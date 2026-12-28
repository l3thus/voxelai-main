"""Gemini anahtarını yalnız geçerli Windows kullanıcısı için saklar."""
import os
import dosya, medya, motor, telefon

def save_key(value):
    key=medya.validate_gemini_key(value)
    dosya.atomic(motor.DATA/"gemini.dpapi",telefon.protect(key.encode()))

def main():
    import tkinter as tk
    from tkinter import simpledialog, messagebox
    root=tk.Tk()
    root.withdraw()
    title="Voxel • Gemini ayarı"
    try:
        while True:
            key=simpledialog.askstring(title,
                "Gemini API anahtarını Ctrl+V ile yapıştır.\n"
                "Anahtar bu Windows hesabında şifreli saklanır.\n\n"
                "Video özeti istediğinde Google’a herkese açık YouTube\n"
                "bağlantısı ve özet isteği gönderilir. API ücretli olabilir.",
                show="●",parent=root)
            if not key:return
            try:save_key(key)
            except ValueError as exc:
                messagebox.showerror(title,str(exc),parent=root)
                continue
            except OSError:
                messagebox.showerror(title,"Anahtar kaydedilemedi. Windows hesabını ve klasör izinlerini kontrol et.",parent=root)
                return
            info="Anahtar kaydedildi. Sohbete YouTube bağlantısıyla birlikte “izle ve özetle” yaz."
            if os.getenv("GEMINI_API_KEY"):
                info+="\nGEMINI_API_KEY ortam değişkeni etkin olduğu sürece Voxel önce onu kullanır."
            messagebox.showinfo(title,info,parent=root)
            return
    finally:root.destroy()

if __name__=="__main__":
    main()
