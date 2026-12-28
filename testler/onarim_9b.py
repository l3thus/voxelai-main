"""Gerçek Coder için tek adımlı düzeltme seçimi. Model çıktısı çalıştırılmaz."""
import argparse
import ast
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import motor, kanit, dosya

# Her seçenek sabit bir ifade. Kodda zaten doğru olan satırlar korunmalı.
# (işlev, parametreler, hatalı gövde, test, aday ifadeler, doğru seçenek)
CASES=[
    ("paket","adet, boy","kalan = adet % boy\n    tam = adet // boy\n    return tam",
     "paket(13, 5) == 3 and paket(10, 5) == 2",["tam + 1","tam + (kalan > 0)","kalan","tam - 1"],"B"),
    ("kargo","kg","taban = 30\n    ek = max(kg - 2, 0) * 4\n    return taban - ek",
     "kargo(5) == 42",["ek * 2","taban * ek","taban + ek","ek - taban"],"C"),
    ("bakiye","giris, cikis","net = giris - cikis\n    return min(0, net)",
     "bakiye(17, 9) == 8 and bakiye(3, 7) == 0",["max(0, net)","abs(net)","-net","min(net, 0)"],"A"),
    ("dakika","saat, dk","toplam = saat * 60 + dk\n    return toplam // 60",
     "dakika(2, 12) == 132",["toplam % 60","dk","toplam * 60","toplam"],"D"),
    ("sinir","x, alt, ust","deger = max(alt, x)\n    return max(ust, deger)",
     "sinir(9, 1, 4) == 4",["min(alt, deger)","max(x, ust)","min(ust, deger)","x"],"C"),
    ("puan","a, b","fark = a - b\n    return fark",
     "puan(3, 8) == 5 and puan(8, 3) == 5",["-fark","abs(fark)","max(0, fark)","a + b"],"B"),
    ("tahsil","a, b","brut = a + b\n    kalan = a - b\n    return brut + kalan",
     "tahsil(10, 3) == 6",["brut - kalan","kalan - brut","brut + 1","kalan + 1"],"A"),
    ("kutu","n","ilk = n // 4\n    son = n % 4\n    return ilk",
     "kutu(11) == 8",["ilk + son","ilk * son","son - ilk","ilk * 4"],"D"),
    ("rota","n","gidis = n + 2\n    donus = n - 1\n    return gidis + donus",
     "rota(5) == 8",["gidis * 2","gidis - donus","donus * 2","donus + 2"],"C"),
    ("oran","x","pay = x + 1\n    taban = 3\n    return pay * taban",
     "oran(11) == 4",["pay - taban","pay // taban","taban // pay","pay % taban"],"B"),
    ("saat","m","a = m % 60\n    b = m // 60\n    return a + b",
     "saat(125) == 10",["a - b","b - a","b * 2","a * b"],"D"),
    ("indirim","n","ilk = n // 2\n    ikinci = n // 4\n    return ilk * ikinci",
     "indirim(20) == 5",["ilk - ikinci","ikinci - ilk","ilk + ikinci","ilk // ikinci"],"A"),
]

class Probe(motor.ModeEngine):
    def profiles(self):
        return [(4096,"0",False)]

    def choose(self,prompt):
        params=dict(model="Voxel",messages=[dict(role="user",content=prompt)],
                    chat_template_kwargs={"enable_thinking":False},max_tokens=5,
                    temperature=0,seed=42,grammar='root ::= [ABCD]')
        self.select_adapter(True,params)
        out=self.request("/v1/chat/completions",params)
        return out["choices"][0]["message"]["content"].strip(),out["usage"]["prompt_tokens"]

def write_returns(engine,root):
    """Şıksız ölçüm. Yalnız beklenen ifade ağacıyla eşleşen yanıtı kabul et."""
    tasks=[
        ("stok","gelen, satilan","gelen + satilan","stok(11, 4) == 7","gelen - satilan"),
        ("alan","en, boy","en + boy","alan(3, 7) == 21","en * boy"),
        ("sure","saat, dakika","saat + dakika","sure(2, 5) == 125","saat * 60 + dakika"),
    ]
    hits=0
    for name,args,wrong,check,expected in tasks:
        case=(name,args,"return "+wrong,check,[],"")
        prompt=question(root,case,True)
        params=dict(model="Voxel",messages=[dict(role="user",content=prompt+
                    "\nReplace the incorrect return line. Output only one Python return statement. No markdown.")],
                    chat_template_kwargs={"enable_thinking":False},max_tokens=48,temperature=0,seed=42)
        engine.select_adapter(True,params)
        out=engine.request("/v1/chat/completions",params)
        answer=out["choices"][0]["message"]["content"].strip()
        try:hits+=ast.dump(ast.parse(answer))==ast.dump(ast.parse("return "+expected))
        except (SyntaxError,ValueError):pass
    print(json.dumps(dict(free_return=hits,total=len(tasks))),flush=True)

def question(root,case,context):
    name,params,body,check,options,_=case
    test=f"from islem import {name}\nassert {check}\n"
    source=f"def {name}({params}):\n    {body}\n"
    path=root/"test_islem.py"
    path.write_text(test,"utf8")
    (root/"islem.py").write_text(source,"utf8")
    stamp=dosya.digest(path.read_bytes())
    hint,excerpt=kanit.assertion_details(root,path.name,stamp,2)
    if context:hint+=excerpt
    if not options:return test+"AssertionError\n"+hint+"\n"
    return ("Python test failed. Choose the replacement return expression that fixes it. "
            "Reply with A, B, C or D.\n"+test+"AssertionError\n"+hint+"\n"+
            "\n".join(f"{key}. {expr}" for key,expr in zip("ABCD",options)))

def run(engine,root,context):
    answers=""
    tokens=0
    start=time.monotonic()
    for case in CASES:
        answer,n=engine.choose(question(root,case,context))
        answers+=answer or "?"
        tokens+=n
    correct=sum(c==case[-1] for c,case in zip(answers,CASES))
    print(json.dumps(dict(context=context,answers=answers,correct=correct,total=len(CASES),
                          tokens=tokens,seconds=round(time.monotonic()-start,2))),flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",action="store_true")
    parser.add_argument("--free",action="store_true",help="Şıksız, sistemin normal bellek profiliyle")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        engine=motor.ModeEngine() if args.free else Probe()
        root=Path(tmp)
        motor.DATA=root
        motor.child_guard()
        try:
            # Ölçüm sırasında adaptör değiştirme veya geri alma yok.
            motor.Engine.start(engine)
            if not engine.ready:raise RuntimeError(engine.status+" "+(root/"motor.log").read_text("utf8",errors="replace")[-420:])
            print(motor.QWEN.name,engine.label(True),engine.status,engine.ctx,flush=True)
            if args.free:write_returns(engine,root)
            else:
                run(engine,root,False)
                if not args.baseline:run(engine,root,True)
        finally:engine.close()
