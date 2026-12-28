"""Açık Türkçe koşullardan zorunlu ve belirsiz durumları çıkar."""
import re
from collections import defaultdict


NAME=r"([\w-]{1,40})"
YES=r"(?:aktif|açık|acik|etkin)"
NO=r"(?:pasif|kapalı|kapali|devre dışı|devre disi)"
PATTERNS=[
    ("needs",rf"{NAME} i[çc]in {NAME} (?:gerekir|gereklidir|gerekli|zorunlu|zorunludur)"),
    ("needs",rf"{NAME} (?:aktifse|açıksa|etkinse) {NAME} {YES}(?: olur| olmalı)?"),
    ("excludes",rf"{NAME} (?:ve|ile) {NAME} (?:birlikte|aynı anda|ayni anda) (?:{YES} )?olamaz"),
    ("excludes",rf"{NAME} (?:aktifse|açıksa|etkinse) {NAME} {NO}(?: olur| olmalı)?"),
    ("one",rf"{NAME} (?:ile|ve) {NAME} (?:seçeneklerinden |seceneklerinden )?(?:tam|yalnızca|sadece) biri {YES}"),
    ("either",rf"{NAME} (?:ve|ile) {NAME} (?:seçeneklerinden |seceneklerinden )?en az biri {YES}"),
    ("yes",rf"{NAME} {YES}"),
    ("no",rf"{NAME} {NO}"),
]
RULES=[(kind,re.compile(regex,re.I)) for kind,regex in PATTERNS]
CASE=str.maketrans("İI","iı")


def consequences(lines):
    # Her koşul aynı zamanda karşıt tersini verir. A -> B, B -> A anlamına gelmez.
    graph=defaultdict(set)
    names={}
    def literal(name):
        key=name.translate(CASE).lower()
        if key not in names:names[key]=(len(names)+1,name)
        return names[key][0]

    def implies(a,b):
        graph[a].add(b)
        graph[-b].add(-a)

    for line in lines:
        for kind,pattern in RULES:
            match=pattern.fullmatch(line)
            if not match:continue
            a=literal(match[1])
            if kind=="yes":implies(-a,a)
            elif kind=="no":implies(a,-a)
            else:
                b=literal(match[2])
                if kind=="needs":implies(a,b)
                if kind in ("one","excludes"):implies(a,-b)
                if kind in ("one","either"):implies(-a,b)
            break
        else:return None

    def reaches_complement(start):
        todo=[start]
        seen=set()
        while todo:
            here=todo.pop()
            if here==-start:return True
            if here not in seen:
                seen.add(here)
                todo.extend(graph[here]-seen)
        return False

    result={}
    for node,name in names.values():
        on=reaches_complement(-node)
        off=reaches_complement(node)
        if on and off:return {}
        result[name]="aktif" if on else "pasif" if off else "belirsiz"
    return result


def context(text):
    """Kural listesi tamamen anlaşılamıyorsa kısmi çıkarımı cevap gibi sunma."""
    if not 10<len(text)<=4000 or "?" not in text:return ""
    parts=re.split(r"[.;\n]+",text.split("?",1)[0])
    lines=[" ".join(p.split()) for p in parts[:-1] if p.strip()]
    if not 2<=len(lines)<=40:return ""
    result=consequences(lines)
    if result is None:return ""
    if not result:return "Kurallarda çelişki var. Hepsini aynı anda sağlayan bir düzen yok."
    query=parts[-1].translate(CASE).lower()
    targets={n:s for n,s in result.items()
             if re.search(r"(?<![\w-])"+re.escape(n.translate(CASE).lower())+r"(?![\w-])",query)}
    selected=targets or result
    return "Kuralların birlikte verdiği sonuç: "+", ".join(f"{n} = {s}" for n,s in selected.items())
