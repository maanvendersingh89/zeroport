#!/usr/bin/env python3
"""Native cross-platform Desktop App (macOS & Windows) with sleek dark UI matching 127.0.0.1:9090."""

import os
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

import core

BG = "#0c1424"
CARD = "#162238"
BORDER = "#2a3b55"
INPUT_BG = "#101a2c"
TEXT = "#f1f5f9"
MUTED = "#a4b4ca"
ACCENT = "#2563eb"
ACCENT_HOVER = "#1d4ed8"
BTN_BG = "#22324b"
BTN_HOVER = "#304563"
GREEN_FG = "#5ee6b0"
GREEN_BG = "#10382f"
RED_FG = "#fda4af"
RED_BG = "#3c202d"
CODE_FG = "#9ccaff"


def make_button(parent, text, command, variant="default", padx=12, pady=5, compact_text=None):
    """Cross-platform colored button using Frame+Label so macOS & Windows render exact colors."""
    if variant == "primary":
        bg, hover, fg, border = ACCENT, ACCENT_HOVER, "#ffffff", ACCENT
    elif variant == "danger":
        bg, hover, fg, border = RED_BG, "#4c1d24", RED_FG, "#7f1d1d"
    else:
        bg, hover, fg, border = BTN_BG, BTN_HOVER, TEXT, "#374151"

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
        lbl.config(bg=hover)

    def on_leave(_e):
        lbl.config(bg=bg)

    def on_click(_e):
        if getattr(frame, "_disabled", False):
            return
        command()

    for w in (frame, lbl):
        w.bind("<Enter>", on_enter)
        w.bind("<Leave>", on_leave)
        w.bind("<Button-1>", on_click)

    frame._label = lbl
    frame._disabled = False
    frame._bg = bg
    frame._fg = fg
    frame._full_text = text
    frame._compact_text = compact_text
    frame._full_padx = padx
    frame._compact_padx = min(padx, 7)
    return frame


def set_button_compact(frame, compact: bool) -> None:
    if not frame.winfo_exists():
        return
    if compact and getattr(frame, "_compact_text", None):
        frame._label.config(text=frame._compact_text, padx=frame._compact_padx)
    else:
        frame._label.config(text=frame._full_text, padx=frame._full_padx)


def set_button_enabled(frame, enabled: bool) -> None:
    frame._disabled = not enabled
    cursor = "hand2" if enabled else ""
    frame.config(cursor=cursor)
    frame._label.config(
        cursor=cursor,
        fg=frame._fg if enabled else MUTED,
        bg=frame._bg if enabled else CARD,
    )


def make_card(parent):
    outer = tk.Frame(parent, bg=BORDER, padx=1, pady=1)
    inner = tk.Frame(outer, bg=CARD, padx=18, pady=16)
    inner.pack(fill=tk.BOTH, expand=True)
    return outer, inner


def resource_path(rel_path: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel_path


class HostManagerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("ZeroPort")
        self.geometry("1180x850")
        self.minsize(420, 480)
        self.configure(bg=BG)
        self._apply_window_icon()

        self._setup_ttk_style()

        self._is_compact = False
        self._layout_mode = ""
        self._responsive_buttons: list[tk.Frame] = []
        self._domain_buttons: list[tk.Frame] = []

        self.state_data: dict = {}
        self.status_var = tk.StringVar(value="Starting...")
        self.cname_var = tk.StringVar(value="loading...")
        self.domain_var = tk.StringVar()
        self.subdomain_var = tk.StringVar()
        self.mode_var = tk.StringVar(value="Static Website Folder (auto-port)")
        self.folder_var = tk.StringVar()
        self.port_var = tk.StringVar()
        self.www_var = tk.BooleanVar(value=True)

        self._build_ui()
        self.after(120, self._run_auto_setup)

    def _apply_window_icon(self) -> None:
        try:
            ico = resource_path("assets/zeroport.ico")
            if core.IS_WIN and ico.exists():
                self.iconbitmap(default=str(ico))
            png = resource_path("assets/zeroport-64.png")
            if png.exists():
                self._icon_img = tk.PhotoImage(file=str(png))
                self.iconphoto(True, self._icon_img)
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
            font=("TkDefaultFont", 11),
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=CARD,
            foreground=MUTED,
            borderwidth=0,
            font=("TkDefaultFont", 10, "bold"),
        )
        style.map("Dark.Treeview", background=[("selected", "#1e293b")], foreground=[("selected", "#ffffff")])
        style.configure(
            "Dark.TCombobox",
            fieldbackground=INPUT_BG,
            background=BTN_BG,
            foreground=TEXT,
            arrowcolor=TEXT,
            bordercolor=BORDER,
        )
        style.configure(
            "Dark.Horizontal.TProgressbar",
            troughcolor=INPUT_BG,
            background=ACCENT,
            bordercolor=BORDER,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=8,
        )
        style.configure("Dark.TNotebook", background=CARD, borderwidth=0)
        style.configure(
            "Dark.TNotebook.Tab",
            background=BTN_BG,
            foreground=MUTED,
            padding=(12, 5),
            font=("TkDefaultFont", 10, "bold"),
        )
        style.map("Dark.TNotebook.Tab", background=[("selected", INPUT_BG)], foreground=[("selected", TEXT)])

    def _build_ui(self) -> None:
        # Scrollable main canvas
        canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=canvas.yview)
        self.main = tk.Frame(canvas, bg=BG, padx=26, pady=22)
        self.main.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_win = canvas.create_window((0, 0), window=self.main, anchor="nw")
        self._canvas = canvas
        self._canvas_win = canvas_win
        canvas.bind("<Configure>", self._on_canvas_configure)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.bind_all("<MouseWheel>", self._on_mousewheel)
        self.bind_all("<Button-4>", lambda _e: self._scroll_canvas(-1))
        self.bind_all("<Button-5>", lambda _e: self._scroll_canvas(1))

        # Header
        hdr = tk.Frame(self.main, bg=BG)
        hdr.pack(fill=tk.X, pady=(0, 20))
        left_hdr = tk.Frame(hdr, bg=BG)
        left_hdr.pack(side=tk.LEFT)
        try:
            logo_png = resource_path("assets/zeroport-40.png")
            if logo_png.exists():
                self._logo_img = tk.PhotoImage(file=str(logo_png))
                tk.Label(left_hdr, image=self._logo_img, bg=BG).pack(side=tk.LEFT, padx=(0, 12))
        except Exception:
            pass
        title_col = tk.Frame(left_hdr, bg=BG)
        title_col.pack(side=tk.LEFT)
        tk.Label(
            title_col,
            text="ZeroPort",
            bg=BG,
            fg=TEXT,
            font=("TkDefaultFont", 23, "bold"),
        ).pack(anchor=tk.W)
        self.subtitle_lbl = tk.Label(
            title_col,
            text="Hosting dashboard  ·  Caddy + Cloudflare Tunnel",
            bg=BG,
            fg=MUTED,
            font=("TkDefaultFont", 11),
        )
        self.subtitle_lbl.pack(anchor=tk.W, pady=(2, 0))
        hdr_btns = tk.Frame(hdr, bg=BG)
        hdr_btns.pack(side=tk.RIGHT, anchor=tk.N)
        self.install_both_btn = make_button(hdr_btns, "⬇ Install Both", self._install_both, variant="primary", compact_text="⬇")
        self.install_both_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.cmds_btn = make_button(hdr_btns, "⌘ Commands", self._show_commands, compact_text="⌘")
        self.cmds_btn.pack(side=tk.LEFT, padx=(0, 6))
        b_ref = make_button(hdr_btns, "↻ Refresh", self.refresh_state, compact_text="↻")
        b_ref.pack(side=tk.LEFT)
        self._responsive_buttons.extend([self.install_both_btn, self.cmds_btn, b_ref])

        # Alert banner (hidden by default)
        self._last_alert_msg = ""
        self.alert_frame = tk.Frame(self.main, bg=GREEN_BG, padx=12, pady=8)
        self.alert_lbl = tk.Label(self.alert_frame, text="", bg=GREEN_BG, fg=TEXT, anchor=tk.W, justify=tk.LEFT, wraplength=760)
        self.alert_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.alert_copy_btn = make_button(self.alert_frame, "📋 Copy Error", self._copy_alert, variant="danger", padx=8, pady=2, compact_text="📋")
        self._responsive_buttons.append(self.alert_copy_btn)

        # Services responsive grid
        self.svc_grid = tk.Frame(self.main, bg=BG)
        tk.Frame(self.main, bg=ACCENT, height=2).pack(fill=tk.X, pady=(0, 18))
        tk.Label(self.main, text="SERVICE CONTROL", bg=BG, fg=CODE_FG,
                 font=("TkDefaultFont", 10, "bold"), anchor=tk.W).pack(fill=tk.X, pady=(0, 8))
        self.svc_grid.pack(fill=tk.X, pady=(0, 16))

        # Caddy card
        self.c_outer, c_card = make_card(self.svc_grid)
        c_top = tk.Frame(c_card, bg=CARD)
        c_top.pack(fill=tk.X)
        tk.Label(c_top, text="Caddy Web Server", bg=CARD, fg=TEXT, font=("TkDefaultFont", 14, "bold")).pack(side=tk.LEFT)
        self.caddy_badge = tk.Label(c_top, text="● Checking", bg=RED_BG, fg=RED_FG, padx=8, pady=2, font=("TkDefaultFont", 9, "bold"))
        self.caddy_badge.pack(side=tk.RIGHT)
        self.caddy_ver_lbl = tk.Label(c_card, text="Checking binary...", bg=CARD, fg=MUTED, anchor=tk.W, justify=tk.LEFT, wraplength=400, font=("TkDefaultFont", 10))
        self.caddy_ver_lbl.pack(fill=tk.X, pady=(6, 10))
        c_btns = tk.Frame(c_card, bg=CARD)
        c_btns.pack(fill=tk.X)
        self.caddy_inst_btn = make_button(c_btns, "⬇ Install", lambda: self._install("caddy"), compact_text="⬇")
        self.caddy_inst_btn.pack(side=tk.LEFT, padx=(0, 6))
        c_rst = make_button(c_btns, "↻ Restart", lambda: self._svc("caddy", "restart"), compact_text="↻")
        c_rst.pack(side=tk.LEFT, padx=(0, 6))
        c_stp = make_button(c_btns, "⏹ Stop", lambda: self._svc("caddy", "stop"), compact_text="⏹")
        c_stp.pack(side=tk.LEFT, padx=(0, 6))
        c_log = make_button(c_btns, "📄 Logs", lambda: self._show_logs("caddy"), compact_text="📄")
        c_log.pack(side=tk.LEFT, padx=(0, 6))
        self.caddy_rem_btn = make_button(c_btns, "🗑 Remove", lambda: self._remove_pkg("caddy"), variant="danger", compact_text="🗑")
        self.caddy_rem_btn.pack(side=tk.LEFT)
        self._responsive_buttons.extend([self.caddy_inst_btn, c_rst, c_stp, c_log, self.caddy_rem_btn])

        # Cloudflared card
        self.f_outer, f_card = make_card(self.svc_grid)
        f_top = tk.Frame(f_card, bg=CARD)
        f_top.pack(fill=tk.X)
        tk.Label(f_top, text="Cloudflare Tunnel", bg=CARD, fg=TEXT, font=("TkDefaultFont", 14, "bold")).pack(side=tk.LEFT)
        self.cf_badge = tk.Label(f_top, text="● Checking", bg=RED_BG, fg=RED_FG, padx=8, pady=2, font=("TkDefaultFont", 9, "bold"))
        self.cf_badge.pack(side=tk.RIGHT)
        self.cf_ver_lbl = tk.Label(f_card, text="Checking binary...", bg=CARD, fg=MUTED, anchor=tk.W, justify=tk.LEFT, wraplength=400, font=("TkDefaultFont", 10))
        self.cf_ver_lbl.pack(fill=tk.X, pady=(6, 10))
        f_btns = tk.Frame(f_card, bg=CARD)
        f_btns.pack(fill=tk.X)
        self.cf_inst_btn = make_button(f_btns, "⬇ Install", lambda: self._install("cloudflared"), compact_text="⬇")
        self.cf_inst_btn.pack(side=tk.LEFT, padx=(0, 6))
        f_rst = make_button(f_btns, "↻ Restart", lambda: self._svc("cloudflared", "restart"), compact_text="↻")
        f_rst.pack(side=tk.LEFT, padx=(0, 6))
        f_stp = make_button(f_btns, "⏹ Stop", lambda: self._svc("cloudflared", "stop"), compact_text="⏹")
        f_stp.pack(side=tk.LEFT, padx=(0, 6))
        f_log = make_button(f_btns, "📄 Logs", lambda: self._show_logs("cloudflared"), compact_text="📄")
        f_log.pack(side=tk.LEFT, padx=(0, 6))
        self.cf_rem_btn = make_button(f_btns, "🗑 Remove", lambda: self._remove_pkg("cloudflared"), variant="danger", compact_text="🗑")
        self.cf_rem_btn.pack(side=tk.LEFT)
        self._responsive_buttons.extend([self.cf_inst_btn, f_rst, f_stp, f_log, self.cf_rem_btn])

        # Tunnel CNAME card
        t_outer, t_card = make_card(self.main)
        t_outer.pack(fill=tk.X, pady=(0, 12))
        t_top = tk.Frame(t_card, bg=CARD)
        t_top.pack(fill=tk.X, pady=(0, 6))
        tk.Label(t_top, text="Tunnel connection", bg=CARD, fg=TEXT, font=("TkDefaultFont", 14, "bold")).pack(side=tk.LEFT)
        t_actions = tk.Frame(t_top, bg=CARD)
        t_actions.pack(side=tk.RIGHT)
        self.tunnel_setup_btn = make_button(t_actions, "🔑 Login & Setup Tunnel", self._setup_tunnel, variant="primary", compact_text="🔑")
        b_copy_cname = make_button(t_actions, "📋 Copy Target", self._copy_cname, compact_text="📋")
        b_copy_cname.pack(side=tk.RIGHT)
        self._responsive_buttons.extend([self.tunnel_setup_btn, b_copy_cname])
        self.t_line = tk.Frame(t_card, bg=CARD)
        self.t_line.pack(fill=tk.X)
        self.t_hint_lbl = tk.Label(self.t_line, text="DNS target  ·  Cloudflare CNAME", bg=CARD, fg=MUTED, anchor=tk.W, justify=tk.LEFT, font=("TkDefaultFont", 11))
        self.t_hint_lbl.pack(side=tk.LEFT)
        self.t_cname_lbl = tk.Label(self.t_line, textvariable=self.cname_var, bg=INPUT_BG, fg=CODE_FG, padx=8, pady=2, font=("TkFixedFont", 11))
        self.t_cname_lbl.pack(side=tk.LEFT)

        # Add Domain card
        a_outer, a_card = make_card(self.main)
        a_outer.pack(fill=tk.X, pady=(0, 12))
        tk.Label(a_card, text="Publish a domain", bg=CARD, fg=TEXT, font=("TkDefaultFont", 14, "bold")).pack(anchor=tk.W, pady=(0, 10))

        self.form_row = tk.Frame(a_card, bg=CARD)
        self.form_row.pack(fill=tk.X, pady=(0, 10))

        # Col 0: Domain Name
        self.c0 = tk.Frame(self.form_row, bg=CARD)
        tk.Label(self.c0, text="Domain name", bg=CARD, fg=MUTED, font=("TkDefaultFont", 10)).pack(anchor=tk.W, pady=(0, 4))
        tk.Entry(self.c0, textvariable=self.domain_var, bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT, highlightthickness=1, highlightbackground=BORDER, font=("TkDefaultFont", 11)).pack(fill=tk.X, ipady=6)

        # Col 1: Subdomain (optional)
        self.c_sub = tk.Frame(self.form_row, bg=CARD)
        tk.Label(self.c_sub, text="Subdomain (optional)", bg=CARD, fg=MUTED, font=("TkDefaultFont", 10)).pack(anchor=tk.W, pady=(0, 4))
        self.subdomain_entry = tk.Entry(self.c_sub, textvariable=self.subdomain_var, bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT, highlightthickness=1, highlightbackground=BORDER, font=("TkDefaultFont", 11))
        self.subdomain_entry.pack(fill=tk.X, ipady=6)

        # Col 2: Target Type
        self.c1 = tk.Frame(self.form_row, bg=CARD)
        tk.Label(self.c1, text="Target type", bg=CARD, fg=MUTED, font=("TkDefaultFont", 10)).pack(anchor=tk.W, pady=(0, 4))
        mode_cb = ttk.Combobox(
            self.c1,
            textvariable=self.mode_var,
            values=["Static Website Folder (auto-port)", "Local App Port (Node / Python / Docker)"],
            state="readonly",
            style="Dark.TCombobox",
        )
        mode_cb.pack(fill=tk.X, ipady=4)
        mode_cb.bind("<<ComboboxSelected>>", lambda _e: self._toggle_mode())

        # Col 3: Folder Path or Port
        self.c2 = tk.Frame(self.form_row, bg=CARD)
        self.target_lbl = tk.Label(self.c2, text="Folder path (optional)", bg=CARD, fg=MUTED, font=("TkDefaultFont", 10))
        self.target_lbl.pack(anchor=tk.W, pady=(0, 4))
        self.folder_row = tk.Frame(self.c2, bg=CARD)
        self.folder_row.pack(fill=tk.X)
        tk.Entry(self.folder_row, textvariable=self.folder_var, bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT, highlightthickness=1, highlightbackground=BORDER, font=("TkDefaultFont", 11)).pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 6))
        b_browse = make_button(self.folder_row, "📁 Browse", self._browse_folder, padx=8, pady=4, compact_text="📁")
        b_browse.pack(side=tk.RIGHT)
        self._responsive_buttons.append(b_browse)

        self.port_entry = tk.Entry(self.c2, textvariable=self.port_var, bg=INPUT_BG, fg=TEXT, insertbackground=TEXT, relief=tk.FLAT, highlightthickness=1, highlightbackground=BORDER, font=("TkDefaultFont", 11))

        # Checkbox + Submit
        tk.Checkbutton(
            a_card,
            text="Also route www. subdomain",
            variable=self.www_var,
            bg=CARD,
            fg=TEXT,
            selectcolor=INPUT_BG,
            activebackground=CARD,
            activeforeground=TEXT,
            font=("TkDefaultFont", 11),
        ).pack(anchor=tk.W, pady=(0, 10))

        sub_row = tk.Frame(a_card, bg=CARD)
        sub_row.pack(fill=tk.X)
        make_button(sub_row, "＋ Add Domain & Route Tunnel", self._add_domain, variant="primary", padx=14, pady=6).pack(side=tk.LEFT)

        # Configured Domains card
        d_outer, d_card = make_card(self.main)
        d_outer.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        d_hdr = tk.Frame(d_card, bg=CARD)
        d_hdr.pack(fill=tk.X, pady=(0, 8))
        tk.Label(d_hdr, text="Configured domains", bg=CARD, fg=TEXT, font=("TkDefaultFont", 14, "bold")).pack(side=tk.LEFT)

        self.domains_table = tk.Frame(d_card, bg=CARD)
        self.domains_table.pack(fill=tk.BOTH, expand=True)

        # Progress bar (hidden when idle)
        self._install_cancels: dict[str, threading.Event] = {}
        self.progress_frame = tk.Frame(self.main, bg=CARD, padx=12, pady=8, highlightthickness=1, highlightbackground=BORDER)
        self.single_progress_box = tk.Frame(self.progress_frame, bg=CARD)
        single_top = tk.Frame(self.single_progress_box, bg=CARD)
        single_top.pack(fill=tk.X, pady=(0, 5))
        self.progress_lbl = tk.Label(single_top, text="", bg=CARD, fg=TEXT, anchor=tk.W, font=("TkDefaultFont", 10, "bold"))
        self.progress_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.single_stop_btn = make_button(single_top, "⏹ Stop", lambda: self._stop_install(None), variant="danger", padx=8, pady=2)
        self.single_stop_btn.pack(side=tk.RIGHT, padx=(8, 0))
        self.progress_bar = ttk.Progressbar(
            self.single_progress_box,
            style="Dark.Horizontal.TProgressbar",
            orient=tk.HORIZONTAL,
            mode="determinate",
            maximum=100,
        )
        self.progress_bar.pack(fill=tk.X)

        self.multi_progress_box = tk.Frame(self.progress_frame, bg=CARD)
        multi_top = tk.Frame(self.multi_progress_box, bg=CARD)
        multi_top.pack(fill=tk.X, pady=(0, 6))
        tk.Label(multi_top, text="Installing Caddy & Cloudflared", bg=CARD, fg=MUTED, anchor=tk.W, font=("TkDefaultFont", 10, "bold")).pack(side=tk.LEFT)
        self.multi_stop_all_btn = make_button(multi_top, "⏹ Stop All", lambda: self._stop_install(None), variant="danger", padx=8, pady=2)
        self.multi_stop_all_btn.pack(side=tk.RIGHT)
        self.multi_progress_nb = ttk.Notebook(self.multi_progress_box, style="Dark.TNotebook")
        self.multi_progress_nb.pack(fill=tk.X)
        self._pkg_progress: dict[str, dict] = {}
        for pkg, title in (("caddy", "Caddy"), ("cloudflared", "Cloudflared")):
            tab = tk.Frame(self.multi_progress_nb, bg=CARD, padx=10, pady=8)
            tab_top = tk.Frame(tab, bg=CARD)
            tab_top.pack(fill=tk.X, pady=(0, 5))
            lbl = tk.Label(tab_top, text=f"Waiting to install {title}...", bg=CARD, fg=TEXT, anchor=tk.W, font=("TkDefaultFont", 10, "bold"))
            lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)
            stop_btn = make_button(tab_top, "⏹ Stop", lambda p=pkg: self._stop_install(p), variant="danger", padx=8, pady=2)
            stop_btn.pack(side=tk.RIGHT, padx=(8, 0))
            bar = ttk.Progressbar(
                tab,
                style="Dark.Horizontal.TProgressbar",
                orient=tk.HORIZONTAL,
                mode="determinate",
                maximum=100,
            )
            bar.pack(fill=tk.X)
            self.multi_progress_nb.add(tab, text=title)
            self._pkg_progress[pkg] = {"tab": tab, "lbl": lbl, "bar": bar, "stop_btn": stop_btn, "title": title}

        # Footer status
        self.status_lbl = tk.Label(self.main, textvariable=self.status_var, bg=BG, fg=MUTED, anchor=tk.W, font=("TkDefaultFont", 10))
        self.status_lbl.pack(fill=tk.X, pady=(2, 0))

    def _scroll_canvas(self, units: int) -> None:
        bbox = self._canvas.bbox("all")
        if not bbox or (bbox[3] - bbox[1]) <= self._canvas.winfo_height():
            return
        self._canvas.yview_scroll(units, "units")

    def _on_mousewheel(self, event) -> None:
        if isinstance(event.widget, tk.Text):
            return
        if core.IS_MAC:
            units = -int(event.delta) if event.delta else 0
        else:
            units = int(-event.delta / 120) if abs(event.delta) >= 120 else (-1 if event.delta > 0 else 1)
        if units:
            self._scroll_canvas(units)

    def _on_canvas_configure(self, event) -> None:
        self._canvas.itemconfigure(self._canvas_win, width=event.width)
        self._apply_responsive_layout(event.width)

    def _apply_responsive_layout(self, width: int) -> None:
        if width <= 1:
            return
        compact = width < 700
        mode = "wide" if width >= 880 else ("medium" if width >= 620 else "small")

        # Update dynamic wraplengths
        inner_w = max(240, width - 80)
        self.alert_lbl.config(wraplength=max(200, inner_w - 100))
        card_w = max(220, (inner_w // 2) - 40) if mode == "wide" else max(220, inner_w - 40)
        self.caddy_ver_lbl.config(wraplength=card_w)
        self.cf_ver_lbl.config(wraplength=card_w)
        self.t_hint_lbl.config(wraplength=max(200, inner_w - 20))
        self.t_cname_lbl.config(wraplength=max(200, inner_w - 20), anchor=tk.W, justify=tk.LEFT)

        if compact != self._is_compact:
            self._is_compact = compact
            for btn in self._responsive_buttons:
                set_button_compact(btn, compact)
            for btn in self._domain_buttons:
                set_button_compact(btn, compact)

        if mode == self._layout_mode:
            return
        self._layout_mode = mode

        # Header subtitle
        if mode == "small":
            self.subtitle_lbl.pack_forget()
        else:
            self.subtitle_lbl.pack(anchor=tk.W, pady=(2, 0))

        # Service cards grid: 2 columns only on wide (>=880), 1 column on medium/small
        if mode == "wide":
            self.svc_grid.columnconfigure(0, weight=1, uniform="svc")
            self.svc_grid.columnconfigure(1, weight=1, uniform="svc")
            self.c_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=0)
            self.f_outer.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=0)
        else:
            self.svc_grid.columnconfigure(0, weight=1, uniform="")
            self.svc_grid.columnconfigure(1, weight=0, uniform="")
            self.c_outer.grid(row=0, column=0, sticky="nsew", padx=0, pady=(0, 10))
            self.f_outer.grid(row=1, column=0, sticky="nsew", padx=0, pady=0)

        # Tunnel CNAME line
        self.t_hint_lbl.pack_forget()
        self.t_cname_lbl.pack_forget()
        self.t_hint_lbl.pack(anchor=tk.W, pady=(0, 6))
        self.t_cname_lbl.pack(anchor=tk.W, fill=tk.X)

        # Add Domain form grid
        for col_idx in range(4):
            self.form_row.columnconfigure(col_idx, weight=0)
        if mode == "wide":
            for col_idx, w in enumerate((2, 1, 2, 2)):
                self.form_row.columnconfigure(col_idx, weight=w)
            self.c0.grid(row=0, column=0, sticky="ew", padx=(0, 10), pady=0)
            self.c_sub.grid(row=0, column=1, sticky="ew", padx=(0, 10), pady=0)
            self.c1.grid(row=0, column=2, sticky="ew", padx=(0, 10), pady=0)
            self.c2.grid(row=0, column=3, sticky="ew", padx=0, pady=0)
        elif mode == "medium":
            self.form_row.columnconfigure(0, weight=1)
            self.form_row.columnconfigure(1, weight=1)
            self.c0.grid(row=0, column=0, sticky="ew", padx=(0, 10), pady=(0, 8))
            self.c_sub.grid(row=0, column=1, sticky="ew", padx=0, pady=(0, 8))
            self.c1.grid(row=1, column=0, sticky="ew", padx=(0, 10), pady=0)
            self.c2.grid(row=1, column=1, sticky="ew", padx=0, pady=0)
        else:
            self.form_row.columnconfigure(0, weight=1)
            self.c0.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 8))
            self.c_sub.grid(row=1, column=0, sticky="ew", padx=0, pady=(0, 8))
            self.c1.grid(row=2, column=0, sticky="ew", padx=0, pady=(0, 8))
            self.c2.grid(row=3, column=0, sticky="ew", padx=0, pady=0)

        if self.state_data:
            self._render_domains_table()

    def _toggle_mode(self) -> None:
        is_static = self.mode_var.get().startswith("Static")
        if is_static:
            self.target_lbl.config(text="Folder path (optional)")
            self.port_entry.pack_forget()
            self.folder_row.pack(fill=tk.X)
        else:
            self.target_lbl.config(text="Local Port (e.g. 3000, 8000)")
            self.folder_row.pack_forget()
            self.port_entry.pack(fill=tk.X, ipady=6)

    def _browse_folder(self) -> None:
        chosen = filedialog.askdirectory(initialdir=str(core.SITES_DIR))
        if chosen:
            self.folder_var.set(chosen)

    def _show_alert(self, kind: str, msg: str) -> None:
        self._last_alert_msg = msg
        bg = GREEN_BG if kind == "ok" else RED_BG
        fg = "#a7f3d0" if kind == "ok" else RED_FG
        self.alert_frame.config(bg=bg)
        self.alert_lbl.config(bg=bg, fg=fg, text=msg)
        if kind == "err":
            self.alert_copy_btn._label.config(text="📋 Copy Error")
            self.alert_copy_btn.pack(side=tk.RIGHT, padx=(10, 0))
        else:
            self.alert_copy_btn.pack_forget()
        self.alert_frame.pack(fill=tk.X, pady=(0, 12), before=self.main.winfo_children()[2])

    def _copy_alert(self) -> None:
        if not self._last_alert_msg:
            return
        self.clipboard_clear()
        self.clipboard_append(self._last_alert_msg)
        self.alert_copy_btn._label.config(text="✓ Copied")
        self._set_status("Copied error to clipboard.")
        self.after(1500, lambda: self.alert_copy_btn._label.config(text="📋 Copy Error"))

    def _set_status(self, msg: str) -> None:
        self.after(0, lambda: self.status_var.set(msg))

    def _set_progress(self, pct: float | None, msg: str | None = None, target: str | None = None, stoppable: bool = True) -> None:
        def update() -> None:
            if not self.progress_frame.winfo_ismapped():
                self.progress_frame.pack(fill=tk.X, pady=(0, 8), before=self.status_lbl)
            if target and target in self._pkg_progress:
                if self.single_progress_box.winfo_ismapped():
                    self.single_progress_box.pack_forget()
                if not self.multi_progress_box.winfo_ismapped():
                    self.multi_progress_box.pack(fill=tk.X)
                slot = self._pkg_progress[target]
                lbl, bar, tab, base_title = slot["lbl"], slot["bar"], slot["tab"], slot["title"]
                if msg:
                    lbl.config(text=msg)
                if pct is None:
                    if str(bar.cget("mode")) != "indeterminate":
                        bar.config(mode="indeterminate")
                        bar.start(12)
                    self.multi_progress_nb.tab(tab, text=f"{base_title} (...)")
                else:
                    if str(bar.cget("mode")) != "determinate":
                        bar.stop()
                        bar.config(mode="determinate")
                    clamped = max(0.0, min(100.0, pct))
                    bar["value"] = clamped
                    self.multi_progress_nb.tab(tab, text=f"{base_title} ({clamped:.0f}%)")
                return

            if self.multi_progress_box.winfo_ismapped():
                self.multi_progress_box.pack_forget()
            if not self.single_progress_box.winfo_ismapped():
                self.single_progress_box.pack(fill=tk.X)
            if stoppable:
                self.single_stop_btn.pack(side=tk.RIGHT, padx=(8, 0))
            else:
                self.single_stop_btn.pack_forget()
            if msg:
                self.progress_lbl.config(text=msg)
                self.status_var.set(msg)
            if pct is None:
                if str(self.progress_bar.cget("mode")) != "indeterminate":
                    self.progress_bar.config(mode="indeterminate")
                    self.progress_bar.start(12)
            else:
                if str(self.progress_bar.cget("mode")) != "determinate":
                    self.progress_bar.stop()
                    self.progress_bar.config(mode="determinate")
                self.progress_bar["value"] = max(0.0, min(100.0, pct))

        self.after(0, update)

    def _stop_install(self, target: str | None = None) -> None:
        if target:
            ev = self._install_cancels.get(target)
            if ev:
                ev.set()
            slot = self._pkg_progress.get(target)
            if slot:
                set_button_enabled(slot["stop_btn"], False)
                slot["lbl"].config(text=f"Stopping {target}...")
            self._set_status(f"Stopping {target}...")
            return
        for pkg, ev in list(self._install_cancels.items()):
            ev.set()
            slot = self._pkg_progress.get(pkg)
            if slot:
                set_button_enabled(slot["stop_btn"], False)
                slot["lbl"].config(text=f"Stopping {pkg}...")
        set_button_enabled(self.single_stop_btn, False)
        set_button_enabled(self.multi_stop_all_btn, False)
        self.progress_lbl.config(text="Stopping...")
        self._set_status("Stopping installation...")

    def _hide_progress(self) -> None:
        def hide() -> None:
            self.progress_bar.stop()
            for slot in self._pkg_progress.values():
                slot["bar"].stop()
                set_button_enabled(slot["stop_btn"], True)
            set_button_enabled(self.single_stop_btn, True)
            set_button_enabled(self.multi_stop_all_btn, True)
            self.single_progress_box.pack_forget()
            self.multi_progress_box.pack_forget()
            self.progress_frame.pack_forget()

        self.after(0, hide)

    def _run_bg(self, fn) -> None:
        threading.Thread(target=fn, daemon=True).start()

    def _install_packages(self, pkgs: list[str]) -> dict[str, tuple[bool, str]]:
        self._install_cancels = {pkg: threading.Event() for pkg in pkgs}
        try:
            if len(pkgs) <= 1:
                results: dict[str, tuple[bool, str]] = {}
                for pkg in pkgs:
                    self._set_progress(0.0, f"Starting {pkg} install...")
                    results[pkg] = core.install_binary(
                        pkg,
                        log_cb=self._set_status,
                        progress_cb=self._set_progress,
                        cancel_event=self._install_cancels[pkg],
                    )
                self._hide_progress()
                return results

            results = {}
            threads: list[threading.Thread] = []
            self._set_status("Installing Caddy and Cloudflared...")

            def worker(pkg: str) -> None:
                self._set_progress(0.0, f"Starting {pkg} install...", target=pkg)
                ok, msg = core.install_binary(
                    pkg,
                    progress_cb=lambda pct, text, p=pkg: self._set_progress(pct, text, target=p),
                    cancel_event=self._install_cancels[pkg],
                )
                results[pkg] = (ok, msg)

            for pkg in pkgs:
                t = threading.Thread(target=worker, args=(pkg,), daemon=True)
                t.start()
                threads.append(t)
            for t in threads:
                t.join()
            self._hide_progress()
            return results
        finally:
            self._install_cancels.clear()

    def _run_auto_setup(self) -> None:
        def task() -> None:
            core.ensure_dirs()
            missing = [
                pkg for pkg in ("caddy", "cloudflared")
                if not core.find_binary(pkg) and not core.is_auto_install_skipped(pkg)
            ]
            if missing:
                self._install_packages(missing)
            st = core.get_state()
            if st["installed"]["caddy"]["installed"] and not st["services"]["caddy"]["running"]:
                core.service_action("caddy", "start")
            if st["installed"]["cloudflared"]["installed"] and st["tunnel_id"] and not st["services"]["cloudflared"]["running"]:
                core.service_action("cloudflared", "start")
            self.after(0, self.refresh_state)
            self._set_status("Ready — zero ports exposed.")

        self._run_bg(task)

    def refresh_state(self) -> None:
        data = core.get_state()
        self.state_data = data
        self.cname_var.set(data["cname_target"] or "Not configured yet")

        both_installed = data["installed"]["caddy"]["installed"] and data["installed"]["cloudflared"]["installed"]
        if both_installed:
            self.install_both_btn.pack_forget()
        elif not self.install_both_btn.winfo_ismapped():
            self.install_both_btn.pack(side=tk.LEFT, padx=(0, 6), before=self.cmds_btn)

        if data["tunnel_id"]:
            self.tunnel_setup_btn.pack_forget()
        else:
            self.tunnel_setup_btn.pack(side=tk.RIGHT, padx=(0, 6))

        for key, badge, ver_lbl, inst_btn, rem_btn in [
            ("caddy", self.caddy_badge, self.caddy_ver_lbl, self.caddy_inst_btn, self.caddy_rem_btn),
            ("cloudflared", self.cf_badge, self.cf_ver_lbl, self.cf_inst_btn, self.cf_rem_btn),
        ]:
            svc = data["services"][key]
            inst = data["installed"][key]
            if svc["running"]:
                badge.config(text=f"● Running (PID {svc['pid']})", bg=GREEN_BG, fg=GREEN_FG)
            else:
                badge.config(text="● Stopped", bg=BTN_BG, fg=MUTED)
            if inst["installed"]:
                size_part = f" • {inst['size']}" if inst.get("size") else ""
                ver_lbl.config(text=f"{inst['version']}{size_part}\n({inst['path']})")
                inst_btn._full_text = "⬇ Update"
                set_button_compact(inst_btn, self._is_compact)
                set_button_enabled(rem_btn, True)
            else:
                ver_lbl.config(text="Not installed yet")
                inst_btn._full_text = "⬇ Install"
                set_button_compact(inst_btn, self._is_compact)
                set_button_enabled(rem_btn, False)

        self._render_domains_table()

    def _render_domains_table(self) -> None:
        self._domain_buttons.clear()
        for child in self.domains_table.winfo_children():
            child.destroy()

        domains = self.state_data.get("domains", [])
        if not domains:
            tk.Label(self.domains_table, text="No domains yet. Use Publish a domain to create your first route.", bg=CARD, fg=MUTED, anchor=tk.W, pady=10).pack(fill=tk.X)
            return

        if self._layout_mode != "wide":
            for d in domains:
                card = tk.Frame(self.domains_table, bg=CARD, pady=6)
                card.pack(fill=tk.X)
                top = tk.Frame(card, bg=CARD)
                top.pack(fill=tk.X)
                dom_lbl = tk.Label(top, text=d["hostname"], bg=CARD, fg="#60a5fa", cursor="hand2", anchor=tk.W, font=("TkDefaultFont", 11, "bold"))
                dom_lbl.pack(side=tk.LEFT)
                dom_lbl.bind("<Button-1>", lambda _e, val=d["hostname"]: self._copy_value(val, "domain"))
                make_button(top, "↗", lambda u=f"https://{d['hostname']}": webbrowser.open(u), padx=5, pady=1).pack(side=tk.LEFT, padx=(6, 0))
                mode_txt = "Static (Caddy)" if d["mode"] == "static" else "Local Port"
                tk.Label(top, text=mode_txt, bg=CARD, fg=MUTED, font=("TkDefaultFont", 10)).pack(side=tk.RIGHT)

                mid = tk.Frame(card, bg=CARD)
                mid.pack(fill=tk.X, pady=(4, 6))
                svc_lbl = tk.Label(mid, text=d["service"], bg=INPUT_BG, fg=CODE_FG, cursor="hand2", padx=6, pady=2, font=("TkFixedFont", 10))
                svc_lbl.pack(side=tk.LEFT)
                svc_lbl.bind("<Button-1>", lambda _e, val=d["service"]: self._copy_value(val, "local target"))
                make_button(mid, "↗", lambda u=d["service"]: webbrowser.open(u), padx=5, pady=1).pack(side=tk.LEFT, padx=(6, 0))
                if d["folder"]:
                    f_lbl = tk.Label(card, text=d["folder"], bg=CARD, fg=MUTED, anchor=tk.W, cursor="hand2", wraplength=340, justify=tk.LEFT, font=("TkDefaultFont", 10))
                    f_lbl.pack(fill=tk.X, pady=(0, 6))
                    f_lbl.bind("<Button-1>", lambda _e, val=d["folder"]: self._copy_value(val, "folder path"))

                acts = tk.Frame(card, bg=CARD)
                acts.pack(fill=tk.X)
                b_sub = make_button(acts, "＋ Sub", lambda h=d["hostname"]: self._prefill_subdomain(h), padx=7, pady=2, compact_text="＋")
                b_sub.pack(side=tk.LEFT, padx=(0, 5))
                b_dns = make_button(acts, "🌐 DNS", lambda h=d["hostname"]: self._show_dns_for(h), padx=7, pady=2, compact_text="🌐")
                b_dns.pack(side=tk.LEFT, padx=(0, 5))
                b_rem = make_button(acts, "🗑 Remove", lambda h=d["hostname"]: self._remove_domain(h), variant="danger", padx=7, pady=2, compact_text="🗑")
                b_rem.pack(side=tk.LEFT)
                for btn in (b_sub, b_dns, b_rem):
                    set_button_compact(btn, self._is_compact)
                    self._domain_buttons.append(btn)
                tk.Frame(self.domains_table, bg=BORDER, height=1).pack(fill=tk.X, pady=(6, 0))
            return

        headers = [("DOMAIN", 3), ("MODE", 1), ("LOCAL TARGET", 3), ("FOLDER", 3), ("ACTION", 2)]
        hdr_row = tk.Frame(self.domains_table, bg=CARD)
        hdr_row.pack(fill=tk.X, pady=(0, 4))
        for col_idx, (title, weight) in enumerate(headers):
            hdr_row.columnconfigure(col_idx, weight=weight, uniform="tbl")
            tk.Label(hdr_row, text=title, bg=CARD, fg=MUTED, anchor=tk.W, font=("TkDefaultFont", 10, "bold")).grid(row=0, column=col_idx, sticky="ew", padx=4)

        tk.Frame(self.domains_table, bg=BORDER, height=1).pack(fill=tk.X, pady=(0, 4))

        for d in domains:
            row = tk.Frame(self.domains_table, bg=CARD, pady=5)
            row.pack(fill=tk.X)
            for col_idx, (_, weight) in enumerate(headers):
                row.columnconfigure(col_idx, weight=weight, uniform="tbl")

            # Col 0: Domain (click to copy) + open icon
            c0 = tk.Frame(row, bg=CARD)
            c0.grid(row=0, column=0, sticky="ew", padx=4)
            dom_lbl = tk.Label(c0, text=d["hostname"], bg=CARD, fg="#60a5fa", cursor="hand2", anchor=tk.W, font=("TkDefaultFont", 11))
            dom_lbl.pack(side=tk.LEFT)
            dom_lbl.bind("<Button-1>", lambda _e, val=d["hostname"]: self._copy_value(val, "domain"))
            make_button(c0, "↗", lambda u=f"https://{d['hostname']}": webbrowser.open(u), padx=5, pady=1).pack(side=tk.LEFT, padx=(6, 0))

            # Col 1: Mode
            mode_txt = "Static (Caddy)" if d["mode"] == "static" else "Local Port"
            tk.Label(row, text=mode_txt, bg=CARD, fg=TEXT, anchor=tk.W, font=("TkDefaultFont", 11)).grid(row=0, column=1, sticky="ew", padx=4)

            # Col 2: Local Target IP:Port (click to copy) + open icon
            c2 = tk.Frame(row, bg=CARD)
            c2.grid(row=0, column=2, sticky="ew", padx=4)
            svc_lbl = tk.Label(c2, text=d["service"], bg=INPUT_BG, fg=CODE_FG, cursor="hand2", padx=6, pady=2, font=("TkFixedFont", 10))
            svc_lbl.pack(side=tk.LEFT)
            svc_lbl.bind("<Button-1>", lambda _e, val=d["service"]: self._copy_value(val, "local target"))
            make_button(c2, "↗", lambda u=d["service"]: webbrowser.open(u), padx=5, pady=1).pack(side=tk.LEFT, padx=(6, 0))

            # Col 3: Folder (click to copy if set)
            folder_txt = d["folder"] or "—"
            f_lbl = tk.Label(row, text=folder_txt, bg=CARD, fg=MUTED if not d["folder"] else TEXT, anchor=tk.W, cursor="hand2" if d["folder"] else "", font=("TkDefaultFont", 10))
            f_lbl.grid(row=0, column=3, sticky="ew", padx=4)
            if d["folder"]:
                f_lbl.bind("<Button-1>", lambda _e, val=d["folder"]: self._copy_value(val, "folder path"))

            # Col 4: Actions
            c4 = tk.Frame(row, bg=CARD)
            c4.grid(row=0, column=4, sticky="w", padx=4)
            b_sub = make_button(c4, "＋ Sub", lambda h=d["hostname"]: self._prefill_subdomain(h), padx=7, pady=2, compact_text="＋")
            b_sub.pack(side=tk.LEFT, padx=(0, 5))
            b_dns = make_button(c4, "🌐 DNS", lambda h=d["hostname"]: self._show_dns_for(h), padx=7, pady=2, compact_text="🌐")
            b_dns.pack(side=tk.LEFT, padx=(0, 5))
            b_rem = make_button(c4, "🗑 Remove", lambda h=d["hostname"]: self._remove_domain(h), variant="danger", padx=7, pady=2, compact_text="🗑")
            b_rem.pack(side=tk.LEFT)
            for btn in (b_sub, b_dns, b_rem):
                set_button_compact(btn, self._is_compact)
                self._domain_buttons.append(btn)

            tk.Frame(self.domains_table, bg=BORDER, height=1).pack(fill=tk.X)

    def _install(self, name: str) -> None:
        def task() -> None:
            res = self._install_packages([name])
            ok, msg = res[name]
            self.after(0, lambda: (self._show_alert("ok" if ok else "err", f"{name}: {msg}"), self.refresh_state(), self._set_status("Ready")))

        self._run_bg(task)

    def _install_both(self) -> None:
        def task() -> None:
            res = self._install_packages(["caddy", "cloudflared"])
            all_ok = all(ok for ok, _ in res.values())
            summary = " | ".join(f"{k}: {m}" for k, (_, m) in res.items())
            self.after(0, lambda: (self._show_alert("ok" if all_ok else "err", summary), self.refresh_state(), self._set_status("Ready")))

        self._run_bg(task)

    def _remove_pkg(self, name: str) -> None:
        if not messagebox.askyesno(
            f"Remove {name}",
            f"Stop and remove {name}?\n\nYour ~/Sites files, Caddyfile, and ~/.cloudflared tunnel config will be kept.",
        ):
            return

        def task() -> None:
            self._set_progress(None, f"Removing {name}...", stoppable=False)
            ok, msg = core.remove_binary(name, log_cb=self._set_status)
            self._hide_progress()
            self.after(0, lambda: (self._show_alert("ok" if ok else "err", msg), self.refresh_state(), self._set_status("Ready")))

        self._run_bg(task)

    def _show_commands(self) -> None:
        win = tk.Toplevel(self)
        win.title("Install & Remove Commands")
        win.geometry("760x500")
        win.configure(bg=CARD)

        frm = tk.Frame(win, bg=CARD, padx=16, pady=14)
        frm.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frm,
            text="Commands to Install & Remove Caddy and Cloudflared",
            bg=CARD,
            fg=TEXT,
            font=("TkDefaultFont", 14, "bold"),
        ).pack(anchor=tk.W, pady=(0, 10))

        for section in core.get_pkg_commands():
            tk.Label(
                frm,
                text=section["title"],
                bg=CARD,
                fg=MUTED,
                font=("TkDefaultFont", 10, "bold"),
            ).pack(anchor=tk.W, pady=(8, 4))

            for label, cmd in section["items"]:
                row = tk.Frame(frm, bg=CARD)
                row.pack(fill=tk.X, pady=3)
                tk.Label(row, text=label, width=18, anchor=tk.W, bg=CARD, fg=TEXT, font=("TkDefaultFont", 10)).pack(side=tk.LEFT)
                tk.Label(row, text=cmd, bg=INPUT_BG, fg=CODE_FG, padx=8, pady=3, anchor=tk.W, font=("TkFixedFont", 10)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
                make_button(row, "Copy", lambda c=cmd: self._copy_value(c, "command"), padx=8, pady=2).pack(side=tk.RIGHT)

        quick = tk.Frame(frm, bg=CARD)
        quick.pack(fill=tk.X, pady=(14, 0))
        make_button(quick, "⬇ Install Both", lambda: (win.destroy(), self._install_both()), variant="primary").pack(side=tk.LEFT, padx=(0, 6))
        make_button(quick, "⬇ Install Caddy", lambda: (win.destroy(), self._install("caddy"))).pack(side=tk.LEFT, padx=(0, 6))
        make_button(quick, "⬇ Install Cloudflared", lambda: (win.destroy(), self._install("cloudflared"))).pack(side=tk.LEFT, padx=(0, 6))
        make_button(quick, "🗑 Remove Caddy", lambda: (win.destroy(), self._remove_pkg("caddy")), variant="danger").pack(side=tk.LEFT, padx=(0, 6))
        make_button(quick, "🗑 Remove Cloudflared", lambda: (win.destroy(), self._remove_pkg("cloudflared")), variant="danger").pack(side=tk.LEFT)
        make_button(quick, "Close", win.destroy).pack(side=tk.RIGHT)

    def _svc(self, name: str, action: str) -> None:
        def task() -> None:
            ok, msg = core.service_action(name, action)
            self.after(300, lambda: (self._show_alert("ok" if ok else "err", f"{name}: {msg}"), self.refresh_state()))

        self._run_bg(task)

    def _setup_tunnel(self) -> None:
        def task() -> None:
            self._set_status("Opening Cloudflare login in browser...")
            ok, msg = core.tunnel_login_and_create()
            self.after(0, lambda: (self._show_alert("ok" if ok else "err", msg), self.refresh_state()))

        self._run_bg(task)

    def _copy_cname(self) -> None:
        val = self.cname_var.get()
        if not val or val == "Not configured yet":
            return
        self.clipboard_clear()
        self.clipboard_append(val)
        self._show_alert("ok", f"Copied {val} to clipboard.")

    def _add_domain(self) -> None:
        hostname = self.domain_var.get().strip()
        subdomain = self.subdomain_var.get().strip()
        mode = "static" if self.mode_var.get().startswith("Static") else "port"
        folder = self.folder_var.get().strip()
        port_val = self.port_var.get().strip()
        include_www = self.www_var.get()

        def task() -> None:
            self._set_status(f"Adding {subdomain + '.' if subdomain else ''}{hostname}...")
            ok, res = core.add_domain(hostname, mode, folder, port_val, include_www, subdomain)
            if not ok:
                err = res.get("error", "Failed to add domain.")
                self.after(0, lambda: self._show_alert("err", err))
                return
            self.after(0, lambda: (self.domain_var.set(""), self.subdomain_var.set(""), self.folder_var.set(""), self.port_var.set(""), self.refresh_state()))
            failed = [r for r in res.get("dns_results", []) if not r["ok"]]
            if failed:
                self.after(0, lambda: (self._show_alert("ok", f"Added {', '.join(res['hosts'])} on port {res['port']}. Update DNS CNAME manually."), self._show_dns_for(res["hosts"][0])))
            else:
                self.after(0, lambda: self._show_alert("ok", f"Added {', '.join(res['hosts'])} on port {res['port']} and routed DNS automatically!"))

        self._run_bg(task)

    def _prefill_subdomain(self, hostname: str) -> None:
        parts = hostname.split(".")
        base = ".".join(parts[-2:]) if len(parts) >= 2 else hostname
        self.domain_var.set(base)
        self.subdomain_var.set("")
        self.www_var.set(False)
        self.subdomain_entry.focus_set()
        self._show_alert("ok", f"Enter a subdomain (e.g. blog, app) for {base} and choose its folder or port.")

    def _copy_value(self, val: str, label: str = "value") -> None:
        self.clipboard_clear()
        self.clipboard_append(val)
        self._show_alert("ok", f"Copied {label}: {val}")

    def _remove_domain(self, h: str) -> None:
        if not messagebox.askyesno("Remove Domain", f"Remove {h} from tunnel routing?"):
            return

        def task() -> None:
            ok, msg = core.remove_domain(h)
            self.after(0, lambda: (self._show_alert("ok" if ok else "err", msg), self.refresh_state()))

        self._run_bg(task)

    def _show_dns_for(self, hostname: str) -> None:
        parts = hostname.split(".")
        record_name = "@" if len(parts) <= 2 else ".".join(parts[:-2])
        target = self.cname_var.get()

        win = tk.Toplevel(self)
        win.title(f"Cloudflare DNS — {hostname}")
        win.geometry("620x250")
        win.configure(bg=CARD)
        win.resizable(False, False)

        frm = tk.Frame(win, bg=CARD, padx=16, pady=14)
        frm.pack(fill=tk.BOTH, expand=True)
        tk.Label(
            frm,
            text=f"In Cloudflare Dashboard → DNS → Records, delete any existing A/AAAA/CNAME for '{record_name}', then add:",
            bg=CARD,
            fg=MUTED,
            wraplength=580,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 12))

        for label, val in [("Type:", "CNAME"), ("Name:", record_name), ("Target:", target), ("Proxy status:", "Proxied (Orange Cloud)")]:
            row = tk.Frame(frm, bg=CARD)
            row.pack(fill=tk.X, pady=3)
            tk.Label(row, text=label, width=14, anchor=tk.W, bg=CARD, fg=TEXT, font=("TkDefaultFont", 11, "bold")).pack(side=tk.LEFT)
            tk.Label(row, text=val, bg=INPUT_BG, fg=CODE_FG if label in ("Name:", "Target:") else TEXT, padx=8, pady=2, font=("TkFixedFont", 11)).pack(side=tk.LEFT)

        btns = tk.Frame(frm, bg=CARD)
        btns.pack(fill=tk.X, pady=(16, 0))
        make_button(btns, "Copy Target", lambda: (self.clipboard_clear(), self.clipboard_append(target), self._show_alert("ok", f"Copied {target}")), variant="primary").pack(side=tk.LEFT)
        make_button(btns, "Close", win.destroy).pack(side=tk.RIGHT)

    def _show_logs(self, name: str) -> None:
        log_path = core.LOGS_DIR / f"{name}.err.log"
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-50:] if log_path.exists() else ["(empty)"]
        win = tk.Toplevel(self)
        win.title(f"{name} logs")
        win.geometry("760x420")
        win.configure(bg=BG)
        txt = tk.Text(win, bg="#020617", fg="#cbd5e1", font=("TkFixedFont", 10), relief=tk.FLAT, padx=10, pady=10)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        txt.insert("1.0", "\n".join(lines))
        txt.config(state=tk.DISABLED)


def run_cli(argv: list[str]) -> int:
    if not argv:
        return -1
    cmd = argv[0].strip().lower()
    if cmd in ("-h", "--help", "help"):
        print(
            "ZeroPort CLI\n"
            "Usage:\n"
            "  python3 app.py                       Launch desktop GUI\n"
            "  python3 app.py install all           Install or update Caddy and Cloudflared\n"
            "  python3 app.py install caddy         Install or update Caddy\n"
            "  python3 app.py install cloudflare    Install or update Cloudflared\n"
            "  python3 app.py remove all            Stop and remove Caddy and Cloudflared\n"
            "  python3 app.py remove caddy          Stop and remove Caddy\n"
            "  python3 app.py remove cloudflare     Stop and remove Cloudflared\n"
            "  python3 app.py status                Show install and service status"
        )
        return 0
    if cmd == "status":
        st = core.get_state()
        for pkg in ("caddy", "cloudflared"):
            inst = st["installed"][pkg]
            svc = st["services"][pkg]
            ver = inst["version"] if inst["installed"] else "not installed"
            size_part = f" ({inst['size']})" if inst.get("size") else ""
            state = f"running (PID {svc['pid']})" if svc["running"] else "stopped"
            print(f"{pkg}: {ver}{size_part} | {state}")
        return 0
    if cmd in ("install", "remove", "uninstall"):
        if len(argv) < 2:
            print(f"Missing target for '{cmd}'. Use: all, caddy, or cloudflare (cloudflared).", file=sys.stderr)
            return 2
        raw_target = argv[1].strip().lower()
        if raw_target == "all":
            targets = ["caddy", "cloudflared"]
        else:
            target = core.normalize_pkg_name(raw_target)
            if target not in ("caddy", "cloudflared"):
                print(f"Unknown target '{argv[1]}'. Use: all, caddy, or cloudflare (cloudflared).", file=sys.stderr)
                return 2
            targets = [target]
        def cli_progress(_pct: float | None, msg: str) -> None:
            print(f"\r{msg:<72}", end="", flush=True)

        all_ok = True
        for t in targets:
            if cmd == "install":
                ok, msg = core.install_binary(t, progress_cb=cli_progress)
                print()
            else:
                ok, msg = core.remove_binary(t, log_cb=print)
            print(f"{t}: {msg}")
            all_ok = all_ok and ok
        return 0 if all_ok else 1
    print(f"Unknown command '{argv[0]}'. Run with --help for usage.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit(run_cli(sys.argv[1:]))
    app = HostManagerApp()
    app.mainloop()
