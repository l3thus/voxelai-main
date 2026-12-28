"""Koşullar, dışlama, ters çıkarım ve yetersiz bilgi. Serbest metin değerlendirmesi."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
sys.path.insert(1,str(Path(__file__).resolve().parents[1]))
from testler.bagimsiz_9b import LocalModel
import ajan, motor, dosya, kisit

DEV=[
    ("Kuzey için Batı gerekir. Batı için Doğu gerekir. Doğu pasif.", "Kuzey", "PASİF"),
    ("Gök için Deniz gerekir. Deniz aktif. Ada ve Gök birlikte olamaz.", "Gök", "BELİRSİZ"),
    ("Sahil ile Koru seçeneklerinden tam biri aktif. Park için Sahil gerekir. Park aktif.", "Koru", "PASİF"),
    ("Mavi ve Yeşil birlikte olamaz. Sarı için Mavi gerekir. Sarı aktif. Yeşil aktif.", "Mavi", "ÇELİŞKİ"),
]
HOLDOUT=[
    ("Kum için Duru gerekir. Duru ve Yel birlikte olamaz. Yel aktif. Kum ile Kar seçeneklerinden tam biri aktif.", "Kar", "AKTİF"),
    ("Rota için Liman gerekir. Liman için Köprü gerekir. Köprü aktif. Ada pasif.", "Rota", "BELİRSİZ"),
    ("Çam ile Gül seçeneklerinden tam biri aktif. Çam için Nar gerekir. Gül için Nar gerekir. Nar pasif.", "Çam", "ÇELİŞKİ"),
    ("Kaya için Dere gerekir. Dere için Vadi gerekir. Vadi ve Çöl birlikte olamaz. Çöl aktif.", "Kaya", "PASİF"),
]

def ask(facts,target):
    return (facts+f" {target} durumu nedir? Tüm kurallar geçerli. Tek kelimeyle yanıtla. "
            "Kesin açıksa AKTİF, kesin kapalıysa PASİF, iki durum da mümkünse BELİRSİZ, "
            "hiçbir düzen kurallara uymuyorsa ÇELİŞKİ.")

def measure(engine,root,cases):
    guesses=[]
    for facts,target,expected in cases:
        session=ajan.Session(engine,root=root)
        session.work(ask(facts,target),"coder","")
        reply=session.messages[-1]
        if reply["kind"]!="assistant":raise RuntimeError(reply["text"])
        value=reply["text"].strip(" *.\n").partition("\n")[0]
        guesses.append((value[:64],ajan.normal(value)==ajan.normal(expected)))
    return guesses

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--baseline",action="store_true",help="Koşul denetimini kapat")
    args=parser.parse_args()
    engine=LocalModel()
    with (tempfile.TemporaryDirectory() as tmp,patch.object(ajan,"notes",return_value=[]),
          patch.object(kisit,"context",(lambda text:"") if args.baseline else kisit.context),
          patch.object(ajan,"get_prefs",return_value=""),patch.object(ajan,"near_example",return_value=None),
          patch.object(ajan,"TOOLS",[]),patch.object(ajan,"LOCAL_TOOLS",[])):
        motor.DATA=dosya.DATA=root=Path(tmp)
        motor.child_guard()
        try:
            motor.Engine.start(engine)
            if not engine.ready:raise RuntimeError(engine.status)
            for label,cases in [("dev",DEV),("holdout",HOLDOUT)]:
                print(json.dumps({label:measure(engine,root,cases)},ensure_ascii=False),flush=True)
        finally:engine.close()
