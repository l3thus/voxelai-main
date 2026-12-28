"""Yalnız elle incelenmiş iki sabit 9B çıktısına görevlerin özgün kontrollerini uygula."""
import hashlib,json,sys,tempfile,re
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"Egitim9B"))
import alistirma as al
import dongu, dosya

FOLDER=ROOT/"veri/egitim-20261228-165105-421114"
WORK=FOLDER/"yerel-3060"
APPROVED="9cf1cae606ae485c49201cfe16bd8f67ce6aa6d5949e8cfa33b479d8dbb36715"
def evaluate(kind,entries,out):
    code={r[1]:src for r,src in entries}
    rows=[r for r,src in entries]
    try:
        with tempfile.TemporaryDirectory() as temp,patch.object(al,"source",lambda k,r,f:code[r[1]]):
            results=al.evaluate(kind,rows,True,Path(temp))
    except RuntimeError as exc:
        if len(entries)==1:
            error=re.search(r"error CS\d+",str(exc))
            if not error:raise
            out[rows[0][1]]=dict(passed=False,checks="0"*len(rows[0][4]),error=error[0])
            return
        mid=len(entries)//2
        evaluate(kind,entries[:mid],out)
        evaluate(kind,entries[mid:],out)
        return
    for row,bits in zip(rows,results):
        out[row[1]]=dict(passed="0" not in bits,checks=bits)

def run():
    data=(WORK/"yanitlar.json").read_bytes()
    if hashlib.sha256(data).hexdigest()!=APPROVED:raise ValueError("Yanıtlar değişti, çalıştırma reddedildi.")
    answers=json.loads(data)
    ref={al.source(k,r,True):(k,r) for k,rows in al.GROUPS.items() for r in rows}
    tasks=[ref[t[1]["content"]] for t in dongu.colab.examples(FOLDER)[1]]
    report={}
    for label,items in zip(("previous","candidate"),answers,strict=True):
        assert len(items)==25 and all(x["finish"]=="stop" for x in items)
        results={}
        for kind in al.GROUPS:
            batch=[(r,x["answer"]) for (k,r),x in zip(tasks,items[6:],strict=True) if k==kind]
            evaluate(kind,batch,results)
        report[label]=dict(tasks=sum(r["passed"] for r in results.values()),
            passed=sum(r["checks"].count("1") for r in results.values()),
            total=sum(len(r["checks"]) for r in results.values()),details=results)
        print(label,report[label]["tasks"],"/",len(tasks),report[label]["passed"],"/",report[label]["total"],flush=True)
    for key,v in report["previous"]["details"].items():
        newer=report["candidate"]["details"][key]
        if newer["passed"]!=v["passed"]:print(key,v["checks"],"→",newer["checks"])
    dosya.atomic(WORK/"islev.json",json.dumps(report,indent=2).encode())
    import yerel_olc
    yerel_olc.finish(WORK,report)
if __name__=="__main__":run()
