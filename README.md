# Voxel

Windows için yerel yapay zekâ asistanı. Masaüstü uygulaması ve tarayıcı arayüzü `app/` altında bulunur. [Android istemcisi ve APK sürümleri](https://github.com/l3thus/voxelai) ayrı depodadır.

## Windows üzerinde çalıştırma

1. Python ortamında `python -m pip install -r requirements.txt` komutunu çalıştırın.
2. llama.cpp sunucusunu ve ilgili DLL dosyalarını `motor/` içine yerleştirin. Beklenen dosya `motor/llama-server.exe`.
3. GGUF modellerini `model/` içine koyun. Model seçimi için [app/surum.py](app/surum.py) ve [app/motor.py](app/motor.py) dosyalarına bakın.
4. `VOXEL.cmd` ile başlatın. Yerel araçların izinleri ve telefon eşleştirmesi için [ilk adımları](KURULUM.txt) okuyun.

## Kaynaklar

- `testler/` Python ve JavaScript testlerini içerir.
- `Atolye/` kod düzenleme denemeleri için örnek projedir.
- `Egitim9B/` ve `Astra63/` eğitim ve değerlendirme betiklerini içerir. Eğitim verileri, model ağırlıkları ve yerel çıktılar ayrı tutulur.
