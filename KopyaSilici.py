
import tkinter as tk
from tkinter import filedialog, messagebox
from collections import Counter
import os

# ==============================
# FILE FUNCTIONS
# ==============================

def read_file(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return [line.rstrip("\r\n") for line in f]


def save_file(lines, filename):
    path = filedialog.asksaveasfilename(
        initialfile=filename,
        defaultextension=".txt",
        filetypes=[("Text Files", "*.txt")]
    )

    if not path:
        return False

    with open(path, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")

    return True


def browse(entry):
    path = filedialog.askopenfilename(
        filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")]
    )
    if path:
        entry.delete(0, tk.END)
        entry.insert(0, path)


# ==============================
# SECTION 1: FILE COMPARATOR
# ==============================

def compare_files():
    file1 = comp_entry1.get().strip()
    file2 = comp_entry2.get().strip()

    if not file1 or not file2:
        messagebox.showerror("Error", "Select both files!")
        return

    if not os.path.isfile(file1) or not os.path.isfile(file2):
        messagebox.showerror("Error", "File not found!")
        return

    try:
        lines1 = read_file(file1)
        lines2 = read_file(file2)

        count1 = Counter(lines1)
        count2 = Counter(lines2)

        common = count1.keys() & count2.keys()

        duplicate_lines = [
            line for line in lines1
            if line in common
        ]

        unique1 = [line for line in lines1 if line not in common]
        unique2 = [line for line in lines2 if line not in common]

        duplicate_count = sum(
            min(count1[line], count2[line])
            for line in common
        )

        result = (
            f"FILE 1 LINES: {len(lines1):,}\n"
            f"FILE 2 LINES: {len(lines2):,}\n"
            f"COMMON LINES: {len(common):,}\n"
            f"COMMON COPIES: {duplicate_count:,}\n"
            f"FILE 1 UNIQUE: {len(unique1):,}\n"
            f"FILE 2 UNIQUE: {len(unique2):,}"
        )

        comp_result.config(text=result)

        if messagebox.askyesno("Save", "Save comparison results?"):
            save_file(duplicate_lines, "common_lines.txt")
            save_file(unique1, "file1_unique.txt")
            save_file(unique2, "file2_unique.txt")

    except Exception as e:
        messagebox.showerror("Error", str(e))


# ==============================
# SECTION 2: DUPLICATE CLEANER
# ==============================

def clean_duplicates():
    path = cleaner_entry.get().strip()

    if not path:
        messagebox.showerror("Error", "Select a TXT file!")
        return

    if not os.path.isfile(path):
        messagebox.showerror("Error", "File not found!")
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
                f"TOTAL LINES: {len(lines):,}\n"
                f"DUPLICATES REMOVED: {removed:,}\n"
                f"UNIQUE LINES: {len(cleaned):,}"
            )
        )

        if messagebox.askyesno(
            "Save",
            "Save cleaned TXT file?"
        ):
            save_file(cleaned, "cleaned_file.txt")

    except Exception as e:
        messagebox.showerror("Error", str(e))


# ==============================
# GUI
# ==============================

root = tk.Tk()
root.title("TXT MANAGER")
root.geometry("650x700")
root.configure(bg="#10141d")
root.resizable(False, False)

title = tk.Label(
    root,
    text="TXT MANAGER",
    font=("Arial", 25, "bold"),
    fg="#00e5ff",
    bg="#10141d"
)
title.pack(pady=20)

# COMPARATOR

comp_frame = tk.LabelFrame(
    root,
    text="  01 - FILE COMPARATOR  ",
    font=("Arial", 12, "bold"),
    fg="#00e5ff",
    bg="#17202d",
    padx=15,
    pady=15
)
comp_frame.pack(fill="x", padx=25, pady=10)

comp_entry1 = tk.Entry(
    comp_frame, width=55,
    bg="#263445", fg="white",
    insertbackground="white"
)
comp_entry1.pack(pady=8)

tk.Button(
    comp_frame,
    text="SELECT FILE 1",
    command=lambda: browse(comp_entry1),
    width=20
).pack()

comp_entry2 = tk.Entry(
    comp_frame, width=55,
    bg="#263445", fg="white",
    insertbackground="white"
)
comp_entry2.pack(pady=8)

tk.Button(
    comp_frame,
    text="SELECT FILE 2",
    command=lambda: browse(comp_entry2),
    width=20
).pack()

tk.Button(
    comp_frame,
    text="COMPARE FILES",
    command=compare_files,
    bg="#087e8b",
    fg="white",
    font=("Arial", 11, "bold"),
    width=25,
    height=2
).pack(pady=12)

comp_result = tk.Label(
    comp_frame,
    text="Waiting for files...",
    fg="#ffffff",
    bg="#17202d",
    font=("Arial", 10),
    justify="left"
)
comp_result.pack(pady=5)


# DUPLICATE CLEANER

clean_frame = tk.LabelFrame(
    root,
    text="  02 - DUPLICATE CLEANER  ",
    font=("Arial", 12, "bold"),
    fg="#00ff99",
    bg="#17202d",
    padx=15,
    pady=15
)
clean_frame.pack(fill="x", padx=25, pady=15)

cleaner_entry = tk.Entry(
    clean_frame, width=55,
    bg="#263445", fg="white",
    insertbackground="white"
)
cleaner_entry.pack(pady=10)

tk.Button(
    clean_frame,
    text="SELECT TXT FILE",
    command=lambda: browse(cleaner_entry),
    width=20
).pack()

tk.Button(
    clean_frame,
    text="REMOVE DUPLICATES",
    command=clean_duplicates,
    bg="#009b68",
    fg="white",
    font=("Arial", 11, "bold"),
    width=25,
    height=2
).pack(pady=15)

cleaner_result = tk.Label(
    clean_frame,
    text="Waiting for file...",
    fg="white",
    bg="#17202d",
    font=("Arial", 10),
    justify="left"
)
cleaner_result.pack(pady=5)

footer = tk.Label(
    root,
    text="TXT MANAGER | FILE TOOLS",
    fg="#64748b",
    bg="#10141d",
    font=("Arial", 9)
)
footer.pack(pady=15)

root.mainloop()
