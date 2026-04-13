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
from utils.privileges import elevate_privileges

elevate_privileges()

# ──────────────────────────────────────────────────────────────
# DESIGN TOKENS
# ──────────────────────────────────────────────────────────────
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


# ──────────────────────────────────────────────────────────────
# LOG REDIRECTOR
# ──────────────────────────────────────────────────────────────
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


# ──────────────────────────────────────────────────────────────
# PROCESS ROW  — compact single-line card
# ──────────────────────────────────────────────────────────────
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

        # ── Card ──────────────────────────────────────────────
        self.frame = ctk.CTkFrame(
            parent,
            fg_color=C["surface"],
            corner_radius=5,
            cursor="hand2",
        )
        self.frame.grid_columnconfigure(1, weight=1)

        # col 0 — rank badge
        self._badge = ctk.CTkLabel(
            self.frame, text="", width=52, height=26,
            fg_color=C["border"], corner_radius=4,
            font=ctk.CTkFont(family=MONO, size=9),
            text_color=C["t2"],
        )
        self._badge.grid(row=0, column=0, padx=(7, 4), pady=5)

        # col 1 — executable name (expands)
        self._name_lbl = ctk.CTkLabel(
            self.frame, text="", anchor="w",
            font=ctk.CTkFont(family=UI, size=12, weight="bold"),
            text_color=C["t1"],
        )
        self._name_lbl.grid(row=0, column=1, padx=(2, 8), sticky="ew")

        # col 2 — CPU bar
        self._cpu_bar = ctk.CTkProgressBar(
            self.frame, width=78, height=4,
            fg_color=C["border"], progress_color=C["accent"],
        )
        self._cpu_bar.set(0)
        self._cpu_bar.grid(row=0, column=2, padx=(0, 3))

        # col 3 — CPU value
        self._cpu_val = ctk.CTkLabel(
            self.frame, text="0.0%", width=44, anchor="e",
            font=ctk.CTkFont(family=MONO, size=11, weight="bold"),
            text_color=C["accent"],
        )
        self._cpu_val.grid(row=0, column=3, padx=(0, 10))

        # col 4 — RAM bar
        self._ram_bar = ctk.CTkProgressBar(
            self.frame, width=68, height=4,
            fg_color=C["border"], progress_color=C["purple"],
        )
        self._ram_bar.set(0)
        self._ram_bar.grid(row=0, column=4, padx=(0, 3))

        # col 5 — RAM value
        self._ram_val = ctk.CTkLabel(
            self.frame, text="0 MB", width=60, anchor="e",
            font=ctk.CTkFont(family=MONO, size=11, weight="bold"),
            text_color=C["purple"],
        )
        self._ram_val.grid(row=0, column=5, padx=(0, 8))

        # col 6 — affinity badge
        self._aff_lbl = ctk.CTkLabel(
            self.frame, text="", width=64,
            fg_color=C["border"], corner_radius=4,
            font=ctk.CTkFont(family=MONO, size=9),
            text_color=C["t2"],
        )
        self._aff_lbl.grid(row=0, column=6, padx=(0, 8), pady=5)

        # ── Explicit bindings (no recursive walk) ─────────────
        # Click: frame + label widgets (bars don't need click)
        _click_targets = [
            self.frame, self._badge, self._name_lbl,
            self._cpu_val, self._ram_val, self._aff_lbl,
        ]
        for w in _click_targets:
            w.bind("<Button-1>", self._click)

        # Hover: all visible widgets + frame (debounce prevents flicker)
        _hover_targets = _click_targets + [self._cpu_bar, self._ram_bar]
        for w in _hover_targets:
            w.bind("<Enter>", self._hover_on)
            w.bind("<Leave>", self._hover_off_start)

    # ── Hover (debounced) ─────────────────────────────────────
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

    # ── Visibility (guarded to avoid redundant pack calls) ────
    def show(self):
        if not self._is_visible:
            self.frame.pack(fill="x", padx=6, pady=2)
            self._is_visible = True

    def hide(self):
        if self._is_visible:
            self.frame.pack_forget()
            self._is_visible = False

    def set_selected(self, selected: bool):
        self._selected = selected
        self.frame.configure(fg_color=C["selected"] if selected else C["surface"])

    # ── In-place data update ──────────────────────────────────
    def update(self, proc: dict, rank: int, max_ram: float):
        self.name = proc["name"]
        self.pids = proc["pids"]

        cpu   = proc["cpu_usage"]
        ram   = proc["ram_usage_mb"]
        count = len(self.pids)

        self._badge.configure(text=f"#{rank + 1} {count}p")
        self._name_lbl.configure(text=self.name)

        # CPU — bar + color-coded value
        self._cpu_bar.set(min(cpu / 100.0, 1.0))
        self._cpu_val.configure(text=f"{cpu:.1f}%")
        cpu_color = C["danger"] if cpu >= 50 else C["warning"] if cpu >= 15 else C["accent"]
        self._cpu_val.configure(text_color=cpu_color)
        self._cpu_bar.configure(progress_color=cpu_color)

        # RAM
        ram_text = f"{ram:.0f} MB" if ram < 1024 else f"{ram / 1024:.1f} GB"
        self._ram_val.configure(text=ram_text)
        self._ram_bar.set(min(ram / max(max_ram, 1.0), 1.0))

        # Affinity
        if isinstance(proc["affinity"], list):
            aff = proc["affinity"]
            aff_text = f"{len(aff)} cores" if len(aff) > 4 else ",".join(str(c) for c in aff)
        else:
            aff_text = str(proc["affinity"])[:10]
        self._aff_lbl.configure(text=aff_text)


# ──────────────────────────────────────────────────────────────
# MAIN WINDOW
# ──────────────────────────────────────────────────────────────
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

        self.is_scanning              = False
        self._rows: list[ProcessRow]  = []
        self._selected_row: ProcessRow | None = None
        self._selected_name: str | None       = None

        self._setup_ui()

        threading.Thread(target=self.scanner.get_active_processes, daemon=True).start()
        self.after(2000, self._auto_refresh_loop)

    # ──────────────────────────────────────────────────────────
    # UI ASSEMBLY
    # ──────────────────────────────────────────────────────────
    def _setup_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self._build_sidebar()
        self._build_main_area()

    # ── SIDEBAR ───────────────────────────────────────────────
    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=220, fg_color=C["sidebar"], corner_radius=0)
        sb.grid(row=0, column=0, sticky="nsew")
        sb.grid_propagate(False)
        sb.grid_rowconfigure(8, weight=1)

        logo = ctk.CTkFrame(sb, fg_color="transparent")
        logo.grid(row=0, column=0, padx=18, pady=(28, 0), sticky="ew")
        ctk.CTkLabel(logo, text="CoreCommander",
            font=ctk.CTkFont(family=UI, size=17, weight="bold"),
            text_color=C["t1"], anchor="w").pack(anchor="w")
        ctk.CTkLabel(logo, text="Painel de Controlo",
            font=ctk.CTkFont(family=UI, size=11),
            text_color=C["t2"], anchor="w").pack(anchor="w")

        ctk.CTkFrame(sb, height=1, fg_color=C["border"]).grid(
            row=1, column=0, padx=16, pady=20, sticky="ew")

        ctk.CTkButton(sb, text="Atualizar Agora", height=36,
            fg_color=C["accent"], hover_color=C["accent_dim"],
            font=ctk.CTkFont(family=UI, size=13, weight="bold"),
            text_color="#ffffff", corner_radius=8,
            command=self.trigger_refresh,
        ).grid(row=2, column=0, padx=16, sticky="ew")

        ctk.CTkLabel(sb, text="ACOES MANUAIS",
            font=ctk.CTkFont(family=UI, size=10, weight="bold"),
            text_color=C["t3"], anchor="w",
        ).grid(row=3, column=0, padx=20, pady=(22, 6), sticky="w")

        ctk.CTkButton(sb, text="Enviar p/ E-Cores", height=34,
            fg_color=C["danger_dim"], hover_color="#6b0a20",
            border_width=1, border_color=C["danger"],
            font=ctk.CTkFont(family=UI, size=12),
            text_color=C["danger"], corner_radius=8, anchor="w",
            command=self.action_isolate_background,
        ).grid(row=4, column=0, padx=16, pady=(0, 6), sticky="ew")

        ctk.CTkButton(sb, text="Prioridade ALTA", height=34,
            fg_color=C["success_dim"], hover_color="#0a4a30",
            border_width=1, border_color=C["success"],
            font=ctk.CTkFont(family=UI, size=12),
            text_color=C["success"], corner_radius=8, anchor="w",
            command=self.action_set_high_priority,
        ).grid(row=5, column=0, padx=16, sticky="ew")

        ctk.CTkLabel(sb, text="AUTOMACAO",
            font=ctk.CTkFont(family=UI, size=10, weight="bold"),
            text_color=C["t3"], anchor="w",
        ).grid(row=6, column=0, padx=20, pady=(22, 8), sticky="w")

        self._switch_var = ctk.StringVar(value="off")
        ctk.CTkSwitch(sb, text="Motor Watchdog",
            font=ctk.CTkFont(family=UI, size=12),
            text_color=C["t1"], progress_color=C["accent"],
            button_color=C["t1"], command=self.toggle_watchdog,
            variable=self._switch_var, onvalue="on", offvalue="off",
        ).grid(row=7, column=0, padx=20, sticky="w")

        # row 8 spacer (weight=1)

        ctk.CTkLabel(sb, text="v0.1 alpha",
            font=ctk.CTkFont(family=MONO, size=10),
            text_color=C["t3"],
        ).grid(row=9, column=0, padx=16, pady=(0, 16))

    # ── MAIN AREA ─────────────────────────────────────────────
    def _build_main_area(self):
        main = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        # rows: 0=header  1=search  2=col-hdr  3=list(expands)  4=log  5=statusbar
        main.grid_rowconfigure(3, weight=1)

        self._build_header(main)        # row 0
        self._build_search_bar(main)    # row 1
        self._build_col_headers(main)   # row 2

        self._list_frame = ctk.CTkScrollableFrame(
            main,
            fg_color=C["bg"],
            scrollbar_button_color=C["border"],
            scrollbar_button_hover_color=C["surface_hi"],
        )
        self._list_frame.grid(row=3, column=0, sticky="nsew")

        self._build_log_console(main)   # row 4
        self._build_status_bar(main)    # row 5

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
        bar.grid(row=1, column=0, sticky="ew")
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
        hdr.grid(row=2, column=0, sticky="ew")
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
        outer.grid(row=4, column=0, sticky="ew")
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
        bar.grid(row=5, column=0, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(2, weight=1)

        s = {"font": ctk.CTkFont(family=MONO, size=10), "text_color": C["t3"]}

        self._status_count = ctk.CTkLabel(bar, text="-- processos", **s)
        self._status_count.grid(row=0, column=0, padx=(14, 0))

        ctk.CTkLabel(bar, text=" | ", **s).grid(row=0, column=1)

        self._status_scan = ctk.CTkLabel(bar, text="aguardando...", **s)
        self._status_scan.grid(row=0, column=2, sticky="w")

        ctk.CTkLabel(bar, text="auto-refresh: 2s  ", **s).grid(
            row=0, column=3, sticky="e", padx=(0, 14))

    # ──────────────────────────────────────────────────────────
    # SCAN STATE INDICATOR
    # ──────────────────────────────────────────────────────────
    def _set_scanning_state(self, scanning: bool):
        if scanning:
            self._dot_lbl.configure(text="  SCANNING", text_color=C["warning"])
        else:
            self._dot_lbl.configure(text="  LIVE",     text_color=C["success"])

    # ──────────────────────────────────────────────────────────
    # REFRESH LOOP
    # ──────────────────────────────────────────────────────────
    def _auto_refresh_loop(self):
        self.trigger_refresh()
        self.after(2000, self._auto_refresh_loop)

    def trigger_refresh(self):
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
        """Re-render immediately from cached scan data when query changes."""
        if self.scanner.last_scan:
            self._update_ui_with_data(self.scanner.last_scan, 0)

    def _update_ui_with_data(self, processos: list, elapsed: float):
        # Apply search filter
        q = self._search_var.get().strip().lower()
        top = (
            [p for p in processos if q in p["name"].lower()][:50]
            if q else processos[:50]
        )

        max_ram = max((p["ram_usage_mb"] for p in top), default=512.0)
        max_ram = max(max_ram, 512.0)

        # Grow pool as needed (new rows are hidden until show() is called)
        while len(self._rows) < len(top):
            self._rows.append(ProcessRow(self._list_frame, self._on_row_select))

        # Update + show visible rows; restore selection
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

        # Hide excess rows
        for i in range(len(top), len(self._rows)):
            self._rows[i].hide()

        # Status bar
        total_label = f"{len(processos)} processos"
        if q:
            total_label += f"  [{len(top)} filtrados]"
        self._status_count.configure(text=total_label)
        if elapsed > 0:
            self._status_scan.configure(text=f"ultimo scan: {elapsed * 1000:.0f} ms")

        self.is_scanning = False
        self._set_scanning_state(False)

    # ──────────────────────────────────────────────────────────
    # ROW SELECTION
    # ──────────────────────────────────────────────────────────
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

    # ──────────────────────────────────────────────────────────
    # ACTIONS  (logic unchanged)
    # ──────────────────────────────────────────────────────────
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
        self.trigger_refresh()

    def toggle_watchdog(self):
        if self._switch_var.get() == "on":
            self.daemon.start()
            sys_logger.info("Motor Watchdog ATIVADO. A monitorizar em segundo plano...")
        else:
            self.daemon.stop()
            sys_logger.info("Motor Watchdog DESATIVADO.")


# Entry point
if __name__ == "__main__":
    app = CoreCommanderUI()
    app.mainloop()
