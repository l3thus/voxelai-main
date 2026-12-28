"""Yalnızca sentetik girdilerle gerçek yerel mod geçişini sına."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import motor
motor.DATA=motor.BASE/'Egitim9B'/'gecis'
motor.DATA.mkdir(exist_ok=True)
motor.child_guard()
e=motor.ModeEngine()
base=e.request
def check(path,data=None,timeout=200):
    out=base(path,data,timeout)
    if path.endswith('chat/completions'):
        assert bool(out['choices'][0]['message'].get('reasoning_content'))==data['chat_template_kwargs']['enable_thinking']
    return out
e.request=check
try:
    e.start()
    assert e.ready,e.status
    print(e.status,e.ctx,e.vision,flush=True)
    pid=e.proc.pid
    for coder in [False,True,False]:
        q='10 ile 7 toplamı kaç? Sadece rakam.' if coder else 'Sadece TAMAM yaz.'
        result=e.chat([dict(role='user',content=q)],coder=coder)
        assert e.proc.pid==pid and 'reasoning_content' not in result
        assert [Path(x['path']).name for x in e.request('/lora-adapters') if x['scale']==1]==[e.adapters[coder].name]
        print(e.label(coder),result['content'][:30],flush=True)
finally:e.close()

