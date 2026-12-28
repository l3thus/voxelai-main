"""Eğitim için tanınan test çağrıları ve yerel sonuç denetimi."""
import ast
import re
import xml.etree.ElementTree as ET
from pathlib import Path
import dosya

TEST_FILE=re.compile(r"(?i)(?:^|[/\\])(?:tests?[/\\]|test[^/\\]*\.(?:py|[cm]?js|cs)$|[^/\\]+[._-](?:test|spec)\.(?:py|[cm]?js)$|[^/\\]+tests?\.cs$|conftest\.py$)")
LANG={".py":"Python",".js":"JavaScript",".mjs":"JavaScript",".cjs":"JavaScript",".cs":"C#"}
UNITY=re.compile(r"""(?i)(?:&\s+"[A-Z]:\\Program Files\\Unity\\Hub\\Editor\\[\w.]+\\Editor\\Unity.exe"|Unity(?:\.exe)?) -batchmode (?:-nographics )?-runTests -projectPath \. -testPlatform (?:EditMode|PlayMode) -testResults ([\w-]+\.xml)""")
NODE=re.compile(r"node(?:\.exe)? --test ([\w./\\-]+\.[cm]?js)",re.I)
DOTNET=re.compile(r"dotnet(?:\.exe)? test(?: [\w./\\-]+\.(?:csproj|sln))?(?: --no-restore)?",re.I)

def runner(command):
    for name,pat in (("node",NODE),("dotnet",DOTNET),("unity",UNITY)):
        match=pat.fullmatch(command.strip())
        if match:return name,match.groups()

def read(root,name):
    return dosya.raw(dosya.safe_path(root,name))

def snapshot(session,name,args):
    if name=="run_python":
        test=args["path"]
        if not TEST_FILE.search(test):return
        return ("python",{test:session.seen.get(test)},None)
    spec=runner(args["command"])
    if not spec:return
    kind,groups=spec
    if kind=="dotnet":
        target=args["command"].strip().split()[2:]
        if target and target[0]!="--no-restore" and not dosya.safe_path(session.root,target[0]).is_file():return
    xml=None
    if kind=="node":
        paths=[groups[0]] if TEST_FILE.search(groups[0]) else []
    else:
        names=session.names()
        if len(names)>=1200:return
        paths=[x for x in names if x.lower().endswith(".cs") and TEST_FILE.search(x)]
        if kind=="unity":xml=groups[0]
    if not paths or len(paths)>100:return
    hashes={x:dosya.digest(read(session.root,x)) for x in paths}
    if all(hashes.values()):return (kind,hashes,xml)

def xml_passed(data):
    if not data or b"<!DOCTYPE" in data.upper():return False
    try:
        root=ET.fromstring(data)
        cases=list(root.iter("test-case"))
        return (root.tag=="test-run" and root.get("result")=="Passed" and
                int(root.get("passed","0"))==len(cases)>0 and root.get("failed")=="0" and
                int(root.get("total",len(cases)))==len(cases) and
                all(root.get(k,"0")=="0" for k in ("inconclusive","skipped")) and
                all(x.get("result")=="Passed" for x in cases))
    except (ValueError,ET.ParseError):return False

def python_check(code,output):
    if re.search(r"(?i)\bRan 0 tests?\b|\bno tests ran\b",output):return False
    tree=ast.parse(code)
    count=re.search(r"Ran ([1-9]\d*) tests?\b",output)
    if count:
        skipped=re.search(r"skipped=(\d+)",output)
        if skipped and int(skipped[1])>=int(count[1]):return False
        return bool(re.search(r"(?m)^OK\b",output) and any(
            isinstance(n,ast.Assert) or (isinstance(n,ast.Attribute) and n.attr.startswith("assert"))
            for n in ast.walk(tree)))
    # Tanımlanıp hiç çağrılmayan test fonksiyonu kanıt sayılmaz.
    return any(isinstance(n,ast.Assert) and not isinstance(n.test,ast.Constant) for n in tree.body)

def passed(kind,output):
    if not re.match(r"^Çıkış kodu 0(?:\s|$)",output):return False
    if kind=="node":
        return bool(re.search(r"(?m)^[#ℹ] pass [1-9]\d*\s*$",output)
                    and re.search(r"(?m)^[#ℹ] fail 0\s*$",output)
                    and not re.search(r"(?m)^[#ℹ] (?:fail|cancelled|skipped|todo) [1-9]",output))
    if kind=="dotnet":
        return bool(re.search(r"(?i)(?:passed|başarılı)\s*:\s*[1-9]\d*\b",output)
                    and re.search(r"(?i)(?:failed|başarısız)\s*:\s*0\b",output)
                    and not re.search(r"(?i)(?:failed|başarısız|skipped|atlanan)\s*:\s*[1-9]",output))
    return True

def validate(root,proof,files,output,retested):
    kind,hashes,xml=proof
    lang={"python":"Python","node":"JavaScript","dotnet":"C#","unity":"C#"}[kind]
    if not passed(kind,output) or not all(LANG.get(Path(f).suffix.lower())==lang for f in files):return False
    if xml and not xml_passed(read(root,xml)):return False
    tests=[]
    for test,expected in hashes.items():
        data=read(root,test)
        if not data or dosya.digest(data)!=expected:return False
        code=dosya.decode(data)
        if kind=="python" and not python_check(code,output):return False
        tests.append(code)
    combined="\n".join(tests)
    if kind=="node" and not re.search(r"\b(?:assert|expect)\b",combined):return False
    if lang=="C#" and not re.search(r"\b(?:Assert|Should)\b",combined):return False
    # İlk seferde geçen veya çok dosyalı işlerde kaynak-test ilişkisini ayrıca ara.
    if not retested or len(files)>1:
        for name in files:
            stem=Path(name).stem
            if not re.search(r"(?i)\b"+re.escape(stem)+r"\b",combined):return False
    return True
