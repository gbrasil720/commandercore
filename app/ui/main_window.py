import os
import queue
import sys
import threading
import time
from tkinter import messagebox

import customtkinter as ctk

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.cpu_topology import CPUTopology
from core.os_interop import OSInterop
from core.process_scanner import ProcessScanner
from core.watchdog_daemon import WatchdogDaemon
from data.config_manager import ConfigManager
from utils.logger import sys_logger

C = {
    "bg":           "#080b11",
    "sidebar":      "#060810",
    "surface":      "#0e1420",
    "surface_hi":   "#131c2e",
    "selected":     "#0d2145",
    "border":       "#1a2540",
    "accent":       "#0ea5e9",
    "accent_dim":   "#0369a1",
    "success":      "#10b981",
    "success_dim":  "#065f46",
    "danger":       "#f43f5e",
    "danger_dim":   "#4c0519",
    "warning":      "#f59e0b",
    "purple":       "#8b5cf6",
    "t1":           "#e2e8f0",
    "t2":           "#64748b",
    "t3":           "#2d3a4f",
    "log_bg":       "#04060d",
    "divider":      "#111827",
}

MONO = "Consolas"
UI   = "Segoe UI"

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class PrintRedirector:
    _LEVEL_COLORS = {
        "SUCESSO": "#10b981",
        "ERRO":    "#f43f5e",
        "AVISO":   "#f59e0b",
        "INFO":    "#64748b",
    }

    def __init__(self, textbox: ctk.CTkTextbox, app: ctk.CTk):
        self.textbox = textbox
        self.app     = app
        self.queue   = queue.Queue()

        tb = self.textbox._textbox
        for level, color in self._LEVEL_COLORS.items():
            tb.tag_config(level, foreground=color)
        tb.tag_config("DIM",   foreground=C["t3"])
        tb.tag_config("PLAIN", foreground=C["t2"])

        self._pump()

    def write(self, text: str):
        self.queue.put(text)

    def flush(self):
        pass

    def _pump(self):
        updated = False
        while not self.queue.empty():
            self._insert_colored(self.queue.get())
            updated = True
        if updated:
            self.textbox._textbox.see("end")
        self.app.after(50, self._pump)

    def _insert_colored(self, text: str):
        tb = self.textbox._textbox
        tb.configure(state="normal")
        tag = "PLAIN"
        for level in self._LEVEL_COLORS:
            if f"[{level}]" in text:
                tag = level
                break
        if text.startswith("[") and "] [" in text:
            split = text.index("] [") + 1
            tb.insert("end", text[:split], "DIM")
            tb.insert("end", text[split:], tag)
        else:
            tb.insert("end", text, tag)
        tb.configure(state="disabled")


class ProcessRow:
    """
    Flat, single-row card. All widgets in one grid row → ~36 px tall.
    Bindings are explicit (not recursive) for low overhead.
    _is_visible flag avoids redundant pack/pack_forget calls.
    """

    def __init__(self, parent, on_select):
        self._on_select   = on_select
        self._selected    = False
        self._is_visible  = False
        self._leave_id    = None
        self.name: str    = ""
        self.pids: list   = []
        self._last: dict  = {}

        self.frame = ctk.CTkFrame(
            parent,
            fg_color=C["surface"],
            corner_radius=5,
            cursor="hand2",
        )
        self.frame.grid_columnconfigure(1, weight=1)

        self._badge = ctk.CTkLabel(
            self.frame, text="", width=52, height=26,
            fg_color=C["border"], corner_radius=4,
            font=ctk.CTkFont(family=MONO, size=9),
            text_color=C["t2"],
        )
        self._badge.grid(row=0, column=0, padx=(7, 4), pady=5)

        self._name_lbl = ctk.CTkLabel(
            self.frame, text="", anchor="w",
            font=ctk.CTkFont(family=UI, size=12, weight="bold"),
            text_color=C["t1"],
        )
        self._name_lbl.grid(row=0, column=1, padx=(2, 8), sticky="ew")

        self._cpu_bar = ctk.CTkProgressBar(
            self.frame, width=78, height=4,
            fg_color=C["border"], progress_color=C["accent"],
        )
        self._cpu_bar.set(0)
        self._cpu_bar.grid(row=0, column=2, padx=(0, 3))

        self._cpu_val = ctk.CTkLabel(
            self.frame, text="0.0%", width=44, anchor="e",
            font=ctk.CTkFont(family=MONO, size=11, weight="bold"),
            text_color=C["accent"],
        )
        self._cpu_val.grid(row=0, column=3, padx=(0, 10))

        self._ram_bar = ctk.CTkProgressBar(
            self.frame, width=68, height=4,
            fg_color=C["border"], progress_color=C["purple"],
        )
        self._ram_bar.set(0)
        self._ram_bar.grid(row=0, column=4, padx=(0, 3))

        self._ram_val = ctk.CTkLabel(
            self.frame, text="0 MB", width=60, anchor="e",
            font=ctk.CTkFont(family=MONO, size=11, weight="bold"),
            text_color=C["purple"],
        )
        self._ram_val.grid(row=0, column=5, padx=(0, 8))

        self._aff_lbl = ctk.CTkLabel(
            self.frame, text="", width=64,
            fg_color=C["border"], corner_radius=4,
            font=ctk.CTkFont(family=MONO, size=9),
            text_color=C["t2"],
        )
        self._aff_lbl.grid(row=0, column=6, padx=(0, 8), pady=5)

        _click_targets = [
            self.frame, self._badge, self._name_lbl,
            self._cpu_val, self._ram_val, self._aff_lbl,
        ]
        for w in _click_targets:
            w.bind("<Button-1>", self._click)

        _hover_targets = _click_targets + [self._cpu_bar, self._ram_bar]
        for w in _hover_targets:
            w.bind("<Enter>", self._hover_on)
            w.bind("<Leave>", self._hover_off_start)

    def _hover_on(self, _e=None):
        if self._leave_id:
            self.frame.after_cancel(self._leave_id)
            self._leave_id = None
        if not self._selected:
            self.frame.configure(fg_color=C["surface_hi"])

    def _hover_off_start(self, _e=None):
        self._leave_id = self.frame.after(40, self._hover_off)

    def _hover_off(self):
        self._leave_id = None
        if not self._selected:
            self.frame.configure(fg_color=C["surface"])

    def _click(self, _e=None):
        self._on_select(self)

    def show(self):
        if not self._is_visible:
            self.frame.pack(fill="x", padx=6, pady=2)
            self._is_visible = True

    def hide(self):
        if self._is_visible:
            self.frame.pack_forget()
            self._is_visible = False

    def set_selected(self, selected):
        # O try/except e o winfo_exists() impedem o CustomTkinter de crashar 
        # caso a linha esteja a ser atualizada/destruída naquele exato milissegundo.
        try:
            if self.frame.winfo_exists():
                self.frame.configure(fg_color=C["selected"] if selected else C["surface"])
        except Exception:
            pass

    def update(self, proc: dict, rank: int, max_ram: float):
        self.name = proc["name"]
        self.pids = proc["pids"]

        cpu   = proc["cpu_usage"]
        ram   = proc["ram_usage_mb"]
        count = len(self.pids)
        last  = self._last

        badge_text = f"#{rank + 1} {count}p"
        if last.get("badge") != badge_text:
            self._badge.configure(text=badge_text)
            last["badge"] = badge_text

        if last.get("name") != self.name:
            self._name_lbl.configure(text=self.name)
            last["name"] = self.name

        cpu_bar_val = min(cpu / 100.0, 1.0)
        if last.get("cpu_bar") != cpu_bar_val:
            self._cpu_bar.set(cpu_bar_val)
            last["cpu_bar"] = cpu_bar_val

        cpu_text  = f"{cpu:.1f}%"
        cpu_color = C["danger"] if cpu >= 50 else C["warning"] if cpu >= 15 else C["accent"]
        if last.get("cpu_text") != cpu_text or last.get("cpu_color") != cpu_color:
            self._cpu_val.configure(text=cpu_text, text_color=cpu_color)
            last["cpu_text"]  = cpu_text
            last["cpu_color"] = cpu_color

        if last.get("cpu_bar_color") != cpu_color:
            self._cpu_bar.configure(progress_color=cpu_color)
            last["cpu_bar_color"] = cpu_color

        ram_text = f"{ram:.0f} MB" if ram < 1024 else f"{ram / 1024:.1f} GB"
        if last.get("ram_text") != ram_text:
            self._ram_val.configure(text=ram_text)
            last["ram_text"] = ram_text

        ram_bar_val = min(ram / max(max_ram, 1.0), 1.0)
        if last.get("ram_bar") != ram_bar_val:
            self._ram_bar.set(ram_bar_val)
            last["ram_bar"] = ram_bar_val

        if isinstance(proc["affinity"], list):
            aff      = proc["affinity"]
            aff_text = f"{len(aff)} cores" if len(aff) > 4 else ",".join(str(c) for c in aff)
        else:
            aff_text = str(proc["affinity"])[:10]
        if last.get("aff") != aff_text:
            self._aff_lbl.configure(text=aff_text)
            last["aff"] = aff_text


class CoreCommanderUI(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("CoreCommander")
        self.geometry("1080x740")
        self.minsize(900, 600)
        self.configure(fg_color=C["bg"])

        sys_logger.info("A inicializar os motores do sistema...")

        self.config  = ConfigManager()
        self.topo    = CPUTopology()
        self.scanner = ProcessScanner()
        self.daemon  = WatchdogDaemon()

        self.is_scanning                = False
        self._rows: list[ProcessRow]    = []
        self._selected_row: ProcessRow | None = None
        self._selected_name: str | None       = None
        self._search_debounce_id: str | None  = None
        self._active_view: str                = "processes"

        self._setup_ui()

        self.after(0, self._trigger_scan)
        self.after(2000, self._auto_refresh_loop)

    def _setup_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self._build_sidebar()
        self._build_main_area()

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=220, fg_color=C["sidebar"], corner_radius=0)
        sb.grid(row=0, column=0, sticky="nsew")
        sb.grid_propagate(False)
        sb.grid_rowconfigure(9, weight=1)

        logo = ctk.CTkFrame(sb, fg_color="transparent")
        logo.grid(row=0, column=0, padx=18, pady=(28, 0), sticky="ew")
        ctk.CTkLabel(logo, text="CoreCommander",
            font=ctk.CTkFont(family=UI, size=17, weight="bold"),
            text_color=C["t1"], anchor="w").pack(anchor="w")
        ctk.CTkLabel(logo, text="Painel de Controlo",
            font=ctk.CTkFont(family=UI, size=11),
            text_color=C["t2"], anchor="w").pack(anchor="w")

        nav = ctk.CTkFrame(sb, fg_color=C["surface"], corner_radius=8)
        nav.grid(row=1, column=0, padx=16, pady=(16, 0), sticky="ew")
        nav.grid_columnconfigure(0, weight=1)

        self._nav_proc_btn = ctk.CTkButton(
            nav, text="Processos", height=30,
            fg_color=C["accent"], hover_color=C["accent_dim"],
            font=ctk.CTkFont(family=UI, size=11, weight="bold"),
            text_color="#ffffff", corner_radius=6,
            command=lambda: self._switch_view("processes"),
        )
        self._nav_proc_btn.grid(row=0, column=0, padx=4, pady=(4, 2), sticky="ew")

        self._nav_prof_btn = ctk.CTkButton(
            nav, text="Perfis Guardados", height=30,
            fg_color="transparent", hover_color=C["surface_hi"],
            font=ctk.CTkFont(family=UI, size=11),
            text_color=C["t2"], corner_radius=6,
            command=lambda: self._switch_view("profiles"),
        )
        self._nav_prof_btn.grid(row=1, column=0, padx=4, pady=(2, 4), sticky="ew")

        ctk.CTkFrame(sb, height=1, fg_color=C["border"]).grid(
            row=2, column=0, padx=16, pady=20, sticky="ew")

        ctk.CTkButton(sb, text="Atualizar Agora", height=36,
            fg_color=C["accent"], hover_color=C["accent_dim"],
            font=ctk.CTkFont(family=UI, size=13, weight="bold"),
            text_color="#ffffff", corner_radius=8,
            command=self.trigger_refresh,
        ).grid(row=3, column=0, padx=16, sticky="ew")

        ctk.CTkLabel(sb, text="ACOES MANUAIS",
            font=ctk.CTkFont(family=UI, size=10, weight="bold"),
            text_color=C["t3"], anchor="w",
        ).grid(row=4, column=0, padx=20, pady=(22, 6), sticky="w")

        ctk.CTkButton(sb, text="Enviar p/ E-Cores", height=34,
            fg_color=C["danger_dim"], hover_color="#6b0a20",
            border_width=1, border_color=C["danger"],
            font=ctk.CTkFont(family=UI, size=12),
            text_color=C["danger"], corner_radius=8, anchor="w",
            command=self.action_isolate_background,
        ).grid(row=5, column=0, padx=16, pady=(0, 6), sticky="ew")

        ctk.CTkButton(sb, text="Prioridade ALTA", height=34,
            fg_color=C["success_dim"], hover_color="#0a4a30",
            border_width=1, border_color=C["success"],
            font=ctk.CTkFont(family=UI, size=12),
            text_color=C["success"], corner_radius=8, anchor="w",
            command=self.action_set_high_priority,
        ).grid(row=6, column=0, padx=16, sticky="ew")

        ctk.CTkLabel(sb, text="AUTOMACAO",
            font=ctk.CTkFont(family=UI, size=10, weight="bold"),
            text_color=C["t3"], anchor="w",
        ).grid(row=7, column=0, padx=20, pady=(22, 8), sticky="w")

        self._switch_var = ctk.StringVar(value="off")
        ctk.CTkSwitch(sb, text="Motor Watchdog",
            font=ctk.CTkFont(family=UI, size=12),
            text_color=C["t1"], progress_color=C["accent"],
            button_color=C["t1"], command=self.toggle_watchdog,
            variable=self._switch_var, onvalue="on", offvalue="off",
        ).grid(row=8, column=0, padx=20, sticky="w")

        ctk.CTkLabel(sb, text="v0.1 alpha",
            font=ctk.CTkFont(family=MONO, size=10),
            text_color=C["t3"],
        ).grid(row=10, column=0, padx=16, pady=(0, 16))

    def _build_main_area(self):
        main = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        self._build_header(main)

        self._proc_view_frame = ctk.CTkFrame(main, fg_color=C["bg"], corner_radius=0)
        self._proc_view_frame.grid(row=1, column=0, sticky="nsew")
        self._proc_view_frame.grid_columnconfigure(0, weight=1)
        self._proc_view_frame.grid_rowconfigure(2, weight=1)

        self._build_search_bar(self._proc_view_frame)
        self._build_col_headers(self._proc_view_frame)

        self._list_frame = ctk.CTkScrollableFrame(
            self._proc_view_frame,
            fg_color=C["bg"],
            scrollbar_button_color=C["border"],
            scrollbar_button_hover_color=C["surface_hi"],
        )
        self._list_frame.grid(row=2, column=0, sticky="nsew")

        self._prof_view_frame = ctk.CTkFrame(main, fg_color=C["bg"], corner_radius=0)
        self._prof_view_frame.grid(row=1, column=0, sticky="nsew")
        self._prof_view_frame.grid_remove()
        self._build_profiles_view(self._prof_view_frame)

        self._build_log_console(main)
        self._build_status_bar(main)

    def _build_header(self, parent):
        hdr = ctk.CTkFrame(parent, fg_color=C["surface"], corner_radius=0, height=52)
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.grid_propagate(False)
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(hdr, text="Processos em Execucao",
            font=ctk.CTkFont(family=UI, size=15, weight="bold"),
            text_color=C["t1"], anchor="w",
        ).grid(row=0, column=0, padx=20, sticky="w")

        right = ctk.CTkFrame(hdr, fg_color="transparent")
        right.grid(row=0, column=1, padx=16, sticky="e")

        self._dot_lbl = ctk.CTkLabel(right, text="  LIVE",
            font=ctk.CTkFont(family=UI, size=11, weight="bold"),
            text_color=C["success"])
        self._dot_lbl.pack(side="left")

        ctk.CTkLabel(right, text="  |",
            font=ctk.CTkFont(family=UI, size=11), text_color=C["t3"]).pack(side="left")

        self._count_lbl = ctk.CTkLabel(right, text="-- proc.",
            font=ctk.CTkFont(family=UI, size=11), text_color=C["t2"])
        self._count_lbl.pack(side="left", padx=(6, 0))

    def _build_search_bar(self, parent):
        bar = ctk.CTkFrame(parent, fg_color=C["surface"], corner_radius=0, height=44)
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(0, weight=1)

        self._search_var = ctk.StringVar()
        self._search_var.trace_add("write", self._on_search_change)

        ctk.CTkEntry(
            bar,
            placeholder_text="  Pesquisar processo...",
            textvariable=self._search_var,
            fg_color=C["bg"],
            border_color=C["border"],
            border_width=1,
            text_color=C["t1"],
            placeholder_text_color=C["t3"],
            font=ctk.CTkFont(family=UI, size=12),
            height=28,
            corner_radius=6,
        ).grid(row=0, column=0, padx=(14, 4), pady=8, sticky="ew")

        ctk.CTkButton(
            bar,
            text="X",
            width=28, height=28,
            fg_color="transparent",
            hover_color=C["surface_hi"],
            border_width=1,
            border_color=C["border"],
            text_color=C["t2"],
            font=ctk.CTkFont(family=UI, size=11, weight="bold"),
            corner_radius=6,
            command=lambda: self._search_var.set(""),
        ).grid(row=0, column=1, padx=(0, 14), pady=8)

    def _build_col_headers(self, parent):
        hdr = ctk.CTkFrame(parent, fg_color=C["divider"], corner_radius=0, height=24)
        hdr.grid(row=1, column=0, sticky="ew")
        hdr.grid_propagate(False)
        hdr.grid_columnconfigure(1, weight=1)

        s = {"font": ctk.CTkFont(family=UI, size=9, weight="bold"), "text_color": C["t3"]}
        ctk.CTkLabel(hdr, text="RANK",    width=68,  anchor="center", **s).grid(row=0, column=0, padx=(7, 0))
        ctk.CTkLabel(hdr, text="NOME",              anchor="w",      **s).grid(row=0, column=1, padx=(4, 0), sticky="w")
        ctk.CTkLabel(hdr, text="CPU",     width=142, anchor="center", **s).grid(row=0, column=2, padx=4)
        ctk.CTkLabel(hdr, text="RAM",     width=132, anchor="center", **s).grid(row=0, column=3, padx=4)
        ctk.CTkLabel(hdr, text="CORES",   width=78,  anchor="center", **s).grid(row=0, column=4, padx=(0, 8))

    def _build_log_console(self, parent):
        outer = ctk.CTkFrame(parent, fg_color=C["surface"], corner_radius=0)
        outer.grid(row=2, column=0, sticky="ew")
        outer.grid_columnconfigure(0, weight=1)

        hdr = ctk.CTkFrame(outer, fg_color="transparent")
        hdr.grid(row=0, column=0, padx=16, pady=(7, 0), sticky="ew")
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(hdr, text="SISTEMA LOG",
            font=ctk.CTkFont(family=UI, size=9, weight="bold"),
            text_color=C["t3"],
        ).grid(row=0, column=0, sticky="w")

        self._log_textbox = ctk.CTkTextbox(
            outer,
            height=110,
            fg_color=C["log_bg"],
            corner_radius=0,
            font=ctk.CTkFont(family=MONO, size=11),
            text_color=C["t2"],
            border_width=0,
        )
        self._log_textbox.grid(row=1, column=0, padx=0, pady=(5, 0), sticky="ew")
        self._log_textbox.insert("0.0", "[--:--:--] [INFO] Console de sistema inicializado.\n")
        self._log_textbox.configure(state="disabled")

        sys.stdout = PrintRedirector(self._log_textbox, self)

    def _build_status_bar(self, parent):
        bar = ctk.CTkFrame(parent, fg_color=C["divider"], corner_radius=0, height=24)
        bar.grid(row=3, column=0, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(2, weight=1)

        s = {"font": ctk.CTkFont(family=MONO, size=10), "text_color": C["t3"]}

        self._status_count = ctk.CTkLabel(bar, text="-- processos", **s)
        self._status_count.grid(row=0, column=0, padx=(14, 0))

        ctk.CTkLabel(bar, text=" | ", **s).grid(row=0, column=1)

        self._status_scan = ctk.CTkLabel(bar, text="aguardando...", **s)
        self._status_scan.grid(row=0, column=2, sticky="w")

        from core.process_scanner import SCAN_CACHE_TTL
        ctk.CTkLabel(bar, text=f"cache TTL: {SCAN_CACHE_TTL:.0f}s  ", **s).grid(
            row=0, column=3, sticky="e", padx=(0, 14))

    def _set_scanning_state(self, scanning: bool):
        if scanning:
            self._dot_lbl.configure(text="  SCANNING", text_color=C["warning"])
        else:
            self._dot_lbl.configure(text="  LIVE",     text_color=C["success"])

    def _auto_refresh_loop(self):
        if self.wm_state() not in ("iconic", "withdrawn") and self.scanner.is_stale():
            self._trigger_scan()
        self.after(2000, self._auto_refresh_loop)

    def trigger_refresh(self):
        """Manual refresh: invalidate cache so a real scan always runs."""
        self.scanner.invalidate_cache()
        self._trigger_scan()

    def _trigger_scan(self):
        if self.is_scanning:
            return
        self.is_scanning = True
        self._set_scanning_state(True)
        threading.Thread(target=self._scan_in_background, daemon=True).start()

    def _scan_in_background(self):
        t0        = time.perf_counter()
        processos = self.scanner.get_active_processes()
        elapsed   = time.perf_counter() - t0
        self.after(0, self._update_ui_with_data, processos, elapsed)

    def _on_search_change(self, *_):
        """Debounce search: coalesce rapid keystrokes, render after 150 ms pause."""
        if self._search_debounce_id is not None:
            self.after_cancel(self._search_debounce_id)
        self._search_debounce_id = self.after(150, self._flush_search)

    def _flush_search(self):
        self._search_debounce_id = None
        if self.scanner.last_scan:
            self._update_ui_with_data(self.scanner.last_scan, 0)

    def _update_ui_with_data(self, processos: list, elapsed: float):
        q = self._search_var.get().strip().lower()
        top = (
            [p for p in processos if q in p["name"].lower()][:50]
            if q else processos[:50]
        )

        max_ram = max((p["ram_usage_mb"] for p in top), default=512.0)
        max_ram = max(max_ram, 512.0)

        while len(self._rows) < len(top):
            self._rows.append(ProcessRow(self._list_frame, self._on_row_select))

        self._selected_row = None
        for i, proc in enumerate(top):
            row = self._rows[i]
            row.show()
            row.update(proc, rank=i, max_ram=max_ram)
            if proc["name"] == self._selected_name:
                row.set_selected(True)
                self._selected_row = row
            else:
                row.set_selected(False)

        for i in range(len(top), len(self._rows)):
            self._rows[i].hide()

        total_label = f"{len(processos)} processos"
        if q:
            total_label += f"  [{len(top)} filtrados]"
        self._status_count.configure(text=total_label)
        if elapsed > 0:
            self._status_scan.configure(text=f"ultimo scan: {elapsed * 1000:.0f} ms")

        self.is_scanning = False
        self._set_scanning_state(False)

    def _on_row_select(self, row: ProcessRow):
        if self._selected_row and self._selected_row is not row:
            self._selected_row.set_selected(False)
        self._selected_row  = row
        self._selected_name = row.name
        row.set_selected(True)

    def _get_selected_data(self):
        if not self._selected_row:
            messagebox.showwarning(
                "Aviso", "Por favor, seleciona um processo na lista primeiro!"
            )
            return None, None
        return list(self._selected_row.pids), self._selected_row.name

    _SPHERE_SIGNAL = os.path.join(
        os.getenv("APPDATA", ""), "CoreCommander", "sphere_mode.txt"
    )

    def _write_sphere_mode(self, name: str, mode: str):
        if "esfera_main.py" not in name:
            return
        try:
            with open(self._SPHERE_SIGNAL, "w") as f:
                f.write(mode)
            sys_logger.info(f"Benchmark Sphere: modo '{mode}' aplicado.")
        except Exception as e:
            sys_logger.info(f"Sphere signal write failed: {e}")

    def action_isolate_background(self):
        pids, name = self._get_selected_data()
        if not pids:
            return
        bg_cores = self.topo.get_background_cores()
        sucessos = sum(1 for pid in pids if OSInterop.set_process_affinity(pid, bg_cores)[0])
        sys_logger.success(f"Afinidade do {name} alterada para os E-Cores {bg_cores} ({sucessos} PIDs).")
        self.config.add_or_update_profile(
            executable_name=name, p_type="BACKGROUND",
            priority_class="BELOW_NORMAL", allowed_cores=bg_cores, auto_apply=True,
        )
        sys_logger.info(f"Regra de BACKGROUND guardada para {name}.")
        self._write_sphere_mode(name, "BACKGROUND")
        self.scanner.invalidate_affinity([name])
        self.trigger_refresh()

    def action_set_high_priority(self):
        pids, name = self._get_selected_data()
        if not pids:
            return
        perf_cores = self.topo.get_performance_cores()
        sum(1 for pid in pids if OSInterop.set_process_priority(pid, "HIGH")[0])
        for pid in pids:
            OSInterop.set_process_affinity(pid, perf_cores)
        sys_logger.success(f"Prioridade do {name} elevada para ALTA e focado nos P-Cores.")
        self.config.add_or_update_profile(
            executable_name=name, p_type="VIP",
            priority_class="HIGH", allowed_cores=perf_cores, auto_apply=True,
        )
        sys_logger.info(f"Regra VIP guardada permanentemente para {name}.")
        self._write_sphere_mode(name, "OPTIMIZED")
        self.scanner.invalidate_affinity([name])
        self.trigger_refresh()

    def toggle_watchdog(self):
        if self._switch_var.get() == "on":
            self.daemon.start()
            sys_logger.info("Motor Watchdog ATIVADO. A monitorizar em segundo plano...")
        else:
            self.daemon.stop()
            sys_logger.info("Motor Watchdog DESATIVADO.")

    def _switch_view(self, view: str):
        self._active_view = view
        if view == "processes":
            self._prof_view_frame.grid_remove()
            self._proc_view_frame.grid()
            self._nav_proc_btn.configure(fg_color=C["accent"],   text_color="#ffffff",
                                         font=ctk.CTkFont(family=UI, size=11, weight="bold"))
            self._nav_prof_btn.configure(fg_color="transparent", text_color=C["t2"],
                                         font=ctk.CTkFont(family=UI, size=11))
        else:
            self._proc_view_frame.grid_remove()
            self._prof_view_frame.grid()
            self._refresh_profiles_view()
            self._nav_proc_btn.configure(fg_color="transparent", text_color=C["t2"],
                                         font=ctk.CTkFont(family=UI, size=11))
            self._nav_prof_btn.configure(fg_color=C["accent"],   text_color="#ffffff",
                                         font=ctk.CTkFont(family=UI, size=11, weight="bold"))

    def _build_profiles_view(self, parent):
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        hdr = ctk.CTkFrame(parent, fg_color=C["surface"], corner_radius=0, height=44)
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.grid_propagate(False)
        hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(hdr, text="Perfis Guardados",
            font=ctk.CTkFont(family=UI, size=13, weight="bold"),
            text_color=C["t1"], anchor="w",
        ).grid(row=0, column=0, padx=20, sticky="w")

        ctk.CTkLabel(hdr,
            text="regras aplicadas automaticamente ao iniciar",
            font=ctk.CTkFont(family=UI, size=10),
            text_color=C["t2"],
        ).grid(row=0, column=1, padx=(0, 16), sticky="e")

        self._prof_scroll = ctk.CTkScrollableFrame(
            parent,
            fg_color=C["bg"],
            scrollbar_button_color=C["border"],
            scrollbar_button_hover_color=C["surface_hi"],
        )
        self._prof_scroll.grid(row=1, column=0, sticky="nsew")
        self._prof_scroll.grid_columnconfigure(0, weight=1)

    def _refresh_profiles_view(self):
        for w in self._prof_scroll.winfo_children():
            w.destroy()

        self.config.load()
        profiles = self.config.profiles

        if not profiles:
            ctk.CTkLabel(self._prof_scroll,
                text="Nenhum perfil guardado ainda.\n"
                     "Seleciona um processo e aplica uma acão para guardar.",
                font=ctk.CTkFont(family=UI, size=12),
                text_color=C["t2"],
                justify="center",
            ).pack(pady=48)
            return

        for profile in profiles:
            self._build_profile_card(self._prof_scroll, profile)

    def _build_profile_card(self, parent, profile: dict):
        is_vip     = profile["type"] == "VIP"
        type_color = C["success"]     if is_vip else C["danger"]
        type_dim   = C["success_dim"] if is_vip else C["danger_dim"]
        type_label = "VIP"            if is_vip else "BG"
        flip_label = "→ E-Cores"     if is_vip else "→ P-Cores"

        card = ctk.CTkFrame(parent, fg_color=C["surface"], corner_radius=5)
        card.pack(fill="x", padx=6, pady=2)
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(card, text=type_label, width=42, height=22,
            fg_color=type_dim, corner_radius=4,
            font=ctk.CTkFont(family=MONO, size=9, weight="bold"),
            text_color=type_color,
        ).grid(row=0, column=0, padx=(8, 6), pady=8)

        ctk.CTkLabel(card, text=profile["executable_name"], anchor="w",
            font=ctk.CTkFont(family=UI, size=12, weight="bold"),
            text_color=C["t1"],
        ).grid(row=0, column=1, padx=(2, 8), sticky="ew")

        cores      = profile["allowed_cores"]
        cores_text = f"{len(cores)} cores" if len(cores) > 4 else ",".join(str(c) for c in cores)
        ctk.CTkLabel(card, text=cores_text, width=68,
            fg_color=C["border"], corner_radius=4,
            font=ctk.CTkFont(family=MONO, size=9),
            text_color=C["t2"],
        ).grid(row=0, column=2, padx=(0, 6), pady=8)

        ctk.CTkLabel(card, text=profile["priority_class"], width=88,
            font=ctk.CTkFont(family=MONO, size=9),
            text_color=C["t2"], anchor="w",
        ).grid(row=0, column=3, padx=(0, 8))

        ctk.CTkButton(card, text=flip_label, height=26, width=90,
            fg_color=C["surface_hi"], hover_color=C["border"],
            border_width=1, border_color=C["border"],
            font=ctk.CTkFont(family=UI, size=11),
            text_color=C["t1"], corner_radius=6,
            command=lambda p=dict(profile): self._action_flip_profile(p),
        ).grid(row=0, column=4, padx=(0, 6), pady=8)

        ctk.CTkButton(card, text="Remover", height=26, width=74,
            fg_color=C["danger_dim"], hover_color="#6b0a20",
            border_width=1, border_color=C["danger"],
            font=ctk.CTkFont(family=UI, size=11),
            text_color=C["danger"], corner_radius=6,
            command=lambda name=profile["executable_name"]: self._action_remove_profile(name),
        ).grid(row=0, column=5, padx=(0, 8), pady=8)

    def _find_live_pids(self, executable_name: str) -> list:
        if not self.scanner.last_scan:
            return []
        for proc in self.scanner.last_scan:
            if proc["name"].lower() == executable_name.lower():
                return proc["pids"]
        return []

    def _action_flip_profile(self, profile: dict):
        name   = profile["executable_name"]
        is_vip = profile["type"] == "VIP"

        if is_vip:
            cores          = self.topo.get_background_cores()
            p_type         = "BACKGROUND"
            priority_class = "BELOW_NORMAL"
            sphere_mode    = "BACKGROUND"
        else:
            cores          = self.topo.get_performance_cores()
            p_type         = "VIP"
            priority_class = "HIGH"
            sphere_mode    = "OPTIMIZED"

        pids = self._find_live_pids(name)
        if pids:
            for pid in pids:
                OSInterop.set_process_affinity(pid, cores)
                if p_type == "VIP":
                    OSInterop.set_process_priority(pid, "HIGH")
            sys_logger.success(
                f"Perfil de {name} alterado para {p_type} e aplicado a {len(pids)} PID(s)."
            )
            self.scanner.invalidate_affinity([name])
        else:
            sys_logger.info(
                f"Perfil de {name} alterado para {p_type} (processo não está em execucão)."
            )

        self.config.add_or_update_profile(
            executable_name=name, p_type=p_type,
            priority_class=priority_class, allowed_cores=cores, auto_apply=True,
        )
        self._write_sphere_mode(name, sphere_mode)
        self._refresh_profiles_view()

    def _action_remove_profile(self, name: str):
        self.config.remove_profile(name)
        sys_logger.info(f"Perfil de {name} removido.")
        self._refresh_profiles_view()


if __name__ == "__main__":
    app = CoreCommanderUI()
    app.mainloop()
