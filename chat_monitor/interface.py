"""Aparência e componentes comuns às três interfaces Tkinter."""
import tkinter as tk
from tkinter import ttk

BG = "#f1f5f9"
INK = "#172b43"
MUTED = "#435a72"
BLUE = "#1756a9"


class App(tk.Tk):
    def __init__(self, title, subtitle):
        super().__init__()
        self.title(f"{title} | Projeto 4")
        self.geometry("820x640")
        self.minsize(640, 500)
        self.configure(background=BG)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 11), foreground=INK)
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG)
        style.configure("TLabelframe", background=BG)
        style.configure("TLabelframe.Label", background=BG)
        style.configure("TEntry", padding=5)
        style.configure("Hint.TLabel", foreground=MUTED, padding=(0, 5))
        style.configure("Primary.TButton", background=BLUE, foreground="white", padding=(14, 7))
        style.map("Primary.TButton", background=[("disabled", "#64748b"), ("active", "#1e4380")],
                  foreground=[("disabled", "#e2e8f0")])
        header = tk.Frame(self, bg=INK, padx=24, pady=17)
        header.pack(fill="x")
        tk.Label(header, text=title, bg=INK, fg="white",
                 font=("Segoe UI", 22, "bold")).pack(anchor="w")
        tk.Label(header, text=subtitle, bg=INK, fg="#c1d9ef",
                 font=("Segoe UI", 10)).pack(anchor="w")
        self.body = ttk.Frame(self, padding=20)
        self.body.pack(fill="both", expand=True)
        self.body.columnconfigure(0, weight=1)

    def wrapped_label(self, parent, **options):
        """Ajusta textos de estado e endereços à largura disponível."""
        label = ttk.Label(parent, wraplength=1, **options)
        parent.bind("<Configure>", lambda event: label.configure(
            wraplength=max(1, event.width - 4)), add="+")
        return label


def history(parent):
    panel = ttk.Frame(parent)
    panel.rowconfigure(0, weight=1)
    panel.columnconfigure(0, weight=1)
    text = tk.Text(panel, wrap="word", state="disabled", bg="white", fg=INK,
                   width=1, height=6, relief="flat", padx=12, pady=10,
                   font=("Segoe UI", 11))
    scroll = ttk.Scrollbar(panel, command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.grid(row=0, column=1, sticky="ns")
    text.grid(row=0, column=0, sticky="nsew")
    return text


def append(text, line):
    text.configure(state="normal")
    text.insert("end", line + "\n")
    if int(text.index("end-1c").split(".")[0]) > 3000:
        text.delete("1.0", "2.0")
    text.see("end")
    text.configure(state="disabled")


def field(parent, label, value, width, column):
    box = ttk.Frame(parent)
    box.grid(row=0, column=column, sticky="ew", padx=(0, 8) if column < 2 else 0)
    ttk.Label(box, text=label).pack(anchor="w")
    entry = ttk.Entry(box, width=width, font=("Segoe UI", 11))
    entry.insert(0, value)
    entry.pack(fill="x")
    return entry
