"""Onaylanan örnekleri denetle ve yerel eğitim / değerlendirme kopyalarını hazırla."""
import hashlib
import json
import random
import re
import threading
from pathlib import Path
from datetime import datetime

DATA=Path(__file__).resolve().parents[1]/"veri"
LOCK=threading.Lock()
SENSITIVE=re.compile(
    r"-----BEGIN .*PRIVATE KEY|sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w+|AIza[\w-]{30,}|AKIA[A-Z0-9]{16}"
    r"|bearer\s+\S+|(?:password|passwd|şifre|parola|secret|api[_ -]?key|token|authorization)[\"']?\s*[:=]"
    r"|[\w.+-]+@[\w.-]+\.\w+|[a-z]:[\\/]+users[\\/]|/(?:home|Users)/",re.I)

def quality(meta):
    if meta.get("review") in ("approved","corrected"):return 100
    score=75+15*bool(meta.get("failures"))
    if meta.get("files",1)>1:score+=2
    if meta.get("origin")=="exercise":
        n,bad=meta.get("checks"),meta.get("failedBefore")
        if (type(n)!=int or type(bad)!=int or not 1<=bad<=n or n<2
                or not re.fullmatch("[0-9a-f]{64}",meta.get("testId",""))):
            raise ValueError("Eksik sınama kanıtı.")
        score+=min(n,5)+min(bad,3)
    return min(score,99)

def message_id(messages):
    return hashlib.sha256(json.dumps(messages,sort_keys=True).encode()).hexdigest()

def code_check(a,meta):
    if not meta.get("runner"):return
    if meta["runner"] not in ("python","node","dotnet","unity"):raise ValueError("Bilinmeyen test türü.")
    count=meta.get("files",1)
    files=json.loads(a) if count>1 else {"code":a}
    if not isinstance(files,dict) or len(files)!=count or not 1<=count<=8:
        raise ValueError("Kaynak dosyalar eksik.")
    for code in files.values():
        if (not isinstance(code,str) or not code.strip() or code.strip() in ("...","pass")
                or re.search(r"(?m)^\s*(?:<{7}|>{7}|={7}$|\x60{3})",code)):
            raise ValueError("Boş veya tamamlanmamış kaynak.")
        if meta["runner"]=="python":
            import ast
            try:
                if meta.get("fragment"):ast.parse(code)
                else:compile(code,"<örnek>","exec")
            except (ValueError,SyntaxError):raise ValueError("Python sözdizimi geçersiz.") from None

def record(path,question,before,after):
    """Tek bir doğrulanmış kaynak dönüşümünü yerel JSONL havuzuna ekle."""
    return task(path,question,{"kod.py":before},{"kod.py":after},"python",[],{},evidence={"fragment":True})

def task(path,question,before,after,kind,errors,bad,changes=(),*,evidence=None):
    language={"python":"Python","node":"JavaScript","dotnet":"C#","unity":"Unity C#"}[kind]
    if not question.strip() or before==after or not after or len(after)>8:
        return "boyut veya içerik uygun değil"
    if any(SENSITIVE.search(code) or "<|" in code for code in [*after.values(),*before.values(),*bad.values()]):
        return "özel bilgi olabilir"
    # En son başarısız deneme yalnızca girdide kullanılabilir.
    source={**before,**bad}
    if source==after:source=before
    if source.keys()!=after.keys() or all(source[k].strip()==after[k].strip() for k in after):
        return "dosya kümesi tutarsız veya değişiklik yok"
    multi=len(source)>1
    def render(files):
        return json.dumps(files,ensure_ascii=False,sort_keys=True,indent=2) if multi else next(iter(files.values())).strip()
    prompt="Dosya adlarını koru ve yalnızca düzeltilmiş dosyaları aynı JSON biçiminde ver." if multi else "Yanıtta yalnızca düzeltilmiş dosyanın tamamını ver."
    hint=("\nBaşarısız test • "+errors[-1]) if errors and source!=before else ""
    task_text=f"Aşağıdaki {language} kodunu düzelt." if any(source.values()) else f"{language} kodunu oluştur."
    q=question.strip()+hint+"\n\n"+task_text+" "+prompt+"\n\n"+render(source)
    a=render(after)
    meta=dict(runner=kind,files=len(after),failures=len(errors))
    if changes:meta["changes"]=list(changes)
    if errors:meta["error"]=errors[-1]
    if evidence:meta.update(evidence)
    try:
        meta["score"]=quality(meta)
        code_check(a,meta)
    except ValueError as exc:return str(exc)
    return store(path,q,a,meta)

def checked(q,a):
    if not isinstance(q,str) or not isinstance(a,str) or not (0<len(q.strip())<=6000 and 0<len(a.strip())<=14000):
        raise ValueError("Boyut veya içerik uygun değil.")
    if SENSITIVE.search(q+"\n"+a) or "<|" in q+a or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]",q+a):
        raise ValueError("Özel bilgi veya model denetim karakteri olabilir.")
    return [dict(role="user",content=q.strip()),dict(role="assistant",content=a.strip())]

def store(path,q,a,meta):
    import dosya
    try:item={"messages":checked(q,a),"meta":meta}
    except ValueError as exc:return str(exc)
    with LOCK:
        old=path.read_text("utf-8-sig") if path.exists() else ""
        for line in old.splitlines():
            if not line.strip():continue
            user,answer=json.loads(line)["messages"]
            if key_for(user["content"])==key_for(q):
                return "zaten kayıtlı" if answer["content"]==a else "çelişkili yanıt"
        dosya.atomic(path,(old.rstrip()+"\n" if old.strip() else "").encode()+
                     (json.dumps(item,ensure_ascii=False)+"\n").encode())
    return ""

def key_for(q):
    return " ".join(q.casefold().split())

def manage(path,options,*,undo_change=None):
    import dosya
    with LOCK:
        rows=[]
        if path.exists():
            rows=[json.loads(x) for x in path.read_text("utf-8-sig").splitlines() if x.strip()]
        def ident(row):
            return hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest()
        action=options.get("action","list")
        if undo_change:
            match=next((r for r in rows if undo_change in r.get("meta",{}).get("changes",[])
                        and not r["meta"].get("review") and not r["meta"].get("excluded")),None)
            if not match:return False
            options={"id":ident(match)}
            action="exclude"
        if action!="list":
            index=next((i for i,x in enumerate(rows) if ident(x)==options.get("id")),None)
            if index is None:raise ValueError("Kayıt değişti. Listeyi yenile.")
            row=rows[index]
            if action=="delete":rows.pop(index)
            elif action in ("exclude","restore"):
                meta=row.setdefault("meta",{})
                if action=="exclude":meta["excluded"]="undo" if undo_change else "user"
                else:meta.pop("excluded",None)
            elif action=="correct":
                q,a=row["messages"]
                messages=checked(q["content"],options["answer"])
                meta=row.setdefault("meta",{})
                code_check(messages[1]["content"],meta)
                if meta.get("files",1)>1:
                    before=json.loads(a["content"])
                    after=json.loads(messages[1]["content"])
                    if (not isinstance(after,dict) or before.keys()!=after.keys()
                            or not all(isinstance(x,str) for x in after.values())):
                        raise ValueError("Çok dosyalı yanıtta aynı dosya adlarını ve JSON biçimini koru.")
                meta.pop("excluded",None)
                edited=messages!=row["messages"] or meta.get("review")=="corrected"
                meta.update(score=100,review="corrected" if edited else "approved")
                row["messages"]=messages
            else:raise ValueError("Geçersiz işlem.")
            dosya.atomic(path,"".join(json.dumps(x,ensure_ascii=False)+"\n" for x in rows).encode())
            if undo_change:return True
        start=min(max(0,int(options.get("start",0))),max(0,(len(rows)-1)//10*10))
        items=[dict(id=ident(row),messages=row["messages"],meta=row.get("meta",{}))
               for row in reversed(rows[max(0,len(rows)-start-10):len(rows)-start])]
        excluded=sum(bool(r.get("meta",{}).get("excluded")) for r in rows)
        return dict(items=items,start=start,total=len(rows),excluded=excluded)

def inputs(source):
    if source.is_file():
        yield from source.read_text(encoding="utf-8-sig").splitlines()
    for path in sorted((source.parent/"dogrulanmis").glob("*.jsonl")):
        yield from path.read_text(encoding="utf8").splitlines()

def export(source,folder,*,exercise=False):
    unique={}
    code_answers=set()
    categories={}
    if exercise:
        proofs=json.loads((source.parent/"son-kontrol.json").read_text("utf8"))
        verified={p["testId"]:p for p in proofs}
        if len(verified)!=len(proofs):raise ValueError("Yinelenen test kimliği.")
        used=set()
    for i,line in enumerate(inputs(source),1):
        if not line.strip():
            continue
        try:
            row=json.loads(line)
            if row.get("meta",{}).get("excluded"):continue
            if exercise and row.get("meta",{}).get("origin")!="exercise":
                raise ValueError
            question,answer=row["messages"]
            if question.get("role")!="user" or answer.get("role")!="assistant":
                raise ValueError
            q=question["content"].strip()
            a=answer["content"].strip()
            messages=checked(q,a)
            meta=row.get("meta",{})
            code_check(a,meta)
            if exercise:
                proof=verified[meta["testId"]]
                n=meta["checks"]
                if (meta["testId"] in used or quality(meta)!=meta["score"]
                        or proof["messagesId"]!=message_id(messages)
                        or any(proof[k]!=meta[k] for k in ("runner","checks","failedBefore"))
                        or not re.fullmatch("[01]+",proof["before"]) or len(proof["before"])!=n
                        or proof["before"].count("0")!=meta["failedBefore"] or proof["after"]!="1"*n):
                    raise ValueError
                used.add(meta["testId"])
        except (ValueError, KeyError, AttributeError, TypeError):
            raise ValueError(f"{i}. satır geçersiz. user ve assistant mesajlarını kontrol et.")
        key=key_for(q)
        if key in unique and unique[key][1]!=a:
            raise ValueError(f"{i}. satırdaki soru için farklı cevaplar var. Önce tek doğru cevap seç.")
        unique[key]=(q,a)
        if row.get("meta",{}).get("runner"):code_answers.add(a)
        if exercise:categories[a]=row["meta"]["runner"]
    records=list(unique.values())
    if len(records)<2:
        raise ValueError("Biri deneme için en az iki ayrı örnek kaydet. Bunlar yalnız biçim denemesi için yeterli.")
    groups={}
    for q,a in records:
        group=("code",a) if a in code_answers else ("manual",q)
        groups.setdefault(group,[]).append((q,a))
    if len(groups)<2:raise ValueError("Bağımsız sınama için farklı bir çözüm daha gerekli.")
    groups=list(groups.values())
    rng=random.Random(42)
    rng.shuffle(groups)
    target=max(1,round(len(records)*.2))
    train,test=[],[]
    if exercise:
        pools={}
        for group in groups:pools.setdefault(categories[group[0][1]],[]).append(group)
        while len(test)<target and len(groups)>1:
            # Her turda en çok örneği kalan dilden bir çözüm ayır.
            pool=max(pools.values(),key=len)
            group=pool.pop()
            groups.remove(group)
            test.extend(group)
        for group in groups:train.extend(group)
    else:
        for i,group in enumerate(groups):
            (test if len(test)<target and i<len(groups)-1 else train).extend(group)
    folder.mkdir(parents=True,exist_ok=False)
    for name,rows in (("egitim",train),("sinama",test)):
        with (folder/(name+".jsonl")).open("w",encoding="utf8") as f:
            for q,a in rows:
                obj={"messages":[{"role":"user","content":q},{"role":"assistant","content":a}]}
                f.write(json.dumps(obj,ensure_ascii=False)+"\n")
    if exercise:
        from collections import Counter
        report={name:Counter(categories[a] for q,a in rows) for name,rows in (("egitim",train),("sinama",test))}
        (folder/"dagilim.json").write_text(json.dumps(report,indent=2),"utf8")
    return len(train),len(test)

if __name__=="__main__":
    source=DATA/"ornekler.jsonl"
    if not source.is_file() and not any((DATA/"dogrulanmis").glob("*.jsonl")):
        print("Henüz örnek kaydetmedin. Voxel’de Bilgi ve eğitim > Örnek ekle düğmesini kullan.")
    else:
        try:
            folder=DATA/("egitim-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
            train,test=export(source,folder)
            print(f"{train} eğitim ve {test} sınama örneği hazırlandı.\n{folder}")
            print("Hiçbir dosya internete gönderilmedi. Bu adım modeli değiştirmez.")
            print("Özel bilgileri elle de kontrol et. Sonraki adımlar EGITIM.txt içinde.")
        except (ValueError,OSError) as exc:
            print(exc)

