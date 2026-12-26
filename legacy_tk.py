#!/usr/bin/env python3
"""Native cross-platform Desktop App (macOS & Windows) using built-in tkinter."""

import os
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

import core

THEMES = {
    "dark": {
        "BG": "#0b1120",
        "SIDEBAR_BG": "#0b1120",
        "CARD": "#151d2e",
        "BORDER": "#243045",
        "INPUT_BG": "#111827",
        "TEXT": "#f1f5f9",
        "MUTED": "#94a3b8",
        "ACCENT": "#2563eb",
        "ACCENT_HOVER": "#1d4ed8",
        "BTN_BG": "#1e293b",
        "BTN_HOVER": "#283548",
        "BTN_DIS_BG": "#161f30",
        "BTN_DIS_FG": "#64748b",
        "GREEN_DOT": "#22c55e",
        "RED_DOT": "#ef4444",
        "AMBER_DOT": "#f59e0b",
        "ERR_FG": "#f87171",
        "SHIMMER_BASE": "#1e293b",
        "SHIMMER_HI": "#334155",
        "ROW_PULSE_A": "#283548",
        "ROW_PULSE_B": "#1a2436",
    },
    "light": {
        "BG": "#f1f5f9",
        "SIDEBAR_BG": "#e2e8f0",
        "CARD": "#ffffff",
        "BORDER": "#cbd5e1",
        "INPUT_BG": "#f8fafc",
        "TEXT": "#0f172a",
        "MUTED": "#475569",
        "ACCENT": "#2563eb",
        "ACCENT_HOVER": "#1d4ed8",
        "BTN_BG": "#f8fafc",
        "BTN_HOVER": "#e2e8f0",
        "BTN_DIS_BG": "#e2e8f0",
        "BTN_DIS_FG": "#94a3b8",
        "GREEN_DOT": "#16a34a",
        "RED_DOT": "#dc2626",
        "AMBER_DOT": "#d97706",
        "ERR_FG": "#dc2626",
        "SHIMMER_BASE": "#e2e8f0",
        "SHIMMER_HI": "#cbd5e1",
        "ROW_PULSE_A": "#e2e8f0",
        "ROW_PULSE_B": "#f1f5f9",
    },
}

BG = SIDEBAR_BG = CARD = BORDER = INPUT_BG = TEXT = MUTED = ""
ACCENT = ACCENT_HOVER = BTN_BG = BTN_HOVER = BTN_DIS_BG = BTN_DIS_FG = ""
GREEN_DOT = RED_DOT = AMBER_DOT = ERR_FG = ""
SHIMMER_BASE = SHIMMER_HI = ROW_PULSE_A = ROW_PULSE_B = ""


def _apply_theme_colors(theme_name: str) -> str:
    name = theme_name if theme_name in THEMES else "dark"
    palette = THEMES[name]
    globals().update(palette)
    return name


def _load_theme_pref() -> str:
    try:
        saved = core._load_app_state().get("theme", "dark")
        return saved if saved in THEMES else "dark"
    except Exception:
        return "dark"


def _save_theme_pref(theme_name: str) -> None:
    try:
        state = core._load_app_state()
        state["theme"] = theme_name
        core._save_app_state(state)
    except Exception:
        pass


_apply_theme_colors("dark")


def make_button(parent, text, command, variant="default", padx=14, pady=7):
    """Cross-platform colored button using Frame+Label."""
    if variant == "primary":
        bg, hover, fg, border = ACCENT, ACCENT_HOVER, "#ffffff", ACCENT
    else:
        bg, hover, fg, border = BTN_BG, BTN_HOVER, TEXT, BORDER

    frame = tk.Frame(parent, bg=border, padx=1, pady=1, cursor="hand2")
    lbl = tk.Label(
        frame,
        text=text,
        bg=bg,
        fg=fg,
        font=("TkDefaultFont", 10, "bold" if variant == "primary" else "normal"),
        padx=padx,
        pady=pady,
        cursor="hand2",
    )
    lbl.pack(fill=tk.BOTH, expand=True)

    def on_enter(_e):
        if not getattr(frame, "_disabled", False):
            lbl.config(bg=hover)

    def on_leave(_e):
        if not getattr(frame, "_disabled", False):
            lbl.config(bg=bg)

    def on_click(_e):
        if not getattr(frame, "_disabled", False):
            command()

    for w in (frame, lbl):
        w.bind("<Enter>", on_enter)
        w.bind("<Leave>", on_leave)
        w.bind("<Button-1>", on_click)

    frame._label = lbl
    frame._disabled = False
    frame._bg = bg
    frame._fg = fg
    return frame


def set_button_enabled(frame, enabled: bool) -> None:
    frame._disabled = not enabled
    cursor = "hand2" if enabled else ""
    frame.config(cursor=cursor)
    frame._label.config(
        cursor=cursor,
        fg=frame._fg if enabled else BTN_DIS_FG,
        bg=frame._bg if enabled else BTN_DIS_BG,
    )


def make_card(parent, padx=18, pady=16):
    outer = tk.Frame(parent, bg=BORDER, padx=1, pady=1)
    inner = tk.Frame(outer, bg=CARD, padx=padx, pady=pady)
    inner.pack(fill=tk.BOTH, expand=True)
    return outer, inner


def resource_path(rel_path: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel_path


class ShimmerBar(tk.Canvas):
    """Animated skeleton shimmer bar shown while loading."""

    def __init__(self, parent, width=140, height=16, bg=CARD):
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0, bd=0)
        self._bar_w = width
        self._bar_h = height
        self._pos = -60
        self._running = False
        self._after_id = None
        self._base = SHIMMER_BASE
        self._hi = SHIMMER_HI

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._tick()

    def stop(self) -> None:
        self._running = False
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None

    def _tick(self) -> None:
        if not self._running or not self.winfo_exists():
            return
        self.delete("all")
        self.create_rectangle(0, 0, self._bar_w, self._bar_h, fill=self._base, outline="")
        self.create_rectangle(self._pos, 0, self._pos + 56, self._bar_h, fill=self._hi, outline="")
        self._pos += 10
        if self._pos > self._bar_w + 20:
            self._pos = -60
        self._after_id = self.after(35, self._tick)


class AddDomainDialog(tk.Toplevel):
    """Modal dialog for publishing a new domain."""

    def __init__(self, parent, on_submit, existing_domains=None):
        super().__init__(parent)
        self.title("Add domain")
        self.configure(bg=CARD)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.on_submit = on_submit
        self.root_domains = sorted(
            {".".join(d.split(".")[-2:]) for d in (existing_domains or []) if "." in d}
        )

        body = tk.Frame(self, bg=CARD, padx=20, pady=18)
        body.pack(fill=tk.BOTH, expand=True)
        body.columnconfigure(1, weight=1)

        # Domain
        tk.Label(body, text="Domain", bg=CARD, fg=TEXT, anchor="w").grid(
            row=0, column=0, sticky="w", padx=(0, 14), pady=(0, 10)
        )
        self.domain_var = tk.StringVar()
        self.domain_entry = tk.Entry(
            body,
            textvariable=self.domain_var,
            bg=INPUT_BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            width=36,
        )
        self.domain_entry.grid(row=0, column=1, sticky="ew", pady=(0, 10), ipady=5)
        self.domain_var.trace_add("write", lambda *_: self._sync_subdomain_hint())

        # Optional subdomain parent selector (shown when user types a label without '.')
        self.sub_lbl = tk.Label(body, text="Subdomain of", bg=CARD, fg=MUTED, anchor="w")
        self.sub_var = tk.StringVar(value=self.root_domains[0] if self.root_domains else "")
        self.sub_combo = ttk.Combobox(
            body,
            textvariable=self.sub_var,
            values=self.root_domains,
            state="readonly",
            style="Dark.TCombobox",
        )

        # Type
        tk.Label(body, text="Type", bg=CARD, fg=TEXT, anchor="w").grid(
            row=2, column=0, sticky="w", padx=(0, 14), pady=(0, 10)
        )
        self.type_var = tk.StringVar(value="Local app port")
        self.type_combo = ttk.Combobox(
            body,
            textvariable=self.type_var,
            values=["Local app port", "Static folder"],
            state="readonly",
            style="Dark.TCombobox",
        )
        self.type_combo.grid(row=2, column=1, sticky="ew", pady=(0, 10))
        self.type_combo.bind("<<ComboboxSelected>>", lambda _e: self._sync_type())

        # Port / Folder row
        self.target_lbl = tk.Label(body, text="Port", bg=CARD, fg=TEXT, anchor="w")
        self.target_lbl.grid(row=3, column=0, sticky="w", padx=(0, 14), pady=(0, 10))

        self.target_frame = tk.Frame(body, bg=CARD)
        self.target_frame.grid(row=3, column=1, sticky="ew", pady=(0, 10))
        self.target_frame.columnconfigure(0, weight=1)

        self.target_var = tk.StringVar()
        self.target_entry = tk.Entry(
            self.target_frame,
            textvariable=self.target_var,
            bg=INPUT_BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
        )
        self.target_entry.grid(row=0, column=0, sticky="ew", ipady=5)

        self.browse_btn = make_button(self.target_frame, "Browse", self._browse, padx=10, pady=4)

        # Also add www
        self.www_var = tk.BooleanVar(value=True)
        self.www_chk = tk.Checkbutton(
            body,
            text="Also add www",
            variable=self.www_var,
            bg=CARD,
            fg=TEXT,
            selectcolor=INPUT_BG,
            activebackground=CARD,
            activeforeground=TEXT,
            highlightthickness=0,
        )
        self.www_chk.grid(row=4, column=0, columnspan=2, sticky="w", pady=(2, 8))

        # Validation error
        self.err_var = tk.StringVar()
        self.err_lbl = tk.Label(body, textvariable=self.err_var, bg=CARD, fg=ERR_FG, anchor="w")
        self.err_lbl.grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 12))

        # Buttons
        btn_row = tk.Frame(body, bg=CARD)
        btn_row.grid(row=6, column=0, columnspan=2, sticky="e")
        make_button(btn_row, "Cancel", self.destroy, padx=14, pady=6).pack(side=tk.RIGHT)
        make_button(btn_row, "Publish", self._submit, variant="primary", padx=16, pady=6).pack(
            side=tk.RIGHT, padx=(0, 8)
        )

        self.domain_entry.focus_set()
        self.bind("<Return>", lambda _e: self._submit())
        self.bind("<Escape>", lambda _e: self.destroy())

    def _sync_subdomain_hint(self):
        val = self.domain_var.get().strip()
        if val and "." not in val and " " not in val and self.root_domains:
            self.sub_lbl.grid(row=1, column=0, sticky="w", padx=(0, 14), pady=(0, 10))
            self.sub_combo.grid(row=1, column=1, sticky="ew", pady=(0, 10))
        else:
            self.sub_lbl.grid_forget()
            self.sub_combo.grid_forget()

    def _sync_type(self):
        if self.type_var.get() == "Static folder":
            self.target_lbl.config(text="Folder")
            self.browse_btn.grid(row=0, column=1, padx=(8, 0))
        else:
            self.target_lbl.config(text="Port")
            self.browse_btn.grid_forget()

    def _browse(self):
        folder = filedialog.askdirectory(parent=self, title="Select static website folder")
        if folder:
            self.target_var.set(folder)

    def _submit(self):
        domain = self.domain_var.get().strip().lower()
        if domain and "." not in domain and " " not in domain and self.root_domains and self.sub_var.get():
            domain = f"{domain}.{self.sub_var.get()}"
        if not domain or "." not in domain or " " in domain:
            self.err_var.set("Enter a valid domain name (e.g. example.com).")
            return

        is_static = self.type_var.get() == "Static folder"
        target = self.target_var.get().strip()
        if is_static:
            if not target or not Path(target).is_dir():
                self.err_var.set("Select an existing static website folder.")
                return
            mode = "static"
        else:
            if not target.isdigit() or not (1 <= int(target) <= 65535):
                self.err_var.set("Enter a port between 1 and 65535.")
                return
            mode = "port"

        self.err_var.set("")
        self.on_submit(domain, mode, target, self.www_var.get())
        self.destroy()


class HostManagerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("ZeroPort")
        self.geometry("980x640")
        self.minsize(480, 420)
        self.theme_name = _apply_theme_colors(_load_theme_pref())
        self.configure(bg=BG)
        self._apply_window_icon()
        self._setup_ttk_style()

        self.state_data = {}
        self.current_page = "dashboard"
        self.nav_buttons = {}
        self.pages = {}
        self._compact = False
        self._guide_prov_selected = "GoDaddy"
        self._guide_canvas = None
        self._last_logs_text = None
        self._logs_fix_flags = (False, False, False)

        self._build_ui()
        self.bind("<Configure>", self._on_resize)
        self.bind_all("<MouseWheel>", self._on_guide_mousewheel)
        self.refresh_state()

    def _on_guide_mousewheel(self, event) -> None:
        if self.current_page == "guide" and self._guide_canvas and self._guide_canvas.winfo_exists():
            delta = int(-1 * (event.delta / 120)) if abs(event.delta) >= 120 else (-1 if event.delta > 0 else 1)
            self._guide_canvas.yview_scroll(delta, "units")

    def _toggle_theme(self) -> None:
        new_theme = "light" if self.theme_name == "dark" else "dark"
        self.theme_name = _apply_theme_colors(new_theme)
        _save_theme_pref(self.theme_name)
        if hasattr(self, "guide_prov_var"):
            self._guide_prov_selected = self.guide_prov_var.get()
        if hasattr(self, "log_text") and self.log_text.winfo_exists():
            self._last_logs_text = self.log_text.get("1.0", tk.END).rstrip("\n")
        for bar in (
            getattr(self, "dash_cf_shimmer", None),
            getattr(self, "dash_caddy_shimmer", None),
            getattr(self, "dash_dom_shimmer", None),
        ):
            if bar is not None:
                bar.stop()
        self.configure(bg=BG)
        self._setup_ttk_style()
        prev_status = self.status_var.get() if hasattr(self, "status_var") else "Ready"
        prev_width = self.winfo_width()
        for child in self.winfo_children():
            child.destroy()
        self.nav_buttons = {}
        self.pages = {}
        self._compact = False
        self._build_ui()
        self.status_var.set(prev_status)
        if prev_width >= 100:
            self._apply_compact_layout(prev_width < 720)
        if self.state_data:
            self._apply_state(self.state_data)
        if self._last_logs_text is not None:
            self._restore_logs_view()

    def _restore_logs_view(self) -> None:
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.insert("1.0", (self._last_logs_text or "") + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)
        has_caddy, has_cf, has_port = self._logs_fix_flags
        for b in (self.fix_caddy_btn, self.fix_cf_btn, self.fix_setup_btn, self.fix_domains_btn):
            b.pack_forget()
        if has_caddy or has_port:
            self.fix_caddy_btn.pack(side=tk.LEFT, padx=(0, 8))
        if has_cf:
            self.fix_cf_btn.pack(side=tk.LEFT, padx=(0, 8))
            self.fix_setup_btn.pack(side=tk.LEFT, padx=(0, 8))
        if has_port:
            self.fix_domains_btn.pack(side=tk.LEFT)

    def _apply_window_icon(self) -> None:
        try:
            ico = resource_path("assets/zeroport-64.png")
            if ico.exists():
                img = tk.PhotoImage(file=str(ico))
                self.iconphoto(True, img)
                self._icon_img = img
        except Exception:
            pass

    def _setup_ttk_style(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Dark.Treeview",
            background=CARD,
            foreground=TEXT,
            fieldbackground=CARD,
            borderwidth=0,
            rowheight=32,
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=BTN_BG,
            foreground=MUTED,
            borderwidth=0,
            relief="flat",
            font=("TkDefaultFont", 10, "bold"),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", ACCENT)],
            foreground=[("selected", "#ffffff")],
        )
        style.configure(
            "Dark.TCombobox",
            fieldbackground=INPUT_BG,
            background=BTN_BG,
            foreground=TEXT,
            arrowcolor=TEXT,
            borderwidth=1,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", INPUT_BG)],
            foreground=[("readonly", TEXT)],
            background=[("readonly", BTN_BG)],
            selectbackground=[("readonly", ACCENT)],
            selectforeground=[("readonly", "#ffffff")],
        )
        self.option_add("*TCombobox*Listbox.background", CARD)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

    def _build_ui(self) -> None:
        # Root layout: top area (sidebar + content) + bottom status bar
        main_area = tk.Frame(self, bg=BG)
        main_area.pack(fill=tk.BOTH, expand=True)

        # Sidebar
        self.sidebar = tk.Frame(main_area, bg=SIDEBAR_BG, width=190, padx=14, pady=18)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)
        sidebar = self.sidebar

        # Brand
        brand = tk.Frame(sidebar, bg=SIDEBAR_BG)
        brand.pack(fill=tk.X, pady=(0, 22))
        try:
            ico = resource_path("assets/zeroport-40.png")
            if ico.exists():
                self._sidebar_logo = tk.PhotoImage(file=str(ico))
                tk.Label(brand, image=self._sidebar_logo, bg=SIDEBAR_BG).pack(side=tk.LEFT, padx=(0, 8))
        except Exception:
            pass
        tk.Label(
            brand,
            text="ZeroPort",
            bg=SIDEBAR_BG,
            fg=TEXT,
            font=("TkDefaultFont", 16, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT)

        # Nav items
        for key, label in [
            ("dashboard", "Dashboard"),
            ("domains", "Domains"),
            ("services", "Services"),
            ("logs", "Logs"),
            ("guide", "Setup Guide"),
        ]:
            btn = tk.Label(
                sidebar,
                text=label,
                bg=SIDEBAR_BG,
                fg=MUTED,
                font=("TkDefaultFont", 11),
                anchor="w",
                padx=14,
                pady=9,
                cursor="hand2",
            )
            btn.pack(fill=tk.X, pady=2)
            btn.bind("<Button-1>", lambda _e, k=key: self._switch_page(k))
            self.nav_buttons[key] = btn

        # Theme toggle & Refresh status at bottom of sidebar
        refresh_wrap = tk.Frame(sidebar, bg=SIDEBAR_BG)
        refresh_wrap.pack(side=tk.BOTTOM, fill=tk.X)
        theme_label = "☀ Light mode" if self.theme_name == "dark" else "🌙 Dark mode"
        self.theme_btn = make_button(refresh_wrap, theme_label, self._toggle_theme, padx=12, pady=6)
        self.theme_btn.pack(fill=tk.X, pady=(0, 8))
        make_button(refresh_wrap, "Refresh status", self.refresh_state, padx=12, pady=6).pack(fill=tk.X)

        # Vertical divider
        tk.Frame(main_area, bg=BORDER, width=1).pack(side=tk.LEFT, fill=tk.Y)

        # Content container
        self.content = tk.Frame(main_area, bg=BG, padx=26, pady=22)
        self.content.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._build_dashboard_page()
        self._build_domains_page()
        self._build_services_page()
        self._build_logs_page()
        self._build_guide_page()
        for page in self.pages.values():
            page.place(relx=0, rely=0, relwidth=1, relheight=1)

        # Bottom status bar
        tk.Frame(self, bg=BORDER, height=1).pack(fill=tk.X)
        status_bar = tk.Frame(self, bg=BG, padx=12, pady=4)
        status_bar.pack(fill=tk.X)
        self.status_var = tk.StringVar(value="Ready")
        tk.Label(
            status_bar,
            textvariable=self.status_var,
            bg=BG,
            fg=MUTED,
            font=("TkDefaultFont", 9),
            anchor="w",
        ).pack(side=tk.LEFT)

        self._switch_page(self.current_page)

    def _on_resize(self, event) -> None:
        if event.widget is not self:
            return
        compact = event.width < 720
        if compact == self._compact:
            return
        self._apply_compact_layout(compact)

    def _apply_compact_layout(self, compact: bool) -> None:
        self._compact = compact
        self.sidebar.config(width=136 if compact else 190)

        if compact:
            for i in range(3):
                self.dash_cards_row.columnconfigure(i, weight=1 if i == 0 else 0, uniform="")
            self.c1_outer.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 8))
            self.c2_outer.grid(row=1, column=0, sticky="ew", padx=0, pady=(0, 8))
            self.c3_outer.grid(row=2, column=0, sticky="ew", padx=0, pady=0)

            for i in range(4):
                self.dom_btn_bar.columnconfigure(i, weight=1 if i < 2 else 0, uniform="dom_btns" if i < 2 else "")
            self.add_dom_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 6))
            self.open_site_btn.grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=(0, 6))
            self.copy_dns_btn.grid(row=1, column=0, sticky="ew", padx=(0, 4))
            self.remove_dom_btn.grid(row=1, column=1, sticky="ew", padx=(4, 0))
        else:
            for i in range(3):
                self.dash_cards_row.columnconfigure(i, weight=1, uniform="dash_cards")
            self.c1_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=0)
            self.c2_outer.grid(row=0, column=1, sticky="nsew", padx=5, pady=0)
            self.c3_outer.grid(row=0, column=2, sticky="nsew", padx=(10, 0), pady=0)

            for i in range(4):
                self.dom_btn_bar.columnconfigure(i, weight=1, uniform="dom_btns")
            self.add_dom_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6), pady=0)
            self.open_site_btn.grid(row=0, column=1, sticky="ew", padx=6, pady=0)
            self.copy_dns_btn.grid(row=0, column=2, sticky="ew", padx=6, pady=0)
            self.remove_dom_btn.grid(row=0, column=3, sticky="ew", padx=(6, 0), pady=0)

    def _switch_page(self, key: str) -> None:
        self.current_page = key
        self.pages[key].tkraise()
        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.config(bg=ACCENT, fg="#ffffff", font=("TkDefaultFont", 11, "bold"))
            else:
                btn.config(bg=SIDEBAR_BG, fg=MUTED, font=("TkDefaultFont", 11))
        if key == "logs":
            self._load_logs()

    # ---------------- Dashboard ----------------
    def _build_dashboard_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["dashboard"] = page

        tk.Label(
            page, text="Dashboard", bg=BG, fg=TEXT, font=("TkDefaultFont", 18, "bold"), anchor="w"
        ).pack(fill=tk.X)
        tk.Label(
            page,
            text="Local services and tunnel overview",
            bg=BG,
            fg=MUTED,
            font=("TkDefaultFont", 10),
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 18))

        self.dash_cards_row = tk.Frame(page, bg=BG)
        self.dash_cards_row.pack(fill=tk.X)
        cards_row = self.dash_cards_row
        for i in range(3):
            cards_row.columnconfigure(i, weight=1, uniform="dash_cards")

        # Card 1: Cloudflare Tunnel
        self.c1_outer, c1 = make_card(cards_row)
        c1_outer = self.c1_outer
        c1_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        tk.Label(c1, text="Cloudflare Tunnel", bg=CARD, fg=TEXT, font=("TkDefaultFont", 10, "bold"), anchor="w").pack(fill=tk.X)
        self.dash_cf_shimmer = ShimmerBar(c1, width=140, height=18)
        self.dash_cf_status = tk.Label(c1, text="● Checking...", bg=CARD, fg=MUTED, font=("TkDefaultFont", 13, "bold"), anchor="w")
        self.dash_cf_sub = tk.Label(c1, text="", bg=CARD, fg=MUTED, font=("TkDefaultFont", 9), anchor="w")

        # Card 2: Caddy web server
        self.c2_outer, c2 = make_card(cards_row)
        c2_outer = self.c2_outer
        c2_outer.grid(row=0, column=1, sticky="nsew", padx=5)
        tk.Label(c2, text="Caddy web server", bg=CARD, fg=TEXT, font=("TkDefaultFont", 10, "bold"), anchor="w").pack(fill=tk.X)
        self.dash_caddy_shimmer = ShimmerBar(c2, width=140, height=18)
        self.dash_caddy_status = tk.Label(c2, text="● Checking...", bg=CARD, fg=MUTED, font=("TkDefaultFont", 13, "bold"), anchor="w")
        self.dash_caddy_sub = tk.Label(c2, text="", bg=CARD, fg=MUTED, font=("TkDefaultFont", 9), anchor="w")

        # Card 3: Domains
        self.c3_outer, c3 = make_card(cards_row)
        c3_outer = self.c3_outer
        c3_outer.grid(row=0, column=2, sticky="nsew", padx=(10, 0))
        tk.Label(c3, text="Domains", bg=CARD, fg=TEXT, font=("TkDefaultFont", 10, "bold"), anchor="w").pack(fill=tk.X)
        self.dash_dom_shimmer = ShimmerBar(c3, width=90, height=18)
        self.dash_dom_count = tk.Label(c3, text="0", bg=CARD, fg=TEXT, font=("TkDefaultFont", 15, "bold"), anchor="w")
        self.dash_dom_sub = tk.Label(c3, text="published hostnames", bg=CARD, fg=MUTED, font=("TkDefaultFont", 9), anchor="w")

        # Action buttons below cards
        self.dash_actions = tk.Frame(page, bg=BG)
        self.dash_actions.pack(fill=tk.X, pady=(16, 0))
        self.install_missing_btn = make_button(
            self.dash_actions, "Install missing tools", self._install_missing_tools, variant="primary"
        )
        self.setup_tunnel_btn = make_button(
            self.dash_actions, "Login & Setup Tunnel", self._setup_tunnel, variant="primary"
        )

    # ---------------- Domains ----------------
    def _build_domains_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["domains"] = page

        tk.Label(
            page, text="Domains", bg=BG, fg=TEXT, font=("TkDefaultFont", 18, "bold"), anchor="w"
        ).pack(fill=tk.X)
        tk.Label(
            page,
            text="Publish a static folder or a local application through your tunnel.",
            bg=BG,
            fg=MUTED,
            font=("TkDefaultFont", 10),
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 8))

        self.domains_empty_lbl = tk.Label(
            page,
            text='No domains yet. Select "Add domain" to publish your first site.',
            bg=BG,
            fg=MUTED,
            font=("TkDefaultFont", 10),
            anchor="w",
        )
        self.domains_shimmer = ShimmerBar(page, width=260, height=14, bg=BG)

        table_wrap = tk.Frame(page, bg=BORDER, padx=1, pady=1)
        table_wrap.pack(fill=tk.BOTH, expand=True, pady=(8, 14))
        self.domains_tree = ttk.Treeview(
            table_wrap,
            columns=("hostname", "service", "type"),
            show="headings",
            style="Dark.Treeview",
            selectmode="browse",
        )
        self.domains_tree.heading("hostname", text="Hostname")
        self.domains_tree.heading("service", text="Local service")
        self.domains_tree.heading("type", text="Type")
        self.domains_tree.column("hostname", width=240, anchor="w")
        self.domains_tree.column("service", width=260, anchor="w")
        self.domains_tree.column("type", width=160, anchor="w")
        self.domains_tree.pack(fill=tk.BOTH, expand=True)

        self.dom_btn_bar = tk.Frame(page, bg=BG)
        self.dom_btn_bar.pack(fill=tk.X)
        btn_bar = self.dom_btn_bar
        for i in range(4):
            btn_bar.columnconfigure(i, weight=1, uniform="dom_btns")

        self.add_dom_btn = make_button(btn_bar, "Add domain", self._open_add_domain, variant="primary")
        self.open_site_btn = make_button(btn_bar, "Open site", self._open_selected_site)
        self.copy_dns_btn = make_button(btn_bar, "Copy DNS target", self._copy_cname)
        self.remove_dom_btn = make_button(btn_bar, "Remove selected", self._remove_selected_domain)

        self.add_dom_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.open_site_btn.grid(row=0, column=1, sticky="ew", padx=6)
        self.copy_dns_btn.grid(row=0, column=2, sticky="ew", padx=6)
        self.remove_dom_btn.grid(row=0, column=3, sticky="ew", padx=(6, 0))

    # ---------------- Services ----------------
    def _build_services_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["services"] = page

        tk.Label(
            page, text="Services", bg=BG, fg=TEXT, font=("TkDefaultFont", 18, "bold"), anchor="w"
        ).pack(fill=tk.X)
        tk.Label(
            page,
            text="Control the local Caddy and Cloudflare processes.",
            bg=BG,
            fg=MUTED,
            font=("TkDefaultFont", 10),
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 18))

        self.svc_widgets = {}
        for key, title in [("caddy", "Caddy web server"), ("cloudflared", "Cloudflare Tunnel")]:
            tk.Label(page, text=title, bg=BG, fg=TEXT, font=("TkDefaultFont", 10, "bold"), anchor="w").pack(
                fill=tk.X, pady=(0, 6)
            )
            outer, inner = make_card(page, padx=16, pady=14)
            outer.pack(fill=tk.X, pady=(0, 16))

            status_lbl = tk.Label(inner, text="● Stopped", bg=CARD, fg=TEXT, font=("TkDefaultFont", 10), anchor="w")
            status_lbl.pack(fill=tk.X, pady=(0, 10))

            row = tk.Frame(inner, bg=CARD)
            row.pack(fill=tk.X)
            for i in range(5):
                row.columnconfigure(i, weight=1, uniform=f"svc_{key}")

            start_b = make_button(row, "Start", lambda k=key: self._svc(k, "start"))
            stop_b = make_button(row, "Stop", lambda k=key: self._svc(k, "stop"))
            restart_b = make_button(row, "Restart", lambda k=key: self._svc(k, "restart"))
            inst_b = make_button(row, "Install", lambda k=key: self._install_pkg(k), variant="primary")
            rem_b = make_button(row, "Remove", lambda k=key: self._remove_pkg(k))

            start_b.grid(row=0, column=0, sticky="ew", padx=(0, 6))
            stop_b.grid(row=0, column=1, sticky="ew", padx=6)
            restart_b.grid(row=0, column=2, sticky="ew", padx=6)
            inst_b.grid(row=0, column=3, sticky="ew", padx=6)
            rem_b.grid(row=0, column=4, sticky="ew", padx=(6, 0))

            self.svc_widgets[key] = (status_lbl, start_b, stop_b, restart_b, inst_b, rem_b)

        self.emergency_stop_btn = make_button(
            page, "Emergency Stop All", self._emergency_stop_all
        )
        self.emergency_stop_btn.pack(fill=tk.X, pady=(6, 0))

    # ---------------- Logs ----------------
    def _build_logs_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["logs"] = page

        tk.Label(
            page, text="Logs", bg=BG, fg=TEXT, font=("TkDefaultFont", 18, "bold"), anchor="w"
        ).pack(fill=tk.X)
        tk.Label(
            page,
            text="Runtime output and diagnostics.",
            bg=BG,
            fg=MUTED,
            font=("TkDefaultFont", 10),
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 12))

        wrap = tk.Frame(page, bg=BORDER, padx=1, pady=1)
        wrap.pack(fill=tk.BOTH, expand=True)
        self.log_text = tk.Text(
            wrap,
            width=1,
            height=1,
            bg=CARD,
            fg=TEXT,
            font=("Menlo" if sys.platform == "darwin" else "Consolas", 10),
            relief="flat",
            padx=12,
            pady=10,
            state=tk.DISABLED,
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        self.logs_fix_bar = tk.Frame(page, bg=BG)
        self.logs_fix_bar.pack(fill=tk.X, pady=(10, 0))
        self.fix_caddy_btn = make_button(
            self.logs_fix_bar, "Restart Caddy", lambda: self._svc("caddy", "restart"), variant="primary"
        )
        self.fix_cf_btn = make_button(
            self.logs_fix_bar, "Restart Tunnel", lambda: self._svc("cloudflared", "restart"), variant="primary"
        )
        self.fix_setup_btn = make_button(
            self.logs_fix_bar, "Setup Tunnel", self._setup_tunnel
        )
        self.fix_domains_btn = make_button(
            self.logs_fix_bar, "Check Domains", lambda: self._switch_page("domains")
        )

    # ---------------- Setup Guide ----------------
    def _build_guide_page(self) -> None:
        page = tk.Frame(self.content, bg=BG)
        self.pages["guide"] = page

        tk.Label(
            page, text="Setup Guide", bg=BG, fg=TEXT, font=("TkDefaultFont", 18, "bold"), anchor="w"
        ).pack(fill=tk.X)
        tk.Label(
            page,
            text="Keep your domain where you bought it. You only need to let Cloudflare manage its DNS.",
            bg=BG,
            fg=MUTED,
            font=("TkDefaultFont", 10),
            anchor="w",
        ).pack(fill=tk.X, pady=(2, 10))

        # Provider selector row
        prov_row = tk.Frame(page, bg=BG)
        prov_row.pack(fill=tk.X, pady=(0, 12))
        tk.Label(
            prov_row, text="Where did you buy your domain?", bg=BG, fg=TEXT, font=("TkDefaultFont", 10), anchor="w"
        ).pack(side=tk.LEFT, padx=(0, 12))

        providers = {
            "GoDaddy": "https://www.godaddy.com/help/edit-my-domain-nameservers-664",
            "Porkbun": "https://kb.porkbun.com/article/22-how-to-change-your-nameservers",
            "Namecheap": "https://www.namecheap.com/support/knowledgebase/article.aspx/767/10/how-to-change-dns-for-a-domain/",
            "Hostinger": "https://support.hostinger.com/en/articles/1863967-how-to-change-nameservers-at-hostinger",
            "Squarespace / Google": "https://support.squarespace.com/hc/en-us/articles/205812348-Advanced-DNS-settings",
            "Cloudflare": "https://dash.cloudflare.com/",
        }
        self.guide_prov_var = tk.StringVar(value=self._guide_prov_selected)
        prov_combo = ttk.Combobox(
            prov_row,
            textvariable=self.guide_prov_var,
            values=list(providers.keys()),
            state="readonly",
            style="Dark.TCombobox",
            width=26,
        )
        prov_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        canvas = tk.Canvas(page, bg=BG, highlightthickness=0, bd=0)
        self._guide_canvas = canvas
        scroll_frame = tk.Frame(canvas, bg=BG)
        scroll_frame.bind(
            "<Configure>",
            lambda _e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        win_id = canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        canvas.pack(fill=tk.BOTH, expand=True)

        # Step 1
        tk.Label(
            scroll_frame, text="Step 1 · Add your domain to Cloudflare", bg=BG, fg=TEXT, font=("TkDefaultFont", 10, "bold"), anchor="w"
        ).pack(fill=tk.X, pady=(0, 6))
        s1_outer, s1 = make_card(scroll_frame, padx=16, pady=12)
        s1_outer.pack(fill=tk.X, pady=(0, 14))
        tk.Label(
            s1,
            text="Create a free account and add your domain. Check that your email (MX) records were copied. Cloudflare then shows two nameservers.",
            bg=CARD,
            fg=TEXT,
            font=("TkDefaultFont", 10),
            justify=tk.LEFT,
            anchor="w",
            wraplength=640,
        ).pack(fill=tk.X, pady=(0, 10))
        make_button(s1, "Open Cloudflare", lambda: webbrowser.open("https://dash.cloudflare.com/"), padx=14, pady=6).pack(anchor="w")

        # Step 2 (dynamic provider)
        self.guide_step2_lbl = tk.Label(
            scroll_frame,
            text=f"Step 2 · Change nameservers at {self.guide_prov_var.get()}",
            bg=BG,
            fg=TEXT,
            font=("TkDefaultFont", 10, "bold"),
            anchor="w",
        )
        self.guide_step2_lbl.pack(fill=tk.X, pady=(0, 6))
        s2_outer, s2 = make_card(scroll_frame, padx=16, pady=12)
        s2_outer.pack(fill=tk.X, pady=(0, 14))
        tk.Label(
            s2,
            text="Turn DNSSEC off first, if it is on.\n"
            "1. Sign in where you bought the domain.\n"
            "2. Open the domain's settings.\n"
            "3. Find Nameservers (not \"DNS records\").\n"
            "4. Replace the old nameservers with the two that Cloudflare gave you, then save.",
            bg=CARD,
            fg=TEXT,
            font=("TkDefaultFont", 10),
            justify=tk.LEFT,
            anchor="w",
            wraplength=640,
        ).pack(fill=tk.X, pady=(0, 10))
        make_button(
            s2,
            "Open help page",
            lambda: webbrowser.open(providers.get(self.guide_prov_var.get(), "https://dash.cloudflare.com/")),
            padx=14,
            pady=6,
        ).pack(anchor="w")

        def _on_prov_change(_e):
            self._guide_prov_selected = self.guide_prov_var.get()
            self.guide_step2_lbl.config(text=f"Step 2 · Change nameservers at {self._guide_prov_selected}")

        prov_combo.bind("<<ComboboxSelected>>", _on_prov_change)

        # Step 3
        tk.Label(
            scroll_frame, text="Step 3 · Publish from ZeroPort", bg=BG, fg=TEXT, font=("TkDefaultFont", 10, "bold"), anchor="w"
        ).pack(fill=tk.X, pady=(0, 6))
        s3_outer, s3 = make_card(scroll_frame, padx=16, pady=12)
        s3_outer.pack(fill=tk.X, pady=(0, 14))
        tk.Label(
            s3,
            text="Wait until Cloudflare shows the domain as Active (up to 24 hours). Then sign in from the Dashboard and select \"Add domain\". ZeroPort creates the DNS record.",
            bg=CARD,
            fg=TEXT,
            font=("TkDefaultFont", 10),
            justify=tk.LEFT,
            anchor="w",
            wraplength=640,
        ).pack(fill=tk.X)

        # Extra domains / No DNS record
        tk.Label(
            scroll_frame,
            text='Only for extra domains, or "No DNS record"',
            bg=BG,
            fg=TEXT,
            font=("TkDefaultFont", 10, "bold"),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 6))
        s4_outer, s4 = make_card(scroll_frame, padx=16, pady=12)
        s4_outer.pack(fill=tk.X, pady=(0, 14))
        tk.Label(
            s4,
            text="Add this in Cloudflare → DNS, not at the company you bought the domain from.",
            bg=CARD,
            fg=TEXT,
            font=("TkDefaultFont", 10),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 8))

        self.guide_cname_var = tk.StringVar(value="Not set up yet")
        self.guide_tunnel_var = tk.StringVar(value="Not set up yet")

        for k_txt, v_obj in [
            ("Type", "CNAME"),
            ("Name", "@ for the main domain, or www, blog ..."),
            ("Target", self.guide_cname_var),
            ("Tunnel ID", self.guide_tunnel_var),
            ("Proxy status", "Proxied"),
        ]:
            r = tk.Frame(s4, bg=CARD)
            r.pack(fill=tk.X, pady=2)
            tk.Label(r, text=k_txt, bg=CARD, fg=MUTED, font=("TkDefaultFont", 10), width=13, anchor="w").pack(side=tk.LEFT)
            if isinstance(v_obj, tk.StringVar):
                tk.Label(r, textvariable=v_obj, bg=CARD, fg=TEXT, font=("TkDefaultFont", 10), anchor="w").pack(side=tk.LEFT, fill=tk.X, expand=True)
            else:
                tk.Label(r, text=v_obj, bg=CARD, fg=TEXT, font=("TkDefaultFont", 10), anchor="w").pack(side=tk.LEFT)

        cp_bar = tk.Frame(s4, bg=CARD)
        cp_bar.pack(fill=tk.X, pady=(10, 0))
        make_button(cp_bar, "Copy target", lambda: self._copy_text(self.guide_cname_var.get()), padx=14, pady=6).pack(side=tk.LEFT, padx=(0, 8))
        make_button(cp_bar, "Copy Tunnel ID", lambda: self._copy_text(self.guide_tunnel_var.get()), padx=14, pady=6).pack(side=tk.LEFT)

    # ---------------- Helpers & Actions ----------------
    def _format_log_line(self, line: str) -> str | None:
        s = line.strip()
        if not s:
            return None
        # Skip raw code tracebacks / stack traces
        if s.startswith(("Traceback ", "File \"", "raise ", "at 0x", "goroutine ", "panic:")):
            return None
        if any(tok in s for tok in ("Exception:", "Error:", ".py\", line ", "github.com/")):
            return None
        # Parse Caddy JSON logs into readable text
        if s.startswith("{") and s.endswith("}"):
            try:
                import json
                obj = json.loads(s)
                level = str(obj.get("level", "info")).upper()
                msg = obj.get("msg", "")
                err = obj.get("error", "")
                if level == "DEBUG":
                    return None
                if err:
                    return f"[{level}] {msg}: {err}" if msg else f"[{level}] {err}"
                return f"[{level}] {msg}" if msg else None
            except Exception:
                pass
        # Clean up cloudflared timestamps / noise
        for tag, label in ((" ERR ", "[ERROR] "), (" WRN ", "[WARN] "), (" INF ", "[INFO] ")):
            if tag in s:
                msg = s.split(tag, 1)[1].strip()
                if "Registered tunnel connection" in msg:
                    return "[INFO] Tunnel connected to Cloudflare"
                if "Connection" in msg and "terminated" in msg:
                    return f"[WARN] {msg}"
                return f"{label}{msg}"
        return s

    def _load_logs(self) -> None:
        def task():
            issues = []
            has_caddy = False
            has_cf = False
            has_port = False
            logs_dir = getattr(core, "LOGS_DIR", None)
            if logs_dir and logs_dir.exists():
                for p in sorted(logs_dir.glob("*.log")):
                    try:
                        raw_lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[-100:]
                        for ln in raw_lines:
                            fmt = self._format_log_line(ln)
                            if not fmt:
                                continue
                            low = fmt.lower()
                            is_issue = any(
                                k in low
                                for k in (
                                    "[error]",
                                    "[warn]",
                                    "failed",
                                    "refused",
                                    "already in use",
                                    "port",
                                    "bind",
                                    "cannot",
                                    "unable",
                                    "timeout",
                                    "terminated",
                                )
                            )
                            if not is_issue:
                                continue
                            if "caddy" in p.name or "caddy" in low:
                                has_caddy = True
                            if "cloudflared" in p.name or "tunnel" in low or "cloudflare" in low:
                                has_cf = True
                            if any(k in low for k in ("port", "already in use", "bind", "refused", "dial tcp")):
                                has_port = True
                            if not issues or issues[-1] != fmt:
                                issues.append(fmt)
                    except Exception:
                        pass
            text = "\n".join(issues[-40:]) if issues else "No Caddy, Cloudflare, or port issues detected."

            def do():
                self._last_logs_text = text
                self._logs_fix_flags = (has_caddy, has_cf, has_port)
                self._restore_logs_view()

            self.after(0, do)

        self._run_bg(task)

    def _append_log(self, msg: str) -> None:
        def do():
            self.log_text.config(state=tk.NORMAL)
            self.log_text.insert(tk.END, msg.rstrip() + "\n")
            self.log_text.see(tk.END)
            self.log_text.config(state=tk.DISABLED)

        self.after(0, do)

    def _set_status(self, msg: str) -> None:
        self.after(0, lambda: self.status_var.set(msg))

    def _run_bg(self, fn) -> None:
        threading.Thread(target=fn, daemon=True).start()

    def _show_loading_shimmer(self) -> None:
        self._set_status("Loading...")
        for lbl in (
            self.dash_cf_status,
            self.dash_cf_sub,
            self.dash_caddy_status,
            self.dash_caddy_sub,
            self.dash_dom_count,
            self.dash_dom_sub,
        ):
            lbl.pack_forget()
        for bar in (self.dash_cf_shimmer, self.dash_caddy_shimmer, self.dash_dom_shimmer):
            bar.pack(anchor="w", pady=(14, 34))
            bar.start()

    def _hide_loading_shimmer(self) -> None:
        for bar in (self.dash_cf_shimmer, self.dash_caddy_shimmer, self.dash_dom_shimmer):
            bar.stop()
            bar.pack_forget()
        self.dash_cf_status.pack(fill=tk.X, pady=(12, 4))
        self.dash_cf_sub.pack(fill=tk.X, pady=(0, 28))
        self.dash_caddy_status.pack(fill=tk.X, pady=(12, 4))
        self.dash_caddy_sub.pack(fill=tk.X, pady=(0, 28))
        self.dash_dom_count.pack(fill=tk.X, pady=(12, 4))
        self.dash_dom_sub.pack(fill=tk.X, pady=(0, 28))

    def refresh_state(self) -> None:
        self._show_loading_shimmer()

        def task():
            data = core.get_state()
            self.after(0, lambda: self._apply_state(data))

        self._run_bg(task)

    def _apply_state(self, data: dict) -> None:
        self._hide_loading_shimmer()
        self._set_status("Ready")
        self.state_data = data

        # Dashboard: Cloudflare Tunnel
        cf_inst = data["installed"]["cloudflared"]
        cf_svc = data["services"]["cloudflared"]
        if hasattr(self, "guide_tunnel_var"):
            self.guide_tunnel_var.set(data.get("tunnel_id") or "Not set up yet")
            self.guide_cname_var.set(data.get("cname_target") or "Not set up yet")
        if not data["tunnel_id"]:
            self.dash_cf_status.config(text="● Not set up", fg=AMBER_DOT)
            self.dash_cf_sub.config(text="")
        elif cf_svc["running"]:
            self.dash_cf_status.config(text="● Running", fg=GREEN_DOT)
            self.dash_cf_sub.config(text=f"Tunnel {data['tunnel_id']}")
        else:
            self.dash_cf_status.config(text="● Stopped", fg=RED_DOT)
            self.dash_cf_sub.config(text=f"Tunnel {data['tunnel_id']}")

        # Dashboard: Caddy
        ca_inst = data["installed"]["caddy"]
        ca_svc = data["services"]["caddy"]
        if not ca_inst["installed"]:
            self.dash_caddy_status.config(text="● Not installed", fg=AMBER_DOT)
            self.dash_caddy_sub.config(text="")
        elif ca_svc["running"]:
            self.dash_caddy_status.config(text="● Running", fg=GREEN_DOT)
            self.dash_caddy_sub.config(text=ca_inst.get("version") or "")
        else:
            self.dash_caddy_status.config(text="● Stopped", fg=RED_DOT)
            self.dash_caddy_sub.config(text=ca_inst.get("version") or "")

        # Dashboard: Domains count
        domains = data.get("domains", [])
        self.dash_dom_count.config(text=str(len(domains)))

        # Dashboard action buttons
        self.install_missing_btn.pack_forget()
        self.setup_tunnel_btn.pack_forget()
        if not (ca_inst["installed"] and cf_inst["installed"]):
            self.install_missing_btn.pack(fill=tk.X, pady=(0, 8))
        if not data["tunnel_id"]:
            self.setup_tunnel_btn.pack(fill=tk.X)

        # Domains table
        for item in self.domains_tree.get_children():
            self.domains_tree.delete(item)
        if not domains:
            self.domains_empty_lbl.pack(fill=tk.X, pady=(0, 4))
        else:
            self.domains_empty_lbl.pack_forget()
            for d in domains:
                host = d.get("hostname") or d.get("domain", "")
                svc_url = d.get("service") or f"http://127.0.0.1:{d.get('port', '')}"
                kind = d.get("type") or ("Static folder" if d.get("mode") == "static" else "Local app")
                self.domains_tree.insert("", tk.END, iid=host, values=(host, svc_url, kind))

        has_domains = len(domains) > 0
        set_button_enabled(self.open_site_btn, has_domains)
        set_button_enabled(self.copy_dns_btn, bool(data.get("cname_target")))
        set_button_enabled(self.remove_dom_btn, has_domains)

        # Services page
        for key in ("caddy", "cloudflared"):
            lbl, start_b, stop_b, restart_b, inst_b, rem_b = self.svc_widgets[key]
            svc = data["services"][key]
            inst = data["installed"][key]
            ver = inst.get("version") or ""
            if svc["running"]:
                lbl.config(text=f"● Running   {ver}".strip(), fg=GREEN_DOT)
                set_button_enabled(start_b, False)
                set_button_enabled(stop_b, True)
                set_button_enabled(restart_b, True)
            else:
                lbl.config(
                    text=f"● {'Stopped' if inst['installed'] else 'Not installed'}   {ver}".strip(),
                    fg=RED_DOT if inst["installed"] else AMBER_DOT,
                )
                set_button_enabled(start_b, inst["installed"])
                set_button_enabled(stop_b, False)
                set_button_enabled(restart_b, False)
            inst_b._label.config(text="Update" if inst["installed"] else "Install")
            set_button_enabled(rem_b, inst["installed"])

    def _install_pkg(self, name: str) -> None:
        def task():
            self._set_status(f"Installing {name}...")
            ok, msg = core.install_binary(name, log_cb=self._append_log)
            self._append_log(f"{name}: {msg}")
            self._set_status("Ready")
            self.after(0, self.refresh_state)

        self._run_bg(task)

    def _remove_pkg(self, name: str) -> None:
        def task():
            self._set_status(f"Removing {name}...")
            ok, msg = core.remove_binary(name, log_cb=self._append_log)
            self._append_log(f"{name}: {msg}")
            self._set_status("Ready")
            self.after(0, self.refresh_state)

        self._run_bg(task)

    def _install_missing_tools(self) -> None:
        def task():
            self._set_status("Installing missing tools...")
            for pkg in ("caddy", "cloudflared"):
                if not self.state_data.get("installed", {}).get(pkg, {}).get("installed"):
                    ok, msg = core.install_binary(pkg, log_cb=self._append_log)
                    self._append_log(f"{pkg}: {msg}")
            self._set_status("Ready")
            self.after(0, self.refresh_state)

        self._run_bg(task)

    def _setup_tunnel(self) -> None:
        def task():
            self._set_status("Setting up Cloudflare Tunnel...")
            ok, msg = core.tunnel_login_and_create()
            self._append_log(msg)
            self._set_status("Ready" if ok else "Tunnel setup failed")

            def done():
                if not ok:
                    messagebox.showerror("Tunnel setup failed", str(msg))
                self.refresh_state()

            self.after(0, done)

        self._run_bg(task)

    def _emergency_stop_all(self) -> None:
        def task():
            self._set_status("Stopping all services...")
            core.service_action("cloudflared", "stop")
            core.service_action("caddy", "stop")
            self._append_log("Emergency Stop All: stopped cloudflared and caddy")
            self._set_status("Ready")
            self.after(0, self.refresh_state)

        self._run_bg(task)

    def _svc(self, name: str, action: str) -> None:
        def task():
            self._set_status(f"{action.capitalize()}ing {name}...")
            ok, msg = core.service_action(name, action)
            self._append_log(f"{name} {action}: {msg}")
            self._set_status("Ready" if ok else f"{name} {action} failed")
            self.after(0, self.refresh_state)

        self._run_bg(task)

    def _open_add_domain(self) -> None:
        existing = [
            d.get("hostname") or d.get("domain", "")
            for d in self.state_data.get("domains", [])
        ]
        AddDomainDialog(self, self._publish_domain, existing_domains=existing)

    def _publish_domain(self, domain: str, mode: str, target: str, add_www: bool) -> None:
        kind = "Static folder" if mode == "static" else "Local app"
        pending = [domain]
        if add_www and not domain.startswith("www."):
            pending.append(f"www.{domain}")
        for idx, host in enumerate(pending):
            iid = f"__adding_{idx}__"
            if self.domains_tree.exists(iid):
                self.domains_tree.delete(iid)
            self.domains_tree.insert(
                "", tk.END, iid=iid, values=(host, "Publishing...", kind), tags=("shimmer",)
            )
            self.domains_tree.see(iid)
        self._shimmer_row_active = True
        self._shimmer_row_step = 0

        def pulse():
            if not getattr(self, "_shimmer_row_active", False) or not self.domains_tree.exists("__adding_0__"):
                return
            bg = ROW_PULSE_A if self._shimmer_row_step % 2 == 0 else ROW_PULSE_B
            self.domains_tree.tag_configure("shimmer", background=bg, foreground=MUTED)
            self._shimmer_row_step += 1
            self.after(220, pulse)

        pulse()

        def task():
            self._set_status(f"Publishing {domain}...")
            ok, msg = core.add_domain(
                domain,
                mode,
                folder=target if mode == "static" else "",
                port_val=target if mode == "port" else "",
                include_www=add_www,
            )
            self._append_log(f"Add {domain}: {msg}")
            self._set_status("Ready")

            def done():
                self._shimmer_row_active = False
                self.refresh_state()

            self.after(0, done)

        self._run_bg(task)

    def _open_selected_site(self) -> None:
        sel = self.domains_tree.selection()
        if not sel:
            return
        webbrowser.open(f"https://{sel[0]}")

    def _copy_text(self, text: str) -> None:
        if not text or text == "Not set up yet":
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._set_status(f"Copied {text}")

    def _copy_cname(self) -> None:
        target = self.state_data.get("cname_target")
        if target:
            self.clipboard_clear()
            self.clipboard_append(target)
            self._set_status(f"Copied {target}")

    def _remove_selected_domain(self) -> None:
        sel = self.domains_tree.selection()
        if not sel:
            return
        domain = sel[0]
        # Optimistically remove from UI immediately
        self.domains_tree.delete(domain)
        remaining = len(self.domains_tree.get_children())
        self.dash_dom_count.config(text=str(remaining))
        if remaining == 0:
            self.domains_empty_lbl.pack(fill=tk.X, pady=(0, 4))

        def task():
            self._set_status(f"Removing {domain}...")
            ok, msg = core.remove_domain(domain)
            self._append_log(f"Remove {domain}: {msg}")
            self._set_status("Ready")

            def done():
                if not ok:
                    messagebox.showerror("Remove domain failed", str(msg))
                self.refresh_state()

            self.after(0, done)

        self._run_bg(task)


if __name__ == "__main__":
    app = HostManagerApp()
    app.mainloop()
