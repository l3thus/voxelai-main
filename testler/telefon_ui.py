"""A34 denemesi. Yalnız Voxel düğmeleri ve seçicide deneme dosyalarını gösterir."""
import re,subprocess,sys,xml.etree.ElementTree as ET
from pathlib import Path
adb=Path(__file__).resolve().parents[1]/"veri/android-tools/platform-tools/adb.exe"
raw=subprocess.check_output([str(adb),"exec-out","uiautomator","dump","/dev/tty"],timeout=18)
if b"</hierarchy>" not in raw:
    print("UI unavailable")
    sys.exit()
root=ET.fromstring(raw[raw.index(b"<hierarchy"):raw.index(b"</hierarchy>")+12])
seen=set()
for el in root.iter("node"):
    a=el.attrib
    pkg=a["package"]
    if pkg not in seen:
        print(pkg)
        seen.add(pkg)
    text=(a["text"]+" "+a["content-desc"]).strip()
    kind=a["class"].split(".")[-1]
    if pkg=="tr.voxel.mobile":
        if len(text)>85:text="..."
        if not text and a["clickable"]!="true" and kind!="EditText":continue
    elif "documentsui" in pkg or "myfiles" in pkg:
        if not re.search("VoxelTest|KAYDET|Kaydet|Save|Downloads|İndirilen|Son kullanılan|Son dosya|Ara$|^Tamam$",text,re.I):continue
    else:continue
    print(a["bounds"],kind,text)
