"""Gerçek VSTest ve Unity editörü ile Voxel araçlarını sınar. Model kararları sabit."""
import json, os, re, sys, tempfile
from pathlib import Path
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"app"))
import ajan, dosya, gorev, kanit

def tool(name,**args):
    return dict(role="assistant",tool_calls=[dict(id=name,function=dict(name=name,arguments=args))])

def project(root,mode):
    unity=mode!="dotnet"
    def write(file,code):
        path=root/file
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(code,"utf8")
    if unity:
        hub=Path(os.environ["ProgramFiles"])/"Unity/Hub/Editor"
        editor=sorted(hub.glob("*/Editor/Unity.exe"))[-1]
        package=editor.parent/"Data/Resources/PackageManager/BuiltInPackages/com.unity.test-framework/package.json"
        version=json.loads(package.read_text("utf8"))["version"]
        write("Packages/manifest.json",json.dumps({"dependencies":{"com.unity.test-framework":version}}))
        write("ProjectSettings/ProjectVersion.txt","m_EditorVersion: "+editor.parents[1].name+"\n")
        write("Assets/Runtime/Game.asmdef",'{"name":"Game"}')
        write("Assets/Tests/GameTests.asmdef",json.dumps(dict(name="GameTests",references=["Game"],
              optionalUnityReferences=["TestAssemblies"],includePlatforms=["Editor"] if mode=="EditMode" else [])))
        path="Assets/Runtime/Health.cs"
        write(path,"""using UnityEngine;
public class Health : MonoBehaviour {
    public int value = 10;
    public void Damage(int n) { value = value - n; }
}""")
        write("Assets/Tests/HealthTests.cs","""using NUnit.Framework;
using UnityEngine;
public class HealthTests {
    [TestCase(4,6)] [TestCase(15,0)] [TestCase(10,0)]
    public void Damage(int amount,int remaining) {
        var player = new GameObject();
        try {
            var health = player.AddComponent<Health>();
            health.Damage(amount);
            Assert.AreEqual(remaining,health.value);
        } finally { Object.DestroyImmediate(player); }
    }
}""")
        cmd=f'& "{editor}" -batchmode -nographics -runTests -projectPath . -testPlatform {mode} -testResults result.xml'
        return path,cmd,"value - n","Mathf.Max(0, value - n)"
    write("Inventory.csproj",'''<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup><TargetFramework>net10.0</TargetFramework><IsTestProject>true</IsTestProject>
<UseSharedCompilation>false</UseSharedCompilation></PropertyGroup>
<ItemGroup>
<PackageReference Include="Microsoft.NET.Test.Sdk" Version="17.14.1"/>
<PackageReference Include="NUnit" Version="4.3.2"/>
<PackageReference Include="NUnit3TestAdapter" Version="5.0.0"/>
</ItemGroup></Project>''')
    write("Stock.cs","public class Stock { public int Remaining(int count,int sold) => count - sold; }")
    write("StockTests.cs","""using NUnit.Framework;
public class StockTests {
    [TestCase(5,2,3)] [TestCase(0,3,0)] [TestCase(5,5,0)]
    public void Sale(int count,int sold,int expected) {
        Assert.That(new Stock().Remaining(count,sold), Is.EqualTo(expected));
    }
}""")
    return "Stock.cs","dotnet test Inventory.csproj","count - sold","System.Math.Max(0, count - sold)"

def check(base,mode):
    root=base/mode
    path,cmd,old,new=project(root,mode)
    engine=Mock(ctx=24576,ready=True,vision=False)
    s=ajan.Session(engine,root=root,automatic=True)
    memo=gorev.Lessons(root)
    memo.settings(training=True)
    run=tool("powershell",command=cmd)
    engine.chat.side_effect=[dict(content="1. Testi çalıştır\n2. Kodu düzelt\n3. Testi tekrarla"),run,
        tool("read_file",path=path),tool("edit_file",path=path,old=old,new=new),run,dict(content="Bitti.")]
    s.work(path+" dosyasında kalan değer sıfırın altına düşmesin. Kodu düzelt ve test et.","coder","")
    logs=[m["detail"].split("\n",1)[1] for m in s.messages if m.get("detail","").startswith("PS> ")]
    if (len(logs)!=2 or logs[0].startswith("Çıkış kodu 0") or not logs[1].startswith("Çıkış kodu 0")
            or not memo.examples.exists()):
        raise RuntimeError(str([m["text"][:120] for m in s.messages])[-700:]+"\n"+str([l[-450:] for l in logs]))
    rows=[json.loads(x) for x in memo.examples.read_text("utf8").splitlines()]
    assert len(rows)==1 and new in rows[0]["messages"][1]["content"] and rows[0]["meta"]["failures"]==1
    report=dict(mode=mode,command=cmd,outputs=[l[-700:] for l in logs],examples=1)
    if mode!="dotnet":
        xml=(root/"result.xml").read_bytes()
        assert kanit.xml_passed(xml) and ET.fromstring(xml).get("passed")=="3"
        report["result"]=ET.fromstring(xml).attrib
    else:
        assert re.search(r"(?i)(passed|başarılı)\s*:\s*3\b",logs[1]) and "Sale" in logs[0]
    return report

if __name__=="__main__":
    for mode in sys.argv[1:] or ["dotnet","EditMode","PlayMode"]:
        if mode not in ("dotnet","EditMode","PlayMode"):raise ValueError(mode)
        with tempfile.TemporaryDirectory() as tmp, patch.object(dosya,"DATA",Path(tmp)/"local"), \
             patch.object(ajan,"notes",return_value=[]), patch.object(ajan,"near_example",return_value=None), \
             patch.object(ajan,"get_prefs",return_value=""):
            report=check(Path(tmp),mode)
            dosya.atomic(ROOT/f"veri/alistirma/{mode}-proje.json",json.dumps(report,ensure_ascii=False,indent=2).encode())
            print(mode,"geçti",flush=True)
