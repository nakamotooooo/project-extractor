#!/usr/bin/env python3
"""
Universal Project Code Extractor GUI
A modern, framework-agnostic source code extractor with LLM prompt framing,
interactive extension filters, and drag-and-drop support.
"""

import os
import sys
import json
import threading
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

# Optional Drag-and-Drop library support
DND_AVAILABLE = False
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND_AVAILABLE = True
except ImportError:
    pass

# ==============================================================================
# COLOR PALETTE (Catppuccin Mocha Inspired Modern Dark Theme)
# ==============================================================================
THEME = {
    "bg": "#181825",            # Deep base background
    "surface": "#1e1e2e",       # Surface / Cards
    "overlay": "#313244",       # Borders / Inputs / Inactive Badges
    "subtext": "#a6adc8",       # Secondary Text
    "text": "#cdd6f4",          # Main Text
    "accent": "#89b4fa",        # Blue Accent
    "accent_hover": "#b4befe",  # Hover Blue
    "active_badge": "#a6e3a1",  # Green badge (enabled)
    "active_text": "#11111b",   # Dark text for bright badges
    "drop_bg": "#252538",       # Drop zone idle
    "drop_active": "#3b3d54",   # Drop zone hover
    "btn_primary": "#89b4fa",   # Primary Action Button
    "btn_text": "#11111b",      # Primary Button Text
    "success": "#a6e3a1",       # Success status
    "warning": "#f9e2af",       # Warning status
}

# ==============================================================================
# UNIVERSAL CODE EXTRACTOR ENGINE
# ==============================================================================
class ProjectCodeExtractor:
    DEFAULT_EXTENSIONS = [
        '.py', '.ts', '.tsx', '.js', '.jsx', '.php', '.blade.php',
        '.vue', '.html', '.css', '.scss', '.json', '.env', '.sql',
        '.yaml', '.yml', '.toml', '.go', '.rs', '.md'
    ]

    BASE_EXCLUDE_DIRS = {
        'node_modules', '.git', '.vscode', '.idea', 'coverage',
        'logs', 'tmp', 'temp', 'vendor', '__pycache__', 'venv',
        'env', '.venv', 'dist', 'build', 'out', '.next', '.nyc_output',
        'storage/framework', 'storage/logs', '.tox', '.mypy_cache'
    }

    BASE_EXCLUDE_FILES = {
        'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml',
        'composer.lock', 'poetry.lock', '.gitignore', '.DS_Store',
        'Thumbs.db', 'db.sqlite3'
    }

    def __init__(self, project_path, active_extensions, show_file_sizes=True):
        self.project_path = Path(project_path).resolve()
        self.active_extensions = {ext.lower() for ext in active_extensions}
        self.show_file_sizes = show_file_sizes
        self.project_type = self.detect_project_type()

    def detect_project_type(self):
        """Identifies project framework or language."""
        if not self.project_path.exists():
            return "generic"

        # Laravel Detection
        if (self.project_path / 'artisan').exists() and (self.project_path / 'composer.json').exists():
            return "laravel"

        # Node / Next / Nest Detection
        pkg_path = self.project_path / 'package.json'
        if pkg_path.exists():
            try:
                with open(pkg_path, 'r', encoding='utf-8') as f:
                    pkg = json.load(f)
                    deps = {**pkg.get('dependencies', {}), **pkg.get('devDependencies', {})}
                    if 'next' in deps:
                        return "nextjs"
                    if '@nestjs/core' in deps:
                        return "nestjs"
            except Exception:
                pass
            return "nodejs"

        # Python Framework Detection
        if (self.project_path / 'manage.py').exists():
            return "django"
        if (self.project_path / 'pyproject.toml').exists() or (self.project_path / 'requirements.txt').exists():
            return "python"

        # Rust & Go
        if (self.project_path / 'Cargo.toml').exists():
            return "rust"
        if (self.project_path / 'go.mod').exists():
            return "go"

        return "generic"

    @staticmethod
    def format_size(size_bytes):
        if size_bytes >= 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        elif size_bytes >= 1024:
            return f"{size_bytes / 1024:.1f} KB"
        return f"{size_bytes} B"

    def should_include_file(self, file_path):
        name = file_path.name
        if name in self.BASE_EXCLUDE_FILES or name.startswith('.'):
            if name not in {'.env', '.env.local', '.env.example'}:
                return False

        # Match extension (handles single .py or compound .blade.php)
        suffixes = ''.join(file_path.suffixes).lower()
        suffix = file_path.suffix.lower()

        if suffix in self.active_extensions or suffixes in self.active_extensions or name.lower() in self.active_extensions:
            return True
        return False

    def should_include_directory(self, dir_path):
        rel_str = str(dir_path.relative_to(self.project_path)).replace('\\', '/')
        if dir_path.name in self.BASE_EXCLUDE_DIRS or rel_str in self.BASE_EXCLUDE_DIRS:
            return False
        return True

    def read_file_content(self, file_path):
        for enc in ['utf-8', 'utf-8-sig', 'latin1', 'cp1252']:
            try:
                with open(file_path, 'r', encoding=enc) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeError):
                continue
            except Exception as e:
                return f"[Error reading file: {e}]"
        return "[Binary or unreadable file content]"

    def extract(self):
        files_data = []
        for root, dirs, files in os.walk(self.project_path):
            dirs[:] = [d for d in dirs if self.should_include_directory(Path(root) / d)]
            for file in files:
                fpath = Path(root) / file
                if self.should_include_file(fpath):
                    try:
                        rel_path = fpath.relative_to(self.project_path)
                        content = self.read_file_content(fpath)
                        files_data.append({
                            'path': str(rel_path).replace('\\', '/'),
                            'content': content,
                            'size': fpath.stat().st_size
                        })
                    except Exception:
                        pass

        # Sort files alphabetically with root files first
        files_data.sort(key=lambda x: (len(x['path'].split('/')) > 1, x['path'].lower()))

        # Build output string
        output = []
        total_size = sum(f['size'] for f in files_data)
        output.append(f"{self.project_type.upper()} Codebase Extraction")
        output.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        output.append(f"Project Root: {self.project_path.name}")
        output.append(f"Files Extracted: {len(files_data)} ({self.format_size(total_size)})")
        output.append("=" * 80 + "\n")

        for f in files_data:
            size_tag = f" ({self.format_size(f['size'])})" if self.show_file_sizes else ""
            output.append(f"### {f['path']}{size_tag} :\n")
            output.append("```")
            output.append(f['content'])
            if not f['content'].endswith('\n'):
                output.append("")
            output.append("```\n")

        return "\n".join(output), len(files_data), total_size

# ==============================================================================
# MODERN TKINTER APPLICATION
# ==============================================================================
BaseTk = TkinterDnD.Tk if DND_AVAILABLE else tk.Tk

class ModernExtractorApp(BaseTk):
    def __init__(self):
        super().__init__()
        self.title("Universal Code Extractor & Prompt Framer")
        self.geometry("1100x860")
        self.minsize(850, 700)
        self.configure(bg=THEME["bg"])

        self.selected_path = None
        self.extracted_content = ""
        self.active_extensions = set(ProjectCodeExtractor.DEFAULT_EXTENSIONS)
        self.badge_buttons = {}

        self.init_ui()

    def init_ui(self):
        # Header Toolbar
        header = tk.Frame(self, bg=THEME["surface"], height=55)
        header.pack(fill=tk.X, side=tk.TOP)
        header.pack_propagate(False)

        title_lbl = tk.Label(
            header, text="⚡ Codebase Extractor & Prompt Builder",
            font=("Segoe UI", 13, "bold"), fg=THEME["accent"], bg=THEME["surface"]
        )
        title_lbl.pack(side=tk.LEFT, padx=20)

        self.type_badge = tk.Label(
            header, text="No Project Loaded",
            font=("Segoe UI", 9, "bold"), fg=THEME["subtext"], bg=THEME["overlay"],
            padx=10, pady=4
        )
        self.type_badge.pack(side=tk.RIGHT, padx=20)

        # Main Body Frame
        main_body = tk.Frame(self, bg=THEME["bg"])
        main_body.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)

        # -------------------------------------------------------------
        # 1. TOP TEXT AREA (Pre-Prompt)
        # -------------------------------------------------------------
        pre_label_frame = tk.Frame(main_body, bg=THEME["bg"])
        pre_label_frame.pack(fill=tk.X, pady=(0, 4))

        tk.Label(
            pre_label_frame, text="▲ PRE-PROMPT (Instructions before code)",
            font=("Segoe UI", 9, "bold"), fg=THEME["subtext"], bg=THEME["bg"]
        ).pack(side=tk.LEFT)

        self.top_text = ScrolledText(
            main_body, height=4, font=("Consolas", 10),
            bg=THEME["surface"], fg=THEME["text"], insertbackground=THEME["text"],
            relief=tk.FLAT, bd=0, highlightthickness=1, highlightbackground=THEME["overlay"]
        )
        self.top_text.pack(fill=tk.X, pady=(0, 10))
        self.top_text.insert(
            tk.END, "You are a senior software architect. Analyze the following codebase for patterns, bugs, and improvements:\n"
        )

        # -------------------------------------------------------------
        # 2. CENTER SECTION: DROP ZONE & FILTER BADGES
        # -------------------------------------------------------------
        center_frame = tk.Frame(main_body, bg=THEME["surface"], bd=0, highlightthickness=1, highlightbackground=THEME["overlay"])
        center_frame.pack(fill=tk.X, pady=5)

        # Drag and Drop Box
        self.drop_zone = tk.Frame(
            center_frame, bg=THEME["drop_bg"],
            height=90, cursor="hand2", bd=0
        )
        self.drop_zone.pack(fill=tk.X, padx=15, pady=(15, 10))
        self.drop_zone.pack_propagate(False)

        dnd_hint = "📂 Drag & Drop Project Folder Here\n(Or click to browse directory)"
        self.drop_label = tk.Label(
            self.drop_zone, text=dnd_hint,
            font=("Segoe UI", 11, "bold"), fg=THEME["text"], bg=THEME["drop_bg"]
        )
        self.drop_label.pack(expand=True)

        # Attach Click and Drag-and-Drop Handlers
        self.drop_zone.bind("<Button-1>", lambda e: self.browse_directory())
        self.drop_label.bind("<Button-1>", lambda e: self.browse_directory())

        if DND_AVAILABLE:
            self.drop_zone.drop_target_register(DND_FILES)
            self.drop_zone.dnd_bind('<<Drop>>', self.handle_dnd_drop)
            self.drop_zone.dnd_bind('<<DragEnter>>', lambda e: self.drop_zone.configure(bg=THEME["drop_active"]))
            self.drop_zone.dnd_bind('<<DragLeave>>', lambda e: self.drop_zone.configure(bg=THEME["drop_bg"]))

        # Extension Filter Badges Area
        badge_header = tk.Frame(center_frame, bg=THEME["surface"])
        badge_header.pack(fill=tk.X, padx=15, pady=(5, 5))

        tk.Label(
            badge_header, text="File Extension Filter Badges (Click to toggle on/off):",
            font=("Segoe UI", 8, "bold"), fg=THEME["subtext"], bg=THEME["surface"]
        ).pack(side=tk.LEFT)

        # Custom extension input
        self.new_ext_entry = tk.Entry(
            badge_header, font=("Segoe UI", 9), width=10,
            bg=THEME["overlay"], fg=THEME["text"], insertbackground=THEME["text"],
            bd=0, highlightthickness=1, highlightbackground=THEME["overlay"]
        )
        self.new_ext_entry.pack(side=tk.RIGHT, padx=(5, 0))
        self.new_ext_entry.insert(0, ".ext")
        self.new_ext_entry.bind("<FocusIn>", lambda e: self.new_ext_entry.delete(0, tk.END) if self.new_ext_entry.get() == ".ext" else None)
        self.new_ext_entry.bind("<Return>", lambda e: self.add_custom_badge())

        add_badge_btn = tk.Button(
            badge_header, text="+ Add", font=("Segoe UI", 8, "bold"),
            bg=THEME["accent"], fg=THEME["btn_text"], relief=tk.FLAT,
            command=self.add_custom_badge, cursor="hand2", padx=6
        )
        add_badge_btn.pack(side=tk.RIGHT)

        # Badges Container
        self.badges_frame = tk.Frame(center_frame, bg=THEME["surface"])
        self.badges_frame.pack(fill=tk.X, padx=15, pady=(0, 10))
        self.render_badges()

        # Center Bottom Options (Show sizes checkbox, etc.)
        options_row = tk.Frame(center_frame, bg=THEME["surface"])
        options_row.pack(fill=tk.X, padx=15, pady=(0, 12))

        self.show_size_var = tk.BooleanVar(value=True)
        size_cb = tk.Checkbutton(
            options_row, text="Include File Sizes in Code Headers",
            variable=self.show_size_var, font=("Segoe UI", 9),
            bg=THEME["surface"], fg=THEME["text"], selectcolor=THEME["overlay"],
            activebackground=THEME["surface"], activeforeground=THEME["text"]
        )
        size_cb.pack(side=tk.LEFT)

        self.extract_btn = tk.Button(
            options_row, text="⚡ Extract Source Files", font=("Segoe UI", 9, "bold"),
            bg=THEME["btn_primary"], fg=THEME["btn_text"], relief=tk.FLAT,
            padx=14, pady=3, command=self.run_extraction, cursor="hand2"
        )
        self.extract_btn.pack(side=tk.RIGHT)

        # -------------------------------------------------------------
        # 3. BOTTOM TEXT AREA (Post-Prompt)
        # -------------------------------------------------------------
        post_label_frame = tk.Frame(main_body, bg=THEME["bg"])
        post_label_frame.pack(fill=tk.X, pady=(10, 4))

        tk.Label(
            post_label_frame, text="▼ POST-PROMPT (Instructions after code)",
            font=("Segoe UI", 9, "bold"), fg=THEME["subtext"], bg=THEME["bg"]
        ).pack(side=tk.LEFT)

        self.bottom_text = ScrolledText(
            main_body, height=4, font=("Consolas", 10),
            bg=THEME["surface"], fg=THEME["text"], insertbackground=THEME["text"],
            relief=tk.FLAT, bd=0, highlightthickness=1, highlightbackground=THEME["overlay"]
        )
        self.bottom_text.pack(fill=tk.X, pady=(0, 10))
        self.bottom_text.insert(
            tk.END, "Based on the code above, provide concrete suggestions and identify potential performance bottlenecks."
        )

        # -------------------------------------------------------------
        # 4. ACTION BAR & CLIPBOARD / SAVE CONTROLS
        # -------------------------------------------------------------
        actions_bar = tk.Frame(main_body, bg=THEME["bg"])
        actions_bar.pack(fill=tk.X, pady=(5, 0))

        # Copy Entire Prompt (Top Prompt + Extracted Code + Bottom Prompt)
        copy_all_btn = tk.Button(
            actions_bar, text="📋 Copy Full Context (Top + Code + Bottom)",
            font=("Segoe UI", 9, "bold"), bg=THEME["accent"], fg=THEME["btn_text"],
            relief=tk.FLAT, padx=12, pady=7, command=self.copy_full_context, cursor="hand2"
        )
        copy_all_btn.pack(side=tk.LEFT, padx=(0, 8))

        # Copy Extracted Code Only
        copy_code_btn = tk.Button(
            actions_bar, text="📋 Copy Code Only",
            font=("Segoe UI", 9), bg=THEME["overlay"], fg=THEME["text"],
            relief=tk.FLAT, padx=12, pady=7, command=self.copy_code_only, cursor="hand2"
        )
        copy_code_btn.pack(side=tk.LEFT, padx=(0, 8))

        # Preview Button
        preview_btn = tk.Button(
            actions_bar, text="👁️ Preview Output",
            font=("Segoe UI", 9), bg=THEME["overlay"], fg=THEME["text"],
            relief=tk.FLAT, padx=12, pady=7, command=self.open_preview_modal, cursor="hand2"
        )
        preview_btn.pack(side=tk.LEFT, padx=(0, 8))

        # Save to File
        save_file_btn = tk.Button(
            actions_bar, text="💾 Save Prompt to File",
            font=("Segoe UI", 9), bg=THEME["overlay"], fg=THEME["text"],
            relief=tk.FLAT, padx=12, pady=7, command=self.save_to_file, cursor="hand2"
        )
        save_file_btn.pack(side=tk.RIGHT)

        # Bottom Status Bar
        self.status_var = tk.StringVar(value="Ready. Select or drag a project directory to begin.")
        status_bar = tk.Label(
            self, textvariable=self.status_var, font=("Segoe UI", 8),
            fg=THEME["subtext"], bg=THEME["surface"], anchor=tk.W, padx=15, pady=4
        )
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    # =============================================================
    # BADGE RENDERING & INTERACTION
    # =============================================================
    def render_badges(self):
        for widget in self.badges_frame.winfo_children():
            widget.destroy()

        self.badge_buttons = {}
        for ext in sorted(self.active_extensions.union(set(ProjectCodeExtractor.DEFAULT_EXTENSIONS))):
            is_active = ext in self.active_extensions
            btn_bg = THEME["active_badge"] if is_active else THEME["overlay"]
            btn_fg = THEME["active_text"] if is_active else THEME["subtext"]

            btn = tk.Button(
                self.badges_frame, text=ext, font=("Segoe UI", 8, "bold"),
                bg=btn_bg, fg=btn_fg, relief=tk.FLAT, padx=6, pady=2,
                cursor="hand2", bd=0,
                command=lambda e=ext: self.toggle_badge(e)
            )
            btn.pack(side=tk.LEFT, padx=3, pady=3)
            self.badge_buttons[ext] = btn

    def toggle_badge(self, ext):
        if ext in self.active_extensions:
            self.active_extensions.remove(ext)
        else:
            self.active_extensions.add(ext)
        self.render_badges()

    def add_custom_badge(self):
        val = self.new_ext_entry.get().strip().lower()
        if val and val != ".ext":
            if not val.startswith('.'):
                val = '.' + val
            self.active_extensions.add(val)
            self.new_ext_entry.delete(0, tk.END)
            self.render_badges()

    # =============================================================
    # DIRECTORY SELECTION & DRAG-AND-DROP
    # =============================================================
    def handle_dnd_drop(self, event):
        path_str = event.data.strip()
        # Clean paths with curly braces (Windows DND behavior)
        if path_str.startswith('{') and path_str.endswith('}'):
            path_str = path_str[1:-1]
        
        path = Path(path_str)
        if path.is_dir():
            self.set_project(path)
        else:
            messagebox.showwarning("Invalid Path", "Please drop a folder directory, not a file.")

    def browse_directory(self):
        folder = filedialog.askdirectory(title="Select Project Directory")
        if folder:
            self.set_project(Path(folder))

    def set_project(self, folder_path):
        self.selected_path = folder_path
        self.drop_label.configure(
            text=f"📁 {self.selected_path.name}\n({self.selected_path})",
            fg=THEME["accent"]
        )
        extractor = ProjectCodeExtractor(self.selected_path, self.active_extensions)
        self.type_badge.configure(
            text=f"Detected: {extractor.project_type.upper()}",
            fg=THEME["active_text"], bg=THEME["accent"]
        )
        self.status_var.set(f"Selected: {self.selected_path}. Click 'Extract Source Files' to process.")

    # =============================================================
    # CODE EXTRACTION
    # =============================================================
    def run_extraction(self):
        if not self.selected_path or not self.selected_path.exists():
            messagebox.showerror("Error", "Please select or drop a valid project directory first.")
            return

        self.status_var.set("Extracting codebase files...")
        self.extract_btn.configure(state=tk.DISABLED, text="⏳ Processing...")

        def worker():
            try:
                extractor = ProjectCodeExtractor(
                    self.selected_path,
                    self.active_extensions,
                    show_file_sizes=self.show_size_var.get()
                )
                content, count, size = extractor.extract()
                self.extracted_content = content

                def on_done():
                    self.extract_btn.configure(state=tk.NORMAL, text="⚡ Extract Source Files")
                    self.status_var.set(
                        f"✅ Done! Extracted {count} files ({extractor.format_size(size)})."
                    )
                    messagebox.showinfo("Extraction Complete", f"Successfully extracted {count} files!\nYou can now copy or save your prompt.")

                self.after(0, on_done)
            except Exception as e:
                def on_err():
                    self.extract_btn.configure(state=tk.NORMAL, text="⚡ Extract Source Files")
                    self.status_var.set("Extraction failed.")
                    messagebox.showerror("Extraction Error", str(e))
                self.after(0, on_err)

        threading.Thread(target=worker, daemon=True).start()

    # =============================================================
    # COMPOSITION & ACTIONS (COPY / SAVE / PREVIEW)
    # =============================================================
    def assemble_full_prompt(self):
        pre_prompt = self.top_text.get("1.0", tk.END).strip()
        post_prompt = self.bottom_text.get("1.0", tk.END).strip()
        code_content = self.extracted_content.strip()

        parts = []
        if pre_prompt:
            parts.append(pre_prompt)
        if code_content:
            parts.append(code_content)
        if post_prompt:
            parts.append(post_prompt)

        return "\n\n" + ("\n\n" + "="*80 + "\n\n").join(parts) + "\n"

    def copy_full_context(self):
        if not self.extracted_content:
            messagebox.showwarning("Warning", "Please run extraction first before copying.")
            return
        full_text = self.assemble_full_prompt()
        self.clipboard_clear()
        self.clipboard_append(full_text)
        self.status_var.set("📋 Full Prompt (Top + Code + Bottom) copied to clipboard!")

    def copy_code_only(self):
        if not self.extracted_content:
            messagebox.showwarning("Warning", "Please run extraction first before copying.")
            return
        self.clipboard_clear()
        self.clipboard_append(self.extracted_content)
        self.status_var.set("📋 Extracted Code copied to clipboard!")

    def save_to_file(self):
        if not self.extracted_content:
            messagebox.showwarning("Warning", "Please extract code before saving.")
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt"), ("Markdown Files", "*.md"), ("All Files", "*.*")],
            initialfile=f"{self.selected_path.name if self.selected_path else 'project'}-prompt.txt"
        )
        if file_path:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(self.assemble_full_prompt())
            self.status_var.set(f"💾 Saved prompt context to {Path(file_path).name}")

    def open_preview_modal(self):
        """Displays a scrollable modal showing the assembled output."""
        if not self.extracted_content:
            messagebox.showinfo("Preview", "Extract files first to preview output.")
            return

        preview_win = tk.Toplevel(self)
        preview_win.title("Output Preview")
        preview_win.geometry("850x650")
        preview_win.configure(bg=THEME["bg"])

        text_preview = ScrolledText(
            preview_win, font=("Consolas", 9),
            bg=THEME["surface"], fg=THEME["text"],
            relief=tk.FLAT, bd=0
        )
        text_preview.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)
        text_preview.insert(tk.END, self.assemble_full_prompt())
        text_preview.configure(state=tk.DISABLED)


if __name__ == "__main__":
    app = ModernExtractorApp()
    app.mainloop()