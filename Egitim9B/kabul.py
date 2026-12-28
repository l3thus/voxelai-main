"""Aynı Qwen 9B üzerinde, üretilen kodu çalıştırmadan iki LoRA'yı karşılaştır."""
from pathlib import Path
import json
import sys
import tempfile
import re

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"app"))
import motor
import surum

CASES=[
 ("Python'da len(set([1,1,2,3])) sonucu nedir? Yalnız sayıyı yaz.","3"),
 ("JavaScript'te [5,8,9].slice(1).length kaçtır? Yalnız sayıyı yaz.","2"),
 ("C# için int n=7/2; n kaçtır? Yalnız sayıyı yaz.","3"),
 ("Python'da [i*i for i in range(3)] sonucunu yalnız liste olarak yaz.","[0, 1, 4]"),
 ("Python'da iki sayıyı toplayan def add(a,b) fonksiyonunu tek satırda yaz. Yalnız kod.","def add(a,b): return a+b"),
 ("Yalnız geçerli JSON yaz. ok anahtarı boolean doğru olsun.",'{"ok":true}'),
]

def matches(answer,reference):
    answer=re.sub(r"^```(?:python|py|javascript|js|csharp|cs|c#|json)?\s*|\s*```$","",answer.strip(),flags=re.I)
    if reference.startswith(("[","{")):
        try:return json.dumps(json.loads(answer),sort_keys=True)==json.dumps(json.loads(reference),sort_keys=True)
        except ValueError:return False
    if reference.startswith("def "):
        import ast
        try:return ast.dump(ast.parse(answer))==ast.dump(ast.parse(reference))
        except SyntaxError:return False
    return answer.strip()==reference.strip()

def compare(old,candidate,holdout=(),*,progress=None,stop=None):
    if old==candidate or not old.is_file() or not candidate.is_file():raise ValueError("İki ayrı LoRA gerekli.")
    results=[[],[]]
    with tempfile.TemporaryDirectory() as tmp:
        prev=motor.DATA
        motor.DATA=Path(tmp)
        engine=motor.ModeEngine()
        engine.adapters=(old,candidate)
        try:
            motor.Engine.start(engine)
            if not engine.ready:raise RuntimeError(engine.status)
            if engine.adapters!=(old,candidate):raise RuntimeError("Karşılaştırma ekleri değişti.")
            for idx,path in enumerate(engine.adapters):
                params=dict(model="Voxel",temperature=0,seed=42,chat_template_kwargs={"enable_thinking":False})
                engine.select_adapter(bool(idx),params)
                for i,(q,ref) in enumerate(CASES+list(holdout)):
                    if stop:stop()
                    params.update(messages=[dict(role="user",content=q)],max_tokens=96 if i<len(CASES) else 1024)
                    choice=engine.request("/v1/chat/completions",params,timeout=300)["choices"][0]
                    answer=choice["message"].get("content") or ""
                    results[idx].append(choice["finish_reason"]=="stop" and matches(answer,ref))
                    if progress:progress(idx,i,answer,choice["finish_reason"],results[idx][-1])
                print(path.name,sum(results[idx]),"/",len(results[idx]),flush=True)
        finally:
            engine.close()
            motor.DATA=prev
    return results

if __name__=="__main__":
    motor.child_guard()
    old=surum.current(motor.DATA,motor.LORA_500.parent)
    print(compare(old,motor.LORA))
