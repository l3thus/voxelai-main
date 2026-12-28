"""Proje kayıtlarından bir metin dosyasına sonuç yazan işler için kaynak takibi."""
import re
import dosya
import kanit
from masaustu_dosya import normal

OUTPUT=re.compile(r"(?<![\w./-])([\w/-][\w./-]*\.(?:txt|md|csv|json))"
                  r"(?:\s+dosyasina|['’](?:ya|ye|a|e))\s+[^.!?\n]{0,140}?\b(?:yaz|kaydet|aktar)\b")
SOURCE=re.compile(r"\b(?:projedeki\s+(?:kayit\w*|dosya\w*|belge\w*)|kayitlardan|belgelerden|dosyalardan|kaynaklardan|"
                  r"(?:dosyalari|dosyalarini|kayitlari)\s+(?:oku|incele|karsilastir))\b")
DOC=r"[\w/-][\w./-]*\.(?:txt|md|csv|json|tsv|yaml|yml)"
GROUP=re.compile(rf"(?<![\w./-])({DOC}(?:(?:\s*,\s*|\s+(?:ve|ile)\s+){DOC})*)"
                 r"\s+dosyalarini\s+(?:oku|incele|karsilastir)\b")


class Sources:
    def __init__(self,query):
        query=query.replace("\\","/")
        self.outputs=list(dict.fromkeys(OUTPUT.findall(query))) if SOURCE.search(query) else []
        self.read={}
        self.recheck=set()
        if self.outputs:
            for group in GROUP.findall(query):
                self.recheck.update(p for p in re.findall(DOC,group) if p not in self.outputs)

    def observe(self,name,stamp):
        if self.outputs and stamp and not kanit.TEST_FILE.search(name):
            self.read[name]=stamp
            self.recheck.discard(normal(name.replace("\\","/")))

    def refresh(self,path):
        if path not in self.read:return False
        self.recheck.update(normal(p.replace("\\","/")) for p in self.read)
        self.read.clear()
        return True

    def stale(self,root):
        for path,stamp in self.read.items():
            try:
                if dosya.digest(dosya.raw(dosya.safe_path(root,path)))==stamp:continue
            except (OSError,ValueError):
                pass
            return path

    def guide(self,saved):
        if not self.outputs:return []
        missing=[p for p in self.outputs if p not in saved]
        if not missing:return []
        steps=[]
        if self.recheck:
            steps.append("Güncel içeriğini oku • "+", ".join(sorted(self.recheck)))
        elif self.read:
            steps.append("Okunan kaynaklar • "+", ".join(list(self.read)[-12:]))
            steps.append("Ortak ad ve kodları diğer dosyalarda takip et. İstekteki koşulları ve istisnaları kontrol et.")
        else:
            steps.append("Önce read_file ile ilgili proje kayıtlarını oku. Test dosyası tek başına kaynak değildir.")
        steps.append("Sonucu doğrulayınca dosyaya yaz • "+", ".join(missing))
        steps.append("Kaynaklar çelişirse veya eksikse tahmin etme. Hangi bilginin eksik olduğunu bildir.")
        return steps
