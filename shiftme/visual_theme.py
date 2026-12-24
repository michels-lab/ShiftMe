"""Michel's Lab visual tokens, adapted from Michel's Life desktop frontend.

Reference: michel-s-life eaaaa6307d334372debce73386ae53825be04283,
src/MichelsLife/frontend/index.html (palette and interactive states only).
Native Tk controls retain keyboard navigation and platform accessibility.
"""
from tkinter import ttk

BG = "#070914"
PANEL = "#11182b"
CARD = "#10172a"
SURFACE = "#151f38"
TEXT = "#eef4ff"
MUTED = "#9aa8c6"
SOFT = "#65718d"
ACCENT = "#75e4ff"
VIOLET = "#a779ff"
BORDER = "#2a3651"
HOVER = "#243b55"
PRESSED = "#1b3049"
DISABLED = "#8997b3"
FONT = ("Segoe UI", 10)


def configure(window):
    window.configure(bg=BG)
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure(".", font=FONT, background=BG, foreground=TEXT,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                    troughcolor=BG, focuscolor=ACCENT)
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD, borderwidth=1, relief="solid")
    style.configure("Surface.TFrame", background=CARD)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Card.TLabel", background=CARD)
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED)
    style.configure("CardTitle.TLabel", background=CARD, foreground=TEXT,
                    font=("Segoe UI", 13, "bold"))
    style.configure("PhaseTitle.TLabel", background=CARD, foreground=ACCENT,
                    font=("Segoe UI", 10, "bold"))
    style.configure("Nav.TButton", background=BG, foreground=MUTED,
                    font=("Segoe UI", 11, "bold"), padding=(13, 7))
    style.map("Nav.TButton", background=[("pressed", PRESSED), ("active", HOVER),
                    ("selected", SURFACE), ("focus", HOVER)],
              foreground=[("selected", ACCENT), ("active", ACCENT), ("focus", ACCENT)],
              bordercolor=[("selected", ACCENT), ("active", ACCENT), ("focus", ACCENT)])
    style.configure("Library.TButton", padding=(12, 8), anchor="w")
    style.configure("Preview.TLabel", background=PANEL, foreground=MUTED, anchor="center")
    style.configure("TButton", background=SURFACE, foreground=TEXT, padding=(10, 6),
                    borderwidth=1, relief="flat", anchor="center")
    style.map("TButton", background=[("disabled", PANEL), ("pressed", PRESSED),
              ("active", HOVER), ("focus", HOVER)],
              foreground=[("disabled", DISABLED), ("active", ACCENT), ("focus", ACCENT)],
              bordercolor=[("disabled", BORDER), ("active", ACCENT), ("focus", ACCENT)])
    style.configure("Accent.TButton", background="#21495a", foreground=ACCENT,
                    font=("Segoe UI", 10, "bold"))
    style.map("Accent.TButton", background=[("disabled", PANEL), ("pressed", "#2f6376"),
              ("active", "#2b546d"), ("focus", "#2b546d")],
              foreground=[("disabled", DISABLED), ("!disabled", ACCENT)],
              bordercolor=[("!disabled", ACCENT)])
    style.configure("Phase.TButton", background=SURFACE, padding=(4, 5))
    style.map("Phase.TButton", background=[("disabled", PANEL), ("pressed", PRESSED),
              ("active", HOVER), ("selected", "#293952"), ("focus", HOVER)],
              foreground=[("disabled", DISABLED), ("selected", ACCENT), ("active", ACCENT)],
              bordercolor=[("selected", ACCENT), ("active", ACCENT), ("focus", ACCENT)])
    style.configure("Monitor.TButton", padding=(5, 3))
    style.configure("Compact.TButton", padding=(5, 4))
    style.configure("TEntry", fieldbackground=SURFACE, foreground=TEXT,
                    insertcolor=TEXT, padding=(5, 4), bordercolor=BORDER)
    style.map("TEntry", bordercolor=[("focus", ACCENT)], fieldbackground=[("disabled", PANEL)])
    style.configure("TCombobox", fieldbackground=SURFACE, background=SURFACE,
                    foreground=TEXT, arrowcolor=ACCENT, padding=(6, 4),
                    selectbackground=HOVER, selectforeground=TEXT)
    style.map("TCombobox", fieldbackground=[("readonly", SURFACE), ("disabled", PANEL)],
              foreground=[("disabled", DISABLED), ("readonly", TEXT)],
              background=[("active", HOVER)], bordercolor=[("focus", ACCENT), ("active", ACCENT)])
    style.configure("TCheckbutton", background=BG, foreground=TEXT,
                    indicatorbackground=SURFACE, indicatorforeground=ACCENT)
    style.configure("Card.TCheckbutton", background=CARD)
    style.map("TCheckbutton", indicatorbackground=[("selected", HOVER), ("active", HOVER)],
              foreground=[("disabled", DISABLED), ("active", ACCENT)])
    style.configure("TLabelframe", background=CARD, bordercolor=BORDER)
    style.configure("TLabelframe.Label", background=CARD, foreground=TEXT)
    style.configure("TProgressbar", background=ACCENT, troughcolor=SURFACE)
    for key, val in {"background": PANEL, "foreground": TEXT,
                     "selectBackground": HOVER, "selectForeground": ACCENT,
                     "font": FONT}.items():
        window.option_add("*TCombobox*Listbox." + key, val)
    return style


def hover_button(button):
    """Give native image/contact buttons the same hover/focus affordance."""
    def on(_):
        button.configure(bg=HOVER, fg=ACCENT, highlightbackground=ACCENT)
    def off(_):
        button.configure(bg=SURFACE, fg=TEXT, highlightbackground=BORDER)
    button.bind("<Enter>", on, add="+")
    button.bind("<Leave>", off, add="+")
    button.bind("<FocusIn>", on, add="+")
    button.bind("<FocusOut>", off, add="+")
