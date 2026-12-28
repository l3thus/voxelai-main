"""Tek Colab koşusunun Qwen3.5-9B PEFT ekini llama.cpp için dönüştür."""
import json, re, sys
from pathlib import Path
import numpy as np
from safetensors.numpy import load_file

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'veri/gguf_lib'))
import gguf

run = sys.argv[1] if len(sys.argv)>1 else '1798326291'
if not re.fullmatch('[0-9]{10}',run): raise ValueError(run)
src = Path(sys.argv[2]) if len(sys.argv)>2 else Path(__file__).parent/f'colab-{run}'
out = (src if len(sys.argv)>2 else root/'model')/f'Voxel-{run}.gguf'
cfg = json.loads((src/'adapter_config.json').read_text('utf8'))
assert (cfg['base_model_name_or_path'],cfg['r'],cfg['lora_alpha']) == ('Qwen/Qwen3.5-9B',8,16)
w = gguf.GGUFWriter(out.with_suffix('.tmp'), 'qwen35')
w.add_type('adapter')
w.add_string('adapter.type','lora')
w.add_float32('adapter.lora.alpha',16.)
names = dict(in_proj_qkv='attn_qkv',out_proj='ssm_out',q_proj='attn_q',
             k_proj='attn_k',v_proj='attn_v',o_proj='attn_output')
# llama.cpp conversion/qwen.py, _reorder_v_heads. 16 K, 32 V, 128 kanallı.
idx = np.arange(4096).reshape(16,2,128).transpose(1,0,2).reshape(-1)
seen=set()
for key,x in load_file(src/'adapter_model.safetensors').items():
    layer,proj,side = re.fullmatch(r'.*language_model\.layers\.(\d+)\.(?:linear_attn|self_attn)\.(\w+)\.lora_([AB])\.weight',key).groups()
    assert np.isfinite(x).all() and x.shape[0 if side=='A' else 1]==8
    if proj=='in_proj_qkv' and side=='B':
        x=np.concatenate((x[:4096],x[4096+idx]))
    if proj=='out_proj' and side=='A':
        x=x[:,idx]
    name=f'blk.{layer}.{names[proj]}.weight.lora_{side.lower()}'
    seen.add(name)
    w.add_tensor(name,np.ascontiguousarray(x))
assert len(seen)==160
w.write_header_to_file()
w.write_kv_data_to_file()
w.write_tensors_to_file()
w.close()
out.with_suffix('.tmp').replace(out)
print(out.name, len(gguf.GGUFReader(str(out)).tensors))
