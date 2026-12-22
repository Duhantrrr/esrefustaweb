
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from collections import Counter
import os

# =========================
# FILE FUNCTIONS
# =========================

def read_file(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return [line.rstrip("\r\n") for line in f]

def save_file(lines, filename):
    path = filedialog.asksaveasfilename(
        initialfile=filename,
        defaultextension=".txt",
        filetypes=[("TXT Files", "*.txt")]
    )
    if not path:
        return False

    with open(path, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")
    return True

def browse(entry):
    path = filedialog.askopenfilename(
        filetypes=[("TXT Files", "*.txt"), ("All Files", "*.*")]
    )
    if path:
        entry.delete(0, tk.END)
        entry.insert(0, path)

# =========================
# COMPARATOR
# =========================

def compare_files():
    p1 = entry1.get().strip()
    p2 = entry2.get().strip()

    if not os.path.isfile(p1) or not os.path.isfile(p2):
        messagebox.showerror("Error", "Select two valid files!")
        return

    try:
        a = read_file(p1)
        b = read_file(p2)

        c1 = Counter(a)
        c2 = Counter(b)

        common = c1.keys() & c2.keys()

        duplicates = [
            line for line in a if line in common
        ]

        unique1 = [line for line in a if line not in common]
        unique2 = [line for line in b if line not in common]

        duplicate_count = sum(
            min(c1[x], c2[x]) for x in common
        )

        compare_result.config(
            text=(
                f"FILE 1 TOTAL: {len(a):,}\n"
                f"FILE 2 TOTAL: {len(b):,}\n"
                f"COMMON LINE TYPES: {len(common):,}\n"
                f"COMMON COPIES: {duplicate_count:,}\n"
                f"FILE 1 UNIQUE: {len(unique1):,}\n"
                f"FILE 2 UNIQUE: {len(unique2):,}"
            )
        )

        if messagebox.askyesno("Save", "Save comparison results?"):
            save_file(duplicates, "common_lines.txt")
            save_file(unique1, "file1_unique.txt")
            save_file(unique2, "file2_unique.txt")

    except Exception as e:
        messagebox.showerror("Error", str(e))

# =========================
# DUPLICATE CLEANER
# =========================

def clean_duplicates():
    path = cleaner_entry.get().strip()

    if not os.path.isfile(path):
        messagebox.showerror("Error", "Select a valid TXT file!")
        return

    try:
        lines = read_file(path)

        seen = set()
        cleaned = []
        removed = 0

        for line in lines:
            if line in seen:
                removed += 1
            else:
                seen.add(line)
                cleaned.append(line)

        cleaner_result.config(
            text=(
                f"TOTAL LINES: {len(lines):,}\n\n"
                f"DUPLICATES REMOVED: {removed:,}\n\n"
                f"UNIQUE LINES: {len(cleaned):,}"
            )
        )

        if messagebox.askyesno("Save", "Save cleaned file?"):
            save_file(cleaned, "cleaned_file.txt")

    except Exception as e:
        messagebox.showerror("Error", str(e))

# =========================
# MAIN WINDOW
# =========================

root = tk.Tk()
root.title("TXT MANAGER")
root.geometry("650x600")
root.configure(bg="#10141d")
root.resizable(False, False)

tk.Label(
    root,
    text="TXT MANAGER",
    font=("Arial", 25, "bold"),
    fg="#00e5ff",
    bg="#10141d"
).pack(pady=20)

# TABS

style = ttk.Style()
style.theme_use("clam")

style.configure(
    "TNotebook",
    background="#10141d",
    borderwidth=0
)

style.configure(
    "TNotebook.Tab",
    background="#263445",
    foreground="white",
    padding=[25, 12],
    font=("Arial", 10, "bold")
)

style.map(
    "TNotebook.Tab",
    background=[("selected", "#087e8b")],
    foreground=[("selected", "white")]
)

notebook = ttk.Notebook(root)
notebook.pack(fill="both", expand=True, padx=20, pady=10)

# =========================
# TAB 1
# =========================

tab1 = tk.Frame(notebook, bg="#17202d")
notebook.add(tab1, text="FILE COMPARATOR")

tk.Label(
    tab1, text="COMPARE TWO FILES",
    font=("Arial", 16, "bold"),
    fg="#00e5ff", bg="#17202d"
).pack(pady=20)

entry1 = tk.Entry(
    tab1, width=55,
    bg="#263445", fg="white",
    insertbackground="white"
)
entry1.pack(pady=8)

tk.Button(
    tab1, text="SELECT FILE 1",
    command=lambda: browse(entry1),
    width=22
).pack()

entry2 = tk.Entry(
    tab1, width=55,
    bg="#263445", fg="white",
    insertbackground="white"
)
entry2.pack(pady=12)

tk.Button(
    tab1, text="SELECT FILE 2",
    command=lambda: browse(entry2),
    width=22
).pack()

tk.Button(
    tab1,
    text="COMPARE FILES",
    command=compare_files,
    bg="#087e8b",
    fg="white",
    font=("Arial", 12, "bold"),
    width=25,
    height=2
).pack(pady=20)

compare_result = tk.Label(
    tab1,
    text="Waiting for files...",
    fg="white",
    bg="#17202d",
    font=("Arial", 11),
    justify="left"
)
compare_result.pack(pady=10)

# =========================
# TAB 2
# =========================

tab2 = tk.Frame(notebook, bg="#17202d")
notebook.add(tab2, text="DUPLICATE CLEANER")

tk.Label(
    tab2,
    text="DUPLICATE CLEANER",
    font=("Arial", 16, "bold"),
    fg="#00ff99",
    bg="#17202d"
).pack(pady=30)

cleaner_entry = tk.Entry(
    tab2,
    width=55,
    bg="#263445",
    fg="white",
    insertbackground="white"
)
cleaner_entry.pack(pady=15)

tk.Button(
    tab2,
    text="SELECT TXT FILE",
    command=lambda: browse(cleaner_entry),
    width=25
).pack(pady=10)

tk.Button(
    tab2,
    text="REMOVE DUPLICATES",
    command=clean_duplicates,
    bg="#009b68",
    fg="white",
    font=("Arial", 12, "bold"),
    width=25,
    height=2
).pack(pady=25)

cleaner_result = tk.Label(
    tab2,
    text="Waiting for file...",
    fg="white",
    bg="#17202d",
    font=("Arial", 11),
    justify="left"
)
cleaner_result.pack(pady=15)

tk.Label(
    root,
    text="TXT MANAGER | FILE TOOLS",
    fg="#64748b",
    bg="#10141d"
).pack(pady=10)

root.mainloop()
