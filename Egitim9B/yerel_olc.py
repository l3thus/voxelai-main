"""Eğitim süreci kapandıktan sonra aynı llama.cpp motorunda eşleştirilmiş A/B."""
from pathlib import Path
import json,shutil,time
import dongu,kabul,motor,dosya,surum,colab_hazirla

def functional_decision(results):
    old,new=[results[key]["details"] for key in ("previous","candidate")]
    if len(old)!=19 or old.keys()!=new.keys():raise ValueError("İşlev sınamaları eksik.")
    for key in old:
        a,b=old[key]["checks"],new[key]["checks"]
        if not a or len(a)!=len(b) or set(a+b)-set("01"):raise ValueError("Eksik kontrol.")
        if any(x["passed"]!=("0" not in x["checks"]) for x in (old[key],new[key])):
            raise ValueError("Tutarsız görev sonucu.")
    lost=[k for k in old if old[k]["passed"] and not new[k]["passed"]]
    gained=[k for k in old if not old[k]["passed"] and new[k]["passed"]]
    return not lost and bool(gained),lost,gained

def finish(work,results):
    outcome=json.loads((work/"kabul.json").read_text("utf8"))
    report=json.loads((work/"egitim.json").read_text("utf8"))
    valid,lost,gained=functional_decision(results)
    old,new=outcome["previous_results"],outcome["candidate_results"]
    ok,reason=surum.decision(report,old,new)
    if not valid:reason="İşlev testlerinde gerileme" if lost else "Yeni işlev başarısı yok"
    folder=motor.LORA_500.parent
    candidate=work/report["model"]
    if (candidate.parent!=work or candidate.name!=outcome["candidate"] or
            surum.digest(candidate)!=report["sha256"] or report["identity"]["adapter"]!=outcome["previous"]):
        raise ValueError("Model ve ölçüm uyuşmuyor.")
    active=surum.current(motor.DATA,folder)
    before=folder/outcome["previous"]
    if before.parent!=folder or surum.digest(before)!=report["identity"]["sha256"]:
        raise ValueError("Önceki sürüm değişmiş.")
    target=folder/candidate.name
    if active not in (before,target):raise ValueError("Etkin sürüm değişmiş.")
    if target.exists() and surum.digest(target)!=report["sha256"]:raise ValueError("Aday özeti değişti.")
    ok=ok and valid
    if ok and active==before:
        if not target.exists():
            with candidate.open("rb") as src,target.open("xb") as dst:shutil.copyfileobj(src,dst)
        if surum.digest(target)!=report["sha256"]:raise ValueError("Kopya değişti.")
        ok,reason=surum.promote(motor.DATA,folder,before,target,report,old,new)
    if not ok and active==target:
        restored=surum.rollback(motor.DATA,folder,target)
        if restored!=before:raise ValueError("Geri dönüş doğrulanamadı.")
        outcome["rolled_back"]=True
    current=surum.current(motor.DATA,folder)
    outcome.update(eligible=ok,activated=current==target,reason=reason,active=current.name,
                   functional_losses=lost,functional_gains=gained)
    dosya.atomic(work/"kabul.json",json.dumps(outcome,ensure_ascii=False,indent=2).encode())
    print(reason,current.name)

def compare(folder):
    work=folder/"yerel-3060"
    report=json.loads((work/"egitim.json").read_text("utf8"))
    identity=report["identity"]
    active=surum.current(motor.DATA,motor.LORA_500.parent)
    candidate=work/report["model"]
    if (candidate.parent!=work or not surum.valid(work,dict(name=candidate.name,sha256=report["sha256"]))
            or active.name!=identity["adapter"] or surum.digest(active)!=identity["sha256"]
            or dongu.fingerprint(folder)!=identity["dataset"] or surum.digest(motor.QWEN)!=identity["base"]):
        raise ValueError("Model veya veri kimliği değişti.")
    train,test=colab_hazirla.examples(folder)
    if (len(train),len(test))!=(report["train_count"],report["test_count"]):raise ValueError("Küme boyutu değişti.")
    pairs=[(q["content"],a["content"]) for q,a in test]
    tasks=kabul.CASES+pairs
    answers=[[],[]]
    def stop():
        if (work/"DUR").exists():raise SystemExit("Kullanıcı durdurdu.")
    def progress(idx,i,text,end,ok):
        answers[idx].append(dict(index=i,answer=text,finish=end,matched=ok))
        dosya.atomic(work/"yanitlar.json",json.dumps(answers,ensure_ascii=False,indent=2).encode())
        if (i+1)%5==0:print(time.strftime("%H:%M:%S"),"Aday" if idx else "Mevcut",i+1,"/",len(tasks),flush=True)
    stop()
    motor.child_guard()
    old,new=kabul.compare(active,candidate,pairs,progress=progress,stop=stop)
    if len(old)!=len(tasks) or len(new)!=len(tasks):raise ValueError("Eksik ölçüm.")
    ok,reason=surum.decision(report,old,new)
    n=len(kabul.CASES)
    outcome=dict(previous=active.name,candidate=candidate.name,previous_results=old,candidate_results=new,
                 initial_loss=report["initial_loss"],final_loss=report["final_loss"],
                 checks=[sum(old[:n]),sum(new[:n])],holdout=[sum(old[n:]),sum(new[n:])],
                 gains=[i for i in range(len(tasks)) if new[i] and not old[i]],
                 regressions=[i for i in range(len(tasks)) if old[i] and not new[i]],
                 eligible=ok,reason=reason,activated=False)
    def save():
        dosya.atomic(work/"kabul.json",json.dumps(outcome,ensure_ascii=False,indent=2).encode())
    outcome["reference_passed"]=ok
    outcome["eligible"]=False
    if ok:outcome["reason"]="İncelenmiş kodla işlev testi bekleniyor"
    save()
    print(outcome,flush=True)

if __name__=="__main__":
    import sys
    compare(Path(sys.argv[1]).resolve())
