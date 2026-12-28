"""Sentetik bir renk kartıyla yerel görsel motoru dene."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from motor import Engine,child_guard
from masaustu import Image,jpeg
from PIL import ImageDraw

def test(e):
    im=Image.new("RGB",(448,320),"white")
    ImageDraw.Draw(im).rectangle((90,40,350,270),fill="red")
    print(e.status,"vision=",e.vision,flush=True)
    assert e.ready and e.vision
    msg=e.chat([{"role":"user","content":[{"type":"image_url","image_url":{"url":jpeg(im)}},{"type":"text","text":"Resimdeki büyük şeklin rengi nedir? Tek kelimeyle Türkçe yanıtla."}]}],limit=100)
    print(msg["content"],e.speed,flush=True)
    assert "kırmızı" in msg["content"].lower()

if __name__=="__main__":
    child_guard()
    e=Engine()
    try:
        e.start()
        test(e)
    finally:
        e.close()
