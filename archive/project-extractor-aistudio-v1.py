#!/usr/bin/env python3
"""
Universal Project Code Extractor GUI
Supports Next.js, NestJS, React/Vite, Vue/Nuxt, Laravel, Django, Flask, FastAPI,
Python, Go, Rust, Java, C#/.NET, Ruby, and any generic project directory.
"""

import os
import json
import threading
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# Optional native drag-and-drop support via tkinterdnd2
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except ImportError:
    HAS_DND = False


# ==============================================================================
# Theme & Color Palette (Modern Dark Slate)
# ==============================================================================
COLORS = {
    "bg": "#0B1120",          # Main window background
    "surface": "#111827",     # Secondary panels
    "card": "#1E293B",        # Cards / inputs
    "card_hover": "#263449",  # Drop zone hover
    "border": "#334155",      # Subtle borders
    "text": "#F8FAFC",        # Primary text
    "text_muted": "#94A3B8",  # Muted text
    "text_dim": "#64748B",    # Placeholder / dim text
    "accent": "#38BDF8",      # Sky blue accent
    "primary": "#6366F1",     # Indigo primary action
    "primary_hover": "#4F46E5",
    "success": "#10B981",     # Active badge / success
    "success_bg": "#064E3B",
    "success_border": "#059669",
    "inactive_bg": "#0F172A", # Inactive badge
    "warning": "#F59E0B",
    "danger": "#EF4444",
}

FONT_UI = ("Segoe UI", 10)
FONT_UI_BOLD = ("Segoe UI", 10, "bold")
FONT_TITLE = ("Segoe UI", 14, "bold")
FONT_SMALL = ("Segoe UI", 9)
FONT_MONO = ("Consolas", 10)
FONT_MONO_SMALL = ("Consolas", 9)


# ==============================================================================
# Universal Project Extractor Engine
# ==============================================================================
class UniversalProjectExtractor:
    """Framework-aware, customizable project code extractor."""

    COMPOUND_EXTENSIONS = (
        ".blade.php",
        ".module.css",
        ".module.scss",
        ".module.sass",
        ".spec.ts",
        ".spec.tsx",
        ".spec.js",
        ".test.ts",
        ".test.tsx",
        ".test.js",
        ".d.ts",
        ".env.local",
        ".env.example",
        ".env.development",
        ".env.production",
        ".env.test",
    )

    SPECIAL_FILENAMES = {
        "dockerfile",
        "makefile",
        "procfile",
        "artisan",
        "gemfile",
        "rakefile",
        "requirements.txt",
        "requirements-dev.txt",
        "requirements-test.txt",
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "pipfile",
        "tox.ini",
        "pytest.ini",
        ".dockerignore",
        "manifest.in",
        "go.mod",
        "cargo.toml",
    }

    BASE_EXCLUDE_DIRS = {
        "node_modules", ".git", ".svn", ".hg", ".vscode", ".idea",
        "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
        "venv", "env", ".venv", "virtualenv", "__pypackages__",
        "vendor", "coverage", ".nyc_output", "htmlcov", ".coverage",
        "dist", "build", "out", ".next", ".nuxt", ".svelte-kit",
        ".vercel", ".netlify", "target", "bin", "obj",
        "logs", "tmp", "temp", ".tox", ".eggs", ".ipynb_checkpoints",
    }

    BASE_EXCLUDE_FILES = {
        "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb",
        "composer.lock", "poetry.lock", "pipfile.lock", "cargo.lock", "go.sum",
        ".gitignore", ".ds_store", "thumbs.db", "next-env.d.ts",
    }

    # Presets merged from Next.js, NestJS, Laravel, Python, plus common stacks
    FRAMEWORK_CONFIGS = {
        "nextjs": {
            "label": "Next.js",
            "icon": "⚡",
            "extensions": {
                ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
                ".json", ".css", ".scss", ".module.css", ".module.scss",
                ".html", ".prisma", ".graphql", ".gql", ".sql",
                ".env", ".env.local", ".env.example",
            },
            "exclude_dirs": {".next", "out", "public", "test", "tests"},
            "priority_dirs": ["src", "app", "pages", "components", "lib", "hooks", "prisma"],
        },
        "nestjs": {
            "label": "NestJS",
            "icon": "🐱",
            "extensions": {
                ".ts", ".js", ".json", ".hbs", ".html", ".css", ".scss",
                ".prisma", ".graphql", ".gql", ".sql",
                ".env", ".env.local", ".env.example",
            },
            "exclude_dirs": {"test", "public"},
            "priority_dirs": ["src", "prisma"],
        },
        "laravel": {
            "label": "Laravel",
            "icon": "🔺",
            "extensions": {
                ".php", ".blade.php", ".js", ".ts", ".vue", ".jsx", ".tsx",
                ".json", ".css", ".scss", ".html", ".sql", ".sh",
                ".yml", ".yaml", ".env", ".env.example", "artisan",
            },
            "exclude_dirs": {"storage", "public/build", "public/hot", "bootstrap/cache"},
            "priority_dirs": ["routes", "app", "database", "resources", "config", "tests", "public"],
        },
        "django": {
            "label": "Django",
            "icon": "🎸",
            "extensions": {
                ".py", ".pyw", ".pyi", ".html", ".js", ".css", ".scss",
                ".toml", ".cfg", ".ini", ".yml", ".yaml", ".sql", ".sh",
                ".env", ".env.local", ".env.example", "requirements.txt", "pyproject.toml", "dockerfile",
            },
            "exclude_dirs": {"staticfiles", "static", "media", "migrations", "test", "tests"},
            "priority_dirs": [],
        },
        "flask": {
            "label": "Flask",
            "icon": "🌶️",
            "extensions": {
                ".py", ".pyw", ".pyi", ".html", ".js", ".css", ".scss",
                ".toml", ".cfg", ".ini", ".yml", ".yaml", ".sql", ".sh",
                ".env", ".env.local", ".env.example", "requirements.txt", "pyproject.toml", "dockerfile",
            },
            "exclude_dirs": {"static", "instance", "test", "tests"},
            "priority_dirs": [],
        },
        "fastapi": {
            "label": "FastAPI",
            "icon": "🚀",
            "extensions": {
                ".py", ".pyw", ".pyi", ".toml", ".cfg", ".ini",
                ".yml", ".yaml", ".sql", ".sh", ".json",
                ".env", ".env.local", ".env.example", "requirements.txt", "pyproject.toml", "dockerfile",
            },
            "exclude_dirs": {"test", "tests"},
            "priority_dirs": ["app", "src"],
        },
        "python": {
            "label": "Python",
            "icon": "🐍",
            "extensions": {
                ".py", ".pyw", ".pyi", ".toml", ".cfg", ".ini",
                ".yml", ".yaml", ".sql", ".sh", ".html", ".js",
                ".env", ".env.local", ".env.example",
                "requirements.txt", "pyproject.toml", "setup.py", "makefile", "dockerfile",
            },
            "exclude_dirs": {"test", "tests", "legacy_source"},
            "priority_dirs": ["src", "app"],
        },
        "react": {
            "label": "React / Vite",
            "icon": "⚛️",
            "extensions": {
                ".ts", ".tsx", ".js", ".jsx", ".css", ".scss", ".module.css",
                ".html", ".json", ".svg", ".env", ".env.example",
            },
            "exclude_dirs": {"public", "test", "tests"},
            "priority_dirs": ["src", "components", "pages", "hooks"],
        },
        "vue": {
            "label": "Vue / Nuxt",
            "icon": "💚",
            "extensions": {
                ".vue", ".ts", ".js", ".css", ".scss", ".html", ".json",
                ".env", ".env.example",
            },
            "exclude_dirs": {".nuxt", ".output", "public"},
            "priority_dirs": ["src", "pages", "components", "composables"],
        },
        "go": {
            "label": "Go",
            "icon": "🐹",
            "extensions": {".go", "go.mod", ".sql", ".yml", ".yaml", ".json", ".env.example", "dockerfile", "makefile"},
            "exclude_dirs": set(),
            "priority_dirs": ["cmd", "internal", "pkg", "api"],
        },
        "rust": {
            "label": "Rust",
            "icon": "🦀",
            "extensions": {".rs", ".toml", "cargo.toml", ".sql", ".yml", ".yaml", "dockerfile", "makefile"},
            "exclude_dirs": {"target"},
            "priority_dirs": ["src", "crates"],
        },
        "java": {
            "label": "Java / Kotlin",
            "icon": "☕",
            "extensions": {".java", ".kt", ".kts", ".xml", ".gradle", ".properties", ".yml", ".yaml", ".sql"},
            "exclude_dirs": {".gradle", "target", "build"},
            "priority_dirs": ["src"],
        },
        "dotnet": {
            "label": ".NET / C#",
            "icon": "🔷",
            "extensions": {".cs", ".csproj", ".sln", ".razor", ".cshtml", ".json", ".sql", ".xml"},
            "exclude_dirs": {"bin", "obj"},
            "priority_dirs": [],
        },
        "ruby": {
            "label": "Ruby / Rails",
            "icon": "💎",
            "extensions": {".rb", ".erb", ".rake", ".yml", ".yaml", ".sql", ".js", ".css", ".scss", "gemfile"},
            "exclude_dirs": {"tmp", "log", "storage"},
            "priority_dirs": ["app", "config", "db"],
        },
        "generic": {
            "label": "Generic Project",
            "icon": "📁",
            "extensions": {
                ".py", ".js", ".ts", ".tsx", ".jsx", ".php", ".blade.php", ".vue",
                ".go", ".rs", ".java", ".kt", ".cs", ".rb", ".c", ".cpp", ".h",
                ".html", ".css", ".scss", ".json", ".yml", ".yaml", ".toml", ".sql",
                ".sh", ".md", ".env.example", "dockerfile", "makefile",
            },
            "exclude_dirs": set(),
            "priority_dirs": ["src", "app", "lib"],
        },
    }

    COMMON_BADGES = [
        ".py", ".ts", ".tsx", ".js", ".jsx", ".php", ".blade.php", ".vue", ".svelte",
        ".html", ".css", ".scss", ".json", ".yml", ".yaml", ".toml", ".xml",
        ".sql", ".prisma", ".graphql", ".md", ".txt", ".sh", ".env", ".env.example",
        ".go", ".rs", ".java", ".cs", ".rb", ".spec.ts", "dockerfile", "makefile",
    ]

    BINARY_EXTENSIONS = {
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff",
        ".woff", ".woff2", ".ttf", ".eot", ".otf",
        ".mp3", ".mp4", ".wav", ".avi", ".mov", ".webm",
        ".zip", ".tar", ".gz", ".rar", ".7z",
        ".pdf", ".exe", ".dll", ".so", ".dylib", ".bin", ".pyc", ".pyo", ".pyd",
        ".sqlite", ".sqlite3", ".db", ".class", ".jar",
    }

    def __init__(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        self.project_type = self.detect_project_type()
        self.config = self.FRAMEWORK_CONFIGS.get(self.project_type, self.FRAMEWORK_CONFIGS["generic"])
        self.exclude_dirs = set(self.BASE_EXCLUDE_DIRS) | set(self.config.get("exclude_dirs", set()))
        self.exclude_files = set(self.BASE_EXCLUDE_FILES)
        self.max_file_bytes = 1024 * 1024  # 1 MB safety limit per file

    def detect_project_type(self) -> str:
        """Auto-detect project framework or language."""
        p = self.project_path

        # 1. Laravel
        if (p / "artisan").exists() and (p / "composer.json").exists():
            try:
                data = json.loads((p / "composer.json").read_text(encoding="utf-8"))
                if "laravel/framework" in data.get("require", {}):
                    return "laravel"
            except Exception:
                pass

        # 2. JS/TS ecosystem via package.json
        pkg = p / "package.json"
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text(encoding="utf-8"))
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                if "next" in deps:
                    return "nextjs"
                if "@nestjs/core" in deps:
                    return "nestjs"
                if "nuxt" in deps:
                    return "vue"
                if "vue" in deps:
                    return "vue"
                if "react" in deps or "vite" in deps:
                    return "react"
            except Exception:
                pass

        if any((p / f).exists() for f in ("next.config.js", "next.config.ts", "next.config.mjs")):
            return "nextjs"
        if (p / "nest-cli.json").exists():
            return "nestjs"

        # 3. Python frameworks
        if (p / "manage.py").exists():
            try:
                if "django" in (p / "manage.py").read_text(encoding="utf-8", errors="ignore").lower():
                    return "django"
            except Exception:
                pass

        for dep_file in ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile"):
            fp = p / dep_file
            if fp.exists():
                try:
                    txt = fp.read_text(encoding="utf-8", errors="ignore").lower()
                    if "django" in txt:
                        return "django"
                    if "fastapi" in txt:
                        return "fastapi"
                    if "flask" in txt:
                        return "flask"
                    return "python"
                except Exception:
                    pass

        # 4. Other languages
        if (p / "Cargo.toml").exists():
            return "rust"
        if (p / "go.mod").exists():
            return "go"
        if (p / "pom.xml").exists() or (p / "build.gradle").exists() or (p / "build.gradle.kts").exists():
            return "java"
        if list(p.glob("*.sln")) or list(p.glob("*.csproj")):
            return "dotnet"
        if (p / "Gemfile").exists():
            return "ruby"

        # 5. Fallback scan at root/one level for Python or JS
        if list(p.glob("*.py")) or list(p.glob("src/*.py")):
            return "python"

        return "generic"

    @classmethod
    def get_file_token(cls, file_path: Path) -> str:
        """Return extension/compound extension/special filename token (lowercase)."""
        name_lower = file_path.name.lower()

        for comp in cls.COMPOUND_EXTENSIONS:
            if name_lower.endswith(comp):
                return comp

        if name_lower in cls.SPECIAL_FILENAMES:
            return name_lower

        if file_path.suffix:
            return file_path.suffix.lower()

        return name_lower if name_lower.startswith(".") else "[no ext]"

    def should_include_directory(self, dir_path: Path) -> bool:
        """Check whether a directory should be traversed."""
        try:
            rel_str = str(dir_path.relative_to(self.project_path)).replace("\\", "/")
        except ValueError:
            rel_str = dir_path.name

        dir_name = dir_path.name

        # Check relative path exclusions (e.g., public/build, storage/framework)
        for ex in self.exclude_dirs:
            if "/" in ex and (rel_str == ex or rel_str.startswith(ex + "/")):
                return False

        if self.project_type == "laravel" and (
            rel_str.startswith("storage/framework")
            or rel_str.startswith("storage/logs")
            or rel_str.startswith("storage/app")
        ):
            return False

        if dir_name in self.exclude_dirs:
            return False

        # Wildcard pattern check (e.g., *.egg-info)
        for pattern in self.exclude_dirs:
            if "*" in pattern:
                core = pattern.replace("*", "")
                if pattern.startswith("*") and dir_name.endswith(core):
                    return False
                if pattern.endswith("*") and dir_name.startswith(core):
                    return False

        return True

    @staticmethod
    def is_binary_file(file_path: Path) -> bool:
        """Quick check for binary content using null bytes."""
        try:
            with open(file_path, "rb") as f:
                chunk = f.read(2048)
                return b"\x00" in chunk
        except Exception:
            return True

    @staticmethod
    def read_file_content(file_path: Path) -> str:
        """Read file content with encoding fallbacks."""
        for enc in ("utf-8", "utf-8-sig", "latin1", "cp1252"):
            try:
                with open(file_path, "r", encoding=enc) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeError):
                continue
            except Exception as e:
                return f"[Error reading file: {e}]"
        return "[Could not decode file content]"

    @staticmethod
    def format_size(size_bytes: int) -> str:
        """Format a byte count into a human-readable string."""
        if size_bytes >= 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        elif size_bytes >= 1024:
            return f"{size_bytes / 1024:.1f} KB"
        return f"{size_bytes} B"

    def scan_all_candidates(self):
        """
        Walk the project once, collecting metadata for all non-binary, non-excluded files
        and discovering all extension tokens found in the project.
        """
        candidates = []
        discovered_tokens = {}

        for root, dirs, files in os.walk(self.project_path, topdown=True):
            dirs[:] = sorted(
                d for d in dirs if self.should_include_directory(Path(root) / d)
            )
            for fname in sorted(files):
                fpath = Path(root) / fname
                fname_lower = fname.lower()

                if fname_lower in self.exclude_files:
                    continue
                if fpath.suffix.lower() in self.BINARY_EXTENSIONS:
                    continue

                try:
                    stat = fpath.stat()
                except Exception:
                    continue

                if stat.st_size > self.max_file_bytes:
                    continue

                if self.is_binary_file(fpath):
                    continue

                token = self.get_file_token(fpath)
                discovered_tokens[token] = discovered_tokens.get(token, 0) + 1

                rel_path = str(fpath.relative_to(self.project_path)).replace("\\", "/")
                candidates.append({
                    "abs_path": fpath,
                    "path": rel_path,
                    "token": token,
                    "size": stat.st_size,
                    "content": None,  # Lazy loaded when selected
                })

        # Sort based on framework priority or folder hierarchy
        priority_dirs = self.config.get("priority_dirs", [])

        def sort_key(item):
            parts = item["path"].split("/")
            if len(parts) == 1:
                return (0, 0, "", item["path"].lower())
            top = parts[0]
            if priority_dirs:
                p_idx = priority_dirs.index(top) if top in priority_dirs else 99
                return (1, p_idx, top, item["path"].lower())
            if len(parts) == 2:
                return (1, 0, top, item["path"].lower())
            return (2, 0, f"{top}/{parts[1]}", item["path"].lower())

        candidates.sort(key=sort_key)
        return candidates, discovered_tokens

    def filter_and_load(self, candidates, active_tokens: set):
        """Filter candidates by active extension tokens and lazy-load their contents."""
        selected = []
        for item in candidates:
            if item["token"] in active_tokens:
                if item["content"] is None:
                    item["content"] = self.read_file_content(item["abs_path"])
                selected.append(item)
        return selected

    def build_ascii_tree(self, files_data, show_sizes: bool = True) -> str:
        """Build a clean ASCII directory tree of extracted files."""
        tree = {}
        for f in files_data:
            parts = f["path"].split("/")
            curr = tree
            for part in parts[:-1]:
                curr = curr.setdefault(part, {})
            curr.setdefault("__files__", []).append((parts[-1], f["size"]))

        lines = [f"{self.project_path.name}/"]

        def walk_tree(node, prefix=""):
            dirs = sorted(k for k in node.keys() if k != "__files__")
            files = sorted(node.get("__files__", []), key=lambda x: x[0].lower())
            entries = [("dir", d) for d in dirs] + [("file", f) for f in files]

            for idx, (etype, val) in enumerate(entries):
                is_last = idx == len(entries) - 1
                connector = "└── " if is_last else "├── "
                next_prefix = prefix + ("    " if is_last else "│   ")
                if etype == "dir":
                    lines.append(f"{prefix}{connector}{val}/")
                    walk_tree(node[val], next_prefix)
                else:
                    fname, fsize = val
                    size_str = f" ({self.format_size(fsize)})" if show_sizes else ""
                    lines.append(f"{prefix}{connector}{fname}{size_str}")

        walk_tree(tree)
        return "\n".join(lines)

    def format_output(
        self,
        files_data,
        show_sizes: bool = True,
        include_tree: bool = True,
    ) -> str:
        """Generate the formatted extracted code output string."""
        if not files_data:
            return ""

        total_files = len(files_data)
        total_size = sum(f["size"] for f in files_data)
        label = self.config.get("label", "Project")

        out = [
            f"{label} Code Extraction",
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Project: {self.project_path}",
            f"Files: {total_files} ({self.format_size(total_size)} / {total_size:,} bytes)",
            "=" * 80,
            "",
        ]

        if include_tree:
            out.append("### Project Structure :")
            out.append("```")
            out.append(self.build_ascii_tree(files_data, show_sizes=show_sizes))
            out.append("```")
            out.append("")

        for f in files_data:
            size_part = f" ({self.format_size(f['size'])})" if show_sizes else ""
            out.append(f"### {f['path']}{size_part} :")
            out.append("")
            out.append("```")
            content = f["content"] or ""
            out.append(content.rstrip("\n"))
            out.append("```")
            out.append("")
            out.append("")

        return "\n".join(out)


# ==============================================================================
# GUI Components
# ==============================================================================
class ExcludeDirsDialog(tk.Toplevel):
    """Modal dialog to customize excluded directory names."""

    def __init__(self, parent, exclude_dirs: set, on_save):
        super().__init__(parent)
        self.title("Excluded Directories")
        self.geometry("460x420")
        self.configure(bg=COLORS["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.on_save = on_save

        tk.Label(
            self,
            text="Excluded Folder Names / Paths",
            font=FONT_UI_BOLD,
            bg=COLORS["bg"],
            fg=COLORS["text"],
        ).pack(anchor="w", padx=16, pady=(14, 4))

        tk.Label(
            self,
            text="One folder name or relative path per line (e.g. node_modules, tests, storage/logs):",
            font=FONT_SMALL,
            bg=COLORS["bg"],
            fg=COLORS["text_muted"],
        ).pack(anchor="w", padx=16, pady=(0, 8))

        self.text = tk.Text(
            self,
            font=FONT_MONO,
            bg=COLORS["card"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            relief="flat",
            padx=10,
            pady=10,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
        )
        self.text.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.text.insert("1.0", "\n".join(sorted(exclude_dirs)))

        btn_row = tk.Frame(self, bg=COLORS["bg"])
        btn_row.pack(fill="x", padx=16, pady=(0, 14))

        cancel_btn = tk.Label(
            btn_row,
            text="Cancel",
            font=FONT_UI,
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            padx=16,
            pady=7,
            cursor="hand2",
        )
        cancel_btn.pack(side="right", padx=(8, 0))
        cancel_btn.bind("<Button-1>", lambda e: self.destroy())

        save_btn = tk.Label(
            btn_row,
            text="Apply & Rescan",
            font=FONT_UI_BOLD,
            bg=COLORS["primary"],
            fg=COLORS["text"],
            padx=16,
            pady=7,
            cursor="hand2",
        )
        save_btn.pack(side="right")
        save_btn.bind("<Button-1>", lambda e: self._apply())

    def _apply(self):
        lines = self.text.get("1.0", "end").splitlines()
        new_dirs = {line.strip() for line in lines if line.strip()}
        self.on_save(new_dirs)
        self.destroy()


class ProjectExtractorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Universal Project Code Extractor")
        self.root.geometry("1360x880")
        self.root.minsize(1020, 680)
        self.root.configure(bg=COLORS["bg"])

        # Application State
        self.current_project_path: Path | None = None
        self.extractor: UniversalProjectExtractor | None = None
        self.candidates = []
        self.discovered_tokens: dict[str, int] = {}
        self.active_tokens: set[str] = set()
        self.all_badge_tokens: list[str] = []
        self.badge_widgets: dict[str, tk.Label] = {}
        self.filtered_files = []
        self.custom_exclude_dirs: set[str] | None = None
        self.extracted_output_text = ""

        # Tkinter Variables
        self.show_sizes_var = tk.BooleanVar(value=True)
        self.include_tree_var = tk.BooleanVar(value=True)
        self.preview_mode_var = tk.StringVar(value="full")  # "full" or "code"
        self.path_entry_var = tk.StringVar()

        self._setup_ttk_styles()
        self._build_ui()
        self._render_badges()

    # --------------------------------------------------------------------------
    # Styling
    # --------------------------------------------------------------------------
    def _setup_ttk_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(
            "TPanedwindow",
            background=COLORS["bg"],
        )
        style.configure(
            "TNotebook",
            background=COLORS["surface"],
            borderwidth=0,
            tabmargins=[2, 4, 2, 0],
        )
        style.configure(
            "TNotebook.Tab",
            background=COLORS["card"],
            foreground=COLORS["text_muted"],
            padding=[14, 7],
            font=FONT_UI_BOLD,
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", COLORS["primary"]), ("active", COLORS["card_hover"])],
            foreground=[("selected", COLORS["text"]), ("active", COLORS["text"])],
        )
        style.configure(
            "Custom.Treeview",
            background=COLORS["card"],
            foreground=COLORS["text"],
            fieldbackground=COLORS["card"],
            borderwidth=0,
            rowheight=25,
            font=FONT_MONO_SMALL,
        )
        style.configure(
            "Custom.Treeview.Heading",
            background=COLORS["surface"],
            foreground=COLORS["text_muted"],
            font=FONT_UI_BOLD,
            relief="flat",
            padding=[6, 6],
        )
        style.map(
            "Custom.Treeview",
            background=[("selected", COLORS["primary"])],
            foreground=[("selected", COLORS["text"])],
        )
        style.configure(
            "Vertical.TScrollbar",
            background=COLORS["card"],
            troughcolor=COLORS["surface"],
            borderwidth=0,
            arrowcolor=COLORS["text_muted"],
        )

    def _make_pill_button(self, parent, text, command, bg=None, fg=None, bold=False, padx=12, pady=6):
        bg = bg or COLORS["card"]
        fg = fg or COLORS["text"]
        btn = tk.Label(
            parent,
            text=text,
            font=FONT_UI_BOLD if bold else FONT_UI,
            bg=bg,
            fg=fg,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )
        btn.bind("<Button-1>", lambda e: command())
        btn.bind("<Enter>", lambda e: btn.configure(bg=self._lighten_or_hover(bg)))
        btn.bind("<Leave>", lambda e: btn.configure(bg=bg))
        return btn

    @staticmethod
    def _lighten_or_hover(hex_color):
        if hex_color == COLORS["primary"]:
            return COLORS["primary_hover"]
        if hex_color == COLORS["card"]:
            return COLORS["card_hover"]
        if hex_color == COLORS["success_bg"]:
            return "#065F46"
        return COLORS["border"]

    # --------------------------------------------------------------------------
    # Main Layout Construction
    # --------------------------------------------------------------------------
    def _build_ui(self):
        # 1. Top Header Bar
        self._build_header()

        # 2. Main Split PanedWindow (Left: Prompt Builder + Drop Zone | Right: Tree & Output)
        paned = tk.PanedWindow(
            self.root,
            orient="horizontal",
            bg=COLORS["border"],
            sashwidth=5,
            sashrelief="flat",
            bd=0,
        )
        paned.pack(fill="both", expand=True, padx=14, pady=(0, 10))

        left_frame = tk.Frame(paned, bg=COLORS["bg"])
        right_frame = tk.Frame(paned, bg=COLORS["bg"])

        paned.add(left_frame, minsize=460, width=640)
        paned.add(right_frame, minsize=420, width=680)

        self._build_left_workspace(left_frame)
        self._build_right_inspector(right_frame)

        # 3. Bottom Action & Status Bar
        self._build_footer()

    def _build_header(self):
        header = tk.Frame(self.root, bg=COLORS["surface"], height=58)
        header.pack(fill="x", padx=14, pady=(12, 10))
        header.pack_propagate(False)

        # Left branding
        left = tk.Frame(header, bg=COLORS["surface"])
        left.pack(side="left", padx=14)

        tk.Label(
            left,
            text="⚡ Universal Project Extractor",
            font=FONT_TITLE,
            bg=COLORS["surface"],
            fg=COLORS["text"],
        ).pack(side="left")

        self.framework_badge = tk.Label(
            left,
            text="No Project Loaded",
            font=FONT_SMALL,
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            padx=10,
            pady=3,
        )
        self.framework_badge.pack(side="left", padx=(12, 0))

        self.stats_badge = tk.Label(
            left,
            text="0 files • 0 B",
            font=FONT_SMALL,
            bg=COLORS["inactive_bg"],
            fg=COLORS["accent"],
            padx=10,
            pady=3,
        )
        self.stats_badge.pack(side="left", padx=(8, 0))

        # Right global toggles
        right = tk.Frame(header, bg=COLORS["surface"])
        right.pack(side="right", padx=14)

        self.size_chk = tk.Checkbutton(
            right,
            text="Show File Sizes",
            variable=self.show_sizes_var,
            command=self._on_display_options_changed,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            selectcolor=COLORS["card"],
            activebackground=COLORS["surface"],
            activeforeground=COLORS["accent"],
            font=FONT_UI,
            cursor="hand2",
        )
        self.size_chk.pack(side="left", padx=(0, 12))

        self.tree_chk = tk.Checkbutton(
            right,
            text="Include Tree in Output",
            variable=self.include_tree_var,
            command=self._on_display_options_changed,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            selectcolor=COLORS["card"],
            activebackground=COLORS["surface"],
            activeforeground=COLORS["accent"],
            font=FONT_UI,
            cursor="hand2",
        )
        self.tree_chk.pack(side="left", padx=(0, 12))

        self._make_pill_button(
            right,
            "⚙ Excluded Dirs",
            self._open_exclude_dialog,
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            padx=10,
            pady=4,
        ).pack(side="left")

    def _build_left_workspace(self, parent):
        """
        Left column layout exactly matching user workflow:
        1. Top Prompt Text Area (before extracted code)
        2. Center Project Drag & Drop Area + Extension Badges
        3. Bottom Prompt Text Area (after extracted code)
        """
        # --- 1. TOP PROMPT TEXT AREA ---
        top_card = tk.Frame(parent, bg=COLORS["surface"], highlightbackground=COLORS["border"], highlightthickness=1)
        top_card.pack(fill="both", expand=True, pady=(0, 8))

        top_hdr = tk.Frame(top_card, bg=COLORS["surface"])
        top_hdr.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(
            top_hdr,
            text="📝 Top Prompt (Before Project Code)",
            font=FONT_UI_BOLD,
            bg=COLORS["surface"],
            fg=COLORS["accent"],
        ).pack(side="left")
        self._make_pill_button(
            top_hdr,
            "Clear",
            lambda: self._clear_prompt(self.top_prompt, self.top_placeholder),
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            padx=8,
            pady=2,
        ).pack(side="right")

        self.top_placeholder = "Write instructions or context to appear BEFORE the extracted project code..."
        self.top_prompt = self._create_prompt_text(top_card, self.top_placeholder, height=4)

        # --- 2. CENTER DRAG & DROP ZONE + EXTENSION BADGES ---
        center_card = tk.Frame(parent, bg=COLORS["surface"], highlightbackground=COLORS["border"], highlightthickness=1)
        center_card.pack(fill="x", pady=(0, 8))

        # Drop Zone Canvas / Box
        self.drop_zone = tk.Frame(
            center_card,
            bg=COLORS["card"],
            highlightbackground=COLORS["accent"],
            highlightthickness=2,
            cursor="hand2",
        )
        self.drop_zone.pack(fill="x", padx=10, pady=(10, 8))

        dnd_hint = (
            "📂 Drag & Drop Project Folder Here (or Click to Browse)"
            if HAS_DND
            else "📂 Click Here to Select Project Folder (or Paste Path Below)"
        )
        self.drop_title_lbl = tk.Label(
            self.drop_zone,
            text=dnd_hint,
            font=FONT_UI_BOLD,
            bg=COLORS["card"],
            fg=COLORS["text"],
            pady=6,
            cursor="hand2",
        )
        self.drop_title_lbl.pack(fill="x", padx=10, pady=(6, 0))

        self.drop_sub_lbl = tk.Label(
            self.drop_zone,
            text="Supports Next.js, NestJS, Laravel, Django, Flask, FastAPI, Python, Go, Rust, or any codebase"
            + ("" if HAS_DND else "  •  Tip: pip install tkinterdnd2 for OS drag & drop"),
            font=FONT_SMALL,
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            pady=4,
            cursor="hand2",
        )
        self.drop_sub_lbl.pack(fill="x", padx=10, pady=(0, 6))

        for w in (self.drop_zone, self.drop_title_lbl, self.drop_sub_lbl):
            w.bind("<Button-1>", lambda e: self._browse_folder())
            w.bind("<Enter>", lambda e: self._set_drop_hover(True))
            w.bind("<Leave>", lambda e: self._set_drop_hover(False))

        if HAS_DND:
            for w in (self.drop_zone, self.drop_title_lbl, self.drop_sub_lbl):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)

        # Path bar + Quick Buttons
        path_row = tk.Frame(center_card, bg=COLORS["surface"])
        path_row.pack(fill="x", padx=10, pady=(0, 8))

        self.path_entry = tk.Entry(
            path_row,
            textvariable=self.path_entry_var,
            font=FONT_MONO_SMALL,
            bg=COLORS["card"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
        )
        self.path_entry.pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 6))
        self.path_entry.bind("<Return>", lambda e: self._load_from_entry())

        self._make_pill_button(
            path_row, "Load", self._load_from_entry, bg=COLORS["primary"], fg=COLORS["text"], bold=True, padx=10, pady=4
        ).pack(side="left", padx=(0, 4))

        self._make_pill_button(
            path_row, "↻ Rescan", self._rescan_current, bg=COLORS["card"], fg=COLORS["text_muted"], padx=10, pady=4
        ).pack(side="left")

        # Extension Badges Section
        badge_hdr = tk.Frame(center_card, bg=COLORS["surface"])
        badge_hdr.pack(fill="x", padx=10, pady=(2, 4))

        tk.Label(
            badge_hdr,
            text="🏷 File Extension Badges (click to include/exclude):",
            font=FONT_UI_BOLD,
            bg=COLORS["surface"],
            fg=COLORS["text"],
        ).pack(side="left")

        # Add custom extension entry
        self.custom_ext_var = tk.StringVar()
        ext_entry = tk.Entry(
            badge_hdr,
            textvariable=self.custom_ext_var,
            width=10,
            font=FONT_MONO_SMALL,
            bg=COLORS["card"],
            fg=COLORS["text"],
            insertbackground=COLORS["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
        )
        ext_entry.pack(side="right", padx=(4, 0), ipady=2)
        ext_entry.bind("<Return>", lambda e: self._add_custom_extension())

        self._make_pill_button(
            badge_hdr, "+ Ext", self._add_custom_extension, bg=COLORS["card"], fg=COLORS["accent"], padx=7, pady=2
        ).pack(side="right", padx=(6, 0))

        self._make_pill_button(
            badge_hdr, "None", lambda: self._set_all_badges(False), bg=COLORS["card"], fg=COLORS["text_muted"], padx=7, pady=2
        ).pack(side="right", padx=(4, 0))

        self._make_pill_button(
            badge_hdr, "All", lambda: self._set_all_badges(True), bg=COLORS["card"], fg=COLORS["text_muted"], padx=7, pady=2
        ).pack(side="right", padx=(4, 0))

        self._make_pill_button(
            badge_hdr, "Default", self._reset_default_badges, bg=COLORS["card"], fg=COLORS["text_muted"], padx=7, pady=2
        ).pack(side="right")

        # Wrapping Badge Container using disabled tk.Text with embedded Label pills
        badge_wrap_frame = tk.Frame(center_card, bg=COLORS["inactive_bg"], highlightbackground=COLORS["border"], highlightthickness=1)
        badge_wrap_frame.pack(fill="x", padx=10, pady=(0, 10))

        self.badge_text = tk.Text(
            badge_wrap_frame,
            height=5,
            wrap="word",
            bg=COLORS["inactive_bg"],
            bd=0,
            padx=6,
            pady=6,
            cursor="arrow",
            highlightthickness=0,
        )
        badge_scroll = ttk.Scrollbar(badge_wrap_frame, orient="vertical", command=self.badge_text.yview)
        self.badge_text.configure(yscrollcommand=badge_scroll.set)
        badge_scroll.pack(side="right", fill="y")
        self.badge_text.pack(side="left", fill="both", expand=True)
        self.badge_text.configure(state="disabled")

        # --- 3. BOTTOM PROMPT TEXT AREA ---
        bot_card = tk.Frame(parent, bg=COLORS["surface"], highlightbackground=COLORS["border"], highlightthickness=1)
        bot_card.pack(fill="both", expand=True)

        bot_hdr = tk.Frame(bot_card, bg=COLORS["surface"])
        bot_hdr.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(
            bot_hdr,
            text="📝 Bottom Prompt (After Project Code)",
            font=FONT_UI_BOLD,
            bg=COLORS["surface"],
            fg=COLORS["accent"],
        ).pack(side="left")
        self._make_pill_button(
            bot_hdr,
            "Clear",
            lambda: self._clear_prompt(self.bottom_prompt, self.bottom_placeholder),
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            padx=8,
            pady=2,
        ).pack(side="right")

        self.bottom_placeholder = "Write your question, task, or instructions to appear AFTER the extracted project code..."
        self.bottom_prompt = self._create_prompt_text(bot_card, self.bottom_placeholder, height=4)

    def _create_prompt_text(self, parent, placeholder: str, height: int = 4) -> tk.Text:
        wrap = tk.Frame(parent, bg=COLORS["card"])
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        txt = tk.Text(
            wrap,
            height=height,
            wrap="word",
            font=FONT_UI,
            bg=COLORS["card"],
            fg=COLORS["text_dim"],
            insertbackground=COLORS["accent"],
            relief="flat",
            padx=10,
            pady=8,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["accent"],
        )
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)

        txt.insert("1.0", placeholder)
        txt._placeholder = placeholder
        txt._has_placeholder = True

        def on_focus_in(_):
            if txt._has_placeholder:
                txt.delete("1.0", "end")
                txt.configure(fg=COLORS["text"])
                txt._has_placeholder = False

        def on_focus_out(_):
            if not txt.get("1.0", "end").strip():
                txt.delete("1.0", "end")
                txt.insert("1.0", placeholder)
                txt.configure(fg=COLORS["text_dim"])
                txt._has_placeholder = True
            self._update_preview_only()

        txt.bind("<FocusIn>", on_focus_in)
        txt.bind("<FocusOut>", on_focus_out)
        txt.bind("<KeyRelease>", lambda e: self._update_preview_only())
        return txt

    def _clear_prompt(self, txt: tk.Text, placeholder: str):
        txt.delete("1.0", "end")
        txt.insert("1.0", placeholder)
        txt.configure(fg=COLORS["text_dim"])
        txt._has_placeholder = True
        self._update_preview_only()

    def _get_prompt_value(self, txt: tk.Text) -> str:
        if getattr(txt, "_has_placeholder", False):
            return ""
        return txt.get("1.0", "end").strip()

    def _build_right_inspector(self, parent):
        container = tk.Frame(parent, bg=COLORS["surface"], highlightbackground=COLORS["border"], highlightthickness=1)
        container.pack(fill="both", expand=True)

        self.notebook = ttk.Notebook(container)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=6)

        # --- Tab 1: Structure & Files ---
        tree_tab = tk.Frame(self.notebook, bg=COLORS["surface"])
        self.notebook.add(tree_tab, text=" 📁 Project Structure & File Sizes ")

        # Extension summary bar
        self.ext_summary_lbl = tk.Label(
            tree_tab,
            text="Drop or select a project directory to inspect its file tree and sizes.",
            font=FONT_SMALL,
            bg=COLORS["inactive_bg"],
            fg=COLORS["text_muted"],
            anchor="w",
            padx=10,
            pady=6,
            justify="left",
            wraplength=580,
        )
        self.ext_summary_lbl.pack(fill="x", padx=6, pady=(6, 6))

        tree_frame = tk.Frame(tree_tab, bg=COLORS["card"])
        tree_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        self.tree = ttk.Treeview(
            tree_frame,
            columns=("size", "ext"),
            show="tree headings",
            style="Custom.Treeview",
        )
        self.tree.heading("#0", text="Directory / File", anchor="w")
        self.tree.heading("size", text="Size", anchor="e")
        self.tree.heading("ext", text="Type", anchor="center")

        self.tree.column("#0", width=400, stretch=True)
        self.tree.column("size", width=95, anchor="e", stretch=False)
        self.tree.column("ext", width=90, anchor="center", stretch=False)

        tree_scroll_y = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        tree_scroll_x = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=tree_scroll_y.set, xscrollcommand=tree_scroll_x.set)

        tree_scroll_y.pack(side="right", fill="y")
        tree_scroll_x.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)

        # --- Tab 2: Output Preview ---
        preview_tab = tk.Frame(self.notebook, bg=COLORS["surface"])
        self.notebook.add(preview_tab, text=" 📄 Output Preview ")

        prev_ctrl = tk.Frame(preview_tab, bg=COLORS["surface"])
        prev_ctrl.pack(fill="x", padx=8, pady=6)

        tk.Label(
            prev_ctrl,
            text="Preview Mode:",
            font=FONT_UI_BOLD,
            bg=COLORS["surface"],
            fg=COLORS["text_muted"],
        ).pack(side="left", padx=(0, 8))

        for val, lbl in (("full", "Full (Top + Code + Bottom)"), ("code", "Extracted Code Only")):
            tk.Radiobutton(
                prev_ctrl,
                text=lbl,
                variable=self.preview_mode_var,
                value=val,
                command=self._update_preview_only,
                bg=COLORS["surface"],
                fg=COLORS["text"],
                selectcolor=COLORS["card"],
                activebackground=COLORS["surface"],
                activeforeground=COLORS["accent"],
                font=FONT_SMALL,
                cursor="hand2",
            ).pack(side="left", padx=(0, 10))

        self.preview_stats_lbl = tk.Label(
            prev_ctrl,
            text="",
            font=FONT_SMALL,
            bg=COLORS["surface"],
            fg=COLORS["accent"],
        )
        self.preview_stats_lbl.pack(side="right")

        prev_box = tk.Frame(preview_tab, bg=COLORS["card"])
        prev_box.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        self.preview_text = tk.Text(
            prev_box,
            wrap="none",
            font=FONT_MONO_SMALL,
            bg=COLORS["card"],
            fg=COLORS["text"],
            relief="flat",
            padx=10,
            pady=10,
            state="disabled",
        )
        p_scroll_y = ttk.Scrollbar(prev_box, orient="vertical", command=self.preview_text.yview)
        p_scroll_x = ttk.Scrollbar(prev_box, orient="horizontal", command=self.preview_text.xview)
        self.preview_text.configure(yscrollcommand=p_scroll_y.set, xscrollcommand=p_scroll_x.set)

        p_scroll_y.pack(side="right", fill="y")
        p_scroll_x.pack(side="bottom", fill="x")
        self.preview_text.pack(fill="both", expand=True)

    def _build_footer(self):
        footer = tk.Frame(self.root, bg=COLORS["surface"], height=56)
        footer.pack(fill="x", padx=14, pady=(0, 12))
        footer.pack_propagate(False)

        self.status_lbl = tk.Label(
            footer,
            text="Ready — Drag & drop or browse a project folder to begin.",
            font=FONT_UI,
            bg=COLORS["surface"],
            fg=COLORS["text_muted"],
            anchor="w",
        )
        self.status_lbl.pack(side="left", padx=14, fill="x", expand=True)

        actions = tk.Frame(footer, bg=COLORS["surface"])
        actions.pack(side="right", padx=14)

        self._make_pill_button(
            actions, "📋 Copy Code Only", lambda: self._copy_output(full=False), bg=COLORS["card"], fg=COLORS["text"], padx=12, pady=7
        ).pack(side="left", padx=(0, 8))

        self._make_pill_button(
            actions, "💾 Save Code Only", lambda: self._save_output(full=False), bg=COLORS["card"], fg=COLORS["text"], padx=12, pady=7
        ).pack(side="left", padx=(0, 8))

        self._make_pill_button(
            actions,
            "✨ Copy Full Prompt",
            lambda: self._copy_output(full=True),
            bg=COLORS["primary"],
            fg=COLORS["text"],
            bold=True,
            padx=14,
            pady=7,
        ).pack(side="left", padx=(0, 8))

        self._make_pill_button(
            actions,
            "📄 Save Full Prompt",
            lambda: self._save_output(full=True),
            bg=COLORS["success_bg"],
            fg=COLORS["text"],
            bold=True,
            padx=14,
            pady=7,
        ).pack(side="left")

    # --------------------------------------------------------------------------
    # Project Loading & Drag-and-Drop
    # --------------------------------------------------------------------------
    def _set_drop_hover(self, active: bool):
        bg = COLORS["card_hover"] if active else COLORS["card"]
        for w in (self.drop_zone, self.drop_title_lbl, self.drop_sub_lbl):
            w.configure(bg=bg)

    def _on_drop(self, event):
        raw = event.data
        try:
            paths = self.root.tk.splitlist(raw)
        except Exception:
            paths = [raw]

        if not paths:
            return

        target = Path(paths[0].strip().strip('"').strip("{}"))
        if target.is_file():
            target = target.parent

        if target.is_dir():
            self.load_project(target)
        else:
            self._set_status(f"⚠️ Dropped item is not a valid directory: {target}", error=True)

    def _browse_folder(self):
        chosen = filedialog.askdirectory(title="Select Project Directory")
        if chosen:
            self.load_project(Path(chosen))

    def _load_from_entry(self):
        raw = self.path_entry_var.get().strip().strip('"')
        if not raw:
            return
        p = Path(raw)
        if p.is_file():
            p = p.parent
        if p.is_dir():
            self.load_project(p)
        else:
            messagebox.showerror("Invalid Path", f"Directory does not exist:\n{raw}")

    def _rescan_current(self):
        if self.current_project_path and self.current_project_path.exists():
            self.load_project(self.current_project_path, preserve_badges=True)
        else:
            self._set_status("ℹ️ No project loaded yet.", error=True)

    def load_project(self, path: Path, preserve_badges: bool = False):
        self.current_project_path = path.resolve()
        self.path_entry_var.set(str(self.current_project_path))
        self.drop_title_lbl.configure(text=f"📁 {self.current_project_path.name}")
        self.drop_sub_lbl.configure(text=str(self.current_project_path))
        self._set_status(f"🔍 Scanning {self.current_project_path.name}...")

        def worker():
            extractor = UniversalProjectExtractor(str(self.current_project_path))
            if self.custom_exclude_dirs is not None:
                extractor.exclude_dirs = set(self.custom_exclude_dirs)
            candidates, discovered = extractor.scan_all_candidates()
            self.root.after(0, lambda: self._on_scan_complete(extractor, candidates, discovered, preserve_badges))

        threading.Thread(target=worker, daemon=True).start()

    def _on_scan_complete(self, extractor, candidates, discovered, preserve_badges):
        self.extractor = extractor
        self.candidates = candidates
        self.discovered_tokens = discovered

        cfg = extractor.config
        self.framework_badge.configure(
            text=f"{cfg['icon']} {cfg['label']}",
            bg=COLORS["primary"],
            fg=COLORS["text"],
        )

        if not preserve_badges:
            # Activate framework default extensions that exist (or defaults in general)
            self.active_tokens = set(cfg["extensions"])

        # Combine discovered tokens + framework defaults + any user active tokens
        merged = set(discovered.keys()) | set(cfg["extensions"]) | self.active_tokens
        self.all_badge_tokens = sorted(
            merged,
            key=lambda t: (-discovered.get(t, 0), t),
        )

        self._render_badges()
        self._refresh_extraction()
        self._set_status(f"✅ Loaded {cfg['label']} project ({len(candidates)} candidate files found).")

    # --------------------------------------------------------------------------
    # Extension Badges Management
    # --------------------------------------------------------------------------
    def _render_badges(self):
        tokens = self.all_badge_tokens if self.all_badge_tokens else UniversalProjectExtractor.COMMON_BADGES
        if not self.all_badge_tokens and not self.active_tokens:
            self.active_tokens = {".py", ".ts", ".tsx", ".js", ".jsx", ".php", ".blade.php", ".json", ".html", ".css", ".sql"}

        self.badge_text.configure(state="normal")
        self.badge_text.delete("1.0", "end")
        self.badge_widgets.clear()

        for tok in tokens:
            count = self.discovered_tokens.get(tok, 0)
            is_active = tok in self.active_tokens
            label_text = f"{tok} ({count})" if count > 0 else tok

            pill = tk.Label(
                self.badge_text,
                text=label_text,
                font=FONT_SMALL,
                padx=8,
                pady=3,
                cursor="hand2",
                relief="flat",
                highlightthickness=1,
            )
            self._style_badge(pill, is_active)
            pill.bind("<Button-1>", lambda e, t=tok: self._toggle_badge(t))
            self.badge_widgets[tok] = pill

            self.badge_text.window_create("end", window=pill, padx=3, pady=3)
            self.badge_text.insert("end", " ")

        self.badge_text.configure(state="disabled")

    @staticmethod
    def _style_badge(widget: tk.Label, active: bool):
        if active:
            widget.configure(
                bg=COLORS["success_bg"],
                fg=COLORS["text"],
                highlightbackground=COLORS["success_border"],
            )
        else:
            widget.configure(
                bg=COLORS["card"],
                fg=COLORS["text_dim"],
                highlightbackground=COLORS["border"],
            )

    def _toggle_badge(self, token: str):
        if token in self.active_tokens:
            self.active_tokens.remove(token)
        else:
            self.active_tokens.add(token)

        if token in self.badge_widgets:
            self._style_badge(self.badge_widgets[token], token in self.active_tokens)

        self._refresh_extraction()

    def _set_all_badges(self, state: bool):
        tokens = self.all_badge_tokens or UniversalProjectExtractor.COMMON_BADGES
        if state:
            self.active_tokens = set(tokens)
        else:
            self.active_tokens.clear()

        for tok, w in self.badge_widgets.items():
            self._style_badge(w, tok in self.active_tokens)

        self._refresh_extraction()

    def _reset_default_badges(self):
        if self.extractor:
            self.active_tokens = set(self.extractor.config["extensions"])
        else:
            self.active_tokens = {".py", ".ts", ".tsx", ".js", ".jsx", ".php", ".blade.php", ".json", ".html", ".css", ".sql"}
        for tok, w in self.badge_widgets.items():
            self._style_badge(w, tok in self.active_tokens)
        self._refresh_extraction()

    def _add_custom_extension(self):
        raw = self.custom_ext_var.get().strip().lower()
        if not raw:
            return
        if not raw.startswith(".") and raw not in UniversalProjectExtractor.SPECIAL_FILENAMES:
            # Allow filenames like Dockerfile or extensions like rs -> .rs
            if "." not in raw and len(raw) <= 6:
                raw = f".{raw}"

        self.custom_ext_var.set("")
        self.active_tokens.add(raw)
        if not self.all_badge_tokens:
            self.all_badge_tokens = list(UniversalProjectExtractor.COMMON_BADGES)
        if raw not in self.all_badge_tokens:
            self.all_badge_tokens.insert(0, raw)
        self._render_badges()
        self._refresh_extraction()

    def _open_exclude_dialog(self):
        current = (
            self.custom_exclude_dirs
            if self.custom_exclude_dirs is not None
            else (self.extractor.exclude_dirs if self.extractor else UniversalProjectExtractor.BASE_EXCLUDE_DIRS)
        )

        def on_save(new_dirs):
            self.custom_exclude_dirs = new_dirs
            if self.current_project_path:
                self.load_project(self.current_project_path, preserve_badges=True)

        ExcludeDirsDialog(self.root, current, on_save)

    # --------------------------------------------------------------------------
    # Extraction, Tree Rendering & Live Preview
    # --------------------------------------------------------------------------
    def _on_display_options_changed(self):
        self._render_tree()
        self._regenerate_output_and_preview()

    def _refresh_extraction(self):
        if not self.extractor:
            return
        self.filtered_files = self.extractor.filter_and_load(self.candidates, self.active_tokens)
        total_size = sum(f["size"] for f in self.filtered_files)
        self.stats_badge.configure(
            text=f"{len(self.filtered_files)} files • {UniversalProjectExtractor.format_size(total_size)}"
        )
        self._render_tree()
        self._regenerate_output_and_preview()

    def _render_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

        show_sizes = self.show_sizes_var.get()
        if show_sizes:
            self.tree.column("size", width=95, minwidth=65)
            self.tree.heading("size", text="Size")
        else:
            self.tree.column("size", width=0, minwidth=0)
            self.tree.heading("size", text="")

        if not self.filtered_files:
            self.ext_summary_lbl.configure(
                text="No files matched the currently active extension badges."
                if self.extractor
                else "Drop or select a project directory to inspect its file tree and sizes."
            )
            return

        # Extension breakdown summary
        ext_counts = {}
        ext_sizes = {}
        for f in self.filtered_files:
            t = f["token"]
            ext_counts[t] = ext_counts.get(t, 0) + 1
            ext_sizes[t] = ext_sizes.get(t, 0) + f["size"]

        parts = []
        for t, cnt in sorted(ext_counts.items(), key=lambda x: x[1], reverse=True)[:8]:
            if show_sizes:
                parts.append(f"{t}: {cnt} ({UniversalProjectExtractor.format_size(ext_sizes[t])})")
            else:
                parts.append(f"{t}: {cnt}")
        self.ext_summary_lbl.configure(text="📊 Breakdown:  " + "   |   ".join(parts))

        # Build hierarchical treeview nodes
        dir_nodes = {}

        def ensure_dir(dir_parts):
            curr_key = ""
            parent_id = ""
            for part in dir_parts:
                curr_key = f"{curr_key}/{part}" if curr_key else part
                if curr_key not in dir_nodes:
                    dir_nodes[curr_key] = self.tree.insert(
                        parent_id, "end", text=f"📂 {part}", values=("", ""), open=True
                    )
                parent_id = dir_nodes[curr_key]
            return parent_id

        # Calculate folder totals if sizes enabled
        folder_sizes = {}
        for f in self.filtered_files:
            parts = f["path"].split("/")
            for i in range(1, len(parts)):
                key = "/".join(parts[:i])
                folder_sizes[key] = folder_sizes.get(key, 0) + f["size"]

        for f in self.filtered_files:
            parts = f["path"].split("/")
            parent_id = ensure_dir(parts[:-1]) if len(parts) > 1 else ""
            size_str = UniversalProjectExtractor.format_size(f["size"]) if show_sizes else ""
            self.tree.insert(
                parent_id,
                "end",
                text=f"📄 {parts[-1]}",
                values=(size_str, f["token"]),
            )

        if show_sizes:
            for key, node_id in dir_nodes.items():
                self.tree.item(node_id, values=(UniversalProjectExtractor.format_size(folder_sizes.get(key, 0)), "folder"))

    def _regenerate_output_and_preview(self):
        if self.extractor and self.filtered_files:
            self.extracted_output_text = self.extractor.format_output(
                self.filtered_files,
                show_sizes=self.show_sizes_var.get(),
                include_tree=self.include_tree_var.get(),
            )
        else:
            self.extracted_output_text = ""

        self._update_preview_only()

    def _build_combined_text(self, full: bool) -> str:
        code = self.extracted_output_text
        if not full:
            return code

        top = self._get_prompt_value(self.top_prompt)
        bottom = self._get_prompt_value(self.bottom_prompt)

        sections = []
        if top:
            sections.append(top)
        if code:
            sections.append(code)
        if bottom:
            sections.append(bottom)

        return "\n\n".join(sections)

    def _update_preview_only(self):
        is_full = self.preview_mode_var.get() == "full"
        content = self._build_combined_text(full=is_full)

        char_count = len(content)
        approx_tokens = char_count // 4
        self.preview_stats_lbl.configure(text=f"{char_count:,} chars • ~{approx_tokens:,} tokens")

        # Cap UI preview rendering for responsiveness on giant repos (copy/save always uses full content)
        max_preview = 350_000
        if len(content) > max_preview:
            display_txt = (
                content[:max_preview]
                + f"\n\n... [Preview truncated at {max_preview:,} chars for UI speed — Copy & Save use the full {char_count:,} chars] ..."
            )
        else:
            display_txt = content or "[Extracted output will appear here once a project is loaded]"

        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", display_txt)
        self.preview_text.configure(state="disabled")

    # --------------------------------------------------------------------------
    # Copy & Save Actions
    # --------------------------------------------------------------------------
    def _copy_output(self, full: bool):
        text = self._build_combined_text(full=full)
        if not text.strip():
            self._set_status("⚠️ Nothing to copy yet.", error=True)
            return

        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()

        kind = "Full Prompt + Code" if full else "Extracted Code"
        self._set_status(f"✅ Copied {kind} ({len(text):,} chars • ~{len(text)//4:,} tokens) to clipboard!")

    def _save_output(self, full: bool):
        text = self._build_combined_text(full=full)
        if not text.strip():
            self._set_status("⚠️ Nothing to save yet.", error=True)
            return

        proj_prefix = self.extractor.project_type if self.extractor else "project"
        default_name = f"{proj_prefix}-full-prompt.txt" if full else f"{proj_prefix}-project-code.txt"

        filepath = filedialog.asksaveasfilename(
            title="Save Output As",
            initialfile=default_name,
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("Markdown files", "*.md"), ("All files", "*.*")],
        )
        if not filepath:
            return

        try:
            Path(filepath).write_text(text, encoding="utf-8")
            self._set_status(f"💾 Saved to {filepath}")
        except Exception as e:
            messagebox.showerror("Save Error", f"Could not write file:\n{e}")

    def _set_status(self, msg: str, error: bool = False):
        self.status_lbl.configure(
            text=msg,
            fg=COLORS["warning"] if error else COLORS["text_muted"],
        )


def main():
    root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
    ProjectExtractorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()