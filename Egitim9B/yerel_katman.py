"""Qwen3.5-9B Q4_K_M metin katmanlarını GGUF düzeninde sırayla GPU'ya aç."""
from pathlib import Path
import sys, math
import numpy as np
import torch
import torch.nn.functional as F

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"veri/gguf_lib"))
import gguf

DT=torch.bfloat16

def weight(t,device="cuda"):
    if t.tensor_type==gguf.GGMLQuantizationType.F32:
        return torch.from_numpy(t.data.copy()).to(device)
    out=torch.empty(tuple(map(int,reversed(t.shape))),device=device,dtype=DT)
    for start in range(0,len(out),512):
        x=gguf.dequantize(t.data[start:start+512],t.tensor_type)
        out[start:start+len(x)].copy_(torch.from_numpy(x))
    return out

def norm(x,w):
    return F.rms_norm(x.float(),(x.shape[-1],),w,eps=1e-6)

def rope(x):
    # Tek metin dizisinde üç mRoPE ekseninin konumları aynı.
    theta=torch.arange(x.shape[1],device=x.device)[:,None]*1e7**(-torch.arange(32,device=x.device)/32.)
    c,s=theta.cos()[:,None,:],theta.sin()[:,None,:]
    a,b,tail=x.split((32,32,192),-1)
    return torch.cat((a*c-b*s,a*s+b*c,tail),-1)

def delta(q,k,v,beta,g,chunk=32):
    """Gated DeltaNet. GGUF'de V başlıkları K başlığına göre iki grup halinde."""
    b,n,h,d=v.shape
    pad=(-n)%chunk
    def pack(t):
        t=t.transpose(1,2).float()
        return F.pad(t,(0,0,0,pad)).reshape(b,t.shape[1],-1,chunk,t.shape[-1])
    def repeat(x):
        x=pack(x)
        return (x*(x.square().sum(-1,keepdim=True)+1e-6).rsqrt()).repeat(1,2,1,1,1)
    q,k,v=repeat(q)/math.sqrt(d),repeat(k),pack(v)
    beta=pack(beta[...,None])
    g=pack(g[...,None]).cumsum(-2)
    decay=(g-g.transpose(-2,-1)).tril().exp().tril()
    kt=k.transpose(-2,-1)
    # Çapraz terimleri blok içinde sonlu geometrik seriyle çöz.
    p=-((k*beta)@kt*decay).tril(-1)
    inv=torch.eye(chunk,device=k.device)+p
    for _ in range(1,int(math.log2(chunk))):
        p=p@p
        inv=inv+inv@p
    values=inv@(beta*v)
    keys=inv@(beta*k*g.exp())
    att=(q@kt)*decay
    state=k.new_zeros((b,h,d,d))
    out=[]
    for i in range(values.shape[2]):
        end=g[:,:,i,-1:]
        val=values[:,:,i]-keys[:,:,i]@state
        out.append((q[:,:,i]*g[:,:,i].exp())@state+att[:,:,i]@val)
        state=state*end.exp()+(k[:,:,i]*(end-g[:,:,i]).exp()).transpose(-2,-1)@val
    return torch.cat(out,2)[:,:,:n].transpose(1,2)

class Block:
    def __init__(self,base,adapter,i,train=False):
        self.prefix=f"blk.{i}."
        self.w={name[len(self.prefix):]:weight(t) for name,t in base.items() if name.startswith(self.prefix)}
        self.adapter={name:weight(t).requires_grad_(train) for name,t in adapter.items() if name.startswith(self.prefix)}
        if len(self.adapter)!=(8 if i%4==3 else 4):raise ValueError("LoRA katmanı eksik")
    def proj(self,x,name):
        y=F.linear(x.to(DT),self.w[name+".weight"])
        a=self.prefix+name+".weight.lora_"
        if a+"a" in self.adapter:
            return y.float()+2*F.linear(F.linear(x.float(),self.adapter[a+"a"]),self.adapter[a+"b"])
        return y
    def full(self,x):
        b,n,_=x.shape
        q,gate=self.proj(x,"attn_q").view(b,n,16,512).chunk(2,-1)
        k=self.proj(x,"attn_k").view(b,n,4,256)
        v=self.proj(x,"attn_v").view(b,n,4,256)
        q=rope(norm(q,self.w["attn_q_norm.weight"]))
        k=rope(norm(k,self.w["attn_k_norm.weight"]))
        y=F.scaled_dot_product_attention(q.transpose(1,2).to(DT),
            k.transpose(1,2).repeat_interleave(4,1).to(DT),
            v.transpose(1,2).repeat_interleave(4,1).to(DT),is_causal=True)
        return self.proj((y.transpose(1,2)*gate.sigmoid()).reshape(b,n,4096),"attn_output")
    def linear(self,x):
        b,n,_=x.shape
        u=self.proj(x,"attn_qkv").transpose(1,2)
        u=F.conv1d(u,self.w["ssm_conv1d.weight"][:,None,:],padding=3,groups=8192)
        q,k,v=F.silu(u[:,:,:n].transpose(1,2)).reshape(b,n,64,128).split([16,16,32],2)
        beta=self.proj(x,"ssm_beta").float().sigmoid()
        g=self.w["ssm_a"]*F.softplus(self.proj(x,"ssm_alpha").float()+self.w["ssm_dt.bias"])
        y=norm(delta(q,k,v,beta,g),self.w["ssm_norm.weight"]).reshape(b,n,4096)
        return self.proj(y*F.silu(self.proj(x,"attn_gate").float()),"ssm_out")
    def __call__(self,x):
        y=norm(x,self.w["attn_norm.weight"])
        x=x+(self.full(y) if "attn_q.weight" in self.w else self.linear(y))
        y=norm(x,self.w["post_attention_norm.weight"])
        return x+self.proj(F.silu(self.proj(y,"ffn_gate"))*self.proj(y,"ffn_up"),"ffn_down").float()

def check_delta():
    torch.manual_seed(42)
    q,k=[torch.randn(2,67,2,8,device="cuda") for _ in range(2)]
    v=torch.randn(2,67,4,8,device="cuda")
    beta,g=torch.rand_like(v[...,0]),-torch.rand_like(v[...,0])
    y=delta(q,k,v,beta,g)
    q,k=[(x/(x.square().sum(-1,keepdim=True)+1e-6).sqrt()).repeat(1,1,2,1) for x in (q,k)]
    state=0
    ref=[]
    for i in range(q.shape[1]):
        state=state*g[:,i,:,None,None].exp()
        key=k[:,i,:,:,None]
        residual=v[:,i]-(key*state).sum(-2)
        state=state+key*(beta[:,i,:,None]*residual).unsqueeze(-2)
        ref.append((state*q[:,i,:,:,None]).sum(-2)/math.sqrt(8))
    torch.testing.assert_close(y,torch.stack(ref,1),rtol=1e-4,atol=2e-5)
