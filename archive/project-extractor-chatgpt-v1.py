#!/usr/bin/env python3
"""
Project Extractor Studio
A Tkinter desktop app for collecting source/configuration files from a project.

Optional drag-and-drop support:
    pip install tkinterdnd2

Run:
    python project_extractor_studio.py
"""

from __future__ import annotations

import fnmatch
import os
import queue
import re
import threading
from collections import Counter
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


APP_TITLE = "Project Extractor Studio"

# Broad defaults for mixed-language projects. Users can toggle every badge.
DEFAULT_EXTENSIONS = [
    ".py", ".pyw", ".pyi", ".js", ".jsx", ".mjs", ".cjs",
    ".ts", ".tsx", ".mts", ".cts", ".php", ".blade.php",
    ".java", ".kt", ".kts", ".go", ".rs", ".c", ".h", ".cpp",
    ".hpp", ".cs", ".fs", ".rb", ".erb", ".swift", ".m", ".mm",
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".vue",
    ".svelte", ".astro", ".sql", ".graphql", ".gql", ".prisma",
    ".json", ".jsonc", ".xml", ".yaml", ".yml", ".toml", ".ini",
    ".cfg", ".conf", ".properties", ".env.example", ".md", ".mdx",
    ".rst", ".txt", ".sh", ".bash", ".zsh", ".ps1", ".bat",
    ".cmd", ".dockerfile", ".tf", ".hcl", ".proto", ".ipynb",
]

# These exact filenames are useful even though they may not have a conventional
# extension. Actual secret files (for example ".env") are deliberately omitted.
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

DEFAULT_EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", ".idea", ".vscode", ".next", ".nuxt",
    ".output", ".turbo", ".vercel", ".netlify", ".cache",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".venv", "venv", "virtualenv", "env",
    "node_modules", "vendor", "dist", "build", "coverage",
    ".nyc_output", "htmlcov", "target", "bin", "obj",
    "logs", "log", "tmp", "temp", ".gradle", ".terraform",
}

# Files which are almost never useful in a code prompt, or may contain secrets.
DEFAULT_EXCLUDED_FILES = {
    ".env", ".env.local", ".env.production", ".env.development",
    ".env.test", ".env.staging", ".env.production.local",
    "id_rsa", "id_ed25519", "known_hosts",
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "composer.lock", ".DS_Store", "thumbs.db",
}

BG = "#10141d"
PANEL = "#171e2a"
PANEL_ALT = "#1d2634"
INPUT_BG = "#0e141e"
BORDER = "#2b3748"
TEXT = "#e8edf5"
MUTED = "#8d9aab"
ACCENT = "#4da3ff"
ACCENT_HOVER = "#70b5ff"
GREEN = "#26c281"
RED = "#f07178"
CHIP_ON = "#173b35"
CHIP_OFF = "#242d3a"


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} GB"


def read_text_file(path: Path, max_file_mb: int = 5) -> str:
    """Read text safely, trying common encodings and skipping binary data."""
    try:
        if path.stat().st_size > max_file_mb * 1024 * 1024:
            return f"[Skipped: file is larger than {max_file_mb} MB]"
        raw = path.read_bytes()
    except Exception as exc:
        return f"[Error reading file: {exc}]"

    if b"\x00" in raw[:8192]:
        return "[Skipped: appears to be a binary file]"

    for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return "[Could not decode file content]"


def detect_project_type(root: Path) -> str:
    """Lightweight framework hints; extraction itself remains framework-agnostic."""
    package = root / "package.json"
    if package.is_file():
        try:
            import json
            data = json.loads(package.read_text(encoding="utf-8"))
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            if "next" in deps:
                return "Next.js"
            if "@nestjs/core" in deps:
                return "NestJS"
        except Exception:
            pass

    composer = root / "composer.json"
    if (root / "artisan").exists() and composer.is_file():
        try:
            import json
            data = json.loads(composer.read_text(encoding="utf-8"))
            if "laravel/framework" in data.get("require", {}):
                return "Laravel"
        except Exception:
            pass

    if (root / "manage.py").exists():
        return "Python / Django"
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
    return "Generic project"


def parse_drop_path(data: str) -> str:
    """Parse TkDND's brace-quoted paths, including paths containing spaces."""
    if not data:
        return ""
    if data.startswith("{") and data.endswith("}"):
        return data[1:-1]
    # Tcl list parsing handles multiple dropped items and quoted paths.
    try:
        parts = tk.Tcl().splitlist(data)
        return str(parts[0]) if parts else data
    except Exception:
        return data.strip("{}")


class ProjectExtractor:
    def __init__(self, root: Path, extensions: set[str], filenames: set[str],
                 excluded_dirs: set[str], excluded_files: set[str],
                 show_sizes: bool):
        self.root = root.resolve()
        self.extensions = {e.lower() for e in extensions}
        self.filenames = {n.lower() for n in filenames}
        self.excluded_dirs = excluded_dirs
        self.excluded_files = {n.lower() for n in excluded_files}
        self.show_sizes = show_sizes

    def _directory_allowed(self, path: Path) -> bool:
        name = path.name.lower()
        return name not in self.excluded_dirs and not any(
            fnmatch.fnmatch(name, pattern.lower())
            for pattern in self.excluded_dirs if "*" in pattern
        )

    def _file_allowed(self, path: Path) -> bool:
        name = path.name.lower()
        if name in self.excluded_files:
            return False
        if name.endswith((".pyc", ".pyo", ".pyd")):
            return False
        # Compound extensions must be checked before normal suffixes.
        all_suffixes = "".join(path.suffixes).lower()
        if any(all_suffixes.endswith(ext) for ext in self.extensions):
            return True
        if path.suffix.lower() in self.extensions:
            return True
        return name in self.filenames

    def collect(self):
        collected = []
        errors = []
        for current, dirs, files in os.walk(self.root, topdown=True, followlinks=False):
            current_path = Path(current)
            dirs[:] = sorted(
                d for d in dirs
                if self._directory_allowed(current_path / d)
                and not (current_path / d).is_symlink()
            )
            for filename in sorted(files):
                path = current_path / filename
                if path.is_symlink() or not self._file_allowed(path):
                    continue
                try:
                    stat = path.stat()
                    relative = path.relative_to(self.root).as_posix()
                    content = read_text_file(path)
                    collected.append({
                        "path": relative,
                        "content": content,
                        "size": stat.st_size,
                    })
                except Exception as exc:
                    errors.append(f"{path}: {exc}")

        # Natural-ish folder grouping: root files first, then lexical paths.
        collected.sort(key=lambda item: (
            0 if "/" not in item["path"] else 1,
            item["path"].split("/")[0] if "/" in item["path"] else "",
            item["path"].count("/"),
            item["path"].lower(),
        ))
        return collected, errors

    def render(self, files):
        total_bytes = sum(item["size"] for item in files)
        project_type = detect_project_type(self.root)
        lines = [
            f"{project_type} — Project Code Extraction",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Project: {self.root}",
            f"Files: {len(files)} | Total size: {human_size(total_bytes)} ({total_bytes:,} bytes)",
            "=" * 88,
            "",
        ]
        for item in files:
            size_suffix = f" ({human_size(item['size'])})" if self.show_sizes else ""
            lines.append(f"### {item['path']}{size_suffix}")
            lines.append("")
            lines.append("```")
            lines.append(item["content"].rstrip("\n"))
            lines.extend(["```", "", ""])
        return "\n".join(lines), total_bytes, project_type


class ExtractorApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1180x900")
        self.root.minsize(850, 680)
        self.root.configure(bg=BG)

        self.project_path = None
        self.extracted_text = ""
        self.file_records = []
        self.worker_queue = queue.Queue()
        self.show_sizes = tk.BooleanVar(value=True)
        self.extensions = {ext: True for ext in DEFAULT_EXTENSIONS}
        self.extension_buttons = {}
        self.status_var = tk.StringVar(value="Ready — choose or drop a project folder")
        self.project_var = tk.StringVar(value="No project selected")
        self.file_count_var = tk.StringVar(value="0 files")
        self.size_var = tk.StringVar(value="0 B")
        self.type_var = tk.StringVar(value="Project type: —")

        self._setup_style()
        self._build_ui()
        self._setup_drag_drop()
        self.root.after(120, self._poll_queue)

    def _setup_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Panel.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=BG, foreground=TEXT,
                        font=("Segoe UI Semibold", 19))
        style.configure("Section.TLabel", background=PANEL, foreground=TEXT,
                        font=("Segoe UI Semibold", 11))
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 10),
                        padding=(14, 8), background=ACCENT, foreground="#07111f")
        style.map("Accent.TButton", background=[("active", ACCENT_HOVER)])
        style.configure("Dark.TButton", font=("Segoe UI", 9), padding=(10, 7),
                        background=PANEL_ALT, foreground=TEXT)
        style.map("Dark.TButton", background=[("active", "#2a394d")])
        style.configure("TCheckbutton", background=PANEL, foreground=TEXT)
        style.map("TCheckbutton", background=[("active", PANEL)])

    def _build_ui(self):
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True, padx=22, pady=18)

        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x", pady=(0, 14))
        title_area = tk.Frame(header, bg=BG)
        title_area.pack(side="left", fill="x", expand=True)
        tk.Label(title_area, text="Project Extractor Studio", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 21)).pack(anchor="w")
        tk.Label(title_area, text="Collect project source files into one clean, prompt-ready document",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 0))
        ttk.Button(header, text="Open folder", style="Dark.TButton",
                   command=self.choose_folder).pack(side="right", padx=(8, 0))
        ttk.Button(header, text="Clear", style="Dark.TButton",
                   command=self.clear_all).pack(side="right")

        # Top prompt editor
        self.top_prompt = self._text_panel(
            outer, "PROMPT BEFORE PROJECT", "Write instructions or context to prepend…", height=5
        )

        # Project drop zone / summary
        self.drop_panel = tk.Frame(outer, bg=PANEL, highlightbackground=BORDER,
                                   highlightthickness=1, padx=16, pady=13)
        self.drop_panel.pack(fill="x", pady=(12, 10))
        self.drop_inner = tk.Frame(self.drop_panel, bg=PANEL)
        self.drop_inner.pack(fill="x")
        tk.Label(self.drop_inner, text="＋", bg=PANEL, fg=ACCENT,
                 font=("Segoe UI Light", 27)).pack(side="left", padx=(3, 13))
        info = tk.Frame(self.drop_inner, bg=PANEL)
        info.pack(side="left", fill="x", expand=True)
        tk.Label(info, text="Drop a project folder here", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 12)).pack(anchor="w")
        tk.Label(info, text="Or click Browse to select a directory. Subfolders are scanned automatically.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 0))
        ttk.Button(self.drop_inner, text="Browse", style="Accent.TButton",
                   command=self.choose_folder).pack(side="right", padx=(10, 2))
        self.project_label = tk.Label(self.drop_panel, textvariable=self.project_var,
                                      bg=PANEL, fg=ACCENT, font=("Consolas", 9),
                                      anchor="w", justify="left", wraplength=1000)
        self.project_label.pack(fill="x", pady=(12, 0))

        # Extension controls
        self._build_extension_panel(outer)

        # Output heading and actions
        output_header = tk.Frame(outer, bg=BG)
        output_header.pack(fill="x", pady=(12, 6))
        tk.Label(output_header, text="EXTRACTED PROJECT", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 11)).pack(side="left")
        ttk.Checkbutton(output_header, text="Show file sizes", variable=self.show_sizes,
                        command=self._refresh_sizes).pack(side="left", padx=(14, 0))
        ttk.Button(output_header, text="Copy extraction", style="Dark.TButton",
                   command=self.copy_extraction).pack(side="right", padx=(6, 0))
        ttk.Button(output_header, text="Copy all prompts + code", style="Dark.TButton",
                   command=self.copy_combined).pack(side="right", padx=(6, 0))
        ttk.Button(output_header, text="Save output", style="Dark.TButton",
                   command=self.save_output).pack(side="right")

        output_wrap = tk.Frame(outer, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        output_wrap.pack(fill="both", expand=True)
        self.output = self._make_text(output_wrap, height=13, wrap="none")
        self.output.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        yscroll = ttk.Scrollbar(output_wrap, orient="vertical", command=self.output.yview)
        yscroll.pack(side="right", fill="y", padx=(0, 5), pady=7)
        xscroll = ttk.Scrollbar(outer, orient="horizontal", command=self.output.xview)
        xscroll.pack(fill="x")
        self.output.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.output.insert("1.0", "Your extracted project will appear here.\n\n"
                                  "1. Drop a folder or click Browse.\n"
                                  "2. Turn extension badges on or off.\n"
                                  "3. Click Extract project.")

        # Bottom prompt editor
        self.bottom_prompt = self._text_panel(
            outer, "PROMPT AFTER PROJECT", "Write additional instructions to append…", height=4
        )

        # Footer / primary action
        footer = tk.Frame(outer, bg=BG)
        footer.pack(fill="x", pady=(12, 0))
        meta = tk.Frame(footer, bg=BG)
        meta.pack(side="left", fill="x", expand=True)
        tk.Label(meta, textvariable=self.status_var, bg=BG, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w")
        stats = tk.Frame(meta, bg=BG)
        stats.pack(anchor="w", pady=(4, 0))
        tk.Label(stats, textvariable=self.type_var, bg=BG, fg=ACCENT,
                 font=("Segoe UI", 9)).pack(side="left")
        tk.Label(stats, text="  •  ", bg=BG, fg=MUTED).pack(side="left")
        tk.Label(stats, textvariable=self.file_count_var, bg=BG, fg=TEXT,
                 font=("Segoe UI", 9)).pack(side="left")
        tk.Label(stats, text="  •  ", bg=BG, fg=MUTED).pack(side="left")
        tk.Label(stats, textvariable=self.size_var, bg=BG, fg=TEXT,
                 font=("Segoe UI", 9)).pack(side="left")
        self.extract_button = ttk.Button(footer, text="Extract project",
                                         style="Accent.TButton", command=self.extract_project)
        self.extract_button.pack(side="right")

    def _text_panel(self, parent, heading, placeholder, height):
        panel = tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        panel.pack(fill="x", pady=(0, 2))
        bar = tk.Frame(panel, bg=PANEL)
        bar.pack(fill="x", padx=11, pady=(7, 2))
        tk.Label(bar, text=heading, bg=PANEL, fg=MUTED,
                 font=("Segoe UI Semibold", 8)).pack(side="left")
        text = self._make_text(panel, height=height, wrap="word")
        text.pack(fill="x", padx=9, pady=(2, 8))
        text.insert("1.0", "")
        text._placeholder = placeholder
        return text

    def _make_text(self, parent, height, wrap):
        return tk.Text(parent, height=height, bg=INPUT_BG, fg=TEXT, insertbackground=TEXT,
                       selectbackground="#315b83", selectforeground="#ffffff",
                       relief="flat", borderwidth=0, padx=10, pady=8,
                       font=("Consolas", 9), wrap=wrap, undo=True,
                       highlightthickness=0, spacing1=1, spacing3=1)

    def _build_extension_panel(self, parent):
        panel = tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        panel.pack(fill="x", pady=(0, 2))
        top = tk.Frame(panel, bg=PANEL)
        top.pack(fill="x", padx=12, pady=(8, 4))
        tk.Label(top, text="FILE EXTENSIONS", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 9)).pack(side="left")
        ttk.Button(top, text="All on", style="Dark.TButton",
                   command=lambda: self.set_all_extensions(True)).pack(side="right", padx=(5, 0))
        ttk.Button(top, text="All off", style="Dark.TButton",
                   command=lambda: self.set_all_extensions(False)).pack(side="right")
        tk.Label(top, text="Click badges to include or exclude file types",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(side="left", padx=(10, 0))

        holder = tk.Frame(panel, bg=PANEL)
        holder.pack(fill="x", padx=10, pady=(2, 9))
        self.extension_canvas = tk.Canvas(holder, bg=PANEL, height=78,
                                          highlightthickness=0, bd=0)
        self.extension_canvas.pack(side="left", fill="x", expand=True)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.extension_canvas.yview)
        scroll.pack(side="right", fill="y")
        self.extension_canvas.configure(yscrollcommand=scroll.set)
        self.extension_inner = tk.Frame(self.extension_canvas, bg=PANEL)
        self.extension_window = self.extension_canvas.create_window(
            (0, 0), window=self.extension_inner, anchor="nw"
        )
        self.extension_inner.bind("<Configure>", self._update_extension_scroll)
        self.extension_canvas.bind("<Configure>", self._resize_extension_inner)
        self._render_extension_badges()

    def _update_extension_scroll(self, _event=None):
        self.extension_canvas.configure(scrollregion=self.extension_canvas.bbox("all"))

    def _resize_extension_inner(self, event):
        self.extension_canvas.itemconfigure(self.extension_window, width=event.width)

    def _render_extension_badges(self):
        for child in self.extension_inner.winfo_children():
            child.destroy()
        self.extension_buttons.clear()
        for ext in sorted(self.extensions):
            self._add_extension_badge(ext)

    def _add_extension_badge(self, ext):
        enabled = self.extensions[ext]
        button = tk.Button(
            self.extension_inner, text=ext, command=lambda e=ext: self.toggle_extension(e),
            bg=CHIP_ON if enabled else CHIP_OFF,
            fg=GREEN if enabled else MUTED,
            activebackground="#24554b" if enabled else "#344154",
            activeforeground=TEXT, relief="flat", bd=0, padx=8, pady=4,
            font=("Segoe UI", 8), cursor="hand2"
        )
        button.pack(side="left", padx=3, pady=3)
        self.extension_buttons[ext] = button

    def toggle_extension(self, ext):
        self.extensions[ext] = not self.extensions[ext]
        button = self.extension_buttons[ext]
        enabled = self.extensions[ext]
        button.configure(bg=CHIP_ON if enabled else CHIP_OFF,
                         fg=GREEN if enabled else MUTED,
                         activebackground="#24554b" if enabled else "#344154")

    def set_all_extensions(self, enabled):
        for ext in self.extensions:
            self.extensions[ext] = enabled
        self._render_extension_badges()

    def _setup_drag_drop(self):
        try:
            from tkinterdnd2 import DND_FILES
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_drop)
            self.drop_panel.drop_target_register(DND_FILES)
            self.drop_panel.dnd_bind("<<Drop>>", self._on_drop)
            self.drop_inner.drop_target_register(DND_FILES)
            self.drop_inner.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            # Folder browsing still works without tkinterdnd2.
            pass

    def _on_drop(self, event):
        path_text = parse_drop_path(event.data)
        path = Path(path_text).expanduser()
        if path.is_file():
            path = path.parent
        if path.is_dir():
            self.set_project(path)
        else:
            messagebox.showwarning("Invalid folder", "Please drop a project directory.")

    def choose_folder(self):
        selected = filedialog.askdirectory(title="Select project directory")
        if selected:
            self.set_project(Path(selected))

    def set_project(self, path: Path):
        self.project_path = path.resolve()
        self.project_var.set(str(self.project_path))
        self.status_var.set("Project selected — ready to extract")
        self.extracted_text = ""
        self.file_records = []
        self.file_count_var.set("Not extracted")
        self.size_var.set("—")
        self.type_var.set(f"Project type: {detect_project_type(self.project_path)}")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", "Folder selected. Configure extensions, then click Extract project.")

    def extract_project(self):
        if not self.project_path or not self.project_path.is_dir():
            messagebox.showinfo("Select a project", "Choose or drop a project directory first.")
            return
        enabled = {ext for ext, active in self.extensions.items() if active}
        if not enabled and not any(name.lower() in DEFAULT_FILENAMES for name in DEFAULT_FILENAMES):
            messagebox.showwarning("No file types selected", "Enable at least one extension.")
            return

        self.extract_button.configure(state="disabled")
        self.status_var.set("Scanning project…")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", "Scanning files. Large projects may take a moment…")

        # Snapshot options before starting the worker.
        options = (
            self.project_path, enabled, set(DEFAULT_FILENAMES),
            set(DEFAULT_EXCLUDED_DIRS), set(DEFAULT_EXCLUDED_FILES), self.show_sizes.get()
        )

        def work():
            try:
                extractor = ProjectExtractor(*options)
                files, errors = extractor.collect()
                rendered, total_bytes, project_type = extractor.render(files)
                self.worker_queue.put(("success", files, errors, rendered, total_bytes, project_type))
            except Exception as exc:
                self.worker_queue.put(("error", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _poll_queue(self):
        try:
            while True:
                result = self.worker_queue.get_nowait()
                if result[0] == "error":
                    self.extract_button.configure(state="normal")
                    self.status_var.set("Extraction failed")
                    messagebox.showerror("Extraction error", result[1])
                    continue
                _, files, errors, rendered, total_bytes, project_type = result
                self.file_records = files
                self.extracted_text = rendered
                self.output.delete("1.0", "end")
                self.output.insert("1.0", rendered)
                self.extract_button.configure(state="normal")
                self.file_count_var.set(f"{len(files)} files")
                self.size_var.set(human_size(total_bytes))
                self.type_var.set(f"Project type: {project_type}")
                if files:
                    status = f"Extraction complete — {len(files)} files collected"
                else:
                    status = "No matching text files found — enable more extensions"
                if errors:
                    status += f" | {len(errors)} file(s) skipped due to errors"
                self.status_var.set(status)
        except queue.Empty:
            pass
        self.root.after(120, self._poll_queue)

    def _refresh_sizes(self):
        if not self.file_records:
            return
        self.extracted_text = self._render_current()
        self.output.delete("1.0", "end")
        self.output.insert("1.0", self.extracted_text)

    def _render_current(self):
        total_bytes = sum(item["size"] for item in self.file_records)
        project_type = detect_project_type(self.project_path) if self.project_path else "Project"
        lines = [
            f"{project_type} — Project Code Extraction",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Project: {self.project_path}",
            f"Files: {len(self.file_records)} | Total size: {human_size(total_bytes)} ({total_bytes:,} bytes)",
            "=" * 88, "",
        ]
        for item in self.file_records:
            suffix = f" ({human_size(item['size'])})" if self.show_sizes.get() else ""
            lines.extend([f"### {item['path']}{suffix}", "", "```",
                          item["content"].rstrip("\n"), "```", "", ""])
        return "\n".join(lines)

    def _get_text(self, widget):
        return widget.get("1.0", "end-1c").strip()

    def combined_text(self):
        top = self._get_text(self.top_prompt)
        bottom = self._get_text(self.bottom_prompt)
        sections = []
        if top:
            sections.append(top)
        if self.extracted_text.strip():
            sections.append(self.extracted_text.strip())
        if bottom:
            sections.append(bottom)
        return "\n\n".join(sections)

    def copy_extraction(self):
        text = self.output.get("1.0", "end-1c")
        if not text.strip() or not self.file_records:
            messagebox.showinfo("Nothing to copy", "Extract a project first.")
            return
        self._copy(text, "Extraction copied to clipboard")

    def copy_combined(self):
        text = self.combined_text()
        if not text.strip():
            messagebox.showinfo("Nothing to copy", "Add a prompt or extract a project first.")
            return
        self._copy(text, "Prompts and extracted project copied")

    def _copy(self, text, status):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()
        self.status_var.set(status)

    def save_output(self):
        text = self.combined_text()
        if not text.strip():
            messagebox.showinfo("Nothing to save", "Add a prompt or extract a project first.")
            return
        filename = (self.project_path.name if self.project_path else "project") + "-extracted.txt"
        path = filedialog.asksaveasfilename(
            title="Save extracted project",
            initialfile=filename,
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("Markdown files", "*.md"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            Path(path).write_text(text, encoding="utf-8")
            self.status_var.set(f"Saved: {path}")
        except Exception as exc:
            messagebox.showerror("Save failed", str(exc))

    def clear_all(self):
        self.project_path = None
        self.project_var.set("No project selected")
        self.extracted_text = ""
        self.file_records = []
        self.file_count_var.set("0 files")
        self.size_var.set("0 B")
        self.type_var.set("Project type: —")
        self.status_var.set("Ready — choose or drop a project folder")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", "Your extracted project will appear here.")
        self.top_prompt.delete("1.0", "end")
        self.bottom_prompt.delete("1.0", "end")


def main():
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except ImportError:
        root = tk.Tk()
    ExtractorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
