#!/usr/bin/env python3
"""
Project Extractor  —  drag & drop a project folder, get prompt-ready code.

  * Custom dark-theme Folder Explorer modal centered over a blurred backdrop
    when clicking "Browse…" or the drop zone — includes Quick Access, Drives,
    clickable breadcrumbs + editable path bar, live folder filter, Back/Forward/Up
    history, hidden-folder toggle, automatic project-folder badges, and keyboard
    navigation (Enter, Up/Down, Backspace, Ctrl+L, Ctrl+F, Esc)
  * Instant sleek startup splash screen with app logo, name, live loading phase
    text, and a smooth narrow infinite linear glowing loading bar that fades out
    automatically once the entire app is settled and ready
  * Custom sleek rounded-pill scrollbars (ModernScrollbar) with hover expansion,
    glow halo, smooth drag tracking, file-header marker ticks on the extracted
    output track, and a floating live file/percent HUD pill while dragging
  * Full-window blurred drag-and-drop overlay: drag a folder ANYWHERE over the
    app to blur the background and reveal a big centered frosted-glass drop zone
    with an animated dotted rounded border
  * Custom frameless dark title bar (drag, double-click maximize, resize grips,
    minimize/maximize/close vector buttons, Windows taskbar & rounded-corner support)
  * Smart Extension Manager, Files tab (per-file mute), and Options tab
  * Prompt box ABOVE and BELOW the extracted output (copy everything in one click)
  * Starts maximized to the current monitor work area (respecting the taskbar)

Optional packages for drag & drop + real Gaussian blur backdrop:
    pip install tkinterdnd2 pillow
(Without tkinterdnd2 click to browse; without pillow a dark dot-matrix glass
fallback backdrop is used automatically.)

Run:
    python project_extractor_app.py [optional/project/path]
"""

import os
import sys
import math
import time
import json
import queue
import fnmatch
import threading
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except Exception:
    HAS_DND = False

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageGrab, ImageTk
    HAS_PIL = True
except Exception:
    HAS_PIL = False


# ─────────────────────────────────────────────────────────────────────────────
#  Obsidian Dark Theme Palette
# ─────────────────────────────────────────────────────────────────────────────
C = {
    "bg_deep":     "#07090e",   # custom titlebar & outer chrome
    "bg":          "#0b0e15",   # main workspace canvas
    "panel":       "#0f131c",   # sidebar background
    "surface":     "#141925",   # elevated card surface
    "surface_alt": "#111621",   # nested subtle well (category body)
    "surface2":    "#1c2333",   # secondary buttons / active tab / pills
    "surface3":    "#252e42",   # hover elevated surface
    "border":      "#1e2536",   # hairline subtle border
    "border2":     "#2c364f",   # stronger / hover / restored window border
    "editor":      "#0b0e14",   # code & text input background
    "hdr_tint":    "#121929",   # file-header tint inside output preview
    "text":        "#e8ecf6",   # primary bright text
    "text2":       "#bcc5d9",   # secondary readable text
    "muted":       "#76839e",   # subtle metadata / labels
    "dim":         "#4f5a73",   # inactive / disabled text
    "accent":      "#8274f8",   # primary indigo-violet accent
    "accent_hi":   "#9b8fff",   # accent hover
    "accent_bg":   "#1d1a3b",   # soft accent tint
    "accent_bd":   "#463d8f",   # accent border
    "cyan":        "#38bdf8",   # secondary electric cyan
    "cyan_bg":     "#0e2436",   # soft cyan tint
    "cyan_bd":     "#1f5173",   # cyan border
    "success":     "#34d399",   # emerald success
    "success_bg":  "#0f2922",   # soft emerald tint
    "success_bd":  "#1f5a48",   # emerald border
    "warn":        "#fbbf24",   # amber warning
    "danger":      "#fb7185",   # rose danger
    "danger_bg":   "#2d1620",   # soft danger tint
    "danger_hit":  "#d9384e",   # window close button hover
    "sel":         "#2d3563",   # text selection
}

MIN_W, MIN_H = 1080, 680
TITLEBAR_H = 46
FOOTER_H = 52
DROP_H_EMPTY = 136
DROP_H_LOADED = 80
PROMPT_RATIO = 0.16


def blend(c1: str, c2: str, t: float) -> str:
    """Linearly blend hex color c1 toward c2 by ratio t in [0, 1]."""
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    return "#{:02x}{:02x}{:02x}".format(
        int(r1 + (r2 - r1) * t),
        int(g1 + (g2 - g1) * t),
        int(b1 + (b2 - b1) * t),
    )


def rounded_rect_pts(x1, y1, x2, y2, r, segs=12):
    """Return evenly sampled polyline coordinates tracing a rounded rectangle."""
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    pts = []
    corners = [
        (x2 - r, y1 + r, -90,   0),
        (x2 - r, y2 - r,   0,  90),
        (x1 + r, y2 - r,  90, 180),
        (x1 + r, y1 + r, 180, 270),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(segs + 1):
            ang = math.radians(a0 + (a1 - a0) * (i / segs))
            pts.extend((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    pts.extend((pts[0], pts[1]))
    return pts


# ─────────────────────────────────────────────────────────────────────────────
#  Extension Categories & Defaults
# ─────────────────────────────────────────────────────────────────────────────
EXTENSION_GROUPS = [
    ("python",  "Python",                   "#60a5fa", [
        ".py", ".pyw", ".pyi", ".ipynb",
    ]),
    ("jsts",    "JavaScript & TypeScript",  "#facc15", [
        ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts",
    ]),
    ("web",     "Web & UI",                 "#38bdf8", [
        ".html", ".htm", ".css", ".scss", ".sass", ".less",
        ".vue", ".svelte", ".astro",
    ]),
    ("backend", "Backend & Systems",        "#a78bfa", [
        ".php", ".blade.php", ".java", ".kt", ".kts", ".go", ".rs",
        ".c", ".h", ".cpp", ".hpp", ".cs", ".fs", ".rb", ".erb",
        ".swift", ".m", ".mm",
    ]),
    ("data",    "Data & Config",            "#fb923c", [
        ".sql", ".graphql", ".gql", ".prisma",
        ".json", ".jsonc", ".xml", ".yaml", ".yml", ".toml",
        ".ini", ".cfg", ".conf", ".properties", ".env.example",
    ]),
    ("devops",  "Shell & DevOps",           "#34d399", [
        ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd",
        ".dockerfile", ".tf", ".hcl", ".proto",
    ]),
    ("docs",    "Docs & Text",              "#94a3b8", [
        ".md", ".mdx", ".rst", ".txt",
    ]),
]

CUSTOM_GROUP_META = ("custom", "Custom", "#f472b6")

EXT_GROUP_MAP = {
    ext: gid for gid, _title, _col, exts in EXTENSION_GROUPS for ext in exts
}
DEFAULT_EXTENSIONS = [
    ext for _gid, _title, _col, exts in EXTENSION_GROUPS for ext in exts
]
DOCS_GROUP_IDS = {"docs"}

PROJECT_MARKERS = (
    ("manage.py",        "Django",  "#34d399"),
    ("artisan",          "Laravel", "#a78bfa"),
    ("Cargo.toml",       "Rust",    "#fb923c"),
    ("go.mod",           "Go",      "#38bdf8"),
    ("pyproject.toml",   "Python",  "#60a5fa"),
    ("requirements.txt", "Python",  "#60a5fa"),
    ("package.json",     "JS / TS", "#facc15"),
    ("Gemfile",          "Ruby",    "#fb7185"),
    ("pom.xml",          "Java",    "#a78bfa"),
    ("build.gradle",     "Java",    "#a78bfa"),
    ("composer.json",    "PHP",     "#a78bfa"),
)

DEFAULT_FILENAMES = {
    "dockerfile", "makefile", "justfile", "procfile",
    "requirements.txt", "requirements-dev.txt", "requirements-test.txt",
    "pyproject.toml", "setup.py", "setup.cfg", "tox.ini", "pytest.ini",
    "pipfile", "pipfile.lock", "poetry.lock", "uv.lock",
    "gemfile", "gemfile.lock", "rakefile",
    "composer.json", "artisan", "package.json",
    "tsconfig", "tsconfig.json", "next.config.js", "next.config.ts",
    "next.config.mjs", "nest-cli.json", "vite.config.js",
    "vite.config.ts", "webpack.config.js", "webpack.config.ts",
    "cargo.toml", "go.mod", "go.sum",
    ".dockerignore", ".gitignore.example", ".npmrc.example",
}

DEFAULT_EXCLUDED_DIRS = [
    ".git", ".hg", ".svn", ".idea", ".vscode", ".next", ".nuxt",
    ".output", ".turbo", ".vercel", ".netlify", ".cache",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".venv", "venv", "virtualenv", "env",
    "node_modules", "vendor", "dist", "build", "coverage",
    ".nyc_output", "htmlcov", "target", "bin", "obj",
    "logs", "log", "tmp", "temp", ".gradle", ".terraform",
]

DEFAULT_EXCLUDED_FILES = [
    ".env", ".env.local", ".env.production", ".env.development",
    ".env.test", ".env.staging", ".env.production.local",
    "id_rsa", "id_ed25519", "known_hosts",
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "composer.lock", ".DS_Store", "thumbs.db",
]

BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tiff", ".psd",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".mkv", ".flac", ".ogg", ".webm",
    ".zip", ".tar", ".gz", ".7z", ".rar", ".bz2", ".xz", ".exe", ".dll", ".so",
    ".dylib", ".bin", ".class", ".jar", ".pyc", ".pyo", ".pyd", ".o", ".a", ".lib",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".pdf", ".doc", ".docx", ".xls",
    ".xlsx", ".ppt", ".pptx", ".sqlite", ".sqlite3", ".db", ".iso", ".dmg",
    ".apk", ".ipa", ".mo", ".pickle", ".pkl", ".npy", ".onnx", ".pt",
}


# ─────────────────────────────────────────────────────────────────────────────
#  Win32 Helpers (for custom frameless window taskbar, minimize & work area)
# ─────────────────────────────────────────────────────────────────────────────
if sys.platform == "win32":
    import ctypes

    class _RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long), ("top", ctypes.c_long),
            ("right", ctypes.c_long), ("bottom", ctypes.c_long),
        ]

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_ulong),
            ("rcMonitor", _RECT),
            ("rcWork", _RECT),
            ("dwFlags", ctypes.c_ulong),
        ]


def get_work_area(root, hwnd=None):
    """Return (x, y, width, height) of the usable screen area excluding taskbar."""
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        try:
            if hwnd:
                mon = user32.MonitorFromWindow(hwnd, 2)
                if mon:
                    mi = _MONITORINFO()
                    mi.cbSize = ctypes.sizeof(_MONITORINFO)
                    if user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                        r = mi.rcWork
                        return r.left, r.top, r.right - r.left, r.bottom - r.top
        except Exception:
            pass
        try:
            r = _RECT()
            if user32.SystemParametersInfoW(48, 0, ctypes.byref(r), 0):
                return r.left, r.top, r.right - r.left, r.bottom - r.top
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def list_drives():
    """Return available drives/mount roots quickly without stalling on empty media."""
    if sys.platform == "win32":
        try:
            mask = ctypes.windll.kernel32.GetLogicalDrives()
            drives = []
            for i in range(26):
                if mask & (1 << i):
                    letter = chr(ord("A") + i)
                    drives.append((f"Drive ({letter}:)", Path(f"{letter}:\\")))
            if drives:
                return drives
        except Exception:
            pass
    roots = [("Root (/)", Path("/"))]
    for base in ("/Volumes", "/media", "/mnt"):
        bp = Path(base)
        if bp.is_dir():
            try:
                for child in sorted(bp.iterdir()):
                    if child.is_dir():
                        roots.append((child.name, child))
            except OSError:
                pass
    return roots


def list_quick_places():
    """Return common existing user directories for the explorer sidebar."""
    home = Path.home()
    candidates = [
        ("Home",      home),
        ("Desktop",   home / "Desktop"),
        ("Documents", home / "Documents"),
        ("Downloads", home / "Downloads"),
        ("Projects",  home / "Projects"),
        ("Code",      home / "Code"),
        ("Developer", home / "Developer"),
        ("repos",     home / "source" / "repos"),
    ]
    seen, out = set(), []
    for label, p in candidates:
        try:
            if p.is_dir():
                key = str(p.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    out.append((label, p.resolve()))
        except OSError:
            pass
    return out


def quick_project_badge(folder_path: str):
    """Cheap shallow filename check to highlight likely code projects in the explorer."""
    for marker, label, color in PROJECT_MARKERS:
        try:
            if os.path.exists(os.path.join(folder_path, marker)):
                return label, color
        except OSError:
            return None
    return None


def fmt_mtime(ts: float) -> str:
    try:
        dt = datetime.fromtimestamp(ts)
        now = datetime.now()
        if dt.date() == now.date():
            return dt.strftime("Today %H:%M")
        return dt.strftime("%Y-%m-%d")
    except (OSError, ValueError, OverflowError):
        return ""


def is_hidden_entry(entry) -> bool:
    if entry.name.startswith("."):
        return True
    if sys.platform == "win32":
        try:
            st = entry.stat(follow_symlinks=False)
            if getattr(st, "st_file_attributes", 0) & 0x2:  # FILE_ATTRIBUTE_HIDDEN
                return True
        except OSError:
            pass
    return False


# ─────────────────────────────────────────────────────────────────────────────
#  Pure Helpers (no UI)
# ─────────────────────────────────────────────────────────────────────────────
class FileEntry(NamedTuple):
    rel: str
    full: str
    size: int
    name: str


def parse_list(text: str):
    return [p.strip() for p in text.replace("\n", ",").split(",") if p.strip()]


def dir_excluded(name: str, rel: str, patterns) -> bool:
    n, r = name.lower(), rel.lower()
    for p in patterns:
        p = p.strip("/").lower()
        if not p:
            continue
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


def detect_project_type(root: Path) -> str:
    try:
        package = root / "package.json"
        if package.is_file():
            try:
                data = json.loads(package.read_text(encoding="utf-8"))
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                if "next" in deps:
                    return "Next.js"
                if "@nestjs/core" in deps:
                    return "NestJS"
                if "nuxt" in deps:
                    return "Nuxt"
                if "svelte" in deps or "@sveltejs/kit" in deps:
                    return "Svelte"
                if "astro" in deps:
                    return "Astro"
                if "vue" in deps:
                    return "Vue"
                if "react" in deps:
                    return "React"
            except Exception:
                pass
        composer = root / "composer.json"
        if (root / "artisan").exists() and composer.is_file():
            try:
                data = json.loads(composer.read_text(encoding="utf-8"))
                if "laravel/framework" in data.get("require", {}):
                    return "Laravel"
            except Exception:
                pass
        if (root / "manage.py").exists():
            return "Django"
        if (root / "pyproject.toml").exists() or (root / "requirements.txt").exists():
            return "Python"
        if (root / "Cargo.toml").exists():
            return "Rust"
        if (root / "go.mod").exists():
            return "Go"
        if (root / "pom.xml").exists() or (root / "build.gradle").exists():
            return "Java"
        if (root / "Gemfile").exists():
            return "Ruby"
        if package.is_file():
            return "Node.js"
    except OSError:
        pass
    return "Generic"


def scan_project(root: str, exclude_dirs):
    out = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(dirpath, root).replace("\\", "/")
        rel_dir = "" if rel_dir == "." else rel_dir
        dirnames[:] = [
            d for d in dirnames
            if not dir_excluded(d, f"{rel_dir}/{d}" if rel_dir else d, exclude_dirs)
            and not os.path.islink(os.path.join(dirpath, d))
        ]
        for f in filenames:
            if os.path.splitext(f)[1].lower() in BINARY_EXTS:
                continue
            full = os.path.join(dirpath, f)
            if os.path.islink(full):
                continue
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            rel = f"{rel_dir}/{f}" if rel_dir else f
            out.append(FileEntry(rel, full, size, f.lower()))
    return out


def read_text_file(path: str):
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
        entries = (
            [("f", n, s) for n, s in sorted(node["files"], key=lambda x: x[0].lower())]
            + [("d", n, d) for n, d in sorted(node["dirs"].items(), key=lambda x: x[0].lower())]
        )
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
    loaded, skipped = [], 0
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
        out += [
            f"{opts['label']} Code Extraction",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Project: {root}",
            f"Files: {len(loaded)} ({total_bytes:,} bytes)",
            "=" * 80, "",
        ]
    if opts["tree"] and loaded:
        tree = build_tree([(f.rel, f.size) for f, _ in loaded], opts["sizes"])
        out += ["Project Structure", "", "```", f"{root.name}/"] + tree + ["```", "", "=" * 80, ""]
    for f, content in loaded:
        size = f"  ({fmt_size(f.size)})" if opts["sizes"] else ""
        fence = fence_for(content)
        out += [f"### {f.rel}{size} :", "", fence, content.rstrip("\n"), fence + "\n\n"]
    text = "\n".join(out).rstrip("\n") + "\n" if out else ""
    stats = dict(
        files=len(loaded), bytes=total_bytes, lines=text.count("\n"),
        tokens=len(text) // 4, skipped=skipped,
    )
    return text, stats


# ─────────────────────────────────────────────────────────────────────────────
#  Splash Loading Window
# ─────────────────────────────────────────────────────────────────────────────
class SplashScreen:
    """
    Instant centered obsidian splash card displaying the app logo, name,
    loading phase text, and a sleek narrow infinite glowing linear progress bar.
    """

    WIDTH = 420
    HEIGHT = 216
    BAR_W = 286
    BAR_H = 3
    BG = "#0b0f18"
    TRACK = "#182033"

    def __init__(self, root, ui_font, work_area):
        self.root = root
        self.t0 = time.monotonic()
        self._alive = True
        self._anim_job = None
        self._fade_job = None
        self._status = "Initializing workspace…"

        wx, wy, ww, wh = work_area
        x = wx + (ww - self.WIDTH) // 2
        y = wy + (wh - self.HEIGHT) // 2

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=C["border2"])
        self.win.geometry(f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}")
        try:
            self.win.attributes("-topmost", True)
        except tk.TclError:
            pass

        if sys.platform == "win32":
            try:
                self.win.update_idletasks()
                hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
                pref = ctypes.c_int(2)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref),
                )
            except Exception:
                pass

        self.canvas = tk.Canvas(
            self.win, width=self.WIDTH - 2, height=self.HEIGHT - 2,
            bg=self.BG, highlightthickness=0, bd=0,
        )
        self.canvas.pack(padx=1, pady=1)

        self._f_title = (ui_font, 17, "bold")
        self._f_sub = (ui_font, 8)
        self._f_tag = (ui_font, 7, "bold")

        self._draw_static()
        self._draw_bar(0.0)
        self.win.lift()
        try:
            self.win.update_idletasks()
        except tk.TclError:
            pass

    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        return self.canvas.create_polygon(rounded_rect_pts(x1, y1, x2, y2, r, segs=10), **kw)

    def _draw_static(self):
        c = self.canvas
        w = self.WIDTH - 2
        cx = w // 2

        steps = 40
        seg = w / steps
        for i in range(steps):
            t = i / max(1, steps - 1)
            col = blend(C["accent"], C["cyan"], t / 0.45) if t < 0.45 else blend(C["cyan"], self.BG, (t - 0.45) / 0.55)
            c.create_rectangle(i * seg, 0, (i + 1) * seg + 1, 2, fill=col, outline=col)

        self._round_rect(cx - 34, 24, cx + 34, 92, 18, fill="#12162a", outline="")
        self._round_rect(cx - 29, 29, cx + 29, 87, 15, fill="#191938", outline="")

        self._round_rect(cx - 26, 32, cx + 26, 84, 13, fill=C["accent"], outline=C["accent_hi"], width=1.4)
        c.create_line(cx - 8, 49, cx - 15, 58, cx - 8, 67, fill="#ffffff", width=3.0, capstyle="round", joinstyle="round")
        c.create_line(cx + 8, 49, cx + 15, 58, cx + 8, 67, fill="#e0f2fe", width=3.0, capstyle="round", joinstyle="round")
        c.create_line(cx + 3, 47, cx - 3, 69, fill="#e0f2fe", width=2.4, capstyle="round")

        c.create_text(cx, 111, text="Project Extractor", font=self._f_title, fill="#eef2fc")
        self._status_id = c.create_text(cx, 136, text=self._status, font=self._f_sub, fill=C["muted"])

        self._bx1 = (w - self.BAR_W) // 2
        self._bx2 = self._bx1 + self.BAR_W
        self._by = 160
        r = self.BAR_H / 2.0
        c.create_oval(self._bx1, self._by, self._bx1 + self.BAR_H, self._by + self.BAR_H, fill=self.TRACK, outline="")
        c.create_oval(self._bx2 - self.BAR_H, self._by, self._bx2, self._by + self.BAR_H, fill=self.TRACK, outline="")
        c.create_rectangle(self._bx1 + r, self._by, self._bx2 - r, self._by + self.BAR_H, fill=self.TRACK, outline="")

        c.create_text(cx, 188, text="CODE  TO  PROMPT  WORKSPACE", font=self._f_tag, fill="#404b66")

    def _draw_bar(self, elapsed: float):
        c = self.canvas
        c.delete("bar_anim")
        p = (elapsed * 0.92) % 1.0
        seg_len = 0.22 + 0.22 * math.sin(math.pi * p)
        center = -0.14 + 1.28 * p
        f0 = max(0.0, center - seg_len / 2.0)
        f1 = min(1.0, center + seg_len / 2.0)
        if f1 - f0 <= 0.005:
            return

        x0 = self._bx1 + f0 * self.BAR_W
        x1 = self._bx1 + f1 * self.BAR_W
        y0 = self._by
        y1 = y0 + self.BAR_H
        segs = 18
        step_x = (x1 - x0) / segs

        for i in range(segs):
            u = i / max(1, segs - 1)
            sx0 = x0 + i * step_x
            sx1 = x0 + (i + 1) * step_x + 0.8
            if u < 0.42:
                col = blend(self.TRACK, C["accent"], u / 0.42)
                glow = blend(self.BG, C["accent"], 0.22 * (u / 0.42))
            elif u < 0.82:
                k = (u - 0.42) / 0.40
                col = blend(C["accent"], C["cyan"], k)
                glow = blend(self.BG, col, 0.24)
            else:
                k = (u - 0.82) / 0.18
                col = blend(C["cyan"], "#e6f8ff", k)
                glow = blend(self.BG, C["cyan"], 0.28 * (1.0 - 0.45 * k))
            c.create_rectangle(sx0, y0 - 1, sx1, y0, fill=glow, outline="", tags="bar_anim")
            c.create_rectangle(sx0, y1, sx1, y1 + 1, fill=glow, outline="", tags="bar_anim")
            c.create_rectangle(sx0, y0, sx1, y1, fill=col, outline="", tags="bar_anim")

    def elapsed(self) -> float:
        return time.monotonic() - self.t0

    def alive(self) -> bool:
        if not self._alive:
            return False
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def set_status(self, text: str):
        if not self.alive():
            return
        self._status = text
        try:
            self.canvas.itemconfigure(self._status_id, text=text)
        except tk.TclError:
            pass

    def pump(self, text: str = None):
        if not self.alive():
            return
        if text is not None:
            self.set_status(text)
        try:
            self._draw_bar(self.elapsed())
            self.win.update_idletasks()
        except tk.TclError:
            self._alive = False

    def start_loop(self):
        if not self.alive() or self._anim_job:
            return

        def tick():
            self._anim_job = None
            if not self.alive():
                return
            try:
                self._draw_bar(self.elapsed())
            except tk.TclError:
                return
            self._anim_job = self.root.after(16, tick)

        tick()

    def stop_loop(self):
        if self._anim_job:
            try:
                self.root.after_cancel(self._anim_job)
            except tk.TclError:
                pass
            self._anim_job = None

    def fade_out_and_close(self, on_done=None):
        if not self.alive():
            if on_done:
                on_done()
            return
        self.set_status("Ready")
        alpha = [1.0]

        def step():
            self._fade_job = None
            if not self.alive():
                if on_done:
                    on_done()
                return
            alpha[0] -= 0.14
            if alpha[0] <= 0.0:
                self.destroy()
                if on_done:
                    on_done()
                return
            try:
                self.win.attributes("-alpha", alpha[0])
                self._draw_bar(self.elapsed())
            except tk.TclError:
                self.destroy()
                if on_done:
                    on_done()
                return
            self._fade_job = self.root.after(18, step)

        step()

    def destroy(self):
        self.stop_loop()
        if self._fade_job:
            try:
                self.root.after_cancel(self._fade_job)
            except tk.TclError:
                pass
            self._fade_job = None
        self._alive = False
        try:
            self.win.destroy()
        except tk.TclError:
            pass


# ─────────────────────────────────────────────────────────────────────────────
#  Custom Dark Widgets
# ─────────────────────────────────────────────────────────────────────────────
class ModernScrollbar(tk.Canvas):
    """Sleek rounded-pill Canvas scrollbar with hover expansion, glow & optional markers."""

    def __init__(
        self,
        master,
        orient="vertical",
        command=None,
        bg=None,
        thickness=14,
        pill_idle=5,
        pill_active=8,
        show_border=True,
        glow=False,
        on_drag_state=None,
    ):
        self.bg_col = bg or C["editor"]
        self.orient = orient
        self.command = command
        self.pill_idle = pill_idle
        self.pill_active = pill_active
        self.show_border = show_border
        self.glow = glow
        self.on_drag_state = on_drag_state

        kw = {"width": thickness} if orient == "vertical" else {"height": thickness}
        super().__init__(
            master, bg=self.bg_col, highlightthickness=0, bd=0,
            cursor="arrow", **kw,
        )
        self.lo = 0.0
        self.hi = 1.0
        self.markers = []
        self._hover_track = False
        self._hover_thumb = False
        self._dragging = False
        self._drag_offset = 0.0
        self._thumb_span = (0, 0)
        self._pad = 4
        self._min_thumb = 32

        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(seq, self._on_wheel)

    def set(self, lo, hi):
        try:
            self.lo = max(0.0, min(1.0, float(lo)))
            self.hi = max(self.lo, min(1.0, float(hi)))
        except (TypeError, ValueError):
            return
        self._draw()

    def set_markers(self, ratios):
        self.markers = list(ratios) if ratios else []
        self._draw()

    def _metrics(self):
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        length = h if self.orient == "vertical" else w
        track_len = max(1, length - 2 * self._pad)
        span = max(0.0, min(1.0, self.hi - self.lo))
        if span >= 0.999:
            return w, h, track_len, span, 0, 0, 0
        thumb_len = max(self._min_thumb, int(round(track_len * span)))
        thumb_len = min(thumb_len, track_len)
        travel = max(0, track_len - thumb_len)
        frac = (self.lo / (1.0 - span)) if (1.0 - span) > 1e-6 else 0.0
        frac = max(0.0, min(1.0, frac))
        t_start = self._pad + int(round(frac * travel))
        t_end = t_start + thumb_len
        return w, h, track_len, span, t_start, t_end, travel

    def _draw_pill(self, x1, y1, x2, y2, fill):
        if self.orient == "vertical":
            thick = max(2, int(round(x2 - x1)))
            r = thick / 2.0
            if (y2 - y1) <= thick:
                self.create_oval(x1, y1, x2, y1 + thick, fill=fill, outline="")
            else:
                self.create_oval(x1, y1, x2, y1 + thick, fill=fill, outline="")
                self.create_oval(x1, y2 - thick, x2, y2, fill=fill, outline="")
                self.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline="")
        else:
            thick = max(2, int(round(y2 - y1)))
            r = thick / 2.0
            if (x2 - x1) <= thick:
                self.create_oval(x1, y1, x1 + thick, y2, fill=fill, outline="")
            else:
                self.create_oval(x1, y1, x1 + thick, y2, fill=fill, outline="")
                self.create_oval(x2 - thick, y1, x2, y2, fill=fill, outline="")
                self.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline="")

    def _draw(self):
        self.delete("all")
        w, h, track_len, span, t_start, t_end, _travel = self._metrics()
        self._thumb_span = (t_start, t_end)
        if w < 4 or h < 4:
            return

        if self.show_border:
            edge_col = blend(self.bg_col, C["border2"], 0.45 if (self._hover_track or self._dragging) else 0.25)
            if self.orient == "vertical":
                self.create_line(0, 0, 0, h, fill=edge_col, width=1)
            else:
                self.create_line(0, 0, w, 0, fill=edge_col, width=1)

        if self.orient == "vertical" and self.markers and track_len > 24:
            tick_col = (
                C["cyan"]
                if (self._hover_track or self._dragging)
                else blend(self.bg_col, C["cyan"], 0.40)
            )
            for r in self.markers:
                if 0.0 <= r <= 1.0:
                    my = self._pad + int(round(r * track_len))
                    self.create_rectangle(3, my, w - 3, my + 2, fill=tick_col, outline="")

        if span >= 0.999:
            return

        active = self._dragging or self._hover_thumb
        near = self._hover_track
        thick = self.pill_active if (active or near) else self.pill_idle

        if self._dragging:
            fill = C["accent_hi"]
            halo = blend(self.bg_col, C["accent_hi"], 0.34)
        elif self._hover_thumb:
            fill = C["accent"]
            halo = blend(self.bg_col, C["accent"], 0.26)
        elif near:
            fill = "#415075"
            halo = blend(self.bg_col, "#415075", 0.22)
        else:
            fill = "#2e3955"
            halo = None

        if self.orient == "vertical":
            cx = (w + (1 if self.show_border else 0)) // 2
            x1 = cx - thick // 2
            x2 = x1 + thick
            if self.glow and halo and (active or near):
                self._draw_pill(x1 - 2, max(1, t_start - 2), x2 + 2, min(h - 1, t_end + 2), halo)
            self._draw_pill(x1, t_start, x2, t_end, fill)
        else:
            cy = (h + (1 if self.show_border else 0)) // 2
            y1 = cy - thick // 2
            y2 = y1 + thick
            if self.glow and halo and (active or near):
                self._draw_pill(max(1, t_start - 2), y1 - 2, min(w - 1, t_end + 2), y2 + 2, halo)
            self._draw_pill(t_start, y1, t_end, y2, fill)

    def _pos(self, e):
        return e.y if self.orient == "vertical" else e.x

    def _hit_thumb(self, pos):
        s, e = self._thumb_span
        return (s - 3) <= pos <= (e + 3) and e > s

    def _notify_drag(self, active):
        if self.on_drag_state:
            s, e = self._thumb_span
            self.on_drag_state(active, (s + e) / 2.0, self.lo, self.hi)

    def _on_enter(self, e):
        self._hover_track = True
        self._hover_thumb = self._hit_thumb(self._pos(e))
        self.configure(cursor="hand2" if self._hover_thumb else "arrow")
        self._draw()

    def _on_motion(self, e):
        if self._dragging:
            return
        hit = self._hit_thumb(self._pos(e))
        if hit != self._hover_thumb:
            self._hover_thumb = hit
            self.configure(cursor="hand2" if hit else "arrow")
            self._draw()

    def _on_leave(self, _e):
        if self._dragging:
            return
        self._hover_track = False
        self._hover_thumb = False
        self.configure(cursor="arrow")
        self._draw()

    def _move_to_pixel(self, new_start):
        _w, _h, _tl, span, _ts, _te, travel = self._metrics()
        if span >= 0.999 or not self.command:
            return
        new_start = max(self._pad, min(self._pad + travel, new_start))
        frac = (new_start - self._pad) / max(1, travel)
        new_lo = max(0.0, min(1.0 - span, frac * (1.0 - span)))
        self.command("moveto", f"{new_lo:.6f}")

    def _on_press(self, e):
        _w, _h, _tl, span, t_start, t_end, _travel = self._metrics()
        if span >= 0.999 or not self.command:
            return
        pos = self._pos(e)
        thumb_len = t_end - t_start
        if self._hit_thumb(pos):
            self._dragging = True
            self._drag_offset = pos - t_start
        else:
            self._dragging = True
            self._drag_offset = thumb_len / 2.0
            self._move_to_pixel(pos - self._drag_offset)
        self.configure(cursor="hand2")
        self._draw()
        self._notify_drag(True)

    def _on_drag(self, e):
        if not self._dragging or not self.command:
            return
        self._move_to_pixel(self._pos(e) - self._drag_offset)
        self._notify_drag(True)

    def _on_release(self, e):
        if not self._dragging:
            return
        self._dragging = False
        w, h = self.winfo_width(), self.winfo_height()
        inside = (0 <= e.x <= w) and (0 <= e.y <= h)
        self._hover_track = inside
        self._hover_thumb = inside and self._hit_thumb(self._pos(e))
        self.configure(cursor="hand2" if self._hover_thumb else "arrow")
        self._draw()
        self._notify_drag(False)

    def _on_wheel(self, e):
        if not self.command:
            return
        if getattr(e, "num", 0) == 4:
            d = -2
        elif getattr(e, "num", 0) == 5:
            d = 2
        else:
            step = max(1, min(3, round(abs(e.delta) / 60)))
            d = -step if e.delta > 0 else step
        self.command("scroll", d, "units")
        return "break"


class ScrollFrame(tk.Frame):
    """Vertically scrollable frame with sleek rounded-pill scrollbar."""

    def __init__(self, master, bg, pill_idle=4, pill_active=6, thickness=10, show_border=False):
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.canvas._sf = self
        self.sb = ModernScrollbar(
            self, orient="vertical", command=self.canvas.yview,
            bg=bg, thickness=thickness, pill_idle=pill_idle, pill_active=pill_active,
            show_border=show_border, glow=False,
        )
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y", padx=(2, 0))
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self.win, width=e.width),
        )

    def scroll_top(self):
        self.canvas.yview_moveto(0)

    def ensure_visible(self, widget):
        try:
            self.canvas.update_idletasks()
            total_h = max(1, self.inner.winfo_reqheight())
            view_h = max(1, self.canvas.winfo_height())
            if total_h <= view_h:
                return
            wy = widget.winfo_y()
            wh = widget.winfo_height()
            lo, hi = self.canvas.yview()
            top_px = lo * total_h
            bot_px = hi * total_h
            if wy < top_px:
                self.canvas.yview_moveto(max(0.0, wy / total_h))
            elif wy + wh > bot_px:
                self.canvas.yview_moveto(min(1.0, (wy + wh - view_h) / total_h))
        except tk.TclError:
            pass


class FlowFrame(tk.Frame):
    """Wraps visible child widgets left-to-right into rows without destroying them."""

    def __init__(self, master, bg, padx=5, pady=5):
        super().__init__(master, bg=bg, height=1)
        self.padx, self.pady = padx, pady
        self.items = []
        self.visible_items = []
        self.bind("<Configure>", lambda e: self.reflow())
        self.bind("<Map>", lambda e: self.after_idle(self.reflow))

    def add(self, w):
        self.items.append(w)
        self.visible_items.append(w)

    def remove(self, w):
        if w in self.items:
            self.items.remove(w)
        if w in self.visible_items:
            self.visible_items.remove(w)
        w.destroy()
        self.reflow()

    def set_visible(self, widgets):
        vis_set = set(widgets)
        for w in self.items:
            if w not in vis_set:
                w.place_forget()
        self.visible_items = list(widgets)
        self.reflow()

    def clear(self):
        for w in self.items:
            w.destroy()
        self.items = []
        self.visible_items = []
        self.configure(height=1)

    def reflow(self):
        width = self.winfo_width()
        if width < 30:
            return
        x = y = rowh = 0
        for w in self.visible_items:
            ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x + ww > width and x > 0:
                x, y, rowh = 0, y + rowh + self.pady, 0
            w.place(x=x, y=y)
            x += ww + self.padx
            rowh = max(rowh, wh)
        height = y + rowh
        if int(self.cget("height")) != max(height, 1):
            self.configure(height=max(height, 1))


class Switch(tk.Frame):
    """Sleek pill toggle bound to a BooleanVar."""

    def __init__(self, master, text, variable, command=None, bg=None, font=None, sub=None, sub_font=None):
        bg = bg or C["surface"]
        super().__init__(master, bg=bg)
        self.var = variable
        self.command = command
        self._hover = False
        self.c = tk.Canvas(self, width=38, height=20, bg=bg, highlightthickness=0, cursor="hand2")
        self.c.pack(side="left", pady=2)
        txt_box = tk.Frame(self, bg=bg, cursor="hand2")
        txt_box.pack(side="left", padx=(10, 0), fill="x", expand=True)
        self.lbl = tk.Label(txt_box, text=text, bg=bg, fg=C["text"], font=font, anchor="w", cursor="hand2")
        self.lbl.pack(anchor="w")
        widgets = [self.c, txt_box, self.lbl]
        if sub:
            sl = tk.Label(txt_box, text=sub, bg=bg, fg=C["muted"], font=sub_font, anchor="w", cursor="hand2")
            sl.pack(anchor="w")
            widgets.append(sl)
        for w in widgets:
            w.bind("<Button-1>", self._toggle)
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
        self.var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _on_enter(self, _e=None):
        self._hover = True
        self._draw()

    def _on_leave(self, _e=None):
        self._hover = False
        self._draw()

    def _toggle(self, _e=None):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def _draw(self):
        on = self.var.get()
        if on:
            track = C["accent_hi"] if self._hover else C["accent"]
            border = C["accent_hi"]
            thumb = "#ffffff"
        else:
            track = C["surface3"] if self._hover else C["surface2"]
            border = C["border2"]
            thumb = C["text2"] if self._hover else C["muted"]
        self.c.delete("all")
        self.c.create_oval(1, 1, 19, 19, fill=track, outline=border)
        self.c.create_oval(19, 1, 37, 19, fill=track, outline=border)
        self.c.create_rectangle(10, 1, 28, 19, fill=track, outline=track)
        self.c.create_line(10, 1, 28, 1, fill=border)
        self.c.create_line(10, 19, 28, 19, fill=border)
        x = 21 if on else 4
        self.c.create_oval(x, 4, x + 12, 16, fill=thumb, outline=thumb)


class ActionButton(tk.Frame):
    """Crisp bordered flat button with smooth hover states."""

    def __init__(self, parent, text, cmd, kind="secondary", font=None, padx=12, pady=6, bg_parent=None):
        styles = {
            "primary":     (C["accent"],   C["accent_hi"], "#ffffff",  C["accent_hi"]),
            "secondary":   (C["surface2"], C["surface3"],  C["text"],  C["border2"]),
            "subtle":      (C["surface"],  C["surface2"],  C["text2"], C["border"]),
            "ghost":       (bg_parent or C["bg_deep"], C["surface2"], C["muted"], bg_parent or C["bg_deep"]),
            "accent_soft": (C["accent_bg"], blend(C["accent_bg"], C["accent"], 0.28),
                            blend(C["text"], C["accent_hi"], 0.35), C["accent_bd"]),
        }
        self._bg, self._hov, self._fg, self._bd = styles[kind]
        self._kind = kind
        self._cmd = cmd
        super().__init__(
            parent, bg=self._bg, highlightthickness=1,
            highlightbackground=self._bd, highlightcolor=self._bd,
            cursor="hand2", bd=0,
        )
        self.lbl = tk.Label(
            self, text=text, bg=self._bg, fg=self._fg,
            font=font, padx=padx, pady=pady, cursor="hand2",
        )
        self.lbl.pack(fill="both", expand=True)
        for w in (self, self.lbl):
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)
            w.bind("<Button-1>", self._click)

    def _enter(self, _e=None):
        self.configure(bg=self._hov)
        self.lbl.configure(bg=self._hov)
        if self._kind == "ghost":
            self.configure(highlightbackground=C["border2"])
            self.lbl.configure(fg=C["text"])

    def _leave(self, _e=None):
        self.configure(bg=self._bg, highlightbackground=self._bd)
        self.lbl.configure(bg=self._bg, fg=self._fg)

    def _click(self, _e=None):
        if self._cmd:
            self._cmd()

    def set_text(self, text):
        self.lbl.configure(text=text)


class WinControlButton(tk.Canvas):
    """Crisp vector-drawn Minimize / Maximize / Restore / Close button."""

    def __init__(self, parent, mode, cmd, width=46, height=TITLEBAR_H):
        super().__init__(
            parent, width=width, height=height,
            bg=C["bg_deep"], highlightthickness=0, bd=0, cursor="hand2",
        )
        self.mode = mode
        self.cmd = cmd
        self._hover = False
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Button-1>", lambda e: self.cmd())
        self.bind("<Configure>", lambda e: self.draw())
        self.draw()

    def set_mode(self, mode):
        if self.mode != mode:
            self.mode = mode
            self.draw()

    def _set_hover(self, state):
        self._hover = state
        self.draw()

    def draw(self):
        self.delete("all")
        w = max(self.winfo_width(), int(self["width"]))
        h = max(self.winfo_height(), int(self["height"]))
        if self._hover:
            bg = C["danger_hit"] if self.mode == "close" else C["surface2"]
            fg = "#ffffff"
        else:
            bg = C["bg_deep"]
            fg = C["text2"] if self.mode != "close" else C["muted"]
        self.configure(bg=bg)
        cx, cy = w // 2, h // 2
        if self.mode == "min":
            self.create_line(cx - 5, cy + 1, cx + 6, cy + 1, fill=fg, width=1.4)
        elif self.mode == "max":
            self.create_rectangle(cx - 5, cy - 5, cx + 5, cy + 5, outline=fg, width=1.3)
        elif self.mode == "restore":
            self.create_line(cx - 2, cy - 5, cx + 6, cy - 5, fill=fg, width=1.2)
            self.create_line(cx + 6, cy - 5, cx + 6, cy + 3, fill=fg, width=1.2)
            self.create_line(cx + 6, cy + 3, cx + 3, cy + 3, fill=fg, width=1.2)
            self.create_line(cx - 2, cy - 5, cx - 2, cy - 2, fill=fg, width=1.2)
            self.create_rectangle(cx - 6, cy - 2, cx + 3, cy + 6, outline=fg, fill=bg, width=1.2)
        elif self.mode == "close":
            self.create_line(cx - 5, cy - 5, cx + 5, cy + 5, fill=fg, width=1.5)
            self.create_line(cx + 5, cy - 5, cx - 5, cy + 5, fill=fg, width=1.5)


class ExtChip(tk.Frame):
    """Color-coded extension chip with dot, label, live count badge, optional remove."""

    def __init__(self, master, ext, color, font_mono, font_cnt, on_toggle, on_remove=None):
        super().__init__(
            master, bg=C["surface_alt"], highlightthickness=1,
            highlightbackground=C["border"], cursor="hand2", bd=0,
        )
        self.ext = ext
        self.color = color
        self.on_toggle = on_toggle
        self.on_remove = on_remove
        self.enabled = True
        self.count = 0
        self.has_project = False
        self._hover = False

        self.dot = tk.Canvas(self, width=8, height=8, bg=C["surface_alt"], highlightthickness=0, cursor="hand2")
        self.dot.pack(side="left", padx=(7, 4), pady=4)
        self.lbl = tk.Label(self, text=ext, font=font_mono, bg=C["surface_alt"], fg=C["text"], cursor="hand2")
        self.lbl.pack(side="left", pady=2)
        self.cnt = tk.Label(self, text="", font=font_cnt, bg=C["surface_alt"], fg=C["muted"], cursor="hand2")
        self.cnt.pack(side="left", padx=(0, 7))
        self.rm = None
        if on_remove:
            self.cnt.pack_configure(padx=(0, 2))
            self.rm = tk.Label(
                self, text="×", font=font_mono, bg=C["surface_alt"],
                fg=C["muted"], padx=4, cursor="hand2",
            )
            self.rm.pack(side="left", padx=(0, 3))
            self.rm.bind("<Button-1>", self._handle_remove)
            self.rm.bind("<Enter>", lambda e: self.rm.configure(fg=C["danger"]))
            self.rm.bind("<Leave>", lambda e: self.rm.configure(fg=C["muted"]))

        for w in (self, self.dot, self.lbl, self.cnt):
            w.bind("<Button-1>", lambda e: self.on_toggle(self.ext))
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
        self.update_visual(True, 0, False)

    def _handle_remove(self, _e):
        if self.on_remove:
            self.on_remove(self.ext)
        return "break"

    def _inside(self, x_root, y_root):
        try:
            w = self.winfo_containing(x_root, y_root)
        except (KeyError, tk.TclError):
            return False
        while w is not None:
            if w is self:
                return True
            w = getattr(w, "master", None)
        return False

    def _on_enter(self, _e=None):
        if not self._hover:
            self._hover = True
            self._paint()

    def _on_leave(self, e):
        if self._hover and not self._inside(e.x_root, e.y_root):
            self._hover = False
            self._paint()

    def update_visual(self, enabled, count, has_project):
        self.enabled = enabled
        self.count = count
        self.has_project = has_project
        if has_project and count > 0:
            self.cnt.configure(text=f" {count}")
            self.cnt.pack_configure(padx=(0, 2 if self.rm else 6))
        else:
            self.cnt.configure(text="")
            self.cnt.pack_configure(padx=(0, 1 if self.rm else 6))
        self._paint()

    def _paint(self):
        base = C["surface_alt"]
        dimmed_zero = self.has_project and self.count == 0
        if self.enabled:
            if dimmed_zero:
                bg = blend(base, self.color, 0.14 if self._hover else 0.08)
                bd = blend(C["border2"], self.color, 0.45 if self._hover else 0.25)
                fg = blend(C["muted"], C["text"], 0.45 if self._hover else 0.25)
                dot_fill = blend(C["surface_alt"], self.color, 0.55)
                dot_out = dot_fill
                cnt_fg = C["dim"]
            else:
                bg = blend(base, self.color, 0.26 if self._hover else 0.17)
                bd = blend(C["border2"], self.color, 0.72 if self._hover else 0.48)
                fg = blend(C["text"], self.color, 0.16)
                dot_fill = self.color
                dot_out = self.color
                cnt_fg = blend(self.color, C["text"], 0.35)
        else:
            bg = C["surface2"] if self._hover else C["panel"]
            bd = C["border2"] if self._hover else C["border"]
            fg = C["text2"] if self._hover else C["dim"]
            dot_fill = bg
            dot_out = C["muted"] if self._hover else C["dim"]
            cnt_fg = C["muted"] if self.count > 0 else C["dim"]

        self.configure(bg=bg, highlightbackground=bd)
        self.dot.configure(bg=bg)
        self.dot.delete("all")
        self.dot.create_oval(1, 1, 7, 7, fill=dot_fill, outline=dot_out)
        self.lbl.configure(bg=bg, fg=fg)
        self.cnt.configure(bg=bg, fg=cnt_fg)
        if self.rm:
            self.rm.configure(bg=bg)


# ─────────────────────────────────────────────────────────────────────────────
#  Custom Dark Folder Explorer Modal Overlay
# ─────────────────────────────────────────────────────────────────────────────
class FolderExplorerOverlay:
    """
    Beautiful centered obsidian dark-theme directory picker rendered directly
    inside the app over a blurred backdrop (with fallback dot-matrix veil).
    """

    def __init__(self, app):
        self.app = app
        self.outer = app.outer
        self.active = False
        self.current_dir = Path.home()
        self.selected_dir = None
        self.history = []
        self.hist_idx = -1
        self.show_hidden = False
        self.editing_path = False
        self._photo = None
        self._rows = []          # [(Path, frame, subwidgets, base_bg, border_col), ...]
        self._places = []        # [(Path, frame, label, bar), ...]
        self._row_idx = -1
        self._on_select = None
        self._card_rect = (0, 0, 800, 540)

        # Blurred/dimmed full-window backdrop (click outside card closes modal)
        self.backdrop = tk.Canvas(self.outer, bg=C["bg_deep"], highlightthickness=0, bd=0)
        self.backdrop.bind("<Button-1>", lambda e: self.close())

        # Centered modal card
        self.card = tk.Frame(
            self.outer, bg=C["bg"], highlightthickness=1,
            highlightbackground=C["border2"], bd=0,
        )
        self._build_card()

    def _build_card(self):
        app = self.app
        self.card.grid_rowconfigure(3, weight=1)
        self.card.grid_columnconfigure(0, weight=1)

        # Row 0: Header
        hdr = tk.Frame(self.card, bg=C["bg_deep"], height=54)
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.pack_propagate(False)

        icon_box = tk.Canvas(hdr, width=32, height=32, bg=C["bg_deep"], highlightthickness=0)
        icon_box.pack(side="left", padx=(16, 10), pady=11)
        icon_box.create_polygon(rounded_rect_pts(1, 1, 31, 31, 8, segs=8), fill=C["accent_bg"], outline="")
        icon_box.create_line(*rounded_rect_pts(1, 1, 31, 31, 8, segs=8), fill=C["accent_bd"], width=1.1)
        app._draw_folder_icon(icon_box, 16, 16, scale=0.48, fill=C["accent_bg"], edge=C["accent_hi"])

        title_col = tk.Frame(hdr, bg=C["bg_deep"])
        title_col.pack(side="left", fill="y", pady=9)
        tk.Label(title_col, text="Select Project Folder", bg=C["bg_deep"], fg=C["text"], font=app.f_tb, anchor="w").pack(anchor="w")
        tk.Label(title_col, text="Double-click a folder to open · Enter to select", bg=C["bg_deep"], fg=C["muted"], font=app.f_s, anchor="w").pack(anchor="w")

        close_btn = tk.Canvas(hdr, width=34, height=34, bg=C["bg_deep"], highlightthickness=0, cursor="hand2")
        close_btn.pack(side="right", padx=12, pady=10)

        def draw_close(hover=False):
            close_btn.delete("all")
            if hover:
                close_btn.create_polygon(rounded_rect_pts(2, 2, 32, 32, 7, segs=6), fill=C["danger_bg"], outline="")
            fg = C["danger"] if hover else C["muted"]
            close_btn.create_line(12, 12, 22, 22, fill=fg, width=1.6, capstyle="round")
            close_btn.create_line(22, 12, 12, 22, fill=fg, width=1.6, capstyle="round")

        draw_close(False)
        close_btn.bind("<Enter>", lambda e: draw_close(True))
        close_btn.bind("<Leave>", lambda e: draw_close(False))
        close_btn.bind("<Button-1>", lambda e: self.close())

        # Row 1: Gradient accent hairline
        self.grad_line = tk.Canvas(self.card, height=2, bg=C["bg_deep"], highlightthickness=0, bd=0)
        self.grad_line.grid(row=1, column=0, sticky="ew")
        self.grad_line.bind("<Configure>", lambda e: self._draw_grad_line())

        # Row 2: Navigation & Breadcrumb / Editable Path bar
        nav = tk.Frame(self.card, bg=C["panel"], height=48)
        nav.grid(row=2, column=0, sticky="ew")
        nav.pack_propagate(False)

        nbtns = tk.Frame(nav, bg=C["panel"])
        nbtns.pack(side="left", padx=(14, 8), pady=9)
        self.btn_back = self._nav_btn(nbtns, "←", self.go_back)
        self.btn_fwd = self._nav_btn(nbtns, "→", self.go_forward)
        self.btn_up = self._nav_btn(nbtns, "↑", self.go_up)
        self.btn_ref = self._nav_btn(nbtns, "↻", lambda: self._load_dir(self.current_dir, push_hist=False))
        for b in (self.btn_back, self.btn_fwd, self.btn_up, self.btn_ref):
            b.pack(side="left", padx=(0, 3))

        # Path container (switches between clickable breadcrumbs & editable Entry)
        self.path_box = tk.Frame(
            nav, bg=C["editor"], highlightthickness=1,
            highlightbackground=C["border"], highlightcolor=C["accent"],
        )
        self.path_box.pack(side="left", fill="x", expand=True, padx=(0, 14), pady=8, ipady=1)

        self.crumbs_frame = tk.Frame(self.path_box, bg=C["editor"], cursor="xterm")
        self.crumbs_frame.pack(side="left", fill="both", expand=True, padx=(6, 2))
        self.crumbs_frame.bind("<Button-1>", lambda e: self._enter_path_edit())

        self.edit_path_btn = tk.Label(
            self.path_box, text="✎", bg=C["editor"], fg=C["muted"],
            font=(app.f_ui, 10), padx=8, cursor="hand2",
        )
        self.edit_path_btn.pack(side="right", fill="y")
        self.edit_path_btn.bind("<Enter>", lambda e: self.edit_path_btn.configure(fg=C["cyan"]))
        self.edit_path_btn.bind("<Leave>", lambda e: self.edit_path_btn.configure(fg=C["muted"]))
        self.edit_path_btn.bind("<Button-1>", lambda e: self._enter_path_edit())

        self.v_path = tk.StringVar()
        self.path_entry = tk.Entry(
            self.path_box, textvariable=self.v_path, bg=C["editor"], fg=C["text"],
            insertbackground=C["cyan"], relief="flat", bd=0, font=app.f_code_s,
            highlightthickness=0,
        )
        self.path_entry.bind("<Return>", self._commit_path_edit)
        self.path_entry.bind("<Escape>", self._cancel_path_edit)
        self.path_entry.bind("<FocusOut>", lambda e: self._cancel_path_edit() if self.editing_path else None)

        # Row 3: Body (Places sidebar | Folder browser pane)
        body = tk.Frame(self.card, bg=C["bg"])
        body.grid(row=3, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(2, weight=1)

        # Thin separator under nav bar
        tk.Frame(self.card, bg=C["border"], height=1).place(in_=body, x=0, y=0, relwidth=1.0)

        # Left sidebar: Quick Access & Drives
        side = tk.Frame(body, bg=C["panel"], width=192)
        side.grid(row=0, column=0, sticky="ns")
        side.grid_propagate(False)
        side.pack_propagate(False)
        self.places_sf = ScrollFrame(side, C["panel"], pill_idle=3, pill_active=5, thickness=8)
        self.places_sf.pack(fill="both", expand=True, padx=(8, 4), pady=(10, 8))

        tk.Frame(body, bg=C["border"], width=1).grid(row=0, column=1, sticky="ns")

        # Right pane: Toolbar + Folder list
        right = tk.Frame(body, bg=C["bg"])
        right.grid(row=0, column=2, sticky="nsew")
        right.grid_rowconfigure(2, weight=1)
        right.grid_columnconfigure(0, weight=1)

        tb = tk.Frame(right, bg=C["surface_alt"], height=40)
        tb.grid(row=0, column=0, sticky="ew")
        tb.pack_propagate(False)

        self.dir_meta = tk.Label(tb, text="", bg=C["surface_alt"], fg=C["muted"], font=app.f_s)
        self.dir_meta.pack(side="left", padx=(14, 8))

        # Search filter box
        flt_box = tk.Frame(
            tb, bg=C["editor"], highlightthickness=1,
            highlightbackground=C["border"], highlightcolor=C["accent"],
        )
        flt_box.pack(side="right", padx=(6, 12), pady=6)
        tk.Label(flt_box, text="⌕", bg=C["editor"], fg=C["muted"], font=(app.f_ui, 10)).pack(side="left", padx=(7, 3))
        self.v_filter = tk.StringVar()
        self.filter_entry = tk.Entry(
            flt_box, textvariable=self.v_filter, width=20,
            bg=C["editor"], fg=C["text"], insertbackground=C["cyan"],
            relief="flat", bd=0, font=app.f_s,
        )
        self.filter_entry.pack(side="left", ipady=3, padx=(0, 2))
        self.filter_clear = tk.Label(
            flt_box, text="×", bg=C["editor"], fg=C["muted"],
            font=(app.f_ui, 10), padx=5, cursor="hand2",
        )
        self.filter_clear.bind("<Button-1>", lambda e: self.v_filter.set(""))
        self.filter_clear.bind("<Enter>", lambda e: self.filter_clear.configure(fg=C["text"]))
        self.filter_clear.bind("<Leave>", lambda e: self.filter_clear.configure(fg=C["muted"]))
        self.filter_ph = tk.Label(
            flt_box, text="Filter folders…", bg=C["editor"], fg=C["dim"], font=app.f_s, cursor="xterm",
        )
        self.filter_ph.place(x=24, rely=0.5, anchor="w")
        self.filter_ph.bind("<Button-1>", lambda e: self.filter_entry.focus_set())
        self.filter_entry.bind("<FocusIn>", lambda e: self.filter_ph.place_forget())
        self.filter_entry.bind("<FocusOut>", lambda e: self._sync_filter_ph())
        self.v_filter.trace_add("write", self._on_filter_change)

        # Hidden-folders toggle pill
        self.hid_pill = tk.Frame(
            tb, bg=C["surface"], highlightthickness=1,
            highlightbackground=C["border"], cursor="hand2",
        )
        self.hid_pill.pack(side="right", pady=8)
        self.hid_lbl = tk.Label(
            self.hid_pill, text="Hidden", bg=C["surface"], fg=C["muted"],
            font=app.f_s, padx=8, pady=2, cursor="hand2",
        )
        self.hid_lbl.pack()
        for w in (self.hid_pill, self.hid_lbl):
            w.bind("<Button-1>", lambda e: self._toggle_hidden())

        tk.Frame(right, bg=C["border"], height=1).grid(row=1, column=0, sticky="ew")

        # Scrollable folder list
        self.list_sf = ScrollFrame(right, C["bg"], pill_idle=5, pill_active=7, thickness=12, show_border=True)
        self.list_sf.grid(row=2, column=0, sticky="nsew", padx=(4, 0), pady=(4, 4))
        self.list_sf.canvas.bind("<Button-1>", lambda e: self._select_row(-1))
        self.list_sf.inner.bind("<Button-1>", lambda e: self._select_row(-1))

        # Row 4: Footer divider + Action Footer
        tk.Frame(self.card, bg=C["border"], height=1).grid(row=4, column=0, sticky="ew")
        foot = tk.Frame(self.card, bg=C["bg_deep"], height=58)
        foot.grid(row=5, column=0, sticky="ew")
        foot.pack_propagate(False)

        sel_wrap = tk.Frame(
            foot, bg=C["surface"], highlightthickness=1,
            highlightbackground=C["border"],
        )
        sel_wrap.pack(side="left", fill="x", expand=True, padx=(16, 12), pady=12)
        tk.Label(sel_wrap, text="SELECTED", bg=C["surface"], fg=C["dim"], font=app.f_h, padx=9).pack(side="left")
        self.sel_lbl = tk.Label(
            sel_wrap, text="", bg=C["surface"], fg=C["text2"],
            font=app.f_code_s, anchor="w", padx=4,
        )
        self.sel_lbl.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=5)

        btns = tk.Frame(foot, bg=C["bg_deep"])
        btns.pack(side="right", padx=(0, 16), pady=12)
        ActionButton(btns, "Cancel", self.close, "subtle", app.f_b, padx=14, pady=6).pack(side="left", padx=(0, 8))
        ActionButton(btns, "Select Folder", self.confirm, "primary", app.f_b, padx=18, pady=6).pack(side="left")

        # Keyboard shortcuts scoped while modal is open
        for widget in (self.card, self.list_sf.canvas, self.filter_entry):
            widget.bind("<Up>", lambda e: self._move_sel(-1))
            widget.bind("<Down>", lambda e: self._move_sel(1))
        self.filter_entry.bind("<Return>", lambda e: self.confirm())
        self.filter_entry.bind("<Escape>", lambda e: self.close())

    def _nav_btn(self, parent, symbol, cmd):
        f = tk.Frame(
            parent, bg=C["surface"], width=28, height=28,
            highlightthickness=1, highlightbackground=C["border"], cursor="hand2",
        )
        f.pack_propagate(False)
        l = tk.Label(f, text=symbol, bg=C["surface"], fg=C["text2"], font=self.app.f_b, cursor="hand2")
        l.pack(fill="both", expand=True)
        f._lbl = l
        f._enabled = True

        def enter(_e):
            if f._enabled:
                f.configure(bg=C["surface2"], highlightbackground=C["border2"])
                l.configure(bg=C["surface2"], fg=C["text"])

        def leave(_e):
            f.configure(bg=C["surface"], highlightbackground=C["border"])
            l.configure(bg=C["surface"], fg=C["text2"] if f._enabled else C["dim"])

        def click(_e):
            if f._enabled:
                cmd()

        for w in (f, l):
            w.bind("<Enter>", enter)
            w.bind("<Leave>", leave)
            w.bind("<Button-1>", click)
        return f

    def _set_nav_enabled(self, btn, enabled: bool):
        btn._enabled = enabled
        btn.configure(cursor="hand2" if enabled else "arrow")
        btn._lbl.configure(fg=C["text2"] if enabled else C["dim"], cursor="hand2" if enabled else "arrow")

    def _draw_grad_line(self):
        c = self.grad_line
        c.delete("all")
        w = c.winfo_width()
        if w < 10:
            return
        steps = 44
        seg = w / steps
        for i in range(steps):
            t = i / max(1, steps - 1)
            col = blend(C["accent"], C["cyan"], t / 0.48) if t < 0.48 else blend(C["cyan"], C["border"], (t - 0.48) / 0.52)
            c.create_rectangle(i * seg, 0, (i + 1) * seg + 1, 2, fill=col, outline=col)

    # ── Open / Close / Layout ────────────────────────────────────────────────
    def _compute_card_rect(self):
        ow = max(400, self.outer.winfo_width())
        oh = max(300, self.outer.winfo_height())
        cw = min(max(680, int(ow * 0.62)), 880, ow - 56)
        ch = min(max(460, int(oh * 0.68)), 610, oh - 64)
        cx1 = (ow - cw) // 2
        cy1 = (oh - ch) // 2
        return ow, oh, cx1, cy1, cw, ch

    def _paint_backdrop(self):
        ow, oh, cx1, cy1, cw, ch = self._card_rect
        c = self.backdrop
        c.delete("all")
        self._photo = self.app._build_blurred_backdrop_only(ow, oh, cx1, cy1, cx1 + cw, cy1 + ch)
        if self._photo is not None:
            c.create_image(0, 0, image=self._photo, anchor="nw")
        else:
            c.configure(bg="#060810")
            step = max(28, int(max(ow, oh) / 48))
            for gx in range(step // 2, ow, step):
                for gy in range(step // 2, oh, step):
                    c.create_oval(gx - 1, gy - 1, gx + 1, gy + 1, fill="#151d30", outline="")
        # Soft dark shadow border immediately surrounding the centered modal card
        for pad, col in ((10, "#05070c"), (4, "#0d1220")):
            pts = rounded_rect_pts(cx1 - pad, cy1 - pad, cx1 + cw + pad, cy1 + ch + pad, 6 + pad // 2, segs=8)
            c.create_polygon(pts, fill=col, outline="")

    def reposition(self):
        if not self.active:
            return
        self._card_rect = self._compute_card_rect()
        _ow, _oh, cx1, cy1, cw, ch = self._card_rect
        self.card.place(x=cx1, y=cy1, width=cw, height=ch)
        self.backdrop.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.backdrop.lift()
        self.card.lift()
        self._draw_grad_line()
        self._render_breadcrumbs()
        self._update_selected_label()

    def open(self, initial_dir: Path, preselect: Path = None, on_select=None):
        if self.active:
            return
        self._on_select = on_select
        self.editing_path = False
        self.path_entry.pack_forget()
        self.crumbs_frame.pack(side="left", fill="both", expand=True, padx=(6, 2))
        self.edit_path_btn.pack(side="right", fill="y")

        # Hide transient overlays before grabbing crisp blurred background
        self.app.scroll_hud.place_forget()
        self.app.toast_frame.place_forget()
        self.app.outer.update_idletasks()

        self._card_rect = self._compute_card_rect()
        self._paint_backdrop()

        self.active = True
        self.history = []
        self.hist_idx = -1
        self.v_filter.set("")
        self._build_places()

        _ow, _oh, cx1, cy1, cw, ch = self._card_rect
        self.backdrop.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.card.place(x=cx1, y=cy1, width=cw, height=ch)
        self.backdrop.lift()
        self.card.lift()

        target = initial_dir if (initial_dir and initial_dir.is_dir()) else Path.home()
        self._load_dir(target.resolve(), push_hist=True, preselect=preselect)
        self._draw_grad_line()
        try:
            self.card.focus_set()
        except tk.TclError:
            pass

    def close(self):
        if not self.active:
            return
        self.active = False
        self.editing_path = False
        self.backdrop.place_forget()
        self.card.place_forget()
        self._photo = None
        try:
            self.app.root.focus_set()
        except tk.TclError:
            pass

    def confirm(self):
        if not self.active:
            return
        chosen = self.selected_dir or self.current_dir
        if chosen and chosen.is_dir():
            cb = self._on_select
            self.close()
            if cb:
                cb(chosen)

    def handle_escape(self):
        if self.editing_path:
            self._cancel_path_edit()
        else:
            self.close()

    def handle_key_shortcut(self, action):
        if not self.active:
            return
        if action == "edit_path":
            self._enter_path_edit()
        elif action == "filter":
            self.filter_entry.focus_set()
        elif action == "up":
            if not self.editing_path and self.app.root.focus_get() is not self.filter_entry:
                self.go_up()
        elif action == "confirm":
            if not self.editing_path:
                self.confirm()

    # ── Places Sidebar ───────────────────────────────────────────────────────
    def _build_places(self):
        inner = self.places_sf.inner
        for w in inner.winfo_children():
            w.destroy()
        self._places = []

        def add_section(title, top=6):
            tk.Label(
                inner, text=title, bg=C["panel"], fg=C["dim"],
                font=self.app.f_h, anchor="w",
            ).pack(fill="x", padx=8, pady=(top, 4))

        def add_item(label, path: Path, dot_color):
            row = tk.Frame(inner, bg=C["panel"], cursor="hand2")
            row.pack(fill="x", pady=1)
            bar = tk.Frame(row, bg=C["panel"], width=3)
            bar.pack(side="left", fill="y")
            dot = tk.Canvas(row, width=10, height=10, bg=C["panel"], highlightthickness=0, cursor="hand2")
            dot.pack(side="left", padx=(7, 6), pady=7)
            dot.create_oval(2, 2, 8, 8, fill=dot_color, outline=dot_color)
            lbl = tk.Label(
                row, text=label, bg=C["panel"], fg=C["text2"],
                font=self.app.f, anchor="w", cursor="hand2",
            )
            lbl.pack(side="left", fill="x", expand=True, padx=(0, 6))

            def on_click(_e, p=path):
                self._load_dir(p, push_hist=True)

            def on_enter(_e, r=row, d=dot, l=lbl, b=bar, p=path):
                if self.current_dir != p:
                    for ww in (r, d, l):
                        ww.configure(bg=C["surface"])
                    b.configure(bg=C["surface"])

            def on_leave(_e):
                self._paint_places()

            for w in (row, dot, lbl):
                w.bind("<Button-1>", on_click)
                w.bind("<Enter>", on_enter)
                w.bind("<Leave>", on_leave)
            self._places.append((path, row, bar, dot, lbl))

        add_section("QUICK ACCESS", top=2)
        for label, p in list_quick_places():
            add_item(label, p, C["cyan"] if label == "Home" else C["accent"])

        if self.app.project_path and self.app.project_path.is_dir():
            add_section("CURRENT PROJECT", top=14)
            short = self.app.project_path.name
            if len(short) > 18:
                short = short[:17] + "…"
            add_item(short, self.app.project_path, C["success"])

        drives = list_drives()
        if drives:
            add_section("DRIVES", top=14)
            for label, p in drives:
                add_item(label, p, C["muted"])

    def _paint_places(self):
        cur = str(self.current_dir).lower()
        for path, row, bar, dot, lbl in self._places:
            active = str(path).lower() == cur
            bg = C["accent_bg"] if active else C["panel"]
            bar_col = C["accent"] if active else C["panel"]
            fg = C["text"] if active else C["text2"]
            row.configure(bg=bg)
            bar.configure(bg=bar_col)
            dot.configure(bg=bg)
            lbl.configure(bg=bg, fg=fg)

    # ── Navigation / Breadcrumbs / Editable Path ─────────────────────────────
    def _update_nav_buttons(self):
        self._set_nav_enabled(self.btn_back, self.hist_idx > 0)
        self._set_nav_enabled(self.btn_fwd, self.hist_idx < len(self.history) - 1)
        self._set_nav_enabled(self.btn_up, self.current_dir.parent != self.current_dir)

    def go_back(self):
        if self.hist_idx > 0:
            self.hist_idx -= 1
            self._load_dir(self.history[self.hist_idx], push_hist=False)

    def go_forward(self):
        if self.hist_idx < len(self.history) - 1:
            self.hist_idx += 1
            self._load_dir(self.history[self.hist_idx], push_hist=False)

    def go_up(self):
        parent = self.current_dir.parent
        if parent != self.current_dir:
            self._load_dir(parent, push_hist=True, preselect=self.current_dir)

    def _enter_path_edit(self):
        if self.editing_path:
            return
        self.editing_path = True
        self.crumbs_frame.pack_forget()
        self.edit_path_btn.pack_forget()
        self.v_path.set(str(self.current_dir))
        self.path_box.configure(highlightbackground=C["accent"])
        self.path_entry.pack(side="left", fill="both", expand=True, padx=8)
        self.path_entry.focus_set()
        self.path_entry.selection_range(0, "end")

    def _cancel_path_edit(self, _e=None):
        if not self.editing_path:
            return "break"
        self.editing_path = False
        self.path_entry.pack_forget()
        self.path_box.configure(highlightbackground=C["border"])
        self.crumbs_frame.pack(side="left", fill="both", expand=True, padx=(6, 2))
        self.edit_path_btn.pack(side="right", fill="y")
        self.card.focus_set()
        return "break"

    def _commit_path_edit(self, _e=None):
        raw = self.v_path.get().strip().strip('"')
        if not raw:
            self._cancel_path_edit()
            return "break"
        try:
            target = Path(os.path.expanduser(raw)).resolve()
            if target.is_dir():
                self._cancel_path_edit()
                self._load_dir(target, push_hist=True)
                return "break"
        except OSError:
            pass
        self.path_box.configure(highlightbackground=C["danger"])
        self.app.toast("Folder path not found", C["danger"])
        return "break"

    def _render_breadcrumbs(self):
        for w in self.crumbs_frame.winfo_children():
            w.destroy()

        parts = self.current_dir.parts
        if not parts:
            return
        # Build cumulative (label, Path) list
        crumbs = []
        acc = Path(parts[0])
        lbl0 = parts[0].rstrip("\\/") or "/"
        crumbs.append((lbl0, acc))
        for part in parts[1:]:
            acc = acc / part
            crumbs.append((part, acc))

        # Collapse middle segments if path is very deep
        if len(crumbs) > 5:
            shown = [crumbs[0], ("…", None)] + crumbs[-3:]
        else:
            shown = crumbs

        for i, (label, path) in enumerate(shown):
            if i > 0:
                tk.Label(
                    self.crumbs_frame, text="›", bg=C["editor"],
                    fg=C["dim"], font=self.app.f_s, padx=2,
                ).pack(side="left")
            is_last = (i == len(shown) - 1)
            seg = tk.Label(
                self.crumbs_frame,
                text=label,
                bg=C["editor"],
                fg=C["text"] if is_last else C["muted"],
                font=self.app.f_b if is_last else self.app.f_s,
                padx=4, pady=2,
                cursor="hand2" if path else "xterm",
            )
            seg.pack(side="left")
            if path is not None:
                seg.bind("<Button-1>", lambda e, p=path: self._load_dir(p, push_hist=True))
                seg.bind("<Enter>", lambda e, w=seg: w.configure(bg=C["surface2"], fg=C["text"]))
                seg.bind("<Leave>", lambda e, w=seg, last=is_last: w.configure(
                    bg=C["editor"], fg=C["text"] if last else C["muted"],
                ))
            else:
                seg.bind("<Button-1>", lambda e: self._enter_path_edit())

    # ── Filter & Hidden Controls ─────────────────────────────────────────────
    def _sync_filter_ph(self):
        if self.v_filter.get():
            self.filter_ph.place_forget()
        else:
            self.filter_ph.place(x=24, rely=0.5, anchor="w")

    def _on_filter_change(self, *_):
        if self.v_filter.get():
            self.filter_ph.place_forget()
            self.filter_clear.pack(side="right")
        else:
            self.filter_clear.pack_forget()
            if self.app.root.focus_get() is not self.filter_entry:
                self.filter_ph.place(x=24, rely=0.5, anchor="w")
        if self.active:
            self._render_dir_rows()

    def _toggle_hidden(self):
        self.show_hidden = not self.show_hidden
        if self.show_hidden:
            self.hid_pill.configure(bg=C["cyan_bg"], highlightbackground=C["cyan_bd"])
            self.hid_lbl.configure(bg=C["cyan_bg"], fg=C["cyan"])
        else:
            self.hid_pill.configure(bg=C["surface"], highlightbackground=C["border"])
            self.hid_lbl.configure(bg=C["surface"], fg=C["muted"])
        self._load_dir(self.current_dir, push_hist=False, preselect=self.selected_dir)

    # ── Directory Loading & Rendering ────────────────────────────────────────
    def _load_dir(self, path: Path, push_hist=True, preselect: Path = None):
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path
        self.current_dir = resolved
        if push_hist:
            self.history = self.history[: self.hist_idx + 1]
            if not self.history or self.history[-1] != resolved:
                self.history.append(resolved)
                self.hist_idx = len(self.history) - 1
        self._update_nav_buttons()
        self._render_breadcrumbs()
        self._paint_places()

        self._dir_error = None
        self._all_dirs = []
        self._file_count = 0
        try:
            with os.scandir(resolved) as it:
                for entry in it:
                    try:
                        hidden = is_hidden_entry(entry)
                        if hidden and not self.show_hidden:
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            try:
                                mtime = entry.stat(follow_symlinks=False).st_mtime
                            except OSError:
                                mtime = 0.0
                            self._all_dirs.append((entry.name, Path(entry.path), mtime, hidden))
                        else:
                            self._file_count += 1
                    except OSError:
                        continue
            self._all_dirs.sort(key=lambda item: item[0].lower())
        except PermissionError:
            self._dir_error = "Access denied — you don't have permission to open this folder."
        except OSError as ex:
            self._dir_error = f"Could not read folder: {ex}"

        self.selected_dir = preselect if (preselect and preselect.is_dir() and preselect.parent == resolved) else None
        self._render_dir_rows()
        self.list_sf.scroll_top()

    def _render_dir_rows(self):
        inner = self.list_sf.inner
        for w in inner.winfo_children():
            w.destroy()
        self._rows = []
        self._row_idx = -1

        if self._dir_error:
            self.dir_meta.configure(text="Unavailable")
            tk.Label(
                inner, text=self._dir_error, bg=C["bg"], fg=C["danger"],
                font=self.app.f, pady=40, wraplength=420, justify="center",
            ).pack(fill="x")
            self._update_selected_label()
            return

        q = self.v_filter.get().strip().lower()
        items = [d for d in self._all_dirs if (not q or q in d[0].lower())]

        total_d = len(self._all_dirs)
        if q:
            meta = f"{len(items)} / {total_d} folders  ·  {self._file_count} files"
        else:
            meta = f"{total_d} folder{'s' if total_d != 1 else ''}  ·  {self._file_count} file{'s' if self._file_count != 1 else ''}"
        self.dir_meta.configure(text=meta)

        if not items:
            msg = "No folders match your filter." if q else "This folder has no subfolders.\nClick “Select Folder” to use this directory."
            tk.Label(
                inner, text=msg, bg=C["bg"], fg=C["muted"],
                font=self.app.f, pady=44, justify="center",
            ).pack(fill="x")
            self._update_selected_label()
            return

        limit = 250
        badge_scan_limit = 90
        for idx, (name, path, mtime, hidden) in enumerate(items[:limit]):
            badge = quick_project_badge(str(path)) if idx < badge_scan_limit else None
            icon_col = badge[1] if badge else ("#4a5878" if hidden else "#6d84b0")
            icon_fill = blend(C["surface"], icon_col, 0.22 if badge else 0.12)

            row = tk.Frame(
                inner, bg=C["bg"], highlightthickness=1,
                highlightbackground=C["bg"], cursor="hand2",
            )
            row.pack(fill="x", padx=6, pady=1)

            ic = tk.Canvas(row, width=26, height=22, bg=C["bg"], highlightthickness=0, cursor="hand2")
            ic.pack(side="left", padx=(8, 8), pady=6)
            self.app._draw_folder_icon(ic, 13, 11, scale=0.46, fill=icon_fill, edge=icon_col)

            disp_name = name if len(name) <= 44 else name[:43] + "…"
            lbl = tk.Label(
                row, text=disp_name, bg=C["bg"],
                fg=C["muted"] if hidden else C["text"],
                font=self.app.f_b if badge else self.app.f, anchor="w", cursor="hand2",
            )
            lbl.pack(side="left", fill="x", expand=True)

            sub_widgets = [ic, lbl]
            if badge:
                b_lbl, b_col = badge
                bp = tk.Label(
                    row, text=b_lbl, bg=blend(C["bg"], b_col, 0.16),
                    fg=blend(C["text"], b_col, 0.35), font=self.app.f_code_s,
                    padx=6, pady=1, highlightthickness=1,
                    highlightbackground=blend(C["border"], b_col, 0.45),
                    cursor="hand2",
                )
                bp.pack(side="left", padx=(6, 10))
                bp._is_badge = True
                bp._badge_bg = blend(C["bg"], b_col, 0.16)
                sub_widgets.append(bp)

            dt = tk.Label(
                row, text=fmt_mtime(mtime), bg=C["bg"],
                fg=C["dim"], font=self.app.f_code_s, padx=6, cursor="hand2",
            )
            dt.pack(side="right")
            chev = tk.Label(
                row, text="›", bg=C["bg"], fg=C["bg"],
                font=self.app.f_m, padx=6, cursor="hand2",
            )
            chev.pack(side="right")
            sub_widgets.extend([dt, chev])

            row_idx = len(self._rows)
            self._rows.append((path, row, sub_widgets, chev))

            def bind_all(w, ri=row_idx, p=path):
                w.bind("<Button-1>", lambda e, idx_=ri: self._select_row(idx_))
                w.bind("<Double-Button-1>", lambda e, p_=p: self._load_dir(p_, push_hist=True))
                w.bind("<Enter>", lambda e, idx_=ri: self._hover_row(idx_, True))
                w.bind("<Leave>", lambda e, idx_=ri: self._hover_row(idx_, False))

            for w in [row] + sub_widgets:
                bind_all(w)

            if self.selected_dir and path == self.selected_dir:
                self._row_idx = row_idx

        if len(items) > limit:
            tk.Label(
                inner, text=f"Showing first {limit} of {len(items)} folders — use filter to narrow.",
                bg=C["bg"], fg=C["dim"], font=self.app.f_s, pady=10,
            ).pack(fill="x")

        self._paint_rows()
        self._update_selected_label()
        if self._row_idx >= 0:
            self.list_sf.ensure_visible(self._rows[self._row_idx][1])

    def _paint_rows(self):
        for i, (_p, row, subs, chev) in enumerate(self._rows):
            sel = (i == self._row_idx)
            bg = C["accent_bg"] if sel else C["bg"]
            bd = C["accent_bd"] if sel else C["bg"]
            row.configure(bg=bg, highlightbackground=bd)
            for w in subs:
                if getattr(w, "_is_badge", False):
                    continue
                w.configure(bg=bg)
            chev.configure(fg=C["accent_hi"] if sel else C["bg"])

    def _hover_row(self, idx, on):
        if idx < 0 or idx >= len(self._rows) or idx == self._row_idx:
            return
        _p, row, subs, chev = self._rows[idx]
        bg = C["surface"] if on else C["bg"]
        bd = C["border"] if on else C["bg"]
        row.configure(bg=bg, highlightbackground=bd)
        for w in subs:
            if getattr(w, "_is_badge", False):
                continue
            w.configure(bg=bg)
        chev.configure(fg=C["muted"] if on else C["bg"])

    def _select_row(self, idx):
        self._row_idx = idx
        self.selected_dir = self._rows[idx][0] if (0 <= idx < len(self._rows)) else None
        self._paint_rows()
        self._update_selected_label()
        if 0 <= idx < len(self._rows):
            self.list_sf.ensure_visible(self._rows[idx][1])

    def _move_sel(self, delta):
        if not self._rows:
            return "break"
        if self._row_idx < 0:
            nxt = 0 if delta > 0 else len(self._rows) - 1
        else:
            nxt = max(0, min(len(self._rows) - 1, self._row_idx + delta))
        self._select_row(nxt)
        return "break"

    def _update_selected_label(self):
        target = self.selected_dir or self.current_dir
        p_txt = str(target)
        max_px = max(160, self._card_rect[4] - 380)
        while len(p_txt) > 12 and self.app.f_mono_obj.measure(p_txt) > max_px:
            p_txt = "…" + p_txt[4:]
        self.sel_lbl.configure(text=p_txt)


# ─────────────────────────────────────────────────────────────────────────────
#  Main Application
# ─────────────────────────────────────────────────────────────────────────────
class App:
    def __init__(self):
        if sys.platform == "win32":
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass

        self.root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
        self.root.title("Project Extractor")
        self.root.configure(bg=C["bg_deep"])
        self.root.withdraw()
        self.root.overrideredirect(True)

        self._work_area = get_work_area(self.root)
        self._setup_fonts()
        self.splash = SplashScreen(self.root, self.f_ui, self._work_area)
        self.splash.pump("Initializing workspace…")

        self._hwnd = None
        self._is_max = False
        self._minimizing = False
        self._revealed = False
        self._revealing = False
        self._waiting_reveal = False
        self._reveal_timer = None
        wx, wy, ww, wh = self._work_area
        nw, nh = min(1320, ww - 80), min(840, wh - 80)
        nx, ny = wx + (ww - nw) // 2, wy + (wh - nh) // 2
        self._normal_geom = (nw, nh, nx, ny)
        usable_h = max(450, wh - TITLEBAR_H - 2 - FOOTER_H - 9)
        self._init_prompt_h = max(95, int(usable_h * PROMPT_RATIO))

        self._drag_origin = None
        self._resize_state = None
        self._resize_grips = []

        self._drag_active = False
        self._overlay_photo = None
        self._overlay_dot_id = None
        self._overlay_dot_offset = 0
        self._overlay_hide_job = None
        self._overlay_anim_job = None

        self.project_path = None
        self._last_browse_dir = None
        self.detected = "Generic"
        self.scan_files = []
        self.candidates = []
        self.visible = []
        self.ext_counts = {}
        self.muted_files = set()
        self.out_markers = []
        self.extensions = {e: True for e in DEFAULT_EXTENSIONS}
        self.custom_exts = set()
        self.group_open = {gid: True for gid, *_ in EXTENSION_GROUPS}
        self.group_open["custom"] = True
        self.sidebar_tab = "ext"
        self.file_sort = "path"
        self.cache = {}
        self.q = queue.Queue()
        self.gen = self.scan_gen = 0
        self._deb = {}
        self._toast_after = None
        self._drop_hover = False

        self.cat_views = {}
        self.ext_chips = {}

        self.splash.pump("Building interface…")
        self._build_ui()
        self.explorer = FolderExplorerOverlay(self)
        self._build_ext_groups()
        self.splash.pump("Applying layout…")
        self._refresh_ext_view()
        self.update_counts()

        self.outer.bind("<Configure>", lambda e: self.debounce("exp_re", 40, self.explorer.reposition) if self.explorer.active else None)
        self.root.bind("<Map>", self._on_map)
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<Return>", self._on_return)
        self.root.bind("<BackSpace>", self._on_backspace)
        for seq in ("<Control-l>", "<Control-L>"):
            self.root.bind(seq, lambda e: self.explorer.handle_key_shortcut("edit_path"))
        for seq in ("<Control-f>", "<Control-F>"):
            self.root.bind(seq, lambda e: self.explorer.handle_key_shortcut("filter"))
        for seq in ("<Control-Shift-C>", "<Control-Shift-c>"):
            self.root.bind(seq, lambda e: self.copy_all())
        if sys.platform == "darwin":
            for seq in ("<Command-Shift-C>", "<Command-Shift-c>"):
                self.root.bind(seq, lambda e: self.copy_all())
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(seq, self._on_wheel)

    def _on_escape(self, _e=None):
        if self._drag_active:
            self._hide_drag_overlay()
        elif self.explorer.active:
            self.explorer.handle_escape()

    def _on_return(self, e):
        if self.explorer.active and e.widget not in (self.explorer.path_entry,):
            self.explorer.handle_key_shortcut("confirm")

    def _on_backspace(self, e):
        if self.explorer.active and e.widget not in (self.explorer.path_entry, self.explorer.filter_entry):
            self.explorer.handle_key_shortcut("up")

    # ── Splash & Atomic Reveal Startup ───────────────────────────────────────
    def _set_alpha(self, alpha: float):
        try:
            self.root.attributes("-alpha", alpha)
        except tk.TclError:
            pass

    def _settle_layout(self):
        self.root.update_idletasks()
        self._reflow_all_flows()
        self.root.update_idletasks()
        self._init_sashes()
        self._draw_accent_line()
        self._draw_drop()
        self.root.update()

    def _reveal_window(self):
        if self._revealed or self._revealing:
            return
        self._waiting_reveal = False
        if self._reveal_timer:
            try:
                self.root.after_cancel(self._reveal_timer)
            except tk.TclError:
                pass
            self._reveal_timer = None

        min_show = 0.42
        rem = min_show - self.splash.elapsed()
        if rem > 0.02 and self.splash.alive():
            self.splash.start_loop()
            self._reveal_timer = self.root.after(int(rem * 1000), self._reveal_window)
            return

        self._revealing = True
        self._revealed = True
        self._settle_layout()

        self._set_alpha(1.0)
        self.root.lift()
        if self.splash.alive():
            self.splash.win.lift()

            def finish():
                try:
                    self.root.lift()
                    self.root.focus_force()
                except tk.TclError:
                    pass

            self.splash.fade_out_and_close(on_done=finish)
        else:
            try:
                self.root.focus_force()
            except tk.TclError:
                pass

    def _prepare_and_show(self, startup_path=None):
        if startup_path:
            self.splash.pump("Detecting project…")
            self.project_path = Path(startup_path).resolve()
            self._last_browse_dir = self.project_path.parent
            self.detected = detect_project_type(self.project_path)
            self._update_titlebar_project()
            self.drop.configure(height=DROP_H_LOADED)

        self.splash.pump("Preparing window…")
        nw, nh, nx, ny = self._normal_geom
        self.root.geometry(f"{nw}x{nh}+{nx}+{ny}")
        self.root.update_idletasks()
        self._apply_win32_style()
        self._set_maximized(True)

        self._set_alpha(0.0)
        self.root.deiconify()
        self._settle_layout()
        self._register_dnd()
        self.splash.win.lift()

        self.root.after(30, self._poll)
        self.splash.start_loop()

        if startup_path:
            self.splash.set_status("Scanning project…")
            self._waiting_reveal = True
            self.start_scan()
            self._reveal_timer = self.root.after(2200, self._reveal_window)
        else:
            self._reveal_window()

    # ── setup ────────────────────────────────────────────────────────────────
    def _setup_fonts(self):
        fam = set(tkfont.families())
        pick = lambda *names: next((n for n in names if n in fam), names[-1])
        ui = pick("Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "DejaVu Sans")
        mono = pick("Cascadia Code", "JetBrains Mono", "Consolas", "Menlo", "DejaVu Sans Mono")
        self.f_ui = ui
        self.f_tb = (ui, 10, "bold")
        self.f = (ui, 9)
        self.f_m = (ui, 10)
        self.f_b = (ui, 9, "bold")
        self.f_s = (ui, 8)
        self.f_h = (ui, 8, "bold")
        self.f_big = (ui, 13, "bold")
        self.f_ov_title = (ui, 21, "bold")
        self.f_ov_sub = (ui, 10)
        self.f_code = (mono, 9)
        self.f_code_s = (mono, 8)
        self.f_code_b = (mono, 9, "bold")
        self.f_mono_obj = tkfont.Font(family=mono, size=8)
        self.f_b_obj = tkfont.Font(family=ui, size=8, weight="bold")
        self.f_s_obj = tkfont.Font(family=ui, size=8)

    def _is_inside(self, widget, container):
        w = widget
        while w is not None:
            if w is container:
                return True
            w = getattr(w, "master", None)
        return False

    def _on_wheel(self, e):
        if self._drag_active:
            return
        if getattr(e, "num", 0) == 4:
            d = -2
        elif getattr(e, "num", 0) == 5:
            d = 2
        else:
            step = max(1, min(3, round(abs(e.delta) / 60)))
            d = -step if e.delta > 0 else step
        try:
            w = self.root.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return
        if self.explorer.active and not self._is_inside(w, self.explorer.card):
            return
        if isinstance(w, ModernScrollbar):
            return
        if isinstance(w, tk.Text):
            lo, hi = w.yview()
            if lo > 0.0 or hi < 1.0:
                return
        while w is not None:
            sf = getattr(w, "_sf", None)
            if sf is not None and sf.inner.winfo_reqheight() > w.winfo_height():
                w.yview_scroll(d, "units")
                return
            w = getattr(w, "master", None)

    # ── Win32 / Window management ────────────────────────────────────────────
    def _get_hwnd(self):
        if sys.platform != "win32":
            return None
        try:
            user32 = ctypes.windll.user32
            h = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            self._hwnd = h
            return h
        except Exception:
            return None

    def _apply_win32_style(self):
        if sys.platform != "win32":
            return
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        try:
            user32 = ctypes.windll.user32
            GWL_STYLE, GWL_EXSTYLE = -16, -20
            WS_MINIMIZEBOX = 0x00020000
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            SWP_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0020
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex = (ex & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
            st = user32.GetWindowLongW(hwnd, GWL_STYLE)
            st |= WS_MINIMIZEBOX
            user32.SetWindowLongW(hwnd, GWL_STYLE, st)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_FLAGS)
        except Exception:
            pass

    def _apply_dwm_corners(self, rounded: bool):
        if sys.platform != "win32":
            return
        hwnd = self._get_hwnd()
        if not hwnd:
            return
        try:
            pref = ctypes.c_int(2 if rounded else 1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref),
            )
        except Exception:
            pass

    def _set_maximized(self, maximize: bool):
        if maximize:
            if not self._is_max:
                try:
                    cur_w = self.root.winfo_width()
                    cur_h = self.root.winfo_height()
                    if cur_w >= MIN_W and cur_h >= MIN_H:
                        self._normal_geom = (
                            cur_w, cur_h, self.root.winfo_x(), self.root.winfo_y(),
                        )
                except tk.TclError:
                    pass
            wx, wy, ww, wh = get_work_area(self.root, self._get_hwnd())
            self._is_max = True
            self.root.geometry(f"{ww}x{wh}+{wx}+{wy}")
            self.outer.configure(highlightthickness=0)
            self.btn_max.set_mode("restore")
            self._toggle_resize_grips(False)
            self._apply_dwm_corners(False)
        else:
            self._is_max = False
            nw, nh, nx, ny = self._normal_geom
            self.root.geometry(f"{nw}x{nh}+{nx}+{ny}")
            self.outer.configure(highlightthickness=1, highlightbackground=C["border2"])
            self.btn_max.set_mode("max")
            self._toggle_resize_grips(True)
            self._apply_dwm_corners(True)

    def _toggle_maximize(self):
        self._set_maximized(not self._is_max)

    def _minimize(self):
        if sys.platform == "win32":
            hwnd = self._get_hwnd()
            if hwnd:
                try:
                    ctypes.windll.user32.ShowWindow(hwnd, 6)
                    return
                except Exception:
                    pass
        self._minimizing = True
        self.root.overrideredirect(False)
        self.root.iconify()

    def _on_map(self, _e=None):
        if self._minimizing and self.root.state() == "normal":
            self._minimizing = False
            self.root.overrideredirect(True)
            if self._is_max:
                wx, wy, ww, wh = get_work_area(self.root, self._get_hwnd())
                self.root.geometry(f"{ww}x{wh}+{wx}+{wy}")
            try:
                self.root.focus_force()
            except tk.TclError:
                pass

    def _close(self):
        if self.splash:
            self.splash.destroy()
        self.root.destroy()

    # ── title bar drag ───────────────────────────────────────────────────────
    def _tb_press(self, e):
        self._drag_origin = (
            e.x_root, e.y_root,
            self.root.winfo_x(), self.root.winfo_y(),
            e.x_root - self.root.winfo_x(),
            e.y_root - self.root.winfo_y(),
            self.root.winfo_width(),
        )

    def _tb_drag(self, e):
        if not self._drag_origin:
            return
        sx, sy, ox, oy, rel_x, rel_y, ow = self._drag_origin
        if abs(e.x_root - sx) < 3 and abs(e.y_root - sy) < 3:
            return
        if self._is_max:
            ratio = max(0.08, min(0.92, rel_x / max(ow, 1)))
            nw, nh, _, _ = self._normal_geom
            new_rel_x = int(nw * ratio)
            new_rel_y = min(rel_y, TITLEBAR_H - 6)
            self._set_maximized(False)
            nx = e.x_root - new_rel_x
            ny = e.y_root - new_rel_y
            self.root.geometry(f"{nw}x{nh}+{nx}+{ny}")
            self._drag_origin = (e.x_root, e.y_root, nx, ny, new_rel_x, new_rel_y, nw)
            return
        self.root.geometry(f"+{ox + (e.x_root - sx)}+{oy + (e.y_root - sy)}")

    def _tb_release(self, _e):
        self._drag_origin = None

    # ── window resize grips (when restored) ──────────────────────────────────
    def _build_resize_grips(self):
        cursor_map = {
            "n": "sb_v_double_arrow", "s": "sb_v_double_arrow",
            "e": "sb_h_double_arrow", "w": "sb_h_double_arrow",
            "nw": "top_left_corner", "ne": "top_right_corner",
            "sw": "bottom_left_corner", "se": "bottom_right_corner",
        }
        if sys.platform == "win32":
            cursor_map.update({
                "nw": "size_nw_se", "se": "size_nw_se",
                "ne": "size_ne_sw", "sw": "size_ne_sw",
            })
        specs = [
            ("n",  dict(x=10, y=0, relwidth=1.0, width=-20, height=4)),
            ("s",  dict(x=10, rely=1.0, y=-4, relwidth=1.0, width=-20, height=4)),
            ("w",  dict(x=0, y=10, relheight=1.0, height=-20, width=4)),
            ("e",  dict(relx=1.0, x=-4, y=10, relheight=1.0, height=-20, width=4)),
            ("nw", dict(x=0, y=0, width=10, height=10)),
            ("ne", dict(relx=1.0, x=-10, y=0, width=10, height=10)),
            ("sw", dict(x=0, rely=1.0, y=-10, width=10, height=10)),
            ("se", dict(relx=1.0, x=-10, rely=1.0, y=-10, width=10, height=10)),
        ]
        for edge, kw in specs:
            g = tk.Frame(self.root, bg=C["border2"], cursor=cursor_map[edge], bd=0)
            g.bind("<Button-1>", lambda e, ed=edge: self._rs_start(e, ed))
            g.bind("<B1-Motion>", self._rs_drag)
            g.bind("<ButtonRelease-1>", lambda e: setattr(self, "_resize_state", None))
            self._resize_grips.append((g, kw))

    def _toggle_resize_grips(self, show: bool):
        for g, kw in self._resize_grips:
            if show:
                g.place(**kw)
                g.lift()
            else:
                g.place_forget()

    def _rs_start(self, e, edge):
        if self._is_max:
            return
        self._resize_state = (
            edge, e.x_root, e.y_root,
            self.root.winfo_x(), self.root.winfo_y(),
            self.root.winfo_width(), self.root.winfo_height(),
        )

    def _rs_drag(self, e):
        if not self._resize_state or self._is_max:
            return
        edge, sx, sy, ox, oy, ow, oh = self._resize_state
        dx, dy = e.x_root - sx, e.y_root - sy
        nx, ny, nw, nh = ox, oy, ow, oh
        if "e" in edge:
            nw = max(MIN_W, ow + dx)
        if "s" in edge:
            nh = max(MIN_H, oh + dy)
        if "w" in edge:
            nw = max(MIN_W, ow - dx)
            nx = ox + (ow - nw)
        if "n" in edge:
            nh = max(MIN_H, oh - dy)
            ny = oy + (oh - nh)
        self.root.geometry(f"{nw}x{nh}+{nx}+{ny}")

    # ── UI Building ──────────────────────────────────────────────────────────
    def _build_ui(self):
        self.outer = tk.Frame(
            self.root, bg=C["bg"], highlightthickness=0,
            highlightbackground=C["border2"], bd=0,
        )
        self.outer.pack(fill="both", expand=True)
        self.outer.grid_rowconfigure(2, weight=1)
        self.outer.grid_columnconfigure(0, weight=1)

        self._build_titlebar(self.outer)

        self.accent_line = tk.Canvas(self.outer, height=2, bg=C["bg_deep"], highlightthickness=0, bd=0)
        self.accent_line.grid(row=1, column=0, sticky="ew")
        self.accent_line.bind("<Configure>", lambda e: self._draw_accent_line())

        body = tk.Frame(self.outer, bg=C["bg"])
        body.grid(row=2, column=0, sticky="nsew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(2, weight=1)
        self._build_sidebar(body)
        if self.splash:
            self.splash.pump("Building workspace…")
        tk.Frame(body, bg=C["border"], width=1).grid(row=0, column=1, sticky="ns")
        self._build_main(body)

        tk.Frame(self.outer, bg=C["border"], height=1).grid(row=3, column=0, sticky="ew")
        self._build_footer(self.outer)

        self.toast_frame = tk.Frame(
            self.outer, bg=C["surface2"], highlightthickness=1,
            highlightbackground=C["border2"], bd=0,
        )
        self.toast_bar = tk.Frame(self.toast_frame, bg=C["success"], width=3)
        self.toast_bar.pack(side="left", fill="y")
        self.toast_lbl = tk.Label(
            self.toast_frame, bg=C["surface2"], fg=C["text"],
            font=self.f_b, padx=14, pady=9,
        )
        self.toast_lbl.pack(side="left")

        self.drag_overlay = tk.Canvas(
            self.outer, bg=C["bg_deep"], highlightthickness=0, bd=0, cursor="hand2",
        )
        self.drag_overlay.bind("<Button-1>", lambda e: self._hide_drag_overlay())

        self._build_resize_grips()

    def _draw_accent_line(self):
        c = self.accent_line
        c.delete("all")
        w = c.winfo_width()
        if w < 10:
            return
        steps = 48
        seg = w / steps
        for i in range(steps):
            t = i / max(1, steps - 1)
            col = blend(C["accent"], C["cyan"], t / 0.45) if t < 0.45 else blend(C["cyan"], C["border"], (t - 0.45) / 0.55)
            c.create_rectangle(i * seg, 0, (i + 1) * seg + 1, 2, fill=col, outline=col)

    def _build_titlebar(self, parent):
        tb = tk.Frame(parent, bg=C["bg_deep"], height=TITLEBAR_H)
        tb.grid(row=0, column=0, sticky="ew")
        tb.pack_propagate(False)

        left = tk.Frame(tb, bg=C["bg_deep"])
        left.pack(side="left", fill="y", padx=(14, 12))

        logo = tk.Canvas(left, width=24, height=24, bg=C["bg_deep"], highlightthickness=0)
        logo.pack(side="left", pady=11)
        self._round_rect(logo, 1, 1, 23, 23, 6, fill=C["accent"], outline=C["accent_hi"])
        logo.create_line(9, 8, 6, 12, 9, 16, fill="#ffffff", width=1.7, capstyle="round", joinstyle="round")
        logo.create_line(15, 8, 18, 12, 15, 16, fill="#e0f2fe", width=1.7, capstyle="round", joinstyle="round")
        logo.create_line(13, 7, 11, 17, fill="#e0f2fe", width=1.4, capstyle="round")

        lbl_title = tk.Label(left, text="Project Extractor", bg=C["bg_deep"], fg=C["text"], font=self.f_tb)
        lbl_title.pack(side="left", padx=(10, 0))

        self.tb_sep = tk.Label(left, text="/", bg=C["bg_deep"], fg=C["dim"], font=self.f_m)
        self.tb_proj_pill = tk.Frame(
            left, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"],
        )
        self.tb_proj_dot = tk.Canvas(self.tb_proj_pill, width=8, height=8, bg=C["surface"], highlightthickness=0)
        self.tb_proj_dot.pack(side="left", padx=(8, 5), pady=4)
        self.tb_proj_dot.create_oval(1, 1, 7, 7, fill=C["success"], outline=C["success"])
        self.tb_proj_lbl = tk.Label(
            self.tb_proj_pill, text="", bg=C["surface"], fg=C["text2"], font=self.f_s,
        )
        self.tb_proj_lbl.pack(side="left", padx=(0, 8), pady=2)

        self.tb_drag_spacer = tk.Frame(tb, bg=C["bg_deep"])
        self.tb_drag_spacer.pack(side="left", fill="both", expand=True)

        win_box = tk.Frame(tb, bg=C["bg_deep"])
        win_box.pack(side="right", fill="y")
        self.btn_min = WinControlButton(win_box, "min", self._minimize)
        self.btn_min.pack(side="left", fill="y")
        self.btn_max = WinControlButton(win_box, "max", self._toggle_maximize)
        self.btn_max.pack(side="left", fill="y")
        self.btn_close = WinControlButton(win_box, "close", self._close)
        self.btn_close.pack(side="left", fill="y")

        div_wrap = tk.Frame(tb, bg=C["bg_deep"], width=16)
        div_wrap.pack(side="right", fill="y")
        tk.Frame(div_wrap, bg=C["border2"], width=1, height=20).place(relx=0.5, rely=0.5, anchor="center")

        actions = tk.Frame(tb, bg=C["bg_deep"])
        actions.pack(side="right", fill="y", pady=8)
        ActionButton(actions, "Clear", self.clear_project, "ghost", self.f_s, padx=10, pady=3).pack(side="right", padx=3)
        ActionButton(actions, "↻  Refresh", self.refresh, "ghost", self.f_s, padx=10, pady=3).pack(side="right", padx=3)
        ActionButton(actions, "Browse…", self.browse, "accent_soft", self.f_b, padx=12, pady=3).pack(side="right", padx=(0, 4))

        for w in (tb, left, logo, lbl_title, self.tb_sep, self.tb_proj_pill,
                  self.tb_proj_dot, self.tb_proj_lbl, self.tb_drag_spacer, div_wrap):
            w.bind("<ButtonPress-1>", self._tb_press)
            w.bind("<B1-Motion>", self._tb_drag)
            w.bind("<ButtonRelease-1>", self._tb_release)
            w.bind("<Double-Button-1>", lambda e: self._toggle_maximize())

    def _update_titlebar_project(self):
        if self.project_path:
            self.tb_sep.pack(side="left", padx=(8, 8))
            self.tb_proj_lbl.configure(text=f"{self.project_path.name}  ·  {self.detected}")
            self.tb_proj_pill.pack(side="left", pady=10)
        else:
            self.tb_sep.pack_forget()
            self.tb_proj_pill.pack_forget()

    def _build_footer(self, parent):
        foot = tk.Frame(parent, bg=C["bg_deep"], height=FOOTER_H)
        foot.grid(row=4, column=0, sticky="ew")
        foot.pack_propagate(False)

        left = tk.Frame(foot, bg=C["bg_deep"])
        left.pack(side="left", fill="y", padx=18)
        self.status_dot = tk.Canvas(left, width=10, height=10, bg=C["bg_deep"], highlightthickness=0)
        self.status_dot.pack(side="left", pady=21)
        self.status = tk.Label(
            left, text="Drop a project folder to begin",
            bg=C["bg_deep"], fg=C["muted"], font=self.f, anchor="w",
        )
        self.status.pack(side="left", padx=(8, 0))
        self._set_status("Drop a project folder to begin", C["muted"], C["dim"])

        right = tk.Frame(foot, bg=C["bg_deep"])
        right.pack(side="right", fill="y", padx=14, pady=9)
        ActionButton(right, "Copy everything", self.copy_all, "primary", self.f_b, padx=16, pady=5).pack(side="right", padx=(6, 0))
        ActionButton(right, "Copy output", self.copy_output, "secondary", self.f_b, padx=13, pady=5).pack(side="right", padx=4)
        ActionButton(right, "Save .txt", self.save_file, "subtle", self.f_b, padx=13, pady=5).pack(side="right", padx=4)

        keycap = tk.Label(
            right, text="Ctrl+Shift+C", bg=C["surface"], fg=C["dim"], font=self.f_code_s,
            padx=7, pady=3, highlightthickness=1, highlightbackground=C["border"],
        )
        keycap.pack(side="right", padx=(0, 8), pady=3)

    def _set_status(self, text, fg, dot_color=None):
        self.status.configure(text=text, fg=fg)
        self.status_dot.delete("all")
        dc = dot_color or fg
        self.status_dot.create_oval(1, 1, 9, 9, fill=dc, outline=dc)

    # ── Sidebar with Segmented Tabs ──────────────────────────────────────────
    def _build_sidebar(self, body):
        wrap = tk.Frame(body, bg=C["panel"], width=392)
        wrap.grid(row=0, column=0, sticky="ns")
        wrap.grid_propagate(False)
        wrap.pack_propagate(False)

        tab_outer = tk.Frame(wrap, bg=C["panel"])
        tab_outer.pack(fill="x", padx=14, pady=(12, 10))
        seg = tk.Frame(
            tab_outer, bg=C["bg_deep"], highlightthickness=1,
            highlightbackground=C["border"], padx=3, pady=3,
        )
        seg.pack(fill="x")
        self._tab_btns = {}
        for tid, label in (("ext", "Extensions"), ("files", "Files"), ("opts", "Options")):
            seg.grid_columnconfigure(len(self._tab_btns), weight=1, uniform="tabs")
            f = tk.Frame(seg, bg=C["bg_deep"], cursor="hand2")
            f.grid(row=0, column=len(self._tab_btns), sticky="ew", padx=1)
            l = tk.Label(f, text=label, bg=C["bg_deep"], fg=C["muted"], font=self.f_b, pady=6, cursor="hand2")
            l.pack(fill="x")
            for w in (f, l):
                w.bind("<Button-1>", lambda e, t=tid: self._switch_tab(t))
                w.bind("<Enter>", lambda e, t=tid: self._hover_tab(t, True))
                w.bind("<Leave>", lambda e, t=tid: self._hover_tab(t, False))
            self._tab_btns[tid] = (f, l, label)

        self.tab_host = tk.Frame(wrap, bg=C["panel"])
        self.tab_host.pack(fill="both", expand=True)

        self.page_ext = tk.Frame(self.tab_host, bg=C["panel"])
        self.page_files = tk.Frame(self.tab_host, bg=C["panel"])
        self.page_opts = tk.Frame(self.tab_host, bg=C["panel"])

        self._build_tab_extensions(self.page_ext)
        self._build_tab_files(self.page_files)
        self._build_tab_options(self.page_opts)
        self._switch_tab("ext")

    def _switch_tab(self, tid):
        self.sidebar_tab = tid
        pages = {"ext": self.page_ext, "files": self.page_files, "opts": self.page_opts}
        for k, page in pages.items():
            if k == tid:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        self._paint_tabs()
        if tid == "ext" and self._revealed:
            self.root.after_idle(self._reflow_all_flows)
        elif tid == "files":
            self._render_files_list()

    def _hover_tab(self, tid, on):
        if tid == self.sidebar_tab:
            return
        f, l, _ = self._tab_btns[tid]
        bg = C["surface"] if on else C["bg_deep"]
        fg = C["text2"] if on else C["muted"]
        f.configure(bg=bg)
        l.configure(bg=bg, fg=fg)

    def _paint_tabs(self):
        ext_on = sum(self.extensions.values())
        files_n = len(self.visible)
        badges = {
            "ext": f"Extensions  {ext_on}",
            "files": f"Files  {files_n}" if self.project_path else "Files",
            "opts": "Options",
        }
        for k, (f, l, _base) in self._tab_btns.items():
            active = k == self.sidebar_tab
            bg = C["surface2"] if active else C["bg_deep"]
            fg = C["text"] if active else C["muted"]
            f.configure(bg=bg, highlightthickness=1 if active else 0, highlightbackground=C["border2"])
            l.configure(bg=bg, fg=fg, text=badges[k])

    # ── Sidebar Tab 1: Smart Extension Manager ───────────────────────────────
    def _build_tab_extensions(self, parent):
        s_wrap = tk.Frame(parent, bg=C["panel"])
        s_wrap.pack(fill="x", padx=14, pady=(0, 8))
        s_box = tk.Frame(
            s_wrap, bg=C["editor"], highlightthickness=1,
            highlightbackground=C["border"], highlightcolor=C["accent"],
        )
        s_box.pack(fill="x")
        tk.Label(s_box, text="⌕", bg=C["editor"], fg=C["muted"], font=(self.f_ui, 12)).pack(side="left", padx=(9, 4))
        self.v_ext_search = tk.StringVar()
        self.ext_search = tk.Entry(
            s_box, textvariable=self.v_ext_search, bg=C["editor"], fg=C["text"],
            insertbackground=C["cyan"], relief="flat", bd=0, font=self.f,
            highlightthickness=0,
        )
        self.ext_search.pack(side="left", fill="x", expand=True, ipady=6)
        self.ext_search_clear = tk.Label(
            s_box, text="×", bg=C["editor"], fg=C["muted"],
            font=(self.f_ui, 11), padx=8, cursor="hand2",
        )
        self.ext_search_clear.bind("<Button-1>", lambda e: self.v_ext_search.set(""))
        self.ext_search_clear.bind("<Enter>", lambda e: self.ext_search_clear.configure(fg=C["text"]))
        self.ext_search_clear.bind("<Leave>", lambda e: self.ext_search_clear.configure(fg=C["muted"]))
        self.v_ext_search.trace_add("write", self._on_ext_search_change)
        self.ext_search_ph = tk.Label(
            s_box, text="Filter extensions…", bg=C["editor"], fg=C["dim"], font=self.f, cursor="xterm",
        )
        self.ext_search_ph.place(x=30, rely=0.5, anchor="w")
        self.ext_search_ph.bind("<Button-1>", lambda e: self.ext_search.focus_set())
        self.ext_search.bind("<FocusIn>", lambda e: self.ext_search_ph.place_forget())
        self.ext_search.bind("<FocusOut>", lambda e: self._sync_search_ph())

        presets = tk.Frame(parent, bg=C["panel"])
        presets.pack(fill="x", padx=14, pady=(0, 8))
        for text, cmd in (
            ("All",   lambda: self.set_all_badges(True)),
            ("None",  lambda: self.set_all_badges(False)),
            ("Code",  self.preset_code_only),
            ("Used",  self.preset_used_only),
            ("Reset", self.badges_reset),
        ):
            ActionButton(presets, text, cmd, "subtle", self.f_s, padx=9, pady=3).pack(side="left", padx=(0, 4))

        meta = tk.Frame(parent, bg=C["panel"])
        meta.pack(fill="x", padx=14, pady=(0, 8))
        self.ext_summary = tk.Label(meta, text="", bg=C["panel"], fg=C["muted"], font=self.f_s, anchor="w")
        self.ext_summary.pack(side="left")

        self.v_detected_only = tk.BooleanVar(value=False)
        self.det_pill = tk.Frame(
            meta, bg=C["surface"], highlightthickness=1,
            highlightbackground=C["border"], cursor="hand2",
        )
        self.det_pill.pack(side="right")
        self.det_lbl = tk.Label(
            self.det_pill, text="In project only", bg=C["surface"],
            fg=C["muted"], font=self.f_s, padx=8, pady=2, cursor="hand2",
        )
        self.det_lbl.pack()
        for w in (self.det_pill, self.det_lbl):
            w.bind("<Button-1>", lambda e: self._toggle_detected_only())

        tk.Frame(parent, bg=C["border"], height=1).pack(fill="x", padx=14)
        self.ext_sf = ScrollFrame(parent, C["panel"])
        self.ext_sf.pack(fill="both", expand=True, padx=(10, 8), pady=6)
        self.ext_empty_lbl = tk.Label(
            self.ext_sf.inner, text="", bg=C["panel"], fg=C["muted"],
            font=self.f, justify="center", pady=32,
        )

        tk.Frame(parent, bg=C["border"], height=1).pack(fill="x")
        add_wrap = tk.Frame(parent, bg=C["bg_deep"])
        add_wrap.pack(fill="x")
        tk.Label(
            add_wrap, text="ADD CUSTOM EXTENSION", bg=C["bg_deep"],
            fg=C["muted"], font=self.f_h, anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 5))
        add_row = tk.Frame(add_wrap, bg=C["bg_deep"])
        add_row.pack(fill="x", padx=14)
        self.add_entry = tk.Entry(
            add_row, bg=C["editor"], fg=C["text"], insertbackground=C["cyan"],
            relief="flat", font=self.f_code_s, highlightthickness=1,
            highlightbackground=C["border"], highlightcolor=C["accent"],
        )
        self.add_entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))
        self.add_entry.bind("<Return>", lambda e: self.add_extension())
        ActionButton(add_row, "+ Add", self.add_extension, "secondary", self.f_b, padx=12, pady=5).pack(side="left")
        tk.Label(
            add_wrap, text="e.g. .sol, .zig, .vue.ts  (comma-separated ok)",
            bg=C["bg_deep"], fg=C["dim"], font=self.f_s, anchor="w",
        ).pack(fill="x", padx=14, pady=(5, 11))

    def _sync_search_ph(self):
        if self.v_ext_search.get():
            self.ext_search_ph.place_forget()
        else:
            self.ext_search_ph.place(x=30, rely=0.5, anchor="w")

    def _on_ext_search_change(self, *_):
        has = bool(self.v_ext_search.get())
        if has:
            self.ext_search_ph.place_forget()
            self.ext_search_clear.pack(side="right")
        else:
            self.ext_search_clear.pack_forget()
            if self.root.focus_get() is not self.ext_search:
                self.ext_search_ph.place(x=30, rely=0.5, anchor="w")
        self.debounce("ext_filter", 60, self._refresh_ext_view)

    def _toggle_detected_only(self):
        self.v_detected_only.set(not self.v_detected_only.get())
        self._paint_detected_pill()
        self._refresh_ext_view()

    def _paint_detected_pill(self):
        on = self.v_detected_only.get()
        if on:
            self.det_pill.configure(bg=C["cyan_bg"], highlightbackground=C["cyan_bd"])
            self.det_lbl.configure(bg=C["cyan_bg"], fg=C["cyan"])
        else:
            self.det_pill.configure(bg=C["surface"], highlightbackground=C["border"])
            self.det_lbl.configure(bg=C["surface"], fg=C["muted"])

    def _build_ext_groups(self):
        for w in self.ext_sf.inner.winfo_children():
            if w is not self.ext_empty_lbl:
                w.destroy()
        self.cat_views = {}
        self.ext_chips = {}

        groups = list(EXTENSION_GROUPS) + [(*CUSTOM_GROUP_META, sorted(self.custom_exts))]
        for gid, title, color, exts in groups:
            if self.splash:
                self.splash.pump(f"Loading {title.lower()}…")
            card = tk.Frame(
                self.ext_sf.inner, bg=C["surface"],
                highlightthickness=1, highlightbackground=C["border"], bd=0,
            )
            hdr = tk.Frame(card, bg=C["surface"], cursor="hand2")
            hdr.pack(fill="x")

            chev = tk.Label(hdr, text="▾", bg=C["surface"], fg=C["muted"], font=self.f_s, width=2, cursor="hand2")
            chev.pack(side="left", padx=(6, 0), pady=7)
            dot = tk.Canvas(hdr, width=8, height=8, bg=C["surface"], highlightthickness=0, cursor="hand2")
            dot.pack(side="left", padx=(1, 6))
            dot.create_oval(1, 1, 7, 7, fill=color, outline=color)
            lbl = tk.Label(hdr, text=title, bg=C["surface"], fg=C["text"], font=self.f_b, cursor="hand2", anchor="w")
            lbl.pack(side="left", fill="x", expand=True)

            det_badge = tk.Label(hdr, text="", bg=C["surface"], fg=C["cyan"], font=self.f_code_s, cursor="hand2")
            det_badge.pack(side="left", padx=(0, 6))
            ratio = tk.Label(hdr, text="", bg=C["surface"], fg=C["muted"], font=self.f_code_s, cursor="hand2")
            ratio.pack(side="left", padx=(0, 8))

            tgl = tk.Canvas(hdr, width=16, height=16, bg=C["surface"], highlightthickness=0, cursor="hand2")
            tgl.pack(side="right", padx=(0, 10))
            tgl.bind("<Button-1>", lambda e, g=gid: self._toggle_group(g))

            for w in (hdr, chev, dot, lbl, det_badge, ratio):
                w.bind("<Button-1>", lambda e, g=gid: self._toggle_group_open(g))
                w.bind("<Enter>", lambda e, g=gid: self._hover_cat_hdr(g, True))
                w.bind("<Leave>", lambda e, g=gid: self._hover_cat_hdr(g, False))

            sep = tk.Frame(card, bg=C["border"], height=1)
            body = tk.Frame(card, bg=C["surface_alt"])
            flow = FlowFrame(body, C["surface_alt"], padx=5, pady=5)
            flow.pack(fill="x", padx=8, pady=8)

            self.cat_views[gid] = {
                "title": title, "color": color, "exts": list(exts),
                "card": card, "hdr": hdr, "chev": chev, "dot": dot,
                "lbl": lbl, "det": det_badge, "ratio": ratio, "tgl": tgl,
                "sep": sep, "body": body, "flow": flow,
            }
            for ext in exts:
                self._make_chip(gid, ext, color, is_custom=(gid == "custom"))

    def _make_chip(self, gid, ext, color, is_custom=False):
        view = self.cat_views[gid]
        chip = ExtChip(
            view["flow"], ext, color, self.f_code_s, self.f_s,
            on_toggle=self.toggle_badge,
            on_remove=self.remove_custom_extension if is_custom else None,
        )
        view["flow"].add(chip)
        self.ext_chips[ext] = chip

    def _hover_cat_hdr(self, gid, on):
        v = self.cat_views[gid]
        bg = C["surface2"] if on else C["surface"]
        for w in (v["hdr"], v["chev"], v["dot"], v["lbl"], v["det"], v["ratio"], v["tgl"]):
            w.configure(bg=bg)

    def _draw_group_toggle(self, gid, on_n, total_n):
        v = self.cat_views[gid]
        c = v["tgl"]
        c.delete("all")
        col = v["color"]
        if on_n == total_n and total_n > 0:
            c.create_rectangle(1, 1, 15, 15, fill=col, outline=col)
            c.create_line(4, 8, 7, 11, 12, 5, fill=C["bg_deep"], width=2, capstyle="round", joinstyle="round")
        elif on_n > 0:
            c.create_rectangle(1, 1, 15, 15, fill=blend(C["surface"], col, 0.25), outline=col)
            c.create_line(4, 8, 12, 8, fill=col, width=2, capstyle="round")
        else:
            c.create_rectangle(1, 1, 15, 15, fill=C["panel"], outline=C["border2"])

    def _toggle_group_open(self, gid):
        self.group_open[gid] = not self.group_open.get(gid, True)
        self._refresh_ext_view()

    def _toggle_group(self, gid):
        exts = [e for e in self.cat_views[gid]["exts"] if e in self.extensions]
        if not exts:
            return
        turn_on = not all(self.extensions[e] for e in exts)
        for e in exts:
            self.extensions[e] = turn_on
        self._refresh_ext_view()
        self.schedule_generate()

    def _reflow_all_flows(self):
        for v in self.cat_views.values():
            if v["body"].winfo_ismapped():
                v["flow"].reflow()

    def _refresh_ext_view(self):
        q = self.v_ext_search.get().strip().lower()
        det_only = self.v_detected_only.get()
        has_proj = bool(self.project_path)

        for v in self.cat_views.values():
            v["card"].pack_forget()
        self.ext_empty_lbl.pack_forget()

        shown_groups = 0
        for gid, v in self.cat_views.items():
            exts = [e for e in v["exts"] if e in self.extensions]
            if not exts:
                continue
            title_match = bool(q) and q in v["title"].lower()
            filtered = []
            for e in exts:
                if q and not title_match and q not in e:
                    continue
                if det_only and has_proj and self.ext_counts.get(e, 0) == 0:
                    continue
                filtered.append(e)
            if not filtered:
                continue

            shown_groups += 1
            on_all = sum(1 for e in exts if self.extensions[e])
            group_files = sum(self.ext_counts.get(e, 0) for e in exts) if has_proj else 0
            v["ratio"].configure(text=f"{on_all}/{len(exts)}")
            if has_proj and group_files > 0:
                v["det"].configure(text=f"{group_files}f")
            else:
                v["det"].configure(text="")
            self._draw_group_toggle(gid, on_all, len(exts))

            is_open = True if q else self.group_open.get(gid, True)
            v["chev"].configure(text="▾" if is_open else "▸")
            v["card"].pack(fill="x", padx=4, pady=(0, 7))
            if is_open:
                v["sep"].pack(fill="x")
                v["body"].pack(fill="x")
                for e in filtered:
                    self.ext_chips[e].update_visual(
                        self.extensions[e], self.ext_counts.get(e, 0), has_proj,
                    )
                v["flow"].set_visible([self.ext_chips[e] for e in filtered])
            else:
                v["sep"].pack_forget()
                v["body"].pack_forget()

        if shown_groups == 0:
            if det_only and not has_proj:
                msg = "Load a project first to filter\nby detected extensions."
            elif det_only:
                msg = "No supported extensions detected\nwith current search filter."
            else:
                msg = "No extensions match your filter.\nAdd a custom extension below."
            self.ext_empty_lbl.configure(text=msg)
            self.ext_empty_lbl.pack(fill="x")

        total = len(self.extensions)
        on = sum(self.extensions.values())
        if has_proj:
            detected_n = sum(1 for e in self.extensions if self.ext_counts.get(e, 0) > 0)
            self.ext_summary.configure(text=f"{on}/{total} on  ·  {detected_n} in project")
        else:
            self.ext_summary.configure(text=f"{on} of {total} extensions active")

        self._paint_tabs()
        if self._revealed:
            self.root.after_idle(self._reflow_all_flows)

    # ── extension actions ────────────────────────────────────────────────────
    def toggle_badge(self, ext):
        self.extensions[ext] = not self.extensions[ext]
        gid = EXT_GROUP_MAP.get(ext, "custom")
        chip = self.ext_chips.get(ext)
        if chip:
            chip.update_visual(
                self.extensions[ext], self.ext_counts.get(ext, 0), bool(self.project_path),
            )
        if gid in self.cat_views:
            exts = [e for e in self.cat_views[gid]["exts"] if e in self.extensions]
            on_all = sum(1 for e in exts if self.extensions[e])
            self.cat_views[gid]["ratio"].configure(text=f"{on_all}/{len(exts)}")
            self._draw_group_toggle(gid, on_all, len(exts))
        total = len(self.extensions)
        on = sum(self.extensions.values())
        if self.project_path:
            detected_n = sum(1 for e in self.extensions if self.ext_counts.get(e, 0) > 0)
            self.ext_summary.configure(text=f"{on}/{total} on  ·  {detected_n} in project")
        else:
            self.ext_summary.configure(text=f"{on} of {total} extensions active")
        self._paint_tabs()
        self.schedule_generate()

    def set_all_badges(self, enabled):
        for k in self.extensions:
            self.extensions[k] = enabled
        self._refresh_ext_view()
        self.schedule_generate()

    def preset_code_only(self):
        for ext in self.extensions:
            gid = EXT_GROUP_MAP.get(ext, "custom")
            self.extensions[ext] = gid not in DOCS_GROUP_IDS
        self._refresh_ext_view()
        self.schedule_generate()
        self.toast("Code extensions enabled (docs off)", C["accent_hi"])

    def preset_used_only(self):
        if not self.project_path:
            self.toast("Load a project folder first", C["warn"])
            return
        self._compute_ext_counts()
        found = 0
        for ext in self.extensions:
            on = self.ext_counts.get(ext, 0) > 0
            self.extensions[ext] = on
            if on:
                found += 1
        self._refresh_ext_view()
        self.schedule_generate()
        self.toast(f"Enabled {found} extensions found in project", C["cyan"])

    def badges_reset(self):
        self.extensions = {e: True for e in DEFAULT_EXTENSIONS}
        self.custom_exts.clear()
        self.v_detected_only.set(False)
        self._paint_detected_pill()
        self.v_ext_search.set("")
        old_splash = self.splash
        self.splash = None
        try:
            self._build_ext_groups()
        finally:
            self.splash = old_splash
        self._compute_ext_counts()
        self._refresh_ext_view()
        self.schedule_generate()
        self.toast("Extensions reset to defaults", C["accent_hi"])

    def add_extension(self):
        raw = self.add_entry.get().strip()
        if not raw:
            return
        added, turned_on = [], 0
        for token in raw.replace(" ", ",").split(","):
            ext = token.strip().lower()
            if not ext or ext == ".":
                continue
            if not ext.startswith("."):
                ext = "." + ext
            if ext in self.extensions:
                if not self.extensions[ext]:
                    self.extensions[ext] = True
                    turned_on += 1
                continue
            self.extensions[ext] = True
            self.custom_exts.add(ext)
            self.cat_views["custom"]["exts"].append(ext)
            self._make_chip("custom", ext, CUSTOM_GROUP_META[2], is_custom=True)
            added.append(ext)
        self.add_entry.delete(0, "end")
        if added or turned_on:
            self.group_open["custom"] = True
            self._compute_ext_counts()
            self._refresh_ext_view()
            self.schedule_generate()
            msg = f"Added {', '.join(added)}" if added else f"Enabled {turned_on} existing"
            self.toast(msg, C["success"])

    def remove_custom_extension(self, ext):
        if ext not in self.custom_exts:
            return
        self.custom_exts.discard(ext)
        self.extensions.pop(ext, None)
        v = self.cat_views["custom"]
        if ext in v["exts"]:
            v["exts"].remove(ext)
        chip = self.ext_chips.pop(ext, None)
        if chip:
            v["flow"].remove(chip)
        self._compute_ext_counts()
        self._refresh_ext_view()
        self.schedule_generate()

    def _compute_ext_counts(self):
        counts = {e: 0 for e in self.extensions}
        if not self.scan_files:
            self.ext_counts = counts
            return
        ex_files = parse_list(self.ex_files.get("1.0", "end"))
        ordered = sorted(self.extensions.keys(), key=len, reverse=True)
        for f in self.scan_files:
            if file_excluded(f.name, ex_files):
                continue
            for ext in ordered:
                if f.name.endswith(ext):
                    counts[ext] += 1
                    break
        self.ext_counts = counts

    # ── Sidebar Tab 2: Files List ────────────────────────────────────────────
    def _build_tab_files(self, parent):
        s_wrap = tk.Frame(parent, bg=C["panel"])
        s_wrap.pack(fill="x", padx=14, pady=(0, 8))
        s_box = tk.Frame(
            s_wrap, bg=C["editor"], highlightthickness=1,
            highlightbackground=C["border"], highlightcolor=C["accent"],
        )
        s_box.pack(fill="x")
        tk.Label(s_box, text="⌕", bg=C["editor"], fg=C["muted"], font=(self.f_ui, 12)).pack(side="left", padx=(9, 4))
        self.v_file_search = tk.StringVar()
        fe = tk.Entry(
            s_box, textvariable=self.v_file_search, bg=C["editor"], fg=C["text"],
            insertbackground=C["cyan"], relief="flat", bd=0, font=self.f,
        )
        fe.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 8))
        self.v_file_search.trace_add("write", lambda *_: self.debounce("file_flt", 80, self._render_files_list))

        bar = tk.Frame(parent, bg=C["panel"])
        bar.pack(fill="x", padx=14, pady=(0, 6))
        self.files_summary = tk.Label(bar, text="No project loaded", bg=C["panel"], fg=C["muted"], font=self.f_s)
        self.files_summary.pack(side="left")
        self.sort_lbl = tk.Label(
            bar, text="Sort: Path", bg=C["surface"], fg=C["text2"], font=self.f_s,
            padx=7, pady=2, cursor="hand2", highlightthickness=1, highlightbackground=C["border"],
        )
        self.sort_lbl.pack(side="right")
        self.sort_lbl.bind("<Button-1>", lambda e: self._toggle_file_sort())

        self.unmute_lbl = tk.Label(bar, text="Restore muted", bg=C["panel"], fg=C["cyan"], font=self.f_s, cursor="hand2")
        self.unmute_lbl.bind("<Button-1>", lambda e: self._restore_muted())

        tk.Frame(parent, bg=C["border"], height=1).pack(fill="x", padx=14)
        self.files_sf = ScrollFrame(parent, C["panel"])
        self.files_sf.pack(fill="both", expand=True, padx=(10, 8), pady=6)

    def _toggle_file_sort(self):
        self.file_sort = "size" if self.file_sort == "path" else "path"
        self.sort_lbl.configure(text="Sort: Largest" if self.file_sort == "size" else "Sort: Path")
        self._render_files_list()

    def _restore_muted(self):
        self.muted_files.clear()
        self._render_files_list()
        self.generate()

    def _toggle_file_mute(self, rel):
        if rel in self.muted_files:
            self.muted_files.discard(rel)
        else:
            self.muted_files.add(rel)
        self._render_files_list()
        self.schedule_generate()

    def _render_files_list(self):
        if self.sidebar_tab != "files":
            return
        inner = self.files_sf.inner
        for w in inner.winfo_children():
            w.destroy()

        if not self.project_path:
            self.files_summary.configure(text="No project loaded")
            self.unmute_lbl.pack_forget()
            tk.Label(
                inner, text="Drop a project folder to inspect\nand selectively mute individual files.",
                bg=C["panel"], fg=C["muted"], font=self.f, pady=36, justify="center",
            ).pack(fill="x")
            return

        q = self.v_file_search.get().strip().lower()
        items = [f for f in self.candidates if (not q or q in f.rel.lower())]
        if self.file_sort == "size":
            items.sort(key=lambda f: (-f.size, f.rel.lower()))
        else:
            items.sort(key=lambda f: sort_key(f.rel))

        muted_in_cand = sum(1 for f in self.candidates if f.rel in self.muted_files)
        active_n = len(self.candidates) - muted_in_cand
        self.files_summary.configure(text=f"{active_n} / {len(self.candidates)} included")
        if muted_in_cand:
            self.unmute_lbl.pack(side="right", padx=(0, 8))
        else:
            self.unmute_lbl.pack_forget()

        if not items:
            tk.Label(
                inner, text="No files match current rules.",
                bg=C["panel"], fg=C["muted"], font=self.f, pady=32,
            ).pack(fill="x")
            return

        limit = 220
        for f in items[:limit]:
            muted = f.rel in self.muted_files
            row = tk.Frame(inner, bg=C["surface"] if not muted else C["panel"], cursor="hand2")
            row.pack(fill="x", padx=4, pady=1)

            chk = tk.Canvas(row, width=14, height=14, bg=row["bg"], highlightthickness=0, cursor="hand2")
            chk.pack(side="left", padx=(8, 6), pady=6)
            if muted:
                chk.create_rectangle(1, 1, 13, 13, fill=C["panel"], outline=C["border2"])
            else:
                chk.create_rectangle(1, 1, 13, 13, fill=C["accent"], outline=C["accent"])
                chk.create_line(3, 7, 6, 10, 11, 4, fill="#ffffff", width=1.6, capstyle="round", joinstyle="round")

            name = f.rel if len(f.rel) <= 36 else "…" + f.rel[-35:]
            lbl = tk.Label(
                row, text=name, bg=row["bg"],
                fg=C["dim"] if muted else C["text2"], font=self.f_code_s, anchor="w", cursor="hand2",
            )
            lbl.pack(side="left", fill="x", expand=True)
            sz = tk.Label(
                row, text=fmt_size(f.size), bg=row["bg"],
                fg=C["dim"] if muted else C["muted"], font=self.f_s, padx=8, cursor="hand2",
            )
            sz.pack(side="right")

            def _bind_row(r, c, l, s, rel, is_muted):
                base_bg = C["surface"] if not is_muted else C["panel"]
                hov_bg = C["surface2"]
                for w in (r, c, l, s):
                    w.bind("<Button-1>", lambda e, p=rel: self._toggle_file_mute(p))
                    w.bind("<Enter>", lambda e: (r.configure(bg=hov_bg), c.configure(bg=hov_bg), l.configure(bg=hov_bg), s.configure(bg=hov_bg)))
                    w.bind("<Leave>", lambda e: (r.configure(bg=base_bg), c.configure(bg=base_bg), l.configure(bg=base_bg), s.configure(bg=base_bg)))

            _bind_row(row, chk, lbl, sz, f.rel, muted)

        if len(items) > limit:
            tk.Label(
                inner, text=f"Showing first {limit} of {len(items)} files — use filter to narrow.",
                bg=C["panel"], fg=C["dim"], font=self.f_s, pady=10,
            ).pack(fill="x")

    # ── Sidebar Tab 3: Options & Exclude Rules ───────────────────────────────
    def _card(self, parent, title, subtitle=None, top=10):
        card = tk.Frame(
            parent, bg=C["surface"], highlightthickness=1,
            highlightbackground=C["border"], bd=0,
        )
        card.pack(fill="x", padx=6, pady=(top, 0))
        tk.Label(card, text=title, bg=C["surface"], fg=C["muted"], font=self.f_h, anchor="w").pack(
            fill="x", padx=12, pady=(10, 6 if not subtitle else 2),
        )
        if subtitle:
            tk.Label(card, text=subtitle, bg=C["surface"], fg=C["dim"], font=self.f_s, anchor="w").pack(
                fill="x", padx=12, pady=(0, 6),
            )
        return card

    def _small_text(self, parent, height, value=""):
        t = tk.Text(
            parent, height=height, wrap="word", bg=C["editor"], fg=C["text2"],
            insertbackground=C["cyan"], selectbackground=C["sel"], relief="flat",
            bd=0, padx=9, pady=7, font=self.f_code_s, highlightthickness=1,
            highlightbackground=C["border"], highlightcolor=C["accent"], undo=True,
        )
        t.insert("1.0", value)
        t.pack(fill="x", padx=12, pady=(0, 12))
        return t

    def _build_tab_options(self, parent):
        sf = ScrollFrame(parent, C["panel"])
        sf.pack(fill="both", expand=True, padx=(8, 8), pady=(0, 6))
        p = sf.inner

        c1 = self._card(p, "OUTPUT OPTIONS", top=2)
        self.v_sizes = tk.BooleanVar(value=True)
        self.v_tree = tk.BooleanVar(value=True)
        self.v_header = tk.BooleanVar(value=True)
        self.v_skip_tests = tk.BooleanVar(value=False)
        for text, sub, var in (
            ("Show file sizes",       "Append KB/MB beside headers & tree", self.v_sizes),
            ("Include project tree",  "Add ASCII directory structure block",  self.v_tree),
            ("Include header info",   "Timestamp, root path & file count",    self.v_header),
            ("Skip test files",       "Omit *.spec.*, *.test.*, test_*",      self.v_skip_tests),
        ):
            Switch(
                c1, text, var, self.schedule_generate,
                bg=C["surface"], font=self.f_b, sub=sub, sub_font=self.f_s,
            ).pack(fill="x", padx=12, pady=5)
        tk.Frame(c1, bg=C["surface"], height=6).pack()

        c2 = self._card(p, "MAX FILE SIZE (KB)", "Set 0 for no limit per file")
        self.max_kb = tk.Entry(
            c2, bg=C["editor"], fg=C["text"], insertbackground=C["cyan"],
            relief="flat", font=self.f_code_s, highlightthickness=1,
            highlightbackground=C["border"], highlightcolor=C["accent"],
        )
        self.max_kb.insert(0, "5120")
        self.max_kb.pack(fill="x", padx=12, ipady=6)
        self.max_kb.bind("<KeyRelease>", lambda e: self.debounce("max", 350, self.schedule_generate))
        presets = tk.Frame(c2, bg=C["surface"])
        presets.pack(fill="x", padx=12, pady=(7, 12))
        for label, val in (("No limit", "0"), ("100 KB", "100"), ("500 KB", "500"), ("2 MB", "2048"), ("5 MB", "5120")):
            ActionButton(
                presets, label, lambda v=val: self._set_max_kb(v),
                "subtle", self.f_s, padx=7, pady=2,
            ).pack(side="left", padx=(0, 4))

        c3 = self._card(p, "ALWAYS INCLUDE FILENAMES", "Exact names included regardless of extension")
        self.inc_files = self._small_text(c3, 4, ", ".join(sorted(DEFAULT_FILENAMES)))
        self.inc_files.bind("<KeyRelease>", lambda e: self.debounce("inc", 380, self.schedule_generate))

        c4 = self._card(p, "EXCLUDE FOLDERS", "Names, globs (*.egg-info) or paths (public/build)")
        self.ex_dirs = self._small_text(c4, 4, ", ".join(DEFAULT_EXCLUDED_DIRS))
        self.ex_dirs.bind("<KeyRelease>", lambda e: self.debounce("dirs", 650, self.rescan_keep))

        c5 = self._card(p, "EXCLUDE FILES", "Secrets (.env) excluded by default — remove to include")
        self.ex_files = self._small_text(c5, 3, ", ".join(DEFAULT_EXCLUDED_FILES))
        self.ex_files.bind("<KeyRelease>", lambda e: self.debounce("files", 380, self._on_ex_files_change))

        tk.Frame(p, bg=C["panel"], height=14).pack()

    def _set_max_kb(self, val):
        self.max_kb.delete(0, "end")
        self.max_kb.insert(0, val)
        self.schedule_generate()

    def _on_ex_files_change(self):
        self._compute_ext_counts()
        self._refresh_ext_view()
        self.schedule_generate()

    # ── Main Workspace (Prompts + Drop Zone + Output Preview) ────────────────
    def _text_block(self, parent, wrap="word", font=None, height=4, hero_scroll=False, on_drag_state=None):
        fr = tk.Frame(
            parent, bg=C["editor"], highlightthickness=1,
            highlightbackground=C["border"], highlightcolor=C["accent"], bd=0,
        )
        fr.grid_rowconfigure(0, weight=1)
        fr.grid_columnconfigure(0, weight=1)
        t = tk.Text(
            fr, height=height, bg=C["editor"], fg=C["text"], insertbackground=C["cyan"],
            selectbackground=C["sel"], selectforeground="#ffffff", relief="flat", bd=0,
            padx=14, pady=10, wrap=wrap, font=font or self.f_code, undo=True,
            highlightthickness=0, spacing1=1, spacing3=1,
        )
        t.grid(row=0, column=0, sticky="nsew")

        vs = ModernScrollbar(
            fr, orient="vertical", command=t.yview, bg=C["editor"],
            thickness=14 if hero_scroll else 11,
            pill_idle=5 if hero_scroll else 4,
            pill_active=8 if hero_scroll else 6,
            show_border=hero_scroll,
            glow=hero_scroll,
            on_drag_state=on_drag_state,
        )
        vs.grid(row=0, column=1, sticky="ns")
        t.configure(yscrollcommand=vs.set)

        hs = None
        if wrap == "none":
            hs = ModernScrollbar(
                fr, orient="horizontal", command=t.xview, bg=C["editor"],
                thickness=13 if hero_scroll else 11,
                pill_idle=5 if hero_scroll else 4,
                pill_active=8 if hero_scroll else 6,
                show_border=hero_scroll,
                glow=hero_scroll,
            )
            hs.grid(row=1, column=0, sticky="ew")
            t.configure(xscrollcommand=hs.set)

            corner = tk.Canvas(
                fr, width=14 if hero_scroll else 11, height=13 if hero_scroll else 11,
                bg=C["editor"], highlightthickness=0, bd=0,
            )
            corner.grid(row=1, column=1, sticky="nsew")
            if hero_scroll:
                edge = blend(C["editor"], C["border2"], 0.25)
                corner.create_line(0, 0, 14, 0, fill=edge, width=1)
                corner.create_line(0, 0, 0, 13, fill=edge, width=1)
            corner.create_oval(5, 5, 8, 8, fill="#252e42", outline="")

        return fr, t, vs, hs

    def _placeholder(self, t, text):
        t._ph, t._ph_on = text, False
        t.tag_configure("ph", foreground=C["dim"])

        def show(_e=None):
            if not t.get("1.0", "end-1c"):
                t.insert("1.0", text, "ph")
                t._ph_on = True

        def hide(_e=None):
            if t._ph_on:
                t.delete("1.0", "end")
                t._ph_on = False

        t.bind("<FocusIn>", hide)
        t.bind("<Button-1>", hide, add="+")
        t.bind("<FocusOut>", show)
        show()

    def _prompt_pane(self, parent, badge_text, title, placeholder):
        pane = tk.Frame(parent, bg=C["bg"])
        top = tk.Frame(pane, bg=C["bg"])
        top.pack(fill="x", padx=18, pady=(10, 5))
        tk.Label(
            top, text=badge_text, bg=C["accent_bg"], fg=C["accent_hi"],
            font=self.f_code_s, padx=6, pady=1,
            highlightthickness=1, highlightbackground=C["accent_bd"],
        ).pack(side="left", padx=(0, 8))
        tk.Label(top, text=title, bg=C["bg"], fg=C["text"], font=self.f_b).pack(side="left")

        cnt = tk.Label(
            top, text="", bg=C["surface"], fg=C["muted"], font=self.f_code_s,
            padx=7, pady=2, highlightthickness=1, highlightbackground=C["border"],
        )
        cnt.pack(side="right")
        clr = tk.Label(top, text="clear", bg=C["bg"], fg=C["dim"], font=self.f_s, cursor="hand2")
        clr.pack(side="right", padx=10)
        clr.bind("<Enter>", lambda e: clr.configure(fg=C["text"]))
        clr.bind("<Leave>", lambda e: clr.configure(fg=C["dim"]))

        fr, t, _vs, _hs = self._text_block(pane, wrap="word", font=self.f_m, height=4)
        fr.pack(fill="both", expand=True, padx=18, pady=(0, 4))
        self._placeholder(t, placeholder)
        clr.bind("<Button-1>", lambda e: self._clear_prompt(t))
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
        main.grid(row=0, column=2, sticky="nsew")
        self.paned = tk.PanedWindow(
            main, orient="vertical", bg=C["bg"], sashwidth=6,
            sashpad=1, sashrelief="flat", bd=0, opaqueresize=True,
            sashcursor="sb_v_double_arrow",
        )
        self.paned.pack(fill="both", expand=True, pady=(2, 6))

        top, self.t_top = self._prompt_pane(
            self.paned, "PRE", "Prompt before the code",
            "Write instructions here, e.g. \"You are a senior engineer. Review the codebase below and…\"",
        )

        center = tk.Frame(self.paned, bg=C["bg"])
        self.drop = tk.Canvas(center, height=DROP_H_EMPTY, bg=C["bg"], highlightthickness=0, cursor="hand2")
        self.drop.pack(fill="x", padx=18, pady=(10, 8))
        self.drop.bind("<Configure>", lambda e: self._draw_drop())
        self.drop.bind("<Button-1>", lambda e: self.browse())
        self.drop.bind("<Enter>", lambda e: self._set_drop_hover(True))
        self.drop.bind("<Leave>", lambda e: self._set_drop_hover(False))

        oh = tk.Frame(center, bg=C["bg"])
        oh.pack(fill="x", padx=18, pady=(2, 5))
        tk.Label(
            oh, text="OUT", bg=C["cyan_bg"], fg=C["cyan"],
            font=self.f_code_s, padx=6, pady=1,
            highlightthickness=1, highlightbackground=C["cyan_bd"],
        ).pack(side="left", padx=(0, 8))
        tk.Label(oh, text="Extracted output", bg=C["bg"], fg=C["text"], font=self.f_b).pack(side="left")
        self.out_cnt = tk.Label(
            oh, text="", bg=C["surface"], fg=C["muted"], font=self.f_code_s,
            padx=8, pady=2, highlightthickness=1, highlightbackground=C["border"],
        )
        self.out_cnt.pack(side="right")

        self.out_frame, self.t_out, self.t_out_vs, self.t_out_hs = self._text_block(
            center, wrap="none", height=12, hero_scroll=True,
            on_drag_state=self._on_out_scroll_drag,
        )
        self.out_frame.pack(fill="both", expand=True, padx=18, pady=(0, 4))

        self.scroll_hud = tk.Frame(
            self.out_frame, bg=C["surface2"], highlightthickness=1,
            highlightbackground=C["accent_bd"], bd=0,
        )
        self.scroll_hud_dot = tk.Frame(self.scroll_hud, bg=C["cyan"], width=3)
        self.scroll_hud_dot.pack(side="left", fill="y")
        self.scroll_hud_lbl = tk.Label(
            self.scroll_hud, text="", bg=C["surface2"], fg=C["text"],
            font=self.f_code_s, padx=9, pady=4,
        )
        self.scroll_hud_lbl.pack(side="left")

        self._configure_output_tags()
        self.t_out.bind("<KeyRelease>", lambda e: self.root.after(15, self.update_counts))

        bottom, self.t_bot = self._prompt_pane(
            self.paned, "POST", "Prompt after the code",
            "Add follow-up instructions here, e.g. \"List potential bugs first, then propose a refactor plan.\"",
        )

        self.paned.add(top, minsize=95, height=self._init_prompt_h, stretch="never")
        self.paned.add(center, minsize=270, stretch="always")
        self.paned.add(bottom, minsize=95, height=self._init_prompt_h, stretch="never")

    def _on_out_scroll_drag(self, active, y_px, lo, hi):
        if not active:
            self.scroll_hud.place_forget()
            return
        span = max(0.0, hi - lo)
        pct = int(round((lo / max(1e-9, 1.0 - span)) * 100)) if span < 0.999 else 0
        pct = max(0, min(100, pct))
        fname = ""
        for r, name in self.out_markers:
            if r <= lo + 0.025:
                fname = name
            else:
                break
        txt = f"{fname}  ·  {pct}%" if fname else f"{pct}%"
        self.scroll_hud_lbl.configure(text=txt)
        max_y = max(18, self.out_frame.winfo_height() - 34)
        clamped_y = max(18, min(max_y, int(y_px)))
        self.scroll_hud.place(relx=1.0, x=-22, y=clamped_y, anchor="e")
        self.scroll_hud.lift()

    def _collect_output_markers(self, text: str):
        if not text:
            return []
        lines = text.split("\n")
        total = max(1, len(lines))
        markers = []
        for i, line in enumerate(lines):
            if line.startswith("### ") and line.endswith(" :"):
                rel = line[4:-2].split("  (")[0].strip()
                markers.append((i / total, os.path.basename(rel) or rel))
        if len(markers) > 120:
            step = len(markers) / 120
            markers = [markers[int(i * step)] for i in range(120)]
        return markers

    def _configure_output_tags(self):
        t = self.t_out
        t.tag_configure("file_hdr", foreground=C["cyan"], background=C["hdr_tint"], font=self.f_code_b)
        t.tag_configure("sec_hdr", foreground=C["accent_hi"], font=self.f_code_b)
        t.tag_configure("meta", foreground=C["muted"])
        t.tag_configure("rule", foreground=C["border2"])
        t.tag_configure("fence", foreground=blend(C["dim"], C["accent"], 0.35))
        t.tag_configure("tree_dir", foreground=C["cyan"])
        t.tag_configure("tree_dim", foreground=C["dim"])

    def _highlight_output(self, text: str):
        if not text or len(text) > 320_000:
            return
        t = self.t_out
        lines = text.split("\n")
        in_fence = False
        fence_str = ""
        in_tree = False
        for i, line in enumerate(lines, start=1):
            if not line:
                continue
            ls = line.strip()
            if in_fence:
                if ls == fence_str:
                    t.tag_add("fence", f"{i}.0", f"{i}.end")
                    in_fence = False
                    in_tree = False
                elif in_tree:
                    if line.endswith("/") or "/  (" in line:
                        idx = line.find("/")
                        name_start = max(line.rfind("─ "), line.rfind(" "))
                        if idx > name_start >= 0:
                            t.tag_add("tree_dir", f"{i}.{name_start + 1}", f"{i}.{idx + 1}")
                    for sym in ("├──", "└──", "│"):
                        pos = line.find(sym)
                        if pos >= 0:
                            t.tag_add("tree_dim", f"{i}.0", f"{i}.{pos + len(sym)}")
                continue
            if len(ls) >= 3 and set(ls) == {"`"}:
                t.tag_add("fence", f"{i}.0", f"{i}.end")
                in_fence = True
                fence_str = ls
                if i >= 3 and lines[i - 3].strip() == "Project Structure":
                    in_tree = True
                continue
            if line.startswith("### ") and line.endswith(" :"):
                t.tag_add("file_hdr", f"{i}.0", f"{i}.end")
            elif ls == "=" * 80:
                t.tag_add("rule", f"{i}.0", f"{i}.end")
            elif line == "Project Structure" or (i <= 3 and line.endswith("Code Extraction")):
                t.tag_add("sec_hdr", f"{i}.0", f"{i}.end")
            elif i <= 6 and (line.startswith("Generated:") or line.startswith("Project:") or line.startswith("Files:")):
                t.tag_add("meta", f"{i}.0", f"{i}.end")

    def _init_sashes(self):
        try:
            h = self.paned.winfo_height()
            if h > 300:
                ph = max(95, int(h * PROMPT_RATIO))
                self.paned.sash_place(0, 0, ph)
                self.paned.sash_place(1, 0, h - ph)
        except tk.TclError:
            pass

    # ── Shared Blur Backdrop Engine ──────────────────────────────────────────
    def _build_blurred_backdrop_only(self, ow, oh, cx1, cy1, cx2, cy2):
        """Return a dark Gaussian-blurred screenshot of the app with subtle center glow."""
        if not HAS_PIL:
            return None
        try:
            ox = self.outer.winfo_rootx()
            oy = self.outer.winfo_rooty()
            try:
                grab = ImageGrab.grab(bbox=(ox, oy, ox + ow, oy + oh), all_screens=True)
            except TypeError:
                grab = ImageGrab.grab(bbox=(ox, oy, ox + ow, oy + oh))
            grab = grab.convert("RGB")

            sw, sh = max(1, ow // 2), max(1, oh // 2)
            small = grab.resize((sw, sh), Image.BILINEAR)
            blurred_small = small.filter(ImageFilter.GaussianBlur(radius=9))

            dark_veil = Image.new("RGB", (sw, sh), (6, 9, 17))
            bg_small = Image.blend(blurred_small, dark_veil, 0.66)
            bg_img = bg_small.resize((ow, oh), Image.BILINEAR).convert("RGBA")

            glow_s = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow_s)
            mx, my = sw // 2, sh // 2
            gw = max(60, (cx2 - cx1) // 4)
            gh = max(40, (cy2 - cy1) // 4)
            gd.ellipse((mx - gw - 55, my - gh - 28, mx + 26, my + gh + 22), fill=(130, 116, 248, 56))
            gd.ellipse((mx - 26, my - gh - 18, mx + gw + 55, my + gh + 32), fill=(56, 189, 248, 46))
            glow_s = glow_s.filter(ImageFilter.GaussianBlur(radius=28))
            glow = glow_s.resize((ow, oh), Image.BILINEAR)
            bg_img = Image.alpha_composite(bg_img, glow)
            return ImageTk.PhotoImage(bg_img.convert("RGB"))
        except Exception:
            return None

    def _build_blurred_overlay_image(self, ow, oh, cx1, cy1, cx2, cy2, card_r):
        if not HAS_PIL:
            return None
        try:
            ox = self.outer.winfo_rootx()
            oy = self.outer.winfo_rooty()
            try:
                grab = ImageGrab.grab(bbox=(ox, oy, ox + ow, oy + oh), all_screens=True)
            except TypeError:
                grab = ImageGrab.grab(bbox=(ox, oy, ox + ow, oy + oh))
            grab = grab.convert("RGB")

            sw, sh = max(1, ow // 2), max(1, oh // 2)
            small = grab.resize((sw, sh), Image.BILINEAR)
            blurred_small = small.filter(ImageFilter.GaussianBlur(radius=9))

            dark_veil = Image.new("RGB", (sw, sh), (6, 9, 17))
            bg_small = Image.blend(blurred_small, dark_veil, 0.64)
            bg_img = bg_small.resize((ow, oh), Image.BILINEAR).convert("RGBA")

            glow_s = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow_s)
            mx, my = sw // 2, sh // 2
            gw = max(60, (cx2 - cx1) // 4)
            gh = max(40, (cy2 - cy1) // 4)
            gd.ellipse((mx - gw - 55, my - gh - 28, mx + 26, my + gh + 22), fill=(130, 116, 248, 66))
            gd.ellipse((mx - 26, my - gh - 18, mx + gw + 55, my + gh + 32), fill=(56, 189, 248, 56))
            glow_s = glow_s.filter(ImageFilter.GaussianBlur(radius=28))
            glow = glow_s.resize((ow, oh), Image.BILINEAR)
            bg_img = Image.alpha_composite(bg_img, glow)

            cw, ch = cx2 - cx1, cy2 - cy1
            blurred_full = blurred_small.resize((ow, oh), Image.BILINEAR)
            card_crop = blurred_full.crop((cx1, cy1, cx2, cy2))
            card_tint = Image.new("RGB", (cw, ch), (17, 24, 42))
            frosted = Image.blend(card_crop, card_tint, 0.56).convert("RGBA")

            mask = Image.new("L", (cw * 2, ch * 2), 0)
            md = ImageDraw.Draw(mask)
            if hasattr(md, "rounded_rectangle"):
                md.rounded_rectangle((0, 0, cw * 2 - 1, ch * 2 - 1), radius=card_r * 2, fill=255)
            else:
                r2 = card_r * 2
                md.rectangle((r2, 0, cw * 2 - r2, ch * 2), fill=255)
                md.rectangle((0, r2, cw * 2, ch * 2 - r2), fill=255)
                for px, py in ((0, 0), (cw * 2 - 2 * r2, 0), (0, ch * 2 - 2 * r2), (cw * 2 - 2 * r2, ch * 2 - 2 * r2)):
                    md.ellipse((px, py, px + 2 * r2, py + 2 * r2), fill=255)
            mask = mask.resize((cw, ch), Image.BILINEAR)

            if hasattr(ImageDraw.Draw(frosted), "rounded_rectangle"):
                sheen = Image.new("RGBA", (cw, ch), (255, 255, 255, 0))
                sd = ImageDraw.Draw(sheen)
                sd.rounded_rectangle((1, 1, cw - 2, ch - 2), radius=card_r, outline=(190, 220, 255, 34), width=2)
                frosted = Image.alpha_composite(frosted, sheen)

            bg_img.paste(frosted, (cx1, cy1), mask)
            return ImageTk.PhotoImage(bg_img.convert("RGB"))
        except Exception:
            return None

    # ── Full-Window Blurred Drag & Drop Overlay ──────────────────────────────
    def _register_dnd(self):
        if not HAS_DND:
            return
        targets = (
            self.root, self.outer, self.drop,
            self.t_top, self.t_out, self.t_bot,
            self.drag_overlay,
        )
        for w in targets:
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<DropEnter>>", self._on_drop_enter)
                w.dnd_bind("<<DropPosition>>", self._on_drop_pos)
                w.dnd_bind("<<DropLeave>>", self._on_drop_leave)
                w.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass

    def _cancel_overlay_hide(self):
        if self._overlay_hide_job:
            try:
                self.root.after_cancel(self._overlay_hide_job)
            except tk.TclError:
                pass
            self._overlay_hide_job = None

    def _cancel_overlay_anim(self):
        if self._overlay_anim_job:
            try:
                self.root.after_cancel(self._overlay_anim_job)
            except tk.TclError:
                pass
            self._overlay_anim_job = None

    def _show_drag_overlay(self):
        if self._drag_active or not self._revealed:
            return
        if self.explorer.active:
            self.explorer.close()
        self._drag_active = True
        self._drop_hover = False
        self.scroll_hud.place_forget()
        self._draw_drop()

        c = self.drag_overlay
        ow = self.outer.winfo_width()
        oh = self.outer.winfo_height()
        if ow < 120 or oh < 120:
            self._drag_active = False
            return

        cw = min(max(460, int(ow * 0.44)), 640)
        ch = min(max(300, int(oh * 0.43)), 400)
        cx1, cy1 = (ow - cw) // 2, (oh - ch) // 2
        cx2, cy2 = cx1 + cw, cy1 + ch
        card_r = 26

        self._overlay_photo = self._build_blurred_overlay_image(ow, oh, cx1, cy1, cx2, cy2, card_r)

        c.delete("all")
        if self._overlay_photo is not None:
            c.create_image(0, 0, image=self._overlay_photo, anchor="nw")
        else:
            c.configure(bg="#060810")
            step = max(28, int(max(ow, oh) / 48))
            for gx in range(step // 2, ow, step):
                for gy in range(step // 2, oh, step):
                    c.create_oval(gx - 1, gy - 1, gx + 1, gy + 1, fill="#151d30", outline="")
            for pad, col in ((26, "#0d1324"), (14, "#131c33")):
                halo = rounded_rect_pts(cx1 - pad, cy1 - pad, cx2 + pad, cy2 + pad, card_r + pad)
                c.create_polygon(halo, fill=col, outline="")
            card_pts = rounded_rect_pts(cx1, cy1, cx2, cy2, card_r)
            c.create_polygon(card_pts, fill="#111728", outline="")

        halo_pts = rounded_rect_pts(cx1 - 9, cy1 - 9, cx2 + 9, cy2 + 9, card_r + 9)
        c.create_line(*halo_pts, fill="#243456", width=1.2)

        border_pts = rounded_rect_pts(cx1, cy1, cx2, cy2, card_r, segs=14)
        c.create_line(*border_pts, fill="#1d3652", width=1.5)
        self._overlay_dot_offset = 0
        self._overlay_dot_id = c.create_line(
            *border_pts, fill=C["cyan"], width=3.2,
            dash=(2, 12), capstyle="round", joinstyle="round",
        )

        mx, my = (cx1 + cx2) // 2, (cy1 + cy2) // 2
        iw, ih = 86, 86
        ix1, iy1 = mx - iw // 2, my - 104
        ix2, iy2 = mx + iw // 2, iy1 + ih
        well_pts = rounded_rect_pts(ix1, iy1, ix2, iy2, 22)
        c.create_polygon(well_pts, fill="#0e2438", outline="")
        c.create_line(*well_pts, fill=C["cyan_bd"], width=1.8)

        fcx, fcy = mx, iy1 + ih // 2 + 5
        fpts = [
            fcx - 21, fcy - 14,
            fcx - 7,  fcy - 14,
            fcx - 2,  fcy - 8,
            fcx + 21, fcy - 8,
            fcx + 21, fcy + 16,
            fcx - 21, fcy + 16,
        ]
        c.create_polygon(fpts, fill="#142d46", outline=C["cyan"], width=2.1, joinstyle="round")
        c.create_line(fcx, fcy - 22, fcx, fcy + 5, fill="#e0f2fe", width=2.6, capstyle="round")
        c.create_line(fcx - 8, fcy - 3, fcx, fcy + 6, fcx + 8, fcy - 3,
                      fill="#e0f2fe", width=2.6, capstyle="round", joinstyle="round")

        c.create_text(mx, my + 16, text="Drop your project folder", font=self.f_ov_title, fill="#f3f6ff")
        sub = (
            "Release anywhere on this window to load & extract"
            if not self.project_path
            else "Release anywhere to replace the current project"
        )
        c.create_text(mx, my + 48, text=sub, font=self.f_ov_sub, fill="#a9b8d4")

        if self.project_path:
            pill_txt = f"Current:  {self.project_path.name}  ·  {self.detected}"
            pw = min(cw - 70, self.f_b_obj.measure(pill_txt) + 28)
            p_pts = rounded_rect_pts(mx - pw // 2, my + 78, mx + pw // 2, my + 108, 13)
            c.create_polygon(p_pts, fill=C["accent_bg"], outline="")
            c.create_line(*p_pts, fill=C["accent_bd"], width=1.2)
            c.create_text(mx, my + 93, text=pill_txt, font=self.f_b, fill=blend(C["text"], C["accent_hi"], 0.35))
        else:
            pills = ("Auto-detects stack", "Skips binaries & secrets", "Live preview")
            gap = 10
            widths = [self.f_s_obj.measure(p) + 22 for p in pills]
            total_w = sum(widths) + gap * (len(pills) - 1)
            px = mx - total_w // 2
            for text, pw in zip(pills, widths):
                p_pts = rounded_rect_pts(px, my + 80, px + pw, my + 107, 12)
                c.create_polygon(p_pts, fill="#111a2d", outline="")
                c.create_line(*p_pts, fill="#243456", width=1.1)
                c.create_text(px + pw // 2, my + 93.5, text=text, font=self.f_s, fill="#9cb0cf")
                px += pw + gap

        c.create_text(mx, cy2 + 28, text="Press Esc to cancel", font=self.f_s, fill="#7c8aa6")

        c.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        c.lift()
        self._animate_overlay_dots()

    def _animate_overlay_dots(self):
        if not self._drag_active or not self._overlay_dot_id:
            return
        self._overlay_dot_offset = (self._overlay_dot_offset + 1) % 14
        try:
            self.drag_overlay.itemconfigure(
                self._overlay_dot_id, dashoffset=self._overlay_dot_offset,
            )
        except tk.TclError:
            return
        self._overlay_anim_job = self.root.after(55, self._animate_overlay_dots)

    def _hide_drag_overlay(self):
        self._cancel_overlay_hide()
        self._cancel_overlay_anim()
        if not self._drag_active:
            return
        self._drag_active = False
        self._overlay_dot_id = None
        self.drag_overlay.place_forget()
        self._overlay_photo = None

    def _on_drop_enter(self, e):
        self._cancel_overlay_hide()
        if not self._drag_active:
            self._show_drag_overlay()
        return getattr(e, "action", "copy") or "copy"

    def _on_drop_pos(self, e):
        self._cancel_overlay_hide()
        if not self._drag_active:
            self._show_drag_overlay()
        return getattr(e, "action", "copy") or "copy"

    def _on_drop_leave(self, e):
        self._cancel_overlay_hide()
        self._overlay_hide_job = self.root.after(120, self._hide_drag_overlay)
        return getattr(e, "action", "copy") or "copy"

    def _on_drop(self, e):
        self._hide_drag_overlay()
        try:
            paths = self.root.tk.splitlist(e.data)
        except tk.TclError:
            paths = [e.data]
        if paths:
            p = str(paths[0]).strip()
            if os.path.isfile(p):
                p = os.path.dirname(p)
            if os.path.isdir(p):
                self.load_project(p)
            else:
                self.toast("That isn't a folder", C["danger"])
        self._draw_drop()
        return getattr(e, "action", "copy") or "copy"

    # ── Drop Zone Vector Card (in workspace) ─────────────────────────────────
    def _round_rect(self, c, x1, y1, x2, y2, r, **kw):
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return c.create_polygon(pts, smooth=True, **kw)

    def _draw_folder_icon(self, c, cx, cy, scale=1.0, fill=None, edge=None):
        fill = fill or C["accent_bg"]
        edge = edge or C["accent_hi"]
        s = scale
        pts = [
            cx - 18 * s, cy - 11 * s,
            cx - 6 * s,  cy - 11 * s,
            cx - 2 * s,  cy - 6 * s,
            cx + 18 * s, cy - 6 * s,
            cx + 18 * s, cy + 13 * s,
            cx - 18 * s, cy + 13 * s,
        ]
        c.create_polygon(pts, fill=fill, outline=edge, width=1.6)
        c.create_line(cx - 17 * s, cy - 2 * s, cx + 17 * s, cy - 2 * s, fill=edge, width=1)

    def _set_drop_hover(self, state):
        if self._drop_hover != state:
            self._drop_hover = state
            self._draw_drop()

    def _draw_drop(self):
        c = self.drop
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 60 or h < 40:
            return
        hover = self._drop_hover
        if self.project_path:
            edge = C["cyan"] if hover else C["border2"]
            fill = blend(C["surface"], C["cyan"], 0.06) if hover else C["surface"]
            self._round_rect(c, 2, 2, w - 2, h - 2, 12, fill=fill, outline=edge, width=1.5)
            self._round_rect(c, 16, h // 2 - 22, 60, h // 2 + 22, 10, fill=C["accent_bg"], outline=C["accent_bd"], width=1)
            self._draw_folder_icon(c, 38, h // 2, scale=0.68, fill=C["accent_bg"], edge=C["accent_hi"])

            rx = w - 18
            badge_txt = f"●  {self.detected}"
            bw = self.f_b_obj.measure(badge_txt) + 20
            self._round_rect(c, rx - bw, h // 2 - 21, rx, h // 2 + 2, 9, fill=C["success_bg"], outline=C["success_bd"], width=1)
            c.create_text(rx - bw // 2, h // 2 - 9, text=badge_txt, font=self.f_b, fill=C["success"])
            hint = "Click to browse or drop folder anywhere" if HAS_DND else "Click to browse folder"
            c.create_text(rx, h // 2 + 15, text=hint, anchor="e", font=self.f_s, fill=C["cyan"] if hover else C["dim"])

            max_path_px = max(140, rx - max(bw, 200) - 92)
            p_txt = str(self.project_path)
            while len(p_txt) > 12 and self.f_mono_obj.measure(p_txt) > max_path_px:
                p_txt = "…" + p_txt[4:]
            c.create_text(74, h // 2 - 11, text=self.project_path.name, anchor="w", font=self.f_big, fill=C["text"])
            c.create_text(74, h // 2 + 12, text=p_txt, anchor="w", font=self.f_code_s, fill=C["muted"])
        else:
            edge = C["cyan"] if hover else C["border2"]
            fill = blend(C["surface"], C["accent"], 0.08) if hover else C["surface"]
            self._round_rect(c, 3, 3, w - 3, h - 3, 14, fill=fill, outline=edge, width=1.6, dash=(6, 5))
            self._round_rect(c, w // 2 - 24, h // 2 - 44, w // 2 + 24, h // 2 + 2, 12,
                             fill=C["cyan_bg"] if hover else C["accent_bg"],
                             outline=C["cyan_bd"] if hover else C["accent_bd"], width=1)
            self._draw_folder_icon(c, w // 2, h // 2 - 21, scale=0.72,
                                   fill=C["cyan_bg"] if hover else C["accent_bg"],
                                   edge=C["cyan"] if hover else C["accent_hi"])
            c.create_text(w // 2, h // 2 + 20, text="Drop your project folder anywhere",
                          font=self.f_big, fill=C["cyan"] if hover else C["text"])
            sub = "or click here to browse" if HAS_DND else "click here to browse  ·  pip install tkinterdnd2 pillow for drag & drop + blur"
            c.create_text(w // 2, h // 2 + 43, text=sub, font=self.f_s, fill=C["muted"])

    # ── Project Lifecycle ────────────────────────────────────────────────────
    def browse(self):
        if self._drag_active or not self._revealed:
            return
        pre = None
        if self.project_path and self.project_path.is_dir():
            start_dir = self.project_path.parent
            pre = self.project_path
        elif self._last_browse_dir and self._last_browse_dir.is_dir():
            start_dir = self._last_browse_dir
        else:
            places = list_quick_places()
            start_dir = next((p for lbl, p in places if lbl in ("Projects", "Code", "Developer")), Path.home())

        def on_chosen(chosen: Path):
            self._last_browse_dir = chosen.parent if chosen.parent != chosen else chosen
            self.load_project(chosen)

        self.explorer.open(start_dir, preselect=pre, on_select=on_chosen)

    def load_project(self, path):
        self.project_path = Path(path).resolve()
        self._last_browse_dir = self.project_path.parent
        self.cache = {}
        self.muted_files.clear()
        self.detected = detect_project_type(self.project_path)
        self._update_titlebar_project()
        self.start_scan()

    def refresh(self):
        if self.project_path:
            self.cache = {}
            self.start_scan()

    def clear_project(self):
        self.project_path = None
        self.scan_files, self.candidates, self.visible = [], [], []
        self.ext_counts = {}
        self.out_markers = []
        self.muted_files.clear()
        self.gen += 1
        self.scan_gen += 1
        self.cache = {}
        self.t_out.delete("1.0", "end")
        self.t_out_vs.set_markers([])
        self.scroll_hud.place_forget()
        self.drop.configure(height=DROP_H_EMPTY)
        self._draw_drop()
        self._update_titlebar_project()
        self._refresh_ext_view()
        self._render_files_list()
        self.update_counts()
        self._set_status("Drop a project folder to begin", C["muted"], C["dim"])

    def rescan_keep(self):
        if self.project_path:
            self.start_scan()

    def start_scan(self):
        self.scan_gen += 1
        gen = self.scan_gen
        root = str(self.project_path)
        patterns = parse_list(self.ex_dirs.get("1.0", "end"))
        if int(self.drop.cget("height")) != DROP_H_LOADED:
            self.drop.configure(height=DROP_H_LOADED)
        self._draw_drop()
        self._set_status("Scanning project…", C["cyan"], C["cyan"])

        def work():
            try:
                self.q.put(("scan", gen, scan_project(root, patterns)))
            except Exception as ex:
                self.q.put(("scan_err", gen, str(ex)))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, gen, payload = self.q.get_nowait()
                if kind == "scan" and gen == self.scan_gen:
                    self.scan_files = payload
                    self._compute_ext_counts()
                    self._refresh_ext_view()
                    if self._waiting_reveal and self.splash:
                        self.splash.set_status("Extracting files…")
                    self.generate()
                elif kind == "scan_err" and gen == self.scan_gen:
                    self._set_status(f"Error: {payload}", C["danger"], C["danger"])
                    if self._waiting_reveal:
                        self._reveal_window()
                elif kind == "out" and gen == self.gen:
                    self._on_output(payload)
        except queue.Empty:
            pass
        try:
            if self.root.winfo_exists():
                self.root.after(30, self._poll)
        except tk.TclError:
            pass

    # ── Filtering & Output Generation ────────────────────────────────────────
    def compute_visible(self):
        exts = tuple(sorted(e for e, on in self.extensions.items() if on))
        names = {n.lower() for n in parse_list(self.inc_files.get("1.0", "end"))}
        ex_files = parse_list(self.ex_files.get("1.0", "end"))
        skip_tests = self.v_skip_tests.get()
        raw_kb = self.max_kb.get().strip()
        try:
            max_kb = max(0, int(raw_kb or 0))
            self.max_kb.configure(highlightbackground=C["border"])
        except ValueError:
            max_kb = 0
            self.max_kb.configure(highlightbackground=C["danger"])

        candidates = []
        for f in self.scan_files:
            n = f.name
            if file_excluded(n, ex_files):
                continue
            if not ((exts and n.endswith(exts)) or n in names):
                continue
            if skip_tests and is_test_file(n):
                continue
            if max_kb and f.size > max_kb * 1024:
                continue
            candidates.append(f)

        self.candidates = candidates
        self.visible = [f for f in candidates if f.rel not in self.muted_files]
        return self.visible

    def debounce(self, name, ms, fn):
        if name in self._deb:
            self.root.after_cancel(self._deb[name])
        self._deb[name] = self.root.after(ms, fn)

    def schedule_generate(self):
        self.debounce("gen", 130, self.generate)

    def generate(self):
        if not self.project_path:
            return
        selected = self.compute_visible()
        self._render_files_list()
        self._paint_tabs()
        self.gen += 1
        gen = self.gen
        label = "Project" if self.detected == "Generic" else self.detected
        opts = dict(
            sizes=self.v_sizes.get(), tree=self.v_tree.get(),
            header=self.v_header.get(), label=label,
        )
        root = self.project_path
        cache_ref = self.cache
        self._set_status("Extracting files…", C["cyan"], C["cyan"])

        def work():
            try:
                self.q.put(("out", gen, build_output(root, selected, opts, cache_ref)))
            except Exception as ex:
                self.q.put(("out", gen, (
                    f"[Error: {ex}]\n",
                    dict(files=0, bytes=0, lines=0, tokens=0, skipped=0),
                )))

        threading.Thread(target=work, daemon=True).start()

    def _on_output(self, payload):
        text, st = payload
        self.t_out.delete("1.0", "end")
        self.t_out.insert("1.0", text)
        self._highlight_output(text)
        self.out_markers = self._collect_output_markers(text)
        self.t_out_vs.set_markers([r for r, _ in self.out_markers])
        self.t_out.yview_moveto(0)
        if st["files"]:
            msg = f"{st['files']} files  ·  {fmt_size(st['bytes'])}  ·  {st['lines']:,} lines"
            if st["skipped"]:
                msg += f"  ·  {st['skipped']} binary skipped"
            self._set_status(msg, C["success"], C["success"])
        else:
            self._set_status("No matching files — enable more extensions in the sidebar", C["muted"], C["warn"])
        self.update_counts()
        if self._waiting_reveal:
            self._reveal_window()

    # ── Counts, Clipboard & Save ─────────────────────────────────────────────
    def _prompt(self, t):
        return "" if getattr(t, "_ph_on", False) else t.get("1.0", "end-1c").strip("\n")

    def update_counts(self):
        top = self._prompt(self.t_top)
        out = self.t_out.get("1.0", "end-1c")
        bot = self._prompt(self.t_bot)
        tok = lambda s: len(s) // 4
        self.t_top._cnt.configure(text=f"≈ {fmt_num(tok(top))} tok")
        self.t_bot._cnt.configure(text=f"≈ {fmt_num(tok(bot))} tok")
        self.out_cnt.configure(
            text=f"≈ {fmt_num(tok(out))} tok   ·   total ≈ {fmt_num(tok(top) + tok(out) + tok(bot))} tok",
        )

    def get_all_text(self):
        parts = [
            self._prompt(self.t_top),
            self.t_out.get("1.0", "end-1c").strip("\n"),
            self._prompt(self.t_bot),
        ]
        return "\n\n".join(p for p in parts if p.strip()) + "\n"

    def _clip(self, text, msg):
        if not text.strip():
            self.toast("Nothing to copy yet", C["danger"])
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        self.toast(msg, C["success"])

    def copy_output(self):
        self._clip(self.t_out.get("1.0", "end-1c"), "Output copied to clipboard")

    def copy_all(self):
        self._clip(self.get_all_text(), "Prompt + code + prompt copied")

    def save_file(self):
        text = self.get_all_text()
        if not text.strip():
            self.toast("Nothing to save yet", C["danger"])
            return
        name = f"{self.project_path.name if self.project_path else 'project'}-code.txt"
        path = filedialog.asksaveasfilename(
            parent=self.root, defaultextension=".txt", initialfile=name,
            filetypes=[("Text", "*.txt"), ("Markdown", "*.md"), ("All", "*.*")],
        )
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                self.toast("Saved successfully", C["success"])
            except OSError as e:
                messagebox.showerror("Save failed", str(e), parent=self.root)

    def toast(self, msg, color=None):
        if self._toast_after:
            self.root.after_cancel(self._toast_after)
        col = color or C["success"]
        self.toast_bar.configure(bg=col)
        self.toast_lbl.configure(text=msg, fg=C["text"])
        self.toast_frame.place(relx=1.0, rely=1.0, x=-22, y=-66, anchor="se")
        self.toast_frame.lift()
        self._toast_after = self.root.after(2000, self.toast_frame.place_forget)

    # ── Run ──────────────────────────────────────────────────────────────────
    def run(self):
        startup_path = sys.argv[1] if (len(sys.argv) > 1 and os.path.isdir(sys.argv[1])) else None
        self._prepare_and_show(startup_path)
        self.root.mainloop()


if __name__ == "__main__":
    App().run()