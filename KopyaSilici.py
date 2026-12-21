
import tkinter as tk
from tkinter import filedialog, messagebox
from collections import Counter

def select_file(entry):
    path = filedialog.askopenfilename(
        filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")]
    )
    if path:
        entry.delete(0, tk.END)
        entry.insert(0, path)

def compare_files():
    file1 = entry1.get()
    file2 = entry2.get()

    if not file1 or not file2:
        messagebox.showerror("Hata", "İki dosyayı da seç!")
        return

    try:
        with open(file1, "r", encoding="utf-8", errors="replace") as f:
            lines1 = [line.rstrip("\r\n") for line in f]

        with open(file2, "r", encoding="utf-8", errors="replace") as f:
            lines2 = [line.rstrip("\r\n") for line in f]

        counter1 = Counter(lines1)
        counter2 = Counter(lines2)

        common = counter1.keys() & counter2.keys()

        # İki dosyada ortak olan satırları çıkar
        duplicates = sum(min(counter1[x], counter2[x]) for x in common)

        # Sadece bir dosyada bulunan satırları al
        unique = []

        for line in lines1:
            if counter2[line] == 0:
                unique.append(line)
            else:
                counter2[line] -= 1

        remaining = Counter(lines2)
        for line in lines1:
            if remaining[line] > 0:
                remaining[line] -= 1

        for line, count in remaining.items():
            unique.extend([line] * count)

        output = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt")],
            initialfile="unique_lines.txt"
        )

        if not output:
            return

        with open(output, "w", encoding="utf-8") as f:
            for line in unique:
                f.write(line + "\n")

        result.config(
            text=f"İŞLEM TAMAMLANDI!\n\n"
                 f"Dosya 1 satır: {len(lines1):,}\n"
                 f"Dosya 2 satır: {len(lines2):,}\n\n"
                 f"Kopya satır: {duplicates:,}\n"
                 f"Benzersiz satır: {len(unique):,}\n\n"
                 f"Sonuç dosyası kaydedildi!"
        )

    except Exception as e:
        messagebox.showerror("Hata", str(e))


root = tk.Tk()
root.title("TXT FILE COMPARATOR")
root.geometry("550x420")
root.configure(bg="#10141d")
root.resizable(False, False)

title = tk.Label(
    root, text="TXT FILE COMPARATOR",
    font=("Arial", 19, "bold"),
    fg="#00e5ff", bg="#10141d"
)
title.pack(pady=25)

entry1 = tk.Entry(root, width=48, bg="#202938", fg="white")
entry1.pack(pady=8)

tk.Button(
    root, text="SELECT FILE 1",
    command=lambda: select_file(entry1),
    bg="#087e8b", fg="white", width=20
).pack()

entry2 = tk.Entry(root, width=48, bg="#202938", fg="white")
entry2.pack(pady=12)

tk.Button(
    root, text="SELECT FILE 2",
    command=lambda: select_file(entry2),
    bg="#087e8b", fg="white", width=20
).pack()

tk.Button(
    root, text="COMPARE FILES",
    command=compare_files,
    bg="#00a878", fg="white",
    font=("Arial", 12, "bold"),
    width=25, height=2
).pack(pady=25)

result = tk.Label(
    root, text="Waiting for files...",
    fg="white", bg="#10141d",
    font=("Arial", 11)
)
result.pack(pady=5)

root.mainloop()
