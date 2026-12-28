"""Canlı kurulumdan yalıtılmış 9B başlangıç arızası ve geri dönüş deneyi."""
import json, shutil, sys, tempfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"app"))
import motor, surum, dosya

def verify():
    motor.child_guard()
    current=surum.current(motor.DATA,motor.LORA_500.parent)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        old=folder/current.name
        shutil.copyfile(current,old)
        broken=folder/"Voxel-9999999999.gguf"
        with motor.LORA.open("rb") as f:broken.write_bytes(f.read(128))
        # Geçerli özet, yüklenemeyen GGUF. Asıl ağırlıklara dokunulmaz.
        surum.save(folder,[dict(name=p.name,sha256=surum.digest(p)) for p in (broken,old)])
        with patch.object(motor,"DATA",folder),patch.object(motor,"LORA_500",folder/surum.DEFAULT):
            engine=motor.ModeEngine()
            try:
                assert engine.adapters[1]==broken
                engine.start()
                if not engine.ready:raise RuntimeError(engine.status+"\n"+(folder/"motor.log").read_text("utf8",errors="replace")[-500:])
                assert engine.adapters[1]==old and surum.current(folder,folder)==old
                assert "dönüldü" in engine.status and len(surum.state(folder))==1
                params=dict(model="Voxel",messages=[dict(role="user",content="17 + 8 kaçtır? Yalnız sayıyı yaz.")],
                            max_tokens=32,temperature=0,seed=42,chat_template_kwargs={"enable_thinking":False})
                engine.select_adapter(True,params)
                reply=engine.request("/v1/chat/completions",params)["choices"][0]["message"]["content"].strip()
                scales={Path(x["path"]).name:x["scale"] for x in engine.request("/lora-adapters")}
                assert reply=="25" and scales[old.name]==1 and scales[motor.ASSISTANT_LORA.name]==0,(reply,scales)
                report=dict(base=motor.QWEN.name,fault="truncated GGUF, 128 bytes",status=engine.status,
                            restored=old.name,sha256=surum.digest(old),adapters=scales,answer=reply)
            finally:engine.close()
    assert current==surum.current(motor.DATA,motor.LORA_500.parent)
    dosya.atomic(motor.DATA/"alistirma/geri-donus-9b.json",json.dumps(report,ensure_ascii=False,indent=2).encode())
    print(report)

if __name__=="__main__":verify()
