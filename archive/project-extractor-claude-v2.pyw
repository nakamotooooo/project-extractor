#!/usr/bin/env python3
"""
Project Extractor - a universal, drag & drop project code extractor.

Features
  * Drag & drop a project folder (or click the drop zone to browse)
  * Auto-detects Next.js, NestJS, Laravel, Django, Flask, FastAPI, Python, generic
  * Toggleable extension badges (click to include / exclude)
  * Editable excluded folders / files (comma separated, wildcards allowed)
  * Prompt box above and below the extracted output (all three are editable)
  * Optional per-file sizes and optional project structure tree
  * Copy output, copy everything (prompt + output + prompt), save to file

Drag & drop needs one small package:   pip install tkinterdnd2
(Without it the app still works - just click the drop zone to browse.)
"""

import os
import sys
import json
import fnmatch
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import font as tkfont
from pathlib import Path
from datetime import datetime

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_OK = True
except ImportError:
    DND_OK = False

# --------------------------------------------------------------------------- #
#  Theme
# --------------------------------------------------------------------------- #
C = {
    "bg": "#12141c", "panel": "#1a1d29", "panel2": "#222638", "border": "#2e3350",
    "text": "#e6e8f2", "muted": "#7d84a6", "accent": "#7c6cff", "accent_h": "#9588ff",
    "accent2": "#2dd4bf", "danger": "#ff6b81", "badge_off": "#2a2e45", "editor": "#0e1018",
}

# --------------------------------------------------------------------------- #
#  Presets (the logic of your original extractor scripts, merged)
# --------------------------------------------------------------------------- #
COMMON_EXCLUDE_DIRS = ["node_modules", ".git", ".vscode", ".idea", "coverage", "logs", "tmp", "temp"]
LOCKS = ["package-lock.json", "yarn.lock", "pnpm-lock.yaml", ".gitignore"]

PRESETS = {
    "nextjs": {
        "label": "Next.js",
        "exts": [".ts", ".js", ".tsx", ".jsx", ".json", ".env", ".env.local", ".env.example", ".hbs",
                 ".html", ".css", ".scss", ".sass", ".less", ".sql", ".graphql", ".gql", ".prisma"],
        "dirs": COMMON_EXCLUDE_DIRS + [".nyc_output", "test", "public", ".next", "out", "build", "dist",
                                       ".vercel", ".netlify"],
        "files": LOCKS + ["next-env.d.ts", "*.spec.ts"],
    },
    "nestjs": {
        "label": "NestJS",
        "exts": [".ts", ".js", ".tsx", ".jsx", ".json", ".env", ".env.local", ".env.example", ".hbs",
                 ".html", ".css", ".scss", ".sass", ".less", ".sql", ".graphql", ".gql", ".prisma"],
        "dirs": COMMON_EXCLUDE_DIRS + [".nyc_output", "test", "public", "dist", "build"],
        "files": LOCKS + ["*.spec.ts"],
    },
    "laravel": {
        "label": "Laravel",
        "exts": [".php", ".blade.php", ".js", ".ts", ".vue", ".json", ".env", ".env.example", ".yml",
                 ".yaml", ".md", ".html", ".css", ".scss", ".sass", ".less", ".sql", ".sh"],
        "dirs": COMMON_EXCLUDE_DIRS + ["vendor", ".github", "storage", "build", "hot", "cache"],
        "files": LOCKS + ["composer.lock", ".env.testing"],
    },
    "django": {
        "label": "Django",
        "exts": [".py", ".pyw", ".pyi", ".html", ".js", ".toml", ".cfg", ".ini", ".yaml", ".yml", ".env",
                 ".env.local", ".env.example", ".sql", ".sh", "requirements.txt", "dockerfile", "makefile"],
        "dirs": COMMON_EXCLUDE_DIRS + ["__pycache__", ".pytest_cache", "venv", "env", ".venv", "virtualenv",
                                       "htmlcov", ".tox", ".mypy_cache", ".ruff_cache", "dist", "build",
                                       "*.egg-info", ".eggs", ".ipynb_checkpoints", "test", "tests",
                                       "staticfiles", "static", "media", "migrations"],
        "files": ["*.pyc", "*.pyo", "*.pyd", ".gitignore", "db.sqlite3", "*.sqlite", "*.db", "test_*.py",
                  "*_test.py"],
    },
    "flask": {
        "label": "Flask",
        "exts": [".py", ".pyw", ".pyi", ".html", ".js", ".toml", ".cfg", ".ini", ".yaml", ".yml", ".env",
                 ".env.local", ".env.example", ".sql", ".sh", "requirements.txt", "dockerfile", "makefile"],
        "dirs": COMMON_EXCLUDE_DIRS + ["__pycache__", ".pytest_cache", "venv", "env", ".venv", "dist",
                                       "build", "*.egg-info", "test", "tests", "static", "instance"],
        "files": ["*.pyc", "*.pyo", "*.pyd", ".gitignore", "*.db", "*.sqlite", "test_*.py", "*_test.py"],
    },
    "fastapi": {
        "label": "FastAPI",
        "exts": [".py", ".pyw", ".pyi", ".html", ".js", ".toml", ".cfg", ".ini", ".yaml", ".yml", ".env",
                 ".env.local", ".env.example", ".sql", ".sh", "requirements.txt", "dockerfile", "makefile"],
        "dirs": COMMON_EXCLUDE_DIRS + ["__pycache__", ".pytest_cache", "venv", "env", ".venv", "dist",
                                       "build", "*.egg-info", "test", "tests"],
        "files": ["*.pyc", "*.pyo", "*.pyd", ".gitignore", "test_*.py", "*_test.py"],
    },
    "python": {
        "label": "Python",
        "exts": [".py", ".pyw", ".pyi", ".html", ".js", ".toml", ".cfg", ".ini", ".yaml", ".yml", ".env",
                 ".env.local", ".env.example", ".sql", ".sh", "requirements.txt", "dockerfile", "makefile"],
        "dirs": COMMON_EXCLUDE_DIRS + ["__pycache__", ".pytest_cache", "venv", "env", ".venv", "dist",
                                       "build", "*.egg-info", "test", "tests"],
        "files": ["*.pyc", "*.pyo", "*.pyd", ".gitignore", "test_*.py", "*_test.py"],
    },
    "generic": {
        "label": "Generic",
        "exts": [".py", ".js", ".ts", ".tsx", ".jsx", ".php", ".java", ".kt", ".go", ".rs", ".rb", ".c",
                 ".cpp", ".h", ".cs", ".swift", ".vue", ".svelte", ".html", ".css", ".scss", ".json",
                 ".yml", ".yaml", ".toml", ".sql", ".sh", ".md", ".env", ".env.example"],
        "dirs": COMMON_EXCLUDE_DIRS + ["dist", "build", "__pycache__", "venv", ".venv", "vendor", "target",
                                       ".next", "out"],
        "files": LOCKS + ["*.min.js", "*.min.css"],
    },
}

BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".svg", ".pdf", ".zip", ".tar", ".gz", ".7z",
    ".rar", ".exe", ".dll", ".so", ".dylib", ".bin", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3",
    ".mp4", ".mov", ".avi", ".wav", ".pyc", ".pyo", ".pyd", ".class", ".jar", ".sqlite", ".db", ".lock",
    ".map", ".psd", ".ai", ".DS_Store",
}


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #
def format_size(n):
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n} B"


def ext_key(name):
    """Badge key for a file: '.blade.php', '.ts', '.env.local', or the whole name (Dockerfile)."""
    low = name.lower()
    if low.endswith(".blade.php"):
        return ".blade.php"
    if low.startswith(".env"):
        return low
    suffix = Path(low).suffix
    return suffix if suffix else low


def detect_project_type(path: Path):
    def read(p):
        try:
            return p.read_text(encoding="utf-8", errors="ignore").lower()
        except Exception:
            return ""

    pkg = path / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            if "next" in deps:
                return "nextjs"
            if "@nestjs/core" in deps:
                return "nestjs"
        except Exception:
            pass
    if any((path / f).exists() for f in ("next.config.js", "next.config.ts", "next.config.mjs")):
        return "nextjs"
    if (path / "nest-cli.json").exists():
        return "nestjs"
    comp = path / "composer.json"
    if (path / "artisan").exists() and comp.exists() and "laravel/framework" in read(comp):
        return "laravel"
    if (path / "manage.py").exists() and "django" in read(path / "manage.py"):
        return "django"
    for f in ("requirements.txt", "pyproject.toml", "setup.py"):
        txt = read(path / f)
        for name in ("django", "flask", "fastapi"):
            if name in txt:
                return name
    if any((path / f).exists() for f in ("setup.py", "pyproject.toml", "requirements.txt", "Pipfile")):
        return "python"
    return "generic"


def looks_binary(raw: bytes):
    return b"\x00" in raw[:4096]


def read_text(path):
    try:
        raw = Path(path).read_bytes()
    except Exception as e:
        return f"[Error reading file: {e}]"
    if looks_binary(raw):
        return None
    for enc in ("utf-8", "utf-8-sig", "latin1", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return "[Could not decode file content]"


def matches(name, patterns):
    return any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(name.lower(), p.lower()) for p in patterns)


def split_csv(s):
    return [x.strip() for x in s.split(",") if x.strip()]


# --------------------------------------------------------------------------- #
#  Widgets
# --------------------------------------------------------------------------- #
class HoverButton(tk.Label):
    def __init__(self, parent, text, command, primary=False, **kw):
        self.base = C["accent"] if primary else C["panel2"]
        self.hover = C["accent_h"] if primary else C["border"]
        super().__init__(parent, text=text, bg=self.base, fg="#ffffff" if primary else C["text"],
                         padx=16, pady=8, cursor="hand2", font=("Segoe UI", 10, "bold"), **kw)
        self.bind("<Enter>", lambda e: self.config(bg=self.hover))
        self.bind("<Leave>", lambda e: self.config(bg=self.base))
        self.bind("<Button-1>", lambda e: command())


class PromptBox(tk.Frame):
    """Header + multi-line editor with placeholder."""

    def __init__(self, parent, title, placeholder):
        super().__init__(parent, bg=C["bg"])
        self.placeholder = placeholder
        self.showing_ph = False
        head = tk.Frame(self, bg=C["bg"])
        head.pack(fill="x", pady=(0, 4))
        tk.Label(head, text=title, bg=C["bg"], fg=C["text"], font=("Segoe UI", 10, "bold")).pack(side="left")
        self.count = tk.Label(head, text="", bg=C["bg"], fg=C["muted"], font=("Segoe UI", 9))
        self.count.pack(side="right")
        wrap = tk.Frame(self, bg=C["border"], padx=1, pady=1)
        wrap.pack(fill="both", expand=True)
        self.text = tk.Text(wrap, height=4, wrap="word", bg=C["panel"], fg=C["text"], relief="flat",
                            insertbackground=C["accent2"], padx=10, pady=8, font=("Segoe UI", 10),
                            selectbackground=C["accent"], undo=True, borderwidth=0)
        sb = ttk.Scrollbar(wrap, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.bind("<FocusIn>", self._focus_in)
        self.text.bind("<FocusOut>", self._focus_out)
        self.text.bind("<<Modified>>", self._modified)
        self._show_ph()

    def _show_ph(self):
        if not self.text.get("1.0", "end-1c"):
            self.showing_ph = True
            self.text.insert("1.0", self.placeholder)
            self.text.config(fg=C["muted"])

    def _focus_in(self, _):
        if self.showing_ph:
            self.text.delete("1.0", "end")
            self.text.config(fg=C["text"])
            self.showing_ph = False

    def _focus_out(self, _):
        self._show_ph()

    def _modified(self, _):
        if self.text.edit_modified():
            n = 0 if self.showing_ph else len(self.text.get("1.0", "end-1c"))
            self.count.config(text=f"{n:,} chars" if n else "")
            self.text.edit_modified(False)

    def get(self):
        return "" if self.showing_ph else self.text.get("1.0", "end-1c").strip()

    def clear(self):
        self.text.delete("1.0", "end")
        self.showing_ph = False
        self._show_ph()


# --------------------------------------------------------------------------- #
#  Main app
# --------------------------------------------------------------------------- #
class App:
    def __init__(self, root):
        self.root = root
        root.title("Project Extractor")
        root.geometry("1120x900")
        root.minsize(860, 680)
        root.configure(bg=C["bg"])

        self.project = None
        self.ptype = "generic"
        self.files = []          # dicts: rel, abs, size, ext
        self.enabled = {}        # ext -> bool
        self.badges = {}         # ext -> label widget
        self.cache = {}          # abs path -> text (None = binary)
        self.show_sizes = tk.BooleanVar(value=True)
        self.show_tree = tk.BooleanVar(value=True)
        self.max_kb = tk.IntVar(value=1024)
        self.dirs_var = tk.StringVar()
        self.files_var = tk.StringVar()

        self._style()
        self._build()
        self._draw_drop()
        if DND_OK:
            for w in (self.drop, root):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
            self.drop.dnd_bind("<<DropEnter>>", lambda e: self._draw_drop(hover=True))
            self.drop.dnd_bind("<<DropLeave>>", lambda e: self._draw_drop())

    # ---------------------------------------------------------------- style
    def _style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("Vertical.TScrollbar", background=C["panel2"], troughcolor=C["bg"], bordercolor=C["bg"],
                    arrowcolor=C["muted"], lightcolor=C["panel2"], darkcolor=C["panel2"])
        s.map("Vertical.TScrollbar", background=[("active", C["border"])])
        s.configure("TCheckbutton", background=C["bg"], foreground=C["text"], font=("Segoe UI", 9))
        s.map("TCheckbutton", background=[("active", C["bg"])], foreground=[("active", C["accent2"])])
        mono = [f for f in ("JetBrains Mono", "Cascadia Code", "Consolas", "Menlo", "DejaVu Sans Mono")
                if f in tkfont.families()]
        self.mono = (mono[0] if mono else "Courier", 10)

    # ---------------------------------------------------------------- layout
    def _build(self):
        # header
        head = tk.Frame(self.root, bg=C["bg"])
        head.pack(fill="x", padx=18, pady=(14, 8))
        tk.Label(head, text="{ }", bg=C["accent"], fg="white", font=("Consolas", 14, "bold"),
                 padx=8).pack(side="left")
        tk.Label(head, text="  Project Extractor", bg=C["bg"], fg=C["text"],
                 font=("Segoe UI", 17, "bold")).pack(side="left")
        tk.Label(head, text="  turn any codebase into one clean prompt", bg=C["bg"], fg=C["muted"],
                 font=("Segoe UI", 10)).pack(side="left", pady=(6, 0))
        self.type_pill = tk.Label(head, text="no project", bg=C["panel2"], fg=C["muted"], padx=12, pady=4,
                                  font=("Segoe UI", 9, "bold"))
        self.type_pill.pack(side="right")

        # action bar (bottom)
        bar = tk.Frame(self.root, bg=C["bg"])
        bar.pack(side="bottom", fill="x", padx=18, pady=(6, 14))
        HoverButton(bar, "📋  Copy Output", self.copy_output).pack(side="left", padx=(0, 8))
        HoverButton(bar, "🧩  Copy Everything", self.copy_all, primary=True).pack(side="left", padx=(0, 8))
        HoverButton(bar, "💾  Save…", self.save).pack(side="left", padx=(0, 8))
        HoverButton(bar, "🗑  Clear All", self.clear_all).pack(side="left")
        self.status = tk.Label(bar, text="Ready", bg=C["bg"], fg=C["muted"], font=("Segoe UI", 9))
        self.status.pack(side="right")

        # vertical split: prompt top / center / prompt bottom
        pw = tk.PanedWindow(self.root, orient="vertical", bg=C["bg"], sashwidth=8, sashrelief="flat",
                            borderwidth=0, opaqueresize=True)
        pw.pack(fill="both", expand=True, padx=18)

        self.top = PromptBox(pw, "✍️  Prompt before the code",
                             "Write your instructions here, e.g. “You are a senior engineer. Review this project…”")
        self.bottom = PromptBox(pw, "🎯  Prompt after the code",
                                "Write your closing request here, e.g. “Now find bugs and suggest improvements.”")
        mid = tk.Frame(pw, bg=C["bg"])
        pw.add(self.top, minsize=90, height=120, stretch="never")
        pw.add(mid, minsize=320, stretch="always")
        pw.add(self.bottom, minsize=90, height=120, stretch="never")

        # drop zone
        self.drop = tk.Canvas(mid, height=84, bg=C["bg"], highlightthickness=0, cursor="hand2")
        self.drop.pack(fill="x", pady=(8, 8))
        self.drop.bind("<Configure>", lambda e: self._draw_drop())
        self.drop.bind("<Button-1>", lambda e: self.browse())

        # options row
        opt = tk.Frame(mid, bg=C["bg"])
        opt.pack(fill="x")
        ttk.Checkbutton(opt, text="Show file sizes", variable=self.show_sizes,
                        command=self.generate).pack(side="left", padx=(0, 14))
        ttk.Checkbutton(opt, text="Include structure tree", variable=self.show_tree,
                        command=self.generate).pack(side="left", padx=(0, 14))
        tk.Label(opt, text="Max file KB", bg=C["bg"], fg=C["muted"], font=("Segoe UI", 9)).pack(side="left")
        sp = tk.Spinbox(opt, from_=1, to=100000, width=7, textvariable=self.max_kb, bg=C["panel"],
                        fg=C["text"], relief="flat", buttonbackground=C["panel2"], insertbackground=C["text"],
                        command=self.generate)
        sp.pack(side="left", padx=6)
        sp.bind("<Return>", lambda e: self.generate())
        HoverButton(opt, "↻ Rescan", self.rescan).pack(side="right")
        HoverButton(opt, "↺ Reset preset", self.reset_preset).pack(side="right", padx=8)

        # exclusion entries
        ex = tk.Frame(mid, bg=C["bg"])
        ex.pack(fill="x", pady=(8, 0))
        ex.columnconfigure(1, weight=1)
        for r, (lbl, var) in enumerate((("Exclude folders", self.dirs_var), ("Exclude files", self.files_var))):
            tk.Label(ex, text=lbl, bg=C["bg"], fg=C["muted"], font=("Segoe UI", 9), width=14,
                     anchor="w").grid(row=r, column=0, pady=2)
            e = tk.Entry(ex, textvariable=var, bg=C["panel"], fg=C["text"], relief="flat",
                         insertbackground=C["accent2"], font=("Segoe UI", 9))
            e.grid(row=r, column=1, sticky="ew", ipady=4, pady=2)
            e.bind("<Return>", lambda ev: self.rescan())

        # badges
        bh = tk.Frame(mid, bg=C["bg"])
        bh.pack(fill="x", pady=(10, 4))
        tk.Label(bh, text="🏷  Extensions  (click to toggle)", bg=C["bg"], fg=C["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        for txt, val in (("None", False), ("All", True)):
            l = tk.Label(bh, text=txt, bg=C["bg"], fg=C["accent2"], cursor="hand2", font=("Segoe UI", 9, "underline"))
            l.pack(side="right", padx=6)
            l.bind("<Button-1>", lambda e, v=val: self.set_all(v))
        self.badge_frame = tk.Frame(mid, bg=C["bg"], height=30)
        self.badge_frame.pack(fill="x")
        self.badge_frame.bind("<Configure>", lambda e: self._layout_badges())

        # output
        oh = tk.Frame(mid, bg=C["bg"])
        oh.pack(fill="x", pady=(10, 4))
        tk.Label(oh, text="📄  Extracted output  (editable)", bg=C["bg"], fg=C["text"],
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        self.stats = tk.Label(oh, text="", bg=C["bg"], fg=C["accent2"], font=("Segoe UI", 9))
        self.stats.pack(side="right")
        wrap = tk.Frame(mid, bg=C["border"], padx=1, pady=1)
        wrap.pack(fill="both", expand=True)
        self.out = tk.Text(wrap, wrap="none", bg=C["editor"], fg=C["text"], relief="flat", font=self.mono,
                           insertbackground=C["accent2"], padx=12, pady=10, selectbackground=C["accent"],
                           undo=True, borderwidth=0)
        ys = ttk.Scrollbar(wrap, command=self.out.yview)
        xs = ttk.Scrollbar(wrap, orient="horizontal", command=self.out.xview)
        self.out.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.out.pack(side="left", fill="both", expand=True)
        self.out.tag_configure("hdr", foreground=C["accent2"])

    # ---------------------------------------------------------------- drop zone
    def _draw_drop(self, hover=False):
        c = self.drop
        c.delete("all")
        w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 84)
        col = C["accent2"] if hover else (C["accent"] if not self.project else C["border"])
        c.create_rectangle(3, 3, w - 3, h - 3, outline=col, dash=(7, 5), width=2,
                           fill=C["panel2"] if hover else C["panel"])
        if self.project:
            c.create_text(w / 2, h / 2 - 11, text=f"📂  {self.project.name}", fill=C["text"],
                          font=("Segoe UI", 13, "bold"))
            c.create_text(w / 2, h / 2 + 13, text=f"{self.project}   •   drop another folder or click to change",
                          fill=C["muted"], font=("Segoe UI", 9))
        else:
            msg = "Drop your project folder here" if DND_OK else "Click to choose your project folder"
            c.create_text(w / 2, h / 2 - 11, text=f"⬇  {msg}", fill=C["text"], font=("Segoe UI", 13, "bold"))
            sub = "or click to browse" if DND_OK else "drag & drop: pip install tkinterdnd2"
            c.create_text(w / 2, h / 2 + 13, text=sub, fill=C["muted"], font=("Segoe UI", 9))

    def _on_drop(self, event):
        try:
            items = self.root.tk.splitlist(event.data)
        except Exception:
            items = [event.data]
        self._draw_drop()
        if items:
            p = Path(items[0])
            self.load_project(p if p.is_dir() else p.parent)

    def browse(self):
        d = filedialog.askdirectory(title="Choose project folder")
        if d:
            self.load_project(Path(d))

    # ---------------------------------------------------------------- project logic
    def load_project(self, path: Path):
        self.project = path.resolve()
        self.ptype = detect_project_type(self.project)
        self.enabled = {}
        self.cache = {}
        self._apply_preset_fields()
        self._scan(use_preset=True)
        self._draw_drop()
        self.type_pill.config(text=f"✔ {PRESETS[self.ptype]['label']}", bg=C["accent"], fg="white")

    def _apply_preset_fields(self):
        p = PRESETS[self.ptype]
        self.dirs_var.set(", ".join(p["dirs"]))
        self.files_var.set(", ".join(p["files"]))

    def reset_preset(self):
        if not self.project:
            return
        self._apply_preset_fields()
        self.enabled = {}
        self._scan(use_preset=True)

    def rescan(self):
        if self.project:
            self._scan(use_preset=False)

    def _scan(self, use_preset):
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        ex_dirs, ex_files = split_csv(self.dirs_var.get()), split_csv(self.files_var.get())
        found = []
        for root_, dirs, files in os.walk(self.project):
            dirs[:] = [d for d in dirs if not matches(d, ex_dirs)]
            for f in files:
                key = ext_key(f)
                if key in BINARY_EXTS or matches(f, ex_files):
                    continue
                ap = Path(root_) / f
                try:
                    size = ap.stat().st_size
                except OSError:
                    continue
                rel = ap.relative_to(self.project).as_posix()
                found.append({"rel": rel, "abs": str(ap), "size": size, "ext": key})
        found.sort(key=lambda d: (d["rel"].count("/") > 0, d["rel"].lower()))
        self.files = found

        preset_exts = set(PRESETS[self.ptype]["exts"])
        for f in found:
            if f["ext"] not in self.enabled:
                self.enabled[f["ext"]] = f["ext"] in preset_exts
        self._build_badges()
        self.generate()
        self.root.config(cursor="")

    # ---------------------------------------------------------------- badges
    def _build_badges(self):
        for b in self.badges.values():
            b.destroy()
        self.badges = {}
        counts = {}
        for f in self.files:
            counts[f["ext"]] = counts.get(f["ext"], 0) + 1
        for ext, n in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
            lb = tk.Label(self.badge_frame, text=f"{ext}  {n}", padx=11, pady=4, cursor="hand2",
                          font=("Segoe UI", 9, "bold"))
            lb.bind("<Button-1>", lambda e, x=ext: self.toggle(x))
            self.badges[ext] = lb
            self._style_badge(ext)
        self._layout_badges()

    def _style_badge(self, ext):
        on = self.enabled.get(ext, False)
        self.badges[ext].config(bg=C["accent"] if on else C["badge_off"], fg="white" if on else C["muted"])

    def _layout_badges(self):
        width = self.badge_frame.winfo_width()
        if width < 50:
            return
        x = y = 0
        rowh = 0
        for lb in self.badges.values():
            lb.update_idletasks()
            w, h = lb.winfo_reqwidth(), lb.winfo_reqheight()
            if x + w > width and x > 0:
                x, y = 0, y + rowh + 6
            lb.place(x=x, y=y)
            x += w + 6
            rowh = h
        self.badge_frame.config(height=max(y + rowh, 30))

    def toggle(self, ext):
        self.enabled[ext] = not self.enabled.get(ext, False)
        self._style_badge(ext)
        self.generate()

    def set_all(self, val):
        for ext in self.badges:
            self.enabled[ext] = val
            self._style_badge(ext)
        self.generate()

    # ---------------------------------------------------------------- output
    def _tree(self, paths, sizes):
        root = {}
        for p in paths:
            node = root
            parts = p.split("/")
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = p
        lines = [f"{self.project.name}/"]

        def walk(node, prefix):
            items = sorted(node.items(), key=lambda kv: (not isinstance(kv[1], dict), kv[0].lower()))
            for i, (name, val) in enumerate(items):
                last = i == len(items) - 1
                branch = "└── " if last else "├── "
                if isinstance(val, dict):
                    lines.append(f"{prefix}{branch}{name}/")
                    walk(val, prefix + ("    " if last else "│   "))
                else:
                    sz = f" ({format_size(sizes[val])})" if self.show_sizes.get() else ""
                    lines.append(f"{prefix}{branch}{name}{sz}")

        walk(root, "")
        return "\n".join(lines)

    def generate(self):
        if not self.project:
            return
        try:
            limit = max(1, int(self.max_kb.get())) * 1024
        except (tk.TclError, ValueError):
            limit = 1024 * 1024
        chosen, skipped = [], 0
        for f in self.files:
            if not self.enabled.get(f["ext"]):
                continue
            if f["size"] > limit:
                skipped += 1
                continue
            if f["abs"] not in self.cache:
                self.cache[f["abs"]] = read_text(f["abs"])
            if self.cache[f["abs"]] is None:
                skipped += 1
                continue
            chosen.append(f)

        total = sum(f["size"] for f in chosen)
        label = PRESETS[self.ptype]["label"]
        sizes = {f["rel"]: f["size"] for f in chosen}
        parts = [f"{label} Code Extraction\n"
                 f"Generated: {datetime.now():%Y-%m-%d %H:%M:%S}\n"
                 f"Project: {self.project}\n"
                 f"Files: {len(chosen)} ({total:,} bytes)\n" + "=" * 80 + "\n"]
        if self.show_tree.get() and chosen:
            parts.append("PROJECT STRUCTURE\n" + self._tree([f["rel"] for f in chosen], sizes) + "\n")
        for f in chosen:
            body = self.cache[f["abs"]]
            if not body.endswith("\n"):
                body += "\n"
            size = f" ({format_size(f['size'])})" if self.show_sizes.get() else ""
            parts.append(f"### {f['rel']}{size} :\n\n```\n{body}```\n\n")
        text = "\n".join(parts) if chosen else "No files match the current selection."

        self.out.delete("1.0", "end")
        self.out.insert("1.0", text)
        tokens = len(text) // 4
        extra = f"  •  {skipped} skipped" if skipped else ""
        self.stats.config(text=f"{len(chosen)} files  •  {format_size(total)}  •  ≈{tokens:,} tokens{extra}")
        self.flash(f"Extracted {len(chosen)} files")

    # ---------------------------------------------------------------- actions
    def flash(self, msg):
        self.status.config(text=msg, fg=C["accent2"])
        self.root.after(2500, lambda: self.status.config(text="Ready", fg=C["muted"]))

    def _put(self, text, msg):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.flash(msg)

    def output_text(self):
        return self.out.get("1.0", "end-1c")

    def copy_output(self):
        self._put(self.output_text(), "Output copied ✓")

    def full_text(self):
        return "\n\n".join(x for x in (self.top.get(), self.output_text().strip(), self.bottom.get()) if x)

    def copy_all(self):
        self._put(self.full_text(), "Prompt + output + prompt copied ✓")

    def save(self):
        default = f"{self.ptype}-project-code.txt"
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=default,
                                            filetypes=[("Text", "*.txt"), ("Markdown", "*.md"), ("All", "*.*")])
        if path:
            try:
                Path(path).write_text(self.full_text(), encoding="utf-8")
                self.flash(f"Saved → {Path(path).name}")
            except Exception as e:
                messagebox.showerror("Save failed", str(e))

    def clear_all(self):
        self.top.clear()
        self.bottom.clear()
        self.out.delete("1.0", "end")
        for b in self.badges.values():
            b.destroy()
        self.badges, self.files, self.enabled, self.cache = {}, [], {}, {}
        self.project = None
        self.stats.config(text="")
        self.type_pill.config(text="no project", bg=C["panel2"], fg=C["muted"])
        self._draw_drop()


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = TkinterDnD.Tk() if DND_OK else tk.Tk()
    app = App(root)
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir():
        root.after(200, lambda: app.load_project(Path(sys.argv[1])))
    root.mainloop()


if __name__ == "__main__":
    main()