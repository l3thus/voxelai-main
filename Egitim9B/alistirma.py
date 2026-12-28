"""Sabit örnekleri yerel CPU'da önce hatalı, sonra düzeltilmiş haliyle doğrula."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from textwrap import indent

from alistirma_kod import PYTHON,NODE
from alistirma_cs import CSHARP,UNITY

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"app"))
import dosya,egitim

import ek_gorev as ek
GROUPS={"python":PYTHON+ek.PYTHON,"node":NODE+ek.NODE,"dotnet":CSHARP+ek.CSHARP,"unity":UNITY+ek.UNITY}
EXT={"python":"py","node":"js","dotnet":"cs","unity":"cs"}

def source(kind,row,fixed):
    _,sig,bad,good,_=row
    body=good if fixed else bad
    if kind=="python":return "def "+sig+":\n"+indent(body,"    ")
    if kind=="node":return "function "+sig+" {\n"+indent(body,"  ")+"\n}"
    imports="using System;\n"+("using UnityEngine;\n" if kind=="unity" else "")
    return imports+"public static class Logic\n{\n    public static "+sig+"\n    {\n"+indent(body,"        ")+"\n    }\n}"

def run(args,folder,env):
    flags=getattr(subprocess,"BELOW_NORMAL_PRIORITY_CLASS",0)|getattr(subprocess,"CREATE_NO_WINDOW",0)
    res=subprocess.run(args,cwd=folder,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT,timeout=40,creationflags=flags,encoding="utf8",errors="replace")
    if res.returncode:raise RuntimeError(res.stdout[-1100:])
    return res.stdout

def script(kind,rows,fixed):
    chunks=[]
    for index,row in enumerate(rows):
        name="Case"+str(index)
        checks=row[4]
        target=source(kind,row,fixed)
        if kind=="python":
            chunks.append(target+"\nprint('RESULT', "+", ".join("int("+x+")" for x in checks)+", sep='')")
        elif kind=="node":
            chunks.append("{\n"+target+"\nconsole.log('RESULT'+"+"+".join("Number("+x+")" for x in checks)+");\n}")
        else:
            call=row[1].split("(")[0].split()[-1]
            exprs=[x.replace(call+"(","Logic."+call+"(") for x in checks]
            test='Console.WriteLine("RESULT" + '+ ' + '.join('('+x+' ? "1" : "0")' for x in exprs)+');'
            extra="int[] sample = new int[] {1, 2};" if "sample" in test else ""
            chunks.append("namespace "+name+" {\n"+target+"\nstatic class Checks {public static void Run(){"+extra+test+"}}\n}")
    if kind in {"dotnet","unity"}:
        calls="".join(f"Case{i}.Checks.Run();" for i in range(len(rows)))
        chunks.append("class Program { static void Main(){"+calls+"} }")
    return "\n".join(chunks)

def unity_data():
    hub=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Unity/Hub/Editor"
    for ed in sorted(hub.glob("*/Editor/Data"),reverse=True):
        if (ed/"MonoBleedingEdge/lib/mono/4.5/mcs.exe").is_file():return ed
    raise FileNotFoundError("Unity Mono derleyicisi bulunamadı.")

def evaluate(kind,rows,fixed,folder):
    f=folder/("Program."+EXT[kind])
    f.write_text(script(kind,rows,fixed),"utf8")
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",DOTNET_PROCESSOR_COUNT="1",
             DOTNET_CLI_TELEMETRY_OPTOUT="1",DOTNET_NOLOGO="1",DOTNET_CLI_HOME=str(folder),
             DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE="1",DOTNET_GENERATE_ASPNET_CERTIFICATE="false")
    def execute(*args):return run(list(args),folder,env)
    if kind=="python":result=execute(sys.executable,"-I","-B","-X","utf8",f)
    elif kind=="node":result=execute("node",f)
    elif kind=="dotnet":
        csproj=folder/"Test.csproj"
        csproj.write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework>'
                          '<OutputType>Exe</OutputType><UseSharedCompilation>false</UseSharedCompilation>'
                          '<RunAnalyzers>false</RunAnalyzers><NuGetAudit>false</NuGetAudit></PropertyGroup></Project>',"utf8")
        (folder/"NuGet.Config").write_text("<configuration><packageSources><clear/></packageSources></configuration>","utf8")
        execute("dotnet","build",csproj,"-m:1","--disable-build-servers","--nologo","-v:q")
        result=execute("dotnet",folder/"bin/Debug/net10.0/Test.dll")
    else:
        ed=unity_data()
        mono=ed/"MonoBleedingEdge/bin/mono.exe"
        lib=ed/"MonoBleedingEdge/lib/mono/4.5"
        core=ed/"Managed/UnityEngine"
        env["MONO_PATH"]=str(core)
        execute(mono,lib/"mcs.exe","-r:"+str(core/"UnityEngine.CoreModule.dll"),
                "-r:"+str(lib/"Facades/netstandard.dll"),"-out:Test.exe",f)
        result=execute(mono,"Test.exe")
    results=re.findall(r"(?m)^RESULT([01]+)$",result)
    if len(results)!=len(rows) or any(len(bits)!=len(row[4]) for bits,row in zip(results,rows)):
        raise ValueError("Eksik test çıktısı • "+result[-350:])
    return results

def collect(folder,kinds):
    path=folder/"ornekler.jsonl"
    folder.mkdir(parents=True,exist_ok=True)
    prior=[json.loads(x) for x in path.read_text("utf8").splitlines() if x.strip()] if path.exists() else []
    if any(x.get("meta",{}).get("origin")!="exercise" or x["meta"].get("review") for x in prior):
        raise ValueError("Elle eklenmiş veya düzenlenmiş örnekleri ayrı havuza taşı.")
    excluded={x["meta"]["testId"]:x["meta"]["excluded"] for x in prior if x["meta"].get("excluded")}
    items=[x for x in prior if x["meta"]["runner"] not in kinds]
    previous=folder/"son-kontrol.json"
    report=[r for r in json.loads(previous.read_text("utf8")) if r["runner"] not in kinds] if previous.exists() else []
    for kind in kinds:
        rows=GROUPS[kind]
        with tempfile.TemporaryDirectory() as temp:
            before=evaluate(kind,rows,False,Path(temp))
            after=evaluate(kind,rows,True,Path(temp))
        if len(before)!=len(rows) or len(after)!=len(rows):raise ValueError("Eksik test sonuçları.")
        for row,red,green in zip(rows,before,after):
            name=row[1].split("(")[0].split()[-1]
            if "0" not in red or "0" in green:raise ValueError(f"{kind} {name} • {red} → {green}")
        for row,red,green in zip(rows,before,after):
            name=row[1].split("(")[0].split()[-1]
            file=name+"."+EXT[kind]
            code=source(kind,row,False)
            fixed=source(kind,row,True)
            evidence=dict(origin="exercise",checks=len(green),failedBefore=red.count("0"),
                          testId=hashlib.sha256(json.dumps(row[4]).encode()).hexdigest())
            with tempfile.TemporaryDirectory() as temp:
                one=Path(temp)/"item.jsonl"
                reason=egitim.task(one,row[0],{file:code},{file:fixed},kind,["AssertionError"],{},evidence=evidence)
                if reason:raise ValueError(name+" • "+reason)
                item=json.loads(one.read_text("utf8"))
            if evidence["testId"] in excluded:item["meta"]["excluded"]=excluded[evidence["testId"]]
            items.append(item)
            report.append(dict(runner=kind,name=name,before=red,after=green,
                               messagesId=egitim.message_id(item["messages"]),**evidence))
        print(kind,len(rows),"görev,",sum(map(len,after)),"kontrol",flush=True)
    dosya.atomic(folder/"son-kontrol.json",json.dumps(report,indent=2).encode())
    dosya.atomic(path,"".join(json.dumps(x,ensure_ascii=False)+"\n" for x in items).encode())
    return report

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--grup",choices=list(GROUPS))
    args=parser.parse_args()
    collect(egitim.DATA/"alistirma",[args.grup] if args.grup else GROUPS)
