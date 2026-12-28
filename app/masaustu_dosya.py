"""Windows Masaüstü'nde doğrudan ad arama. Etkin projeyi değiştirmez."""
import ctypes
from pathlib import Path
import re
import stat
import unicodedata

import dosya
import esitle


def normal(text):
    return "".join(c for c in unicodedata.normalize("NFKD",text.casefold().replace("ı","i"))
                   if not unicodedata.combining(c))


def folder():
    # CSIDL_DESKTOPDIRECTORY ayrıca OneDrive'a taşınmış Masaüstü'nü bulur.
    buf=ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None,0x10,None,0,buf)!=0 or not buf.value:
        raise ValueError("Windows Masaüstü klasörünü bulamadım.")
    path=Path(buf.value)
    if not path.is_absolute() or str(path).startswith("\\\\"):
        raise ValueError("Yalnız yerel Masaüstü klasörü destekleniyor.")
    dosya.check_link(path)
    return path


DESKTOP=re.compile(r"\b(?:masa\s*ustu\w*|desktop)\b")
SCREEN=re.compile(r"\b(?:ekran\s*(?:goruntu|resm|alinti)\w*|screen\s*shot\w*)\b")
PHONE=re.compile(r"\b(?:telefon\w*|android\w*|cep telefon\w*)\b")
SEND=re.compile(r"\b(?:at|atar|atsana|gonder|gonderir|gondersene|yolla|yollar|aktar|kopyala)\b")
FIND=re.compile(r"\b(?:bul|bulur|bulsana|ara|arar|listele\w*|goster\w*|neler|hangileri|ne var|var mi|nerede)\b")
REFER=re.compile(r"\b(?:orda\w*|orada\w*|burada\w*|bunu|onu|sunu|dedim ya|bahsediyorum|az once|ayni klasor\w*)\b")
OTHER=re.compile(r"\b(?:proje\w*|esitle\w*|telefondaki|telefonumdaki|indirilenler\w*|belgelerim\w*)\b")
DATE=re.compile(r"\b\d{4}[-_. ]\d{1,2}[-_. ]\d{1,2}\b")
FILE=re.compile(r"[\w-][\w.-]*\.[a-z][a-z0-9]{0,8}\b")
IMAGE=re.compile(r"\b(?:resim\w*|resm\w*|gorsel\w*|fotograf\w*|foto)\b")
IMAGES={".png",".jpeg",".jpg",".gif",".webp",".bmp",".tif",".tiff",".avif"}
IGNORE=re.compile(r"\b(?:dosya\w*|klasor\w*|isimli|adli|adinda\w*|adi|olan\w*|icinde\w*|ve|veya|bir|bu|su|o|bana|benim|bilgisayar\w*|pc\w*|lutfen|ilk|olarak|simdi|en|son|yeni|tum|hepsi\w*|misin|eris|de|da|ki|diye|ya|bak|sadece|yalnizca|tamam|zaman|peki|hadi|hayir|evet|daha|tekrar|ac|goruntule|al|mi)\b")
CORRECTION=re.compile(r"\b(?:bahse[dt]\w*|dedim|dedigim|kastettim|diyorum|degistirdik|yok)\b")


def matches(entries,query):
    """Filtreleri birlikte uygula. Sonuç yoksa daha genel bir dosya seçme."""
    screen=SCREEN.search(query)
    image=IMAGE.search(query)
    quoted=re.search(r"""["“'‘]([^"'”’]+)["”'’]""",query)
    date=DATE.search(query)
    file=FILE.search(query)
    if quoted:
        terms=[quoted[1]]
    elif file and not screen:
        exact=[p for p in entries if normal(p.name)==file[0]]
        if exact:return exact
        terms=[file[0]]
    elif screen or date:
        terms=re.findall(r"\d+",query)
        if date:terms=[date[0],*re.findall(r"\d{4,}",query[date.end():])]
    else:
        rest=query
        for pattern in (DESKTOP,PHONE,FIND,SEND,REFER,IMAGE,IGNORE):
            rest=pattern.sub(" ",rest)
        terms=re.findall(r"[\w-]+(?:\.[\w-]+)*",rest)
    def accepts(p):
        name=normal(p.name)
        if (screen or image) and (p.suffix.lower() not in IMAGES or not p.is_file()):return False
        if screen and not SCREEN.search(name.replace("_"," ")):return False
        return all(t in name for t in terms)
    result=[p for p in entries if accepts(p)]
    if re.search(r"\b(?:en yeni|en son|sonuncu)\b",query) and result:
        result=[max(result,key=lambda p:p.stat().st_mtime_ns)]
    return result


def visible(path):
    try:
        dosya.check_link(path)
        flags=path.stat().st_file_attributes
        return not (flags & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM)
                    or path.name.startswith(".") or path.name.lower()=="desktop.ini")
    except (OSError,ValueError):
        return False


class Desktop:
    def __init__(self):
        self.active=False
        self.names=[]
        self.phone=False
        self.waiting=False

    def answer(self,session,query,history):
        direct=DESKTOP.search(query)
        negative=re.search(r"\b(?:atma\w*|gonderme\w*|yollama\w*|aktarma\w*|istemiyorum|vazgectim|nasil|sadece|yalnizca|iptal)\b",query)
        send=SEND.search(query) and not negative
        find=FIND.search(query)
        target=SCREEN.search(query) or DATE.search(query) or FILE.search(query)
        choice=self.waiting and not negative and not find and (
            target or re.fullmatch(r"(?:telefon(?:uma|a)|onu|bunu|\d{1,6})[.!?]*",query))
        follow=self.active and not OTHER.search(query) and (
            REFER.search(query) or target or send or choice or find and re.search(r"\b(?:dosya\w*|klasor\w*|listele)\b",query))
        if not direct and not follow:return None
        if not (find or send or target or choice or query in {"/masaustu","masaustu"} or direct and CORRECTION.search(query)):
            return None
        if re.search(r"\b(?:sil|tasi|duzenle|olustur|calistir|yeniden adlandir|ekran goruntusu al|uygulama\w*|masaustune|masaustume)\b",query):
            return None
        if session.mobile and not session.pc_access:
            raise ValueError("Masaüstü için PC’de Cihazlar menüsünden bu uygulamaya PC erişimi ver.")
        root=folder()
        query=query.replace(normal(str(root))+"\\","masaustu ").replace(normal(str(root)),"masaustu")
        if re.search(r"[\\/]|\b[a-z]:",query.lstrip("/")):
            return "Masaüstü klasörünün içindeki dosya adını yaz. Alt klasörler bu aramaya dahil değil."
        self.phone=not negative and bool(PHONE.search(query) or self.phone or any(
            PHONE.search(normal(m["content"])) and re.search(r"\b(?:at|gonder|aktar|yolla)\w*",normal(m["content"]))
            for m in history if m["role"]=="user"))
        session.confirm("desktop","Masaüstü",str(root),"Klasördeki dosya ve klasör adlarını listele.")
        if session.stop.is_set() or session.mobile and not session.pc_access:raise InterruptedError
        entries=sorted((p for p in root.iterdir() if visible(p)),key=lambda p:normal(p.name))
        if (choice or follow and not direct and (send and not target or DATE.search(query))) and self.names:
            entries=[p for p in entries if p.name in self.names]
        if choice and query.rstrip(".!?").isdigit() and len(query.rstrip(".!?"))<=3:
            index=int(query.rstrip(".!?"))-1
            found=[p for p in entries if 0<=index<len(self.names) and p.name==self.names[index]]
        elif not (find or send or target or choice) or query=="/masaustu":
            found=entries
        else:
            found=matches(entries,query)
        send=bool(send or choice)
        self.waiting=False
        self.active=True
        self.names=[p.name for p in found]
        if not found:
            return f"{root} içinde eşleşme bulamadım. Dosya adının bir bölümünü veya tarihini yazabilirsin."
        if send and self.phone and len(found)==1 and found[0].is_file():
            return self.transfer(session,root,found[0])
        lines=[f"{i}. "+p.name+("/" if p.is_dir() else "") for i,p in enumerate(found[:150],1)]
        if len(found)>len(lines):lines.append(f"… {len(found)-len(lines)} öğe daha var. Ad veya tarihle daraltabilirsin.")
        if send:
            self.waiting=True
            if len(found)>1:lines.append("Hangisini göndereyim? Numarasını, adını veya tarihini yaz.")
            elif found[0].is_dir():lines.append("Bir klasör seçildi. Aktarmak için tek dosya seç.")
            elif not self.phone:lines.append("Nereye göndereyim?")
        return f"{root} • {len(found)} öğe\n"+"\n".join(lines)

    def transfer(self,session,root,path):
        uid=session.device()
        if not uid:return f"{path.name} bulundu. Aktarmak için önce telefonu eşleştir."
        if not dosya.valid_name(path.name):raise ValueError("Bu dosya aktarıma kapalı.")
        stamp=path.stat()
        session.confirm("desktop",path.name,f"{path}\n→ Telefonun eşitleme klasörü ({uid[:5]})",
                        "Bu dosyanın bir kopyası eşleştirilmiş cihaza açılacak.",force=True)
        if session.device()!=uid or session.mobile and not session.pc_access or folder()!=root:
            raise ValueError("Cihaz veya erişim değişti. Dosya kopyalanmadı.")
        if esitle.path_in(root,path.name).stat()!=stamp:raise ValueError("Dosya değişti. Yeniden seç.")
        result=session.send_phone(path,uid,desktop=True)
        self.phone=False
        return f"{result} dosyasını telefonun eşitleme sırasına ekledim. Teslim henüz doğrulanmadı."
