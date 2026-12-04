import os
import tkinter as tk
from tkinter import filedialog, messagebox

def temizle_ve_kaydet():
    # Arka planda boş bir tkinter penceresi oluştur (dosya seçimi için)
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)

    # Dosya seçme penceresini aç
    dosya_yolu = filedialog.askopenfilename(
        title="Temizlenecek TXT dosyasını seçin",
        filetypes=[("Text Dosyaları", "*.txt"), ("Tüm Dosyalar", "*.*")]
    )

    if not dosya_yolu:
        return # Kullanıcı iptal ettiyse çık

    try:
        with open(dosya_yolu, "r", encoding="utf-8", errors="ignore") as f:
            satirlar = f.readlines()

        yeni_satirlar = []
        silinen_suffix_sayisi = 0

        for satir in satirlar:
            orijinal_satir = satir.strip()
            if not orijinal_satir:
                continue

            # Eğer satırda "|" varsa, ilk "|" işaretinden öncesini al (mail:pass)
            if "|" in orijinal_satir:
                temiz_satir = orijinal_satir.split("|")[0].strip()
                silinen_suffix_sayisi += 1
            else:
                temiz_satir = orijinal_satir

            yeni_satirlar.append(f"{temiz_satir}\n")

        # 1. Kayıt: Orijinal dosyanın üzerine yaz (Bulunduğu konum)
        with open(dosya_yolu, "w", encoding="utf-8") as f:
            f.writelines(yeni_satirlar)

        # 2. Kayıt: İndirilenler klasörüne kopyasını kaydet
        indirilenler = os.path.join(os.path.expanduser("~"), "Downloads")
        if not os.path.exists(indirilenler):
            indirilenler = os.path.join(os.path.expanduser("~"), "İndirilenler")
        
        if os.path.exists(indirilenler):
            dosya_adi = os.path.basename(dosya_yolu)
            isim, uzanti = os.path.splitext(dosya_adi)
            yeni_dosya_yolu = os.path.join(indirilenler, f"{isim}_temiz{uzanti}")
            
            with open(yeni_dosya_yolu, "w", encoding="utf-8") as f:
                f.writelines(yeni_satirlar)
            
            mesaj = (
                f"İşlem Başarılı!\n\n"
                f"Temizlenen satır sayısı: {silinen_suffix_sayisi}\n\n"
                f"1. Dosya güncellendi: {dosya_yolu}\n"
                f"2. Kopyası kaydedildi: {yeni_dosya_yolu}"
            )
        else:
            mesaj = (
                f"İşlem Başarılı!\n\n"
                f"Temizlenen satır sayısı: {silinen_suffix_sayisi}\n\n"
                f"Dosya güncellendi: {dosya_yolu}\n"
                f"(İndirilenler klasörü bulunamadığı için sadece orijinal yerine kaydedildi.)"
            )

        messagebox.showinfo("Bitti", mesaj)

    except Exception as e:
        messagebox.showerror("Hata", f"Dosya işlenirken bir hata oluştu:\n{str(e)}")

if __name__ == "__main__":
    temizle_ve_kaydet()
