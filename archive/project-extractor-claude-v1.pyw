#!/usr/bin/env python3
"""
Project Extractor  -  drag & drop a project folder, get prompt-ready code.

Features
  * Drag & drop a project directory (or click to browse)
  * Prompt box ABOVE and BELOW the extracted output (copy everything in one click)
  * Toggleable extension badges (auto-discovered from the project itself)
  * Framework presets: Next.js, NestJS, Laravel, Django, Flask, FastAPI, Python, Generic
  * Optional file sizes, project tree, header, test-file skipping, size limit
  * Editable exclude lists for folders and files

Install the drag & drop dependency once:
    pip install tkinterdnd2
(Without it the app still works - use the click-to-browse zone.)
"""

import os
import sys
import json
import queue
import fnmatch
import threading
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except Exception:  # library missing -> click-to-browse only
    HAS_DND = False

# ─────────────────────────────────────────────────────────────────────────────
#  Theme
# ─────────────────────────────────────────────────────────────────────────────
C = {
    "bg": "#0e1016", "panel": "#151822", "surface": "#1c2030", "surface2": "#242941",
    "border": "#2b3150", "border2": "#363d63", "text": "#e7e9f3", "muted": "#8c93ad",
    "accent": "#7c6cf0", "accent_hi": "#9285ff", "accent2": "#4cc9f0",
    "success": "#3ddc97", "danger": "#ff6b81", "editor": "#11131b", "sel": "#38407a",
}

# ─────────────────────────────────────────────────────────────────────────────
#  Presets (derived from the Next.js / NestJS / Laravel / Python extractors)
# ─────────────────────────────────────────────────────────────────────────────
BASE_DIRS = ["node_modules", ".git", ".vscode", ".idea", "coverage", "logs", "tmp", "temp",
             "__pycache__", ".cache"]
LOCK_FILES = ["package-lock.json", "yarn.lock", "pnpm-lock.yaml", "composer.lock", ".gitignore"]

NODE_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".env", ".hbs", ".html",
             ".css", ".scss", ".sass", ".less", ".sql", ".graphql", ".gql", ".prisma"}
LARAVEL_EXTS = {".php", ".blade.php", ".js", ".ts", ".vue", ".json", ".env", ".yml", ".yaml",
                ".md", ".html", ".css", ".scss", ".sass", ".less", ".sql", ".sh"}
PY_EXTS = {".py", ".pyw", ".pyi", ".html", ".js", ".toml", ".cfg", ".ini", ".yaml", ".yml",
           ".env", ".sql", ".sh", "requirements.txt", "requirements-dev.txt",
           "requirements-test.txt", "pipfile", "dockerfile", "makefile", "manifest.in",
           ".dockerignore"}
GENERIC_EXTS = {".py", ".pyw", ".js", ".jsx", ".mjs", ".ts", ".tsx", ".vue", ".svelte", ".php",
                ".blade.php", ".java", ".kt", ".go", ".rs", ".c", ".h", ".cpp", ".hpp", ".cs",
                ".rb", ".swift", ".dart", ".lua", ".sh", ".bat", ".ps1", ".html", ".css",
                ".scss", ".sass", ".less", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg",
                ".sql", ".graphql", ".gql", ".prisma", ".env", "dockerfile", "makefile"}

PY_DIRS = ["__pycache__", ".git", ".vscode", ".idea", ".pytest_cache", "venv", "env", ".env",
           "virtualenv", ".venv", "node_modules", "coverage", ".coverage", "htmlcov", ".tox",
           ".mypy_cache", ".ruff_cache", "dist", "build", "*.egg-info", ".eggs", "logs", "tmp",
           "temp", ".ipynb_checkpoints", "test", "tests", "__pypackages__"]
PY_FILES = ["*.pyc", "*.pyo", "*.pyd", ".gitignore"]

PRESETS = {
    "generic": dict(label="Generic / Any project", short="Project", exts=GENERIC_EXTS,
                    dirs=BASE_DIRS + ["dist", "build", "vendor", "target", "venv", ".venv", "env",
                                      ".next", "out", ".tox", ".mypy_cache", ".pytest_cache",
                                      "*.egg-info"],
                    files=LOCK_FILES + ["*.min.js", "*.min.css", "*.map"], skip_tests=False),
    "nextjs": dict(label="Next.js", short="Next.js", exts=NODE_EXTS,
                   dirs=BASE_DIRS + [".nyc_output", "test", "public", ".next", "out", "build",
                                     "dist", ".vercel", ".netlify"],
                   files=LOCK_FILES + ["next-env.d.ts"], skip_tests=True),
    "nestjs": dict(label="NestJS", short="NestJS", exts=NODE_EXTS,
                   dirs=BASE_DIRS + [".nyc_output", "test", "public", "dist", "build"],
                   files=LOCK_FILES, skip_tests=True),
    "laravel": dict(label="Laravel", short="Laravel", exts=LARAVEL_EXTS,
                    dirs=BASE_DIRS + ["vendor", ".github", "storage", "public/build",
                                      "bootstrap/cache"],
                    files=LOCK_FILES + [".env.testing"], skip_tests=False),
    "django": dict(label="Django", short="Django", exts=PY_EXTS,
                   dirs=PY_DIRS + ["staticfiles", "static", "media", "migrations"],
                   files=PY_FILES + ["db.sqlite3", "*.sqlite", "*.db"], skip_tests=True),
    "flask": dict(label="Flask", short="Flask", exts=PY_EXTS,
                  dirs=PY_DIRS + ["static", "instance"],
                  files=PY_FILES + ["*.db", "*.sqlite"], skip_tests=True),
    "fastapi": dict(label="FastAPI", short="FastAPI", exts=PY_EXTS,
                    dirs=PY_DIRS, files=PY_FILES, skip_tests=True),
    "python": dict(label="Python", short="Python", exts=PY_EXTS,
                   dirs=PY_DIRS, files=PY_FILES, skip_tests=True),
}
AUTO_LABEL = "✨ Auto-detect"

SPECIAL_NAMES = {"requirements.txt", "requirements-dev.txt", "requirements-test.txt", "pipfile",
                 "dockerfile", "makefile", "manifest.in", ".dockerignore", "procfile"}
BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tiff", ".psd", ".mp3", ".mp4",
    ".wav", ".avi", ".mov", ".mkv", ".flac", ".ogg", ".webm", ".zip", ".tar", ".gz", ".7z",
    ".rar", ".bz2", ".xz", ".exe", ".dll", ".so", ".dylib", ".bin", ".class", ".jar", ".pyc",
    ".pyo", ".pyd", ".o", ".a", ".lib", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".pdf",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".sqlite", ".sqlite3", ".db", ".lock",
    ".iso", ".dmg", ".apk", ".ipa", ".svgz", ".mo", ".pickle", ".pkl", ".npy", ".onnx", ".pt",
}


# ─────────────────────────────────────────────────────────────────────────────
#  Pure helpers (no UI)
# ─────────────────────────────────────────────────────────────────────────────
class FileEntry(NamedTuple):
    rel: str
    full: str
    size: int
    key: str


def ext_key(name: str) -> str:
    """Badge key for a filename: extension, special filename, or '(no ext)'."""
    low = name.lower()
    if low.startswith(".env"):
        return ".env"
    if low in SPECIAL_NAMES:
        return low
    if low.endswith(".blade.php"):
        return ".blade.php"
    suffix = os.path.splitext(low)[1]
    if suffix:
        return suffix
    return low if low.startswith(".") else "(no ext)"


def parse_list(text: str):
    return [p.strip() for p in text.replace("\n", ",").split(",") if p.strip()]


def dir_excluded(name: str, rel: str, patterns) -> bool:
    n, r = name.lower(), rel.lower()
    for p in patterns:
        p = p.strip("/").lower()
        if "/" in p:
            if fnmatch.fnmatchcase(r, p) or r.startswith(p + "/"):
                return True
        elif fnmatch.fnmatchcase(n, p):
            return True
    return False


def file_excluded(name: str, patterns) -> bool:
    n = name.lower()
    return any(fnmatch.fnmatchcase(n, p.lower()) for p in patterns)


def is_test_file(name: str) -> bool:
    low = name.lower()
    return (".spec." in low or ".test." in low or low.startswith("test_")
            or low.endswith("_test.py") or low.endswith("_test.go"))


def fmt_size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n} B"


def fmt_num(n: int) -> str:
    return f"{n / 1000:.1f}k" if n >= 10000 else f"{n:,}"


def detect_type(path: Path) -> str:
    """Detect the framework of a project directory (best effort, never raises)."""
    try:
        pj = path / "package.json"
        if pj.exists():
            try:
                with open(pj, "r", encoding="utf-8") as f:
                    data = json.load(f)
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
        if (path / "artisan").exists() and (path / "composer.json").exists():
            try:
                with open(path / "composer.json", "r", encoding="utf-8") as f:
                    if "laravel/framework" in json.load(f).get("require", {}):
                        return "laravel"
            except Exception:
                pass
        if (path / "manage.py").exists():
            try:
                if "django" in (path / "manage.py").read_text(errors="ignore").lower():
                    return "django"
            except Exception:
                pass
        for fname in ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile"):
            fp = path / fname
            if fp.exists():
                try:
                    content = fp.read_text(errors="ignore").lower()
                except Exception:
                    continue
                for fw in ("django", "flask", "fastapi"):
                    if fw in content:
                        return fw
        if any((path / f).exists() for f in ("setup.py", "pyproject.toml", "requirements.txt",
                                              "Pipfile", "poetry.lock")):
            return "python"
        for entry in os.scandir(path):
            if entry.is_file() and entry.name.endswith(".py"):
                return "python"
    except OSError:
        pass
    return "generic"


def scan_project(root: str, exclude_dirs):
    """Walk the project (pruning excluded dirs) and return every text-ish file."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root).replace("\\", "/")
        rel_dir = "" if rel_dir == "." else rel_dir
        dirnames[:] = [d for d in dirnames
                       if not dir_excluded(d, f"{rel_dir}/{d}" if rel_dir else d, exclude_dirs)]
        for f in filenames:
            if os.path.splitext(f)[1].lower() in BINARY_EXTS:
                continue
            full = os.path.join(dirpath, f)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            rel = f"{rel_dir}/{f}" if rel_dir else f
            out.append(FileEntry(rel, full, size, ext_key(f)))
    return out


def read_text_file(path: str):
    """Return decoded text, or None if the file looks binary / unreadable."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as e:
        return f"[Error reading file: {e}]"
    if b"\0" in data[:8192]:
        return None
    for enc in ("utf-8-sig", "cp1252", "latin1"):
        try:
            return data.decode(enc).replace("\r\n", "\n")
        except UnicodeDecodeError:
            continue
    return "[Could not decode file content]"


def sort_key(rel: str):
    parts = rel.split("/")
    return [(1 if i < len(parts) - 1 else 0, p.lower()) for i, p in enumerate(parts)]


def build_tree(items, show_sizes):
    """items: [(rel, size)] -> list of tree lines (files first, then folders)."""
    root = {"dirs": {}, "files": []}
    for rel, size in items:
        parts = rel.split("/")
        node = root
        for p in parts[:-1]:
            node = node["dirs"].setdefault(p, {"dirs": {}, "files": []})
        node["files"].append((parts[-1], size))

    def total(node):
        return sum(s for _, s in node["files"]) + sum(total(d) for d in node["dirs"].values())

    lines = []

    def render(node, prefix):
        entries = ([("f", n, s) for n, s in sorted(node["files"], key=lambda x: x[0].lower())]
                   + [("d", n, d) for n, d in sorted(node["dirs"].items(), key=lambda x: x[0].lower())])
        for i, (kind, name, val) in enumerate(entries):
            last = i == len(entries) - 1
            conn = "└── " if last else "├── "
            if kind == "f":
                lines.append(f"{prefix}{conn}{name}" + (f"  ({fmt_size(val)})" if show_sizes else ""))
            else:
                lines.append(f"{prefix}{conn}{name}/" + (f"  ({fmt_size(total(val))})" if show_sizes else ""))
                render(val, prefix + ("    " if last else "│   "))

    render(root, "")
    return lines


def fence_for(content: str) -> str:
    longest = run = 0
    for ch in content:
        run = run + 1 if ch == "`" else 0
        longest = max(longest, run)
    return "`" * max(3, longest + 1)


def build_output(root: Path, files, opts, cache):
    """Read files, build the final text. Runs in a worker thread."""
    loaded = []
    skipped = 0
    for f in files:
        if f.full not in cache:
            cache[f.full] = read_text_file(f.full)
        content = cache[f.full]
        if content is None:
            skipped += 1
            continue
        loaded.append((f, content))
    loaded.sort(key=lambda fc: sort_key(fc[0].rel))

    total_bytes = sum(f.size for f, _ in loaded)
    out = []
    if opts["header"]:
        out += [f"{opts['label']} Code Extraction",
                f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                f"Project: {root}",
                f"Files: {len(loaded)} ({total_bytes:,} bytes)",
                "=" * 80, ""]
    if opts["tree"] and loaded:
        tree = build_tree([(f.rel, f.size) for f, _ in loaded], opts["sizes"])
        out += ["Project Structure", "", "```", f"{root.name}/"] + tree + ["```", "", "=" * 80, ""]
    for f, content in loaded:
        size = f"  ({fmt_size(f.size)})" if opts["sizes"] else ""
        fence = fence_for(content)
        out.append(f"### {f.rel}{size} :")
        out.append("")
        out.append(fence)
        out.append(content.rstrip("\n"))
        out.append(fence + "\n\n")
    text = "\n".join(out).rstrip("\n") + "\n" if out else ""
    stats = dict(files=len(loaded), bytes=total_bytes, lines=text.count("\n"),
                 tokens=len(text) // 4, skipped=skipped)
    return text, stats


# ─────────────────────────────────────────────────────────────────────────────
#  Small custom widgets
# ─────────────────────────────────────────────────────────────────────────────
class ScrollFrame(tk.Frame):
    def __init__(self, master, bg):
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.canvas.bind("<Enter>", self._bind_wheel)
        self.canvas.bind("<Leave>", self._unbind_wheel)

    def _bind_wheel(self, _e):
        self.canvas.bind_all("<MouseWheel>", self._wheel)
        self.canvas.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-2, "units"))
        self.canvas.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(2, "units"))

    def _unbind_wheel(self, _e):
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.unbind_all(seq)

    def _wheel(self, e):
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-e.delta / 120) * 2, "units")


class FlowFrame(tk.Frame):
    """Lays children out left-to-right and wraps to new rows."""

    def __init__(self, master, bg, padx=6, pady=6):
        super().__init__(master, bg=bg, height=1)
        self.padx, self.pady, self.items = padx, pady, []
        self.bind("<Configure>", lambda e: self.reflow())

    def add(self, w):
        self.items.append(w)

    def clear(self):
        for w in self.items:
            w.destroy()
        self.items = []
        self.configure(height=1)

    def reflow(self):
        width = self.winfo_width()
        if width < 30:
            return
        x = y = rowh = 0
        for w in self.items:
            ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x + ww > width and x > 0:
                x, y, rowh = 0, y + rowh + self.pady, 0
            w.place(x=x, y=y)
            x += ww + self.padx
            rowh = max(rowh, wh)
        height = y + rowh
        if int(self.cget("height")) != height:
            self.configure(height=max(height, 1))


class Switch(tk.Frame):
    """iOS-style toggle bound to a BooleanVar."""

    def __init__(self, master, text, variable, command=None, bg=None, font=None):
        bg = bg or C["panel"]
        super().__init__(master, bg=bg)
        self.var, self.command = variable, command
        self.c = tk.Canvas(self, width=40, height=22, bg=bg, highlightthickness=0, cursor="hand2")
        self.c.pack(side="left")
        self.lbl = tk.Label(self, text=text, bg=bg, fg=C["text"], font=font, cursor="hand2", anchor="w")
        self.lbl.pack(side="left", padx=(10, 0))
        for w in (self.c, self.lbl):
            w.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _toggle(self, _e=None):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def _draw(self):
        on = self.var.get()
        col = C["accent"] if on else C["border2"]
        self.c.delete("all")
        self.c.create_oval(1, 1, 21, 21, fill=col, outline=col)
        self.c.create_oval(19, 1, 39, 21, fill=col, outline=col)
        self.c.create_rectangle(11, 1, 29, 22, fill=col, outline=col)
        x = 21 if on else 3
        self.c.create_oval(x, 3, x + 16, 19, fill="#ffffff", outline="#ffffff")


# ─────────────────────────────────────────────────────────────────────────────
#  Application
# ─────────────────────────────────────────────────────────────────────────────
class App:
    def __init__(self):
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass
        self.root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
        self.root.title("Project Extractor")
        self.root.configure(bg=C["bg"])
        self.root.minsize(1040, 700)
        w, h = 1280, 820
        x = (self.root.winfo_screenwidth() - w) // 2
        y = max((self.root.winfo_screenheight() - h) // 2 - 20, 0)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        # state
        self.project_path = None
        self.scan_files = []
        self.enabled, self.known = set(), set()
        self.reset_exts = True
        self.detected = "generic"
        self.active_preset = "generic"
        self.preset_exts = set(PRESETS["generic"]["exts"])
        self.cache = {}
        self.badges = {}
        self._badge_sig = None
        self.visible = []
        self.q = queue.Queue()
        self.gen = self.scan_gen = 0
        self._deb = {}
        self._toast_after = None
        self._drop_hover = False

        self._setup_fonts()
        self._setup_style()
        self._build_ui()
        self.apply_preset("generic", rescan=False)
        self.root.after(40, self._poll)
        self.root.after(350, self._init_sashes)
        self.root.bind("<Control-Shift-C>", lambda e: self.copy_all())

    # ── setup ────────────────────────────────────────────────────────────────
    def _setup_fonts(self):
        fam = set(tkfont.families())
        pick = lambda *names: next((n for n in names if n in fam), names[-1])
        ui = pick("Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "DejaVu Sans")
        mono = pick("Cascadia Code", "JetBrains Mono", "Consolas", "Menlo", "DejaVu Sans Mono")
        self.f = (ui, 10)
        self.f_b = (ui, 10, "bold")
        self.f_s = (ui, 9)
        self.f_h = (ui, 8, "bold")
        self.f_title = (ui, 17, "bold")
        self.f_big = (ui, 14, "bold")
        self.f_code = (mono, 10)
        self.f_code_s = (mono, 9)
        self.f_ui = ui

    def _setup_style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure("TScrollbar", background=C["border"], troughcolor=C["editor"],
                    bordercolor=C["editor"], lightcolor=C["border"], darkcolor=C["border"],
                    arrowcolor=C["muted"], relief="flat", gripcount=0, width=11)
        s.map("TScrollbar", background=[("active", C["border2"])])
        s.configure("TCombobox", fieldbackground=C["surface"], background=C["surface2"],
                    foreground=C["text"], arrowcolor=C["text"], bordercolor=C["border"],
                    lightcolor=C["surface"], darkcolor=C["surface"], padding=6)
        s.map("TCombobox", fieldbackground=[("readonly", C["surface"])],
              foreground=[("readonly", C["text"])],
              selectbackground=[("readonly", C["surface"])],
              selectforeground=[("readonly", C["text"])])
        self.root.option_add("*TCombobox*Listbox.background", C["surface"])
        self.root.option_add("*TCombobox*Listbox.foreground", C["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", C["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        self.root.option_add("*TCombobox*Listbox.font", self.f)

    # ── UI building ──────────────────────────────────────────────────────────
    def btn(self, parent, text, cmd, kind="ghost", font=None, padx=14, pady=7):
        bg, hov, fg = {"primary": (C["accent"], C["accent_hi"], "#ffffff"),
                       "secondary": (C["surface2"], C["border2"], C["text"]),
                       "ghost": (C["panel"], C["surface"], C["muted"])}[kind]
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=font or self.f_b,
                     padx=padx, pady=pady, cursor="hand2")
        b.bind("<Enter>", lambda e: b.configure(bg=hov))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def link(self, parent, text, cmd, bg):
        l = tk.Label(parent, text=text, bg=bg, fg=C["accent2"], font=self.f_s, cursor="hand2")
        l.bind("<Enter>", lambda e: l.configure(fg="#ffffff"))
        l.bind("<Leave>", lambda e: l.configure(fg=C["accent2"]))
        l.bind("<Button-1>", lambda e: cmd())
        return l

    def _build_ui(self):
        r = self.root
        r.grid_rowconfigure(2, weight=1)
        r.grid_columnconfigure(0, weight=1)

        # header
        head = tk.Frame(r, bg=C["panel"])
        head.grid(row=0, column=0, sticky="ew")
        left = tk.Frame(head, bg=C["panel"])
        left.pack(side="left", padx=22, pady=12)
        tk.Label(left, text="⚡ Project Extractor", bg=C["panel"], fg=C["text"],
                 font=self.f_title).pack(anchor="w")
        tk.Label(left, text="Turn any codebase into one clean, prompt-ready block of text",
                 bg=C["panel"], fg=C["muted"], font=self.f_s).pack(anchor="w")
        right = tk.Frame(head, bg=C["panel"])
        right.pack(side="right", padx=16)
        self.btn(right, "📂  Browse", self.browse, "secondary").pack(side="left", padx=4)
        self.btn(right, "⟳  Refresh", self.refresh).pack(side="left", padx=4)
        self.btn(right, "✕  Clear", self.clear_project).pack(side="left", padx=4)
        tk.Frame(r, bg=C["accent"], height=2).grid(row=1, column=0, sticky="ew")

        # body
        body = tk.Frame(r, bg=C["bg"])
        body.grid(row=2, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        self._build_sidebar(body)
        self._build_main(body)

        # footer
        tk.Frame(r, bg=C["border"], height=1).grid(row=3, column=0, sticky="ew")
        foot = tk.Frame(r, bg=C["panel"])
        foot.grid(row=4, column=0, sticky="ew")
        self.status = tk.Label(foot, text="Drop a project folder to begin", bg=C["panel"],
                               fg=C["muted"], font=self.f_s, anchor="w")
        self.status.pack(side="left", padx=22, pady=12)
        fr = tk.Frame(foot, bg=C["panel"])
        fr.pack(side="right", padx=16, pady=8)
        self.btn(fr, "💾  Save .txt", self.save_file, "secondary").pack(side="left", padx=4)
        self.btn(fr, "📋  Copy output", self.copy_output, "secondary").pack(side="left", padx=4)
        self.btn(fr, "🚀  Copy everything", self.copy_all, "primary").pack(side="left", padx=4)

        self.toast_lbl = tk.Label(r, bg=C["surface2"], fg=C["success"], font=self.f_b, padx=16,
                                  pady=9, highlightthickness=1, highlightbackground=C["accent"])

    def _section(self, parent, title):
        row = tk.Frame(parent, bg=C["panel"])
        row.pack(fill="x", padx=18, pady=(20, 8))
        tk.Label(row, text=title, bg=C["panel"], fg=C["muted"], font=self.f_h).pack(side="left")
        return row

    def _small_text(self, parent, height):
        t = tk.Text(parent, height=height, wrap="word", bg=C["editor"], fg=C["text"],
                    insertbackground=C["accent2"], selectbackground=C["sel"], relief="flat",
                    bd=0, padx=10, pady=8, font=self.f_code_s, highlightthickness=1,
                    highlightbackground=C["border"], highlightcolor=C["accent"], undo=True)
        t.pack(fill="x", padx=18)
        return t

    def _build_sidebar(self, body):
        wrap = tk.Frame(body, bg=C["panel"], width=330)
        wrap.grid(row=0, column=0, sticky="ns")
        wrap.grid_propagate(False)
        wrap.pack_propagate(False)
        sf = ScrollFrame(wrap, C["panel"])
        sf.pack(fill="both", expand=True)
        p = sf.inner

        # preset
        self._section(p, "FRAMEWORK PRESET")
        self.preset_var = tk.StringVar(value=AUTO_LABEL)
        cb = ttk.Combobox(p, textvariable=self.preset_var, state="readonly", font=self.f,
                          values=[AUTO_LABEL] + [v["label"] for v in PRESETS.values()])
        cb.pack(fill="x", padx=18)
        cb.bind("<<ComboboxSelected>>", self._on_preset_selected)

        # extension badges
        row = self._section(p, "FILE TYPES  (click to toggle)")
        for text, cmd in (("Preset", self.badges_preset), ("None", self.badges_none), ("All", self.badges_all)):
            self.link(row, text, cmd, C["panel"]).pack(side="right", padx=(8, 0))
        self.flow = FlowFrame(p, C["panel"])
        self.flow.pack(fill="x", padx=18)
        self.badge_hint = tk.Label(p, text="Drop a project to discover its file types", bg=C["panel"],
                                   fg=C["muted"], font=self.f_s, anchor="w")
        self.badge_hint.pack(fill="x", padx=18, pady=(6, 0))

        # options
        self._section(p, "OUTPUT OPTIONS")
        self.v_sizes = tk.BooleanVar(value=True)
        self.v_tree = tk.BooleanVar(value=True)
        self.v_header = tk.BooleanVar(value=True)
        self.v_skip_tests = tk.BooleanVar(value=True)
        for text, var, cmd in (("Show file sizes", self.v_sizes, self.schedule_generate),
                               ("Include project tree", self.v_tree, self.schedule_generate),
                               ("Include header info", self.v_header, self.schedule_generate),
                               ("Skip test files", self.v_skip_tests, self.refresh_view)):
            Switch(p, text, var, cmd, bg=C["panel"], font=self.f).pack(anchor="w", padx=18, pady=5)

        # excludes
        self._section(p, "EXCLUDE FOLDERS")
        self.ex_dirs = self._small_text(p, 4)
        self.ex_dirs.bind("<KeyRelease>", lambda e: self.debounce("dirs", 700, self.rescan_keep))
        tk.Label(p, text="comma separated · names, globs (*.egg-info) or paths (public/build)",
                 bg=C["panel"], fg=C["muted"], font=(self.f_ui, 8), anchor="w").pack(fill="x", padx=18, pady=(4, 0))
        self._section(p, "EXCLUDE FILES")
        self.ex_files = self._small_text(p, 3)
        self.ex_files.bind("<KeyRelease>", lambda e: self.debounce("files", 400, self.refresh_view))

        self._section(p, "SIZE LIMIT PER FILE  (KB, 0 = none)")
        self.max_kb = tk.Entry(p, bg=C["editor"], fg=C["text"], insertbackground=C["accent2"],
                               relief="flat", font=self.f_code_s, highlightthickness=1,
                               highlightbackground=C["border"], highlightcolor=C["accent"])
        self.max_kb.insert(0, "1024")
        self.max_kb.pack(fill="x", padx=18, ipady=7)
        self.max_kb.bind("<KeyRelease>", lambda e: self.debounce("max", 400, self.refresh_view))
        tk.Frame(p, bg=C["panel"], height=24).pack()

    def _text_block(self, parent, wrap="word", font=None):
        fr = tk.Frame(parent, bg=C["border"], padx=1, pady=1)
        t = tk.Text(fr, bg=C["editor"], fg=C["text"], insertbackground=C["accent2"],
                    selectbackground=C["sel"], selectforeground="#ffffff", relief="flat", bd=0,
                    padx=14, pady=10, wrap=wrap, font=font or self.f_code, undo=True,
                    highlightthickness=0, spacing1=1, spacing3=1)
        vs = ttk.Scrollbar(fr, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=vs.set)
        if wrap == "none":
            hs = ttk.Scrollbar(fr, orient="horizontal", command=t.xview)
            t.configure(xscrollcommand=hs.set)
            hs.pack(side="bottom", fill="x")
        vs.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        return fr, t

    def _placeholder(self, t, text):
        t._ph, t._ph_on = text, False
        t.tag_configure("ph", foreground=C["muted"])

        def show(_e=None):
            if not t.get("1.0", "end-1c"):
                t.insert("1.0", text, "ph")
                t._ph_on = True

        def hide(_e=None):
            if t._ph_on:
                t.delete("1.0", "end")
                t._ph_on = False

        t.bind("<FocusIn>", hide)
        t.bind("<FocusOut>", show)
        show()

    def _prompt_pane(self, parent, title, placeholder):
        pane = tk.Frame(parent, bg=C["bg"])
        top = tk.Frame(pane, bg=C["bg"])
        top.pack(fill="x", padx=18, pady=(12, 6))
        tk.Label(top, text=title, bg=C["bg"], fg=C["text"], font=self.f_b).pack(side="left")
        cnt = tk.Label(top, text="", bg=C["bg"], fg=C["muted"], font=self.f_s)
        cnt.pack(side="right")
        fr, t = self._text_block(pane, wrap="word", font=self.f)
        fr.pack(fill="both", expand=True, padx=18, pady=(0, 6))
        self._placeholder(t, placeholder)
        self.link(top, "clear", lambda: self._clear_prompt(t), C["bg"]).pack(side="right", padx=12)
        t._cnt = cnt
        for seq in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            t.bind(seq, lambda e: self.root.after(15, self.update_counts), add="+")
        return pane, t

    def _clear_prompt(self, t):
        t.delete("1.0", "end")
        t._ph_on = False
        self.root.focus_set()
        t.event_generate("<FocusOut>")
        self.update_counts()

    def _build_main(self, body):
        main = tk.Frame(body, bg=C["bg"])
        main.grid(row=0, column=1, sticky="nsew")
        self.paned = tk.PanedWindow(main, orient="vertical", bg=C["bg"], sashwidth=7,
                                    sashrelief="flat", bd=0, opaqueresize=True)
        self.paned.pack(fill="both", expand=True)

        top, self.t_top = self._prompt_pane(self.paned, "✍️  Prompt before the code",
                                            "Write your instructions here, e.g. “You are a senior engineer. "
                                            "Review the project below and…”")
        # center
        center = tk.Frame(self.paned, bg=C["bg"])
        self.drop = tk.Canvas(center, height=150, bg=C["bg"], highlightthickness=0, cursor="hand2")
        self.drop.pack(fill="x", padx=18, pady=(12, 8))
        self.drop.bind("<Configure>", lambda e: self._draw_drop())
        self.drop.bind("<Button-1>", lambda e: self.browse())
        oh = tk.Frame(center, bg=C["bg"])
        oh.pack(fill="x", padx=18, pady=(2, 6))
        tk.Label(oh, text="📄  Extracted output", bg=C["bg"], fg=C["text"], font=self.f_b).pack(side="left")
        self.out_cnt = tk.Label(oh, text="", bg=C["bg"], fg=C["muted"], font=self.f_s)
        self.out_cnt.pack(side="right")
        fr, self.t_out = self._text_block(center, wrap="none")
        fr.pack(fill="both", expand=True, padx=18, pady=(0, 6))
        self.t_out.bind("<KeyRelease>", lambda e: self.root.after(15, self.update_counts))

        bottom, self.t_bot = self._prompt_pane(self.paned, "💬  Prompt after the code",
                                               "Add follow-up instructions here, e.g. “Now list bugs, "
                                               "then propose a refactor plan.”")
        self.paned.add(top, minsize=100, stretch="always")
        self.paned.add(center, minsize=280, stretch="always")
        self.paned.add(bottom, minsize=100, stretch="always")

        if HAS_DND:
            for w in (self.root, self.drop, self.t_out):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
            self.drop.dnd_bind("<<DropEnter>>", self._on_drop_enter)
            self.drop.dnd_bind("<<DropLeave>>", self._on_drop_leave)

    def _init_sashes(self):
        try:
            h = self.paned.winfo_height()
            self.paned.sash_place(0, 0, int(h * 0.17))
            self.paned.sash_place(1, 0, int(h * 0.85))
        except tk.TclError:
            pass

    # ── drop zone drawing ────────────────────────────────────────────────────
    def _round_rect(self, c, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return c.create_polygon(pts, smooth=True, **kw)

    def _draw_drop(self):
        c = self.drop
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 40:
            return
        hover = self._drop_hover
        edge = C["accent2"] if hover else (C["accent"] if self.project_path else C["border2"])
        fill = "#1b2038" if hover else C["surface"]
        self._round_rect(c, 3, 3, w - 3, h - 3, 18, fill=fill, outline=edge, width=2,
                         dash=() if self.project_path else (7, 5))
        if self.project_path:
            c.create_text(34, h // 2, text="📁", font=(self.f_ui, 24), anchor="center", fill=C["text"])
            c.create_text(66, h // 2 - 13, text=self.project_path.name, anchor="w",
                          font=self.f_big, fill=C["text"])
            path_txt = str(self.project_path)
            if len(path_txt) > 80:
                path_txt = "…" + path_txt[-79:]
            c.create_text(66, h // 2 + 12, text=path_txt, anchor="w", font=self.f_s, fill=C["muted"])
            label = PRESETS[self.active_preset]["short"]
            auto = "  ·  auto" if self.preset_var.get() == AUTO_LABEL else ""
            c.create_text(w - 24, h // 2 - 12, text=f"✅  {label}{auto}", anchor="e",
                          font=self.f_b, fill=C["success"])
            c.create_text(w - 24, h // 2 + 12, text="drop another folder to replace", anchor="e",
                          font=self.f_s, fill=C["muted"])
        else:
            c.create_text(w // 2, h // 2 - 34, text="📂", font=(self.f_ui, 30), fill=C["text"])
            c.create_text(w // 2, h // 2 + 8, text="Drop your project folder here", font=self.f_big,
                          fill=C["accent2"] if hover else C["text"])
            sub = "or click to browse" if HAS_DND else "click to browse   ·   pip install tkinterdnd2 for drag & drop"
            c.create_text(w // 2, h // 2 + 34, text=sub, font=self.f_s, fill=C["muted"])

    def _on_drop_enter(self, e):
        self._drop_hover = True
        self._draw_drop()
        return e.action

    def _on_drop_leave(self, e):
        self._drop_hover = False
        self._draw_drop()
        return e.action

    def _on_drop(self, e):
        self._drop_hover = False
        try:
            paths = self.root.tk.splitlist(e.data)
        except tk.TclError:
            paths = [e.data]
        if paths:
            p = paths[0]
            if os.path.isfile(p):
                p = os.path.dirname(p)
            if os.path.isdir(p):
                self.load_project(p)
            else:
                self.toast("That isn't a folder", C["danger"])
        self._draw_drop()
        return e.action

    # ── presets ──────────────────────────────────────────────────────────────
    def _label_to_key(self, label):
        for k, v in PRESETS.items():
            if v["label"] == label:
                return k
        return None

    def _on_preset_selected(self, _e=None):
        key = self._label_to_key(self.preset_var.get()) or self.detected
        self.apply_preset(key, rescan=True)

    def apply_preset(self, key, rescan=True):
        p = PRESETS[key]
        self.active_preset = key
        self.preset_exts = set(p["exts"])
        self.ex_dirs.delete("1.0", "end")
        self.ex_dirs.insert("1.0", ", ".join(p["dirs"]))
        self.ex_files.delete("1.0", "end")
        self.ex_files.insert("1.0", ", ".join(p["files"]))
        self.v_skip_tests.set(p["skip_tests"])
        self.reset_exts = True
        if rescan and self.project_path:
            self.start_scan()
        self._draw_drop()

    # ── project lifecycle ────────────────────────────────────────────────────
    def browse(self):
        d = filedialog.askdirectory(title="Choose a project folder")
        if d:
            self.load_project(d)

    def load_project(self, path):
        self.project_path = Path(path).resolve()
        self.cache.clear()
        self.detected = detect_type(self.project_path)
        chosen = self._label_to_key(self.preset_var.get())
        self.apply_preset(chosen or self.detected, rescan=False)
        self.start_scan()

    def refresh(self):
        if self.project_path:
            self.cache.clear()
            self.start_scan()

    def clear_project(self):
        self.project_path = None
        self.scan_files, self.visible = [], []
        self.gen += 1
        self.scan_gen += 1
        self.enabled, self.known = set(), set()
        self.cache.clear()
        self._badge_sig = None
        self.flow.clear()
        self.badges = {}
        self.badge_hint.configure(text="Drop a project to discover its file types")
        self.t_out.delete("1.0", "end")
        self.drop.configure(height=150)
        self._draw_drop()
        self.update_counts()
        self.status.configure(text="Drop a project folder to begin", fg=C["muted"])

    def rescan_keep(self):
        if self.project_path:
            self.reset_exts = False
            self.start_scan()

    def start_scan(self):
        self.scan_gen += 1
        gen = self.scan_gen
        root = str(self.project_path)
        patterns = parse_list(self.ex_dirs.get("1.0", "end"))
        self.drop.configure(height=96)
        self._draw_drop()
        self.status.configure(text="🔎  Scanning project…", fg=C["accent2"])

        def work():
            try:
                self.q.put(("scan", gen, scan_project(root, patterns)))
            except Exception as ex:  # pragma: no cover
                self.q.put(("scan_err", gen, str(ex)))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, gen, payload = self.q.get_nowait()
                if kind == "scan" and gen == self.scan_gen:
                    self.scan_files = payload
                    self.refresh_view()
                elif kind == "scan_err" and gen == self.scan_gen:
                    self.status.configure(text=f"❌  {payload}", fg=C["danger"])
                elif kind == "out" and gen == self.gen:
                    self._on_output(payload)
        except queue.Empty:
            pass
        self.root.after(40, self._poll)

    # ── filtering / badges ───────────────────────────────────────────────────
    def compute_visible(self):
        ex_files = parse_list(self.ex_files.get("1.0", "end"))
        skip = self.v_skip_tests.get()
        try:
            max_kb = int(self.max_kb.get().strip() or 0)
        except ValueError:
            max_kb = 0
        out = []
        for f in self.scan_files:
            name = f.rel.rsplit("/", 1)[-1]
            if file_excluded(name, ex_files):
                continue
            if skip and is_test_file(name):
                continue
            if max_kb and f.size > max_kb * 1024:
                continue
            out.append(f)
        return out

    def refresh_view(self):
        if not self.project_path:
            return
        self.visible = self.compute_visible()
        counts = {}
        for f in self.visible:
            counts[f.key] = counts.get(f.key, 0) + 1
        keys = set(counts)
        if self.reset_exts:
            self.enabled = {k for k in keys if k in self.preset_exts}
            self.known = set(keys)
            self.reset_exts = False
        else:
            new = keys - self.known
            self.enabled |= {k for k in new if k in self.preset_exts}
            self.known |= keys
        self.rebuild_badges(counts)
        self.schedule_generate()

    def rebuild_badges(self, counts):
        sig = tuple(sorted(counts.items()))
        if sig == self._badge_sig:
            for k in self.badges:
                self._style_badge(k)
            return
        self._badge_sig = sig
        self.flow.clear()
        self.badges = {}
        for key, cnt in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
            b = tk.Label(self.flow, text=f"{key} · {cnt}", font=self.f_s, padx=10, pady=4,
                         cursor="hand2", highlightthickness=1)
            b._key = key
            b.bind("<Button-1>", lambda e, k=key: self.toggle_badge(k))
            b.bind("<Enter>", lambda e, k=key: self._style_badge(k, hover=True))
            b.bind("<Leave>", lambda e, k=key: self._style_badge(k))
            self.flow.add(b)
            self.badges[key] = b
            self._style_badge(key)
        self.flow.reflow()
        self.root.after(30, self.flow.reflow)
        self.badge_hint.configure(
            text=f"{len(counts)} file types found" if counts else "No readable files found in this project")

    def _style_badge(self, key, hover=False):
        b = self.badges.get(key)
        if not b:
            return
        if key in self.enabled:
            bg = C["accent_hi"] if hover else C["accent"]
            b.configure(bg=bg, fg="#ffffff", highlightbackground=bg)
        else:
            bg = C["border"] if hover else C["surface"]
            b.configure(bg=bg, fg=C["muted"], highlightbackground=C["border2"])

    def toggle_badge(self, key):
        if key in self.enabled:
            self.enabled.discard(key)
        else:
            self.enabled.add(key)
        self._style_badge(key, hover=True)
        self.schedule_generate()

    def badges_all(self):
        self.enabled = set(self.badges)
        self._restyle_all()

    def badges_none(self):
        self.enabled = set()
        self._restyle_all()

    def badges_preset(self):
        self.enabled = {k for k in self.badges if k in self.preset_exts}
        self._restyle_all()

    def _restyle_all(self):
        for k in self.badges:
            self._style_badge(k)
        self.schedule_generate()

    # ── generation ───────────────────────────────────────────────────────────
    def debounce(self, name, ms, fn):
        if name in self._deb:
            self.root.after_cancel(self._deb[name])
        self._deb[name] = self.root.after(ms, fn)

    def schedule_generate(self):
        self.debounce("gen", 140, self.generate)

    def generate(self):
        if not self.project_path:
            return
        selected = [f for f in self.visible if f.key in self.enabled]
        self.gen += 1
        gen = self.gen
        opts = dict(sizes=self.v_sizes.get(), tree=self.v_tree.get(), header=self.v_header.get(),
                    label=PRESETS[self.active_preset]["short"])
        root = self.project_path
        self.status.configure(text="⚙️  Extracting…", fg=C["accent2"])

        def work():
            try:
                self.q.put(("out", gen, build_output(root, selected, opts, self.cache)))
            except Exception as ex:  # pragma: no cover
                self.q.put(("out", gen, (f"[Error: {ex}]\n", dict(files=0, bytes=0, lines=0, tokens=0, skipped=0))))

        threading.Thread(target=work, daemon=True).start()

    def _on_output(self, payload):
        text, st = payload
        self.t_out.delete("1.0", "end")
        self.t_out.insert("1.0", text)
        self.t_out.yview_moveto(0)
        self.out_stats = st
        if st["files"]:
            msg = (f"✅  {st['files']} files  ·  {fmt_size(st['bytes'])}  ·  {st['lines']:,} lines")
            if st["skipped"]:
                msg += f"  ·  {st['skipped']} binary skipped"
            self.status.configure(text=msg, fg=C["success"])
        else:
            self.status.configure(text="No files selected — turn on some file-type badges", fg=C["muted"])
        self.update_counts()

    # ── counts / clipboard / save ────────────────────────────────────────────
    def _prompt(self, t):
        return "" if getattr(t, "_ph_on", False) else t.get("1.0", "end-1c").strip("\n")

    def update_counts(self):
        top, out, bot = self._prompt(self.t_top), self.t_out.get("1.0", "end-1c"), self._prompt(self.t_bot)
        tok = lambda s: len(s) // 4
        self.t_top._cnt.configure(text=f"≈ {fmt_num(tok(top))} tokens")
        self.t_bot._cnt.configure(text=f"≈ {fmt_num(tok(bot))} tokens")
        self.out_cnt.configure(text=f"≈ {fmt_num(tok(out))} tokens   ·   total ≈ {fmt_num(tok(top) + tok(out) + tok(bot))}")

    def get_all_text(self):
        parts = [self._prompt(self.t_top), self.t_out.get("1.0", "end-1c").strip("\n"), self._prompt(self.t_bot)]
        return "\n\n".join(p for p in parts if p.strip()) + "\n"

    def _clip(self, text, msg):
        if not text.strip():
            self.toast("Nothing to copy yet", C["danger"])
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        self.toast(msg)

    def copy_output(self):
        self._clip(self.t_out.get("1.0", "end-1c"), "✓  Output copied")

    def copy_all(self):
        self._clip(self.get_all_text(), "✓  Prompt + code + prompt copied")

    def save_file(self):
        text = self.get_all_text()
        if not text.strip():
            self.toast("Nothing to save yet", C["danger"])
            return
        name = f"{self.project_path.name if self.project_path else 'project'}-code.txt"
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=name,
                                            filetypes=[("Text", "*.txt"), ("Markdown", "*.md"), ("All", "*.*")])
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                self.toast("✓  Saved")
            except OSError as e:
                messagebox.showerror("Save failed", str(e))

    def toast(self, msg, color=None):
        if self._toast_after:
            self.root.after_cancel(self._toast_after)
        self.toast_lbl.configure(text=msg, fg=color or C["success"])
        self.toast_lbl.place(relx=1.0, rely=1.0, x=-26, y=-76, anchor="se")
        self.toast_lbl.lift()
        self._toast_after = self.root.after(1900, self.toast_lbl.place_forget)

    # ── run ──────────────────────────────────────────────────────────────────
    def run(self):
        self.update_counts()
        self._draw_drop()
        if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):
            self.root.after(300, lambda: self.load_project(sys.argv[1]))
        self.root.mainloop()


if __name__ == "__main__":
    App().run()