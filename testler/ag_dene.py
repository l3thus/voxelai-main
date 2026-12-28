"""Voxel'i başlat. İlk 15 dakika sadece Android'in başarılı durum sorgularındaki ağ türü geçişlerini ölç."""
import json, sys, time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import astra

def observe(dispatch,output):
    started=time.monotonic()
    last=started
    steps=[]
    selected=None
    def relay(uid,path,body):
        nonlocal last,selected
        result=dispatch(uid,path,body)
        now=time.monotonic()
        network=body.get("network")
        if path!="state" or now-started>900 or network not in ("wifi","cellular"):
            return result
        if selected is None:
            selected=uid
        if uid!=selected:return result
        if not steps or network!=steps[-1]["network"]:
            steps.append(dict(network=network,at=round(now-started,2),
                              gap=round(now-last,2) if steps else None))
            try:astra.dosya.atomic(output,json.dumps(steps).encode())
            except OSError:pass
        last=now
        return result
    return relay

if __name__=="__main__":
    if astra.RUNTIME.exists():
        raise SystemExit("Açık Voxel oturumuna müdahale edilmedi.")
    output=astra.DATA/"ag-deneme.json"
    astra.dosya.atomic(output,b"[]")
    astra.mobile_api=observe(astra.mobile_api,output)
    astra.main()
