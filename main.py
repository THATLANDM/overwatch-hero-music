# -*- coding: utf-8 -*-
"""
OWHeroMusic —— 《守望先锋》英雄音乐播放器（图形界面）

用法：
    python main.py

界面里选英雄就会播放 music/<英雄名>.mp3；
自动识别需要先"框选识别区域"（对准左下角英雄头像），再给每个英雄"采集模板"。
"""

from __future__ import annotations

import queue
import sys
import tempfile
import time
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

try:
    import numpy as np
except Exception:
    np = None

import owmusic as core
from owmusic import HEROES, HERO_BY_ID, Hero

FONT = ("Microsoft YaHei UI", 10)
FONT_SMALL = ("Microsoft YaHei UI", 9)
FONT_BIG = ("Microsoft YaHei UI", 15, "bold")

COLOR_BG = "#f5f6f8"
COLOR_CARD = "#ffffff"
COLOR_ACCENT = "#2f6fdb"
COLOR_MUTED = "#6b7280"


# --------------------------------------------------------------------------
# 截图后的框选窗口
# --------------------------------------------------------------------------
class ScrollableFrame(ttk.Frame):
    """可纵向滚动的容器，避免小屏时控制面板被裁掉。内容放进 .inner。"""

    def __init__(self, master, width=340, **kw):
        super().__init__(master, **kw)
        self.canvas = tk.Canvas(self, borderwidth=0, highlightthickness=0,
                                bg=COLOR_BG, width=width)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        self.bind("<Enter>", self._bind_wheel)
        self.bind("<Leave>", self._unbind_wheel)

    def _on_inner(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, _event=None):
        self.canvas.itemconfigure(self._win, width=self.canvas.winfo_width())

    def _bind_wheel(self, _event=None):
        self.canvas.bind_all("<MouseWheel>", self._wheel)

    def _unbind_wheel(self, _event=None):
        self.canvas.unbind_all("<MouseWheel>")

    def _wheel(self, event):
        if self.inner.winfo_reqheight() <= self.canvas.winfo_height():
            return
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


class ScreenSelect(tk.Toplevel):
    """在整屏截图上拖拽框选，返回屏幕坐标 (x, y, w, h)。"""

    def __init__(self, master, rgb, on_done, title="框选区域", hint=""):
        super().__init__(master)
        self.on_done = on_done
        self.rgb = rgb
        h, w = rgb.shape[:2]
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        scale = 1
        while (w // scale) > sw - 80 or (h // scale) > sh - 140:
            scale += 1
        self.scale = scale
        small = rgb[::scale, ::scale]
        self._tmp = Path(tempfile.gettempdir()) / "owheromusic_select.png"
        core.write_png(self._tmp, small)
        self.photo = tk.PhotoImage(file=str(self._tmp))
        self._rect = None
        self._start = None
        self._result = None

        self.title(title)
        self.configure(bg="#202020")
        self.attributes("-topmost", True)
        self.resizable(False, False)

        top = tk.Frame(self, bg="#202020")
        top.pack(fill="x")
        tk.Label(top, text=hint or "按住鼠标左键拖动，框选需要的画面区域", bg="#202020",
                 fg="#e5e7eb", font=FONT).pack(side="left", padx=10, pady=6)
        self.btn_ok = tk.Button(top, text="确定 (Enter)", command=self._confirm,
                                state="disabled", font=FONT)
        self.btn_ok.pack(side="right", padx=6, pady=5)
        tk.Button(top, text="取消 (Esc)", command=self._cancel, font=FONT).pack(side="right", pady=5)
        self.lbl_size = tk.Label(top, text="", bg="#202020", fg="#9ca3af", font=FONT_SMALL)
        self.lbl_size.pack(side="right", padx=10)

        self.canvas = tk.Canvas(self, width=small.shape[1], height=small.shape[0],
                                highlightthickness=0, bd=0, cursor="crosshair")
        self.canvas.pack()
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.bind("<Escape>", lambda e: self._cancel())
        self.bind("<Return>", lambda e: self._confirm())

        x0 = max(0, (sw - small.shape[1]) // 2)
        y0 = max(0, (sh - small.shape[0]) // 2 - 20)
        self.geometry(f"+{x0}+{y0}")
        self.transient(master)
        self.after(60, self._focus)

    def _focus(self):
        try:
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    # -- 拖拽 ------------------------------------------------------------
    def _press(self, event):
        self._start = (event.x, event.y)
        if self._rect:
            self.canvas.delete(self._rect)
            self._rect = None
        self.btn_ok.config(state="disabled")
        self.lbl_size.config(text="")

    def _drag(self, event):
        if not self._start:
            return
        x0, y0 = self._start
        x1, y1 = event.x, event.y
        if self._rect:
            self.canvas.coords(self._rect, x0, y0, x1, y1)
        else:
            self._rect = self.canvas.create_rectangle(x0, y0, x1, y1, outline="#ff3b30", width=2)

    def _release(self, event):
        if not self._start:
            return
        x0, y0 = self._start
        x1, y1 = event.x, event.y
        rx, ry = min(x0, x1), min(y0, y1)
        rw, rh = abs(x1 - x0), abs(y1 - y0)
        self._result = (rx, ry, rw, rh)
        self.lbl_size.config(text=f"{rw * self.scale} × {rh * self.scale}")
        self.btn_ok.config(state="normal" if rw > 4 and rh > 4 else "disabled")

    def _confirm(self):
        if not self._result:
            return
        rx, ry, rw, rh = self._result
        s = self.scale
        h, w = self.rgb.shape[:2]
        x = max(0, min(int(rx * s), w - 2))
        y = max(0, min(int(ry * s), h - 2))
        cw = max(2, min(int(rw * s), w - x))
        ch = max(2, min(int(rh * s), h - y))
        if cw < 8 or ch < 8:
            messagebox.showwarning("太小了", "选区太小，请重新框选。", parent=self)
            return
        cb = self.on_done
        self._cleanup()
        if cb:
            cb(x, y, cw, ch)

    def _cancel(self):
        self._cleanup()

    def _cleanup(self):
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self._tmp.unlink()
        except OSError:
            pass
        self.destroy()


# --------------------------------------------------------------------------
# 主程序
# --------------------------------------------------------------------------
class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = core.load_config()
        self.events = queue.Queue()
        self.current_hero = None
        self.last_track = None
        self._shot_busy = False
        self._last_shot = None
        self._tick = 0
        self._pump_id = None
        self._closing = False
        self._ow_running = False
        self._ow_foreground = False

        core.ensure_dirs()
        self.matcher = core.TemplateMatcher()
        self.lib = core.MusicLibrary()
        self.screen = core.Screen()
        self.player = core.Player(str(self.cfg.get("player_backend", "mci")))
        self.player.volume = float(self.cfg.get("volume", 65))
        self.player.loop = bool(self.cfg.get("loop", True))
        self.player.set_volume(self.player.volume)

        self._build_style()
        self._build_ui()
        core.add_log_handler(self._log_from_thread)

        self.detector = core.HeroDetector(self.cfg, self.matcher, self.screen, self.events)
        self.detector.start()
        self.hotkeys = core.HotkeyListener(self.cfg.get("hotkeys", {}), self._on_hotkey)
        self.hotkeys.start()
        self.root.after(500, self._refresh_hotkey_label)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._apply_topmost()
        self._refresh_region_label()
        self._refresh_template_label()
        self._refresh_music_state()
        self._pump()

        core.log("程序已启动。")
        if not self.cfg.get("region"):
            core.log("自动识别还没配置：点『框选识别区域』，对准左下角的英雄头像框一下。")
        if self.matcher.count() == 0:
            core.log("还没有任何英雄模板：选好英雄后点『采集模板』即可。")
        core.log(f"音乐文件夹：{core.MUSIC_DIR}（文件名用英雄名，例如 源氏.mp3）")

    # ------------------------------------------------------------------
    # 界面
    # ------------------------------------------------------------------
    def _build_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", font=FONT)
        style.configure("TFrame", background=COLOR_BG)
        style.configure("Card.TFrame", background=COLOR_CARD, relief="flat")
        style.configure("TLabel", background=COLOR_BG, font=FONT)
        style.configure("Card.TLabel", background=COLOR_CARD, font=FONT)
        style.configure("Muted.TLabel", foreground=COLOR_MUTED, background=COLOR_CARD, font=FONT_SMALL)
        style.configure("Big.TLabel", font=FONT_BIG, background=COLOR_CARD, foreground="#111827")
        style.configure("TButton", font=FONT, padding=(8, 4))
        style.configure("Accent.TButton", font=FONT, padding=(10, 6))
        style.configure("TLabelframe", background=COLOR_CARD, bordercolor="#dfe3e8")
        style.configure("TLabelframe.Label", background=COLOR_CARD, font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("Treeview", font=FONT, rowheight=25, background=COLOR_CARD,
                        fieldbackground=COLOR_CARD)
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 9, "bold"))
        style.configure("TCheckbutton", background=COLOR_CARD, font=FONT)
        style.configure("TRadiobutton", background=COLOR_CARD, font=FONT)
        style.configure("TSpinbox", font=FONT)
        self.root.configure(bg=COLOR_BG)
        self.root.title("OW 英雄音乐播放器")
        self.root.geometry("1100x860")
        self.root.minsize(1000, 720)

    def _build_ui(self):
        root = self.root
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        # ---------- 顶部状态卡 ----------
        head = tk.Frame(root, bg=COLOR_CARD, bd=0, highlightthickness=1,
                        highlightbackground="#e5e7eb")
        head.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        head.columnconfigure(1, weight=1)

        tk.Label(head, text="当前英雄", bg=COLOR_CARD, fg=COLOR_MUTED, font=FONT_SMALL)\
            .grid(row=0, column=0, sticky="w", padx=(14, 6), pady=(10, 0))
        self.lbl_hero = tk.Label(head, text="（未选择）", bg=COLOR_CARD, fg="#111827", font=FONT_BIG)
        self.lbl_hero.grid(row=1, column=0, columnspan=2, sticky="w", padx=(14, 6), pady=(0, 4))

        self.lbl_track = tk.Label(head, text="♪ 未播放", bg=COLOR_CARD, fg="#374151", font=FONT)
        self.lbl_track.grid(row=2, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 10))

        right = tk.Frame(head, bg=COLOR_CARD)
        right.grid(row=0, column=2, rowspan=3, sticky="e", padx=14, pady=8)
        self.lbl_ow = tk.Label(right, text="守望先锋：未运行", bg=COLOR_CARD, fg=COLOR_MUTED, font=FONT_SMALL)
        self.lbl_ow.pack(anchor="e")
        self.lbl_rec = tk.Label(right, text="自动识别：等待中", bg=COLOR_CARD, fg=COLOR_MUTED, font=FONT_SMALL)
        self.lbl_rec.pack(anchor="e")
        self.lbl_hotkey = tk.Label(right, text="", bg=COLOR_CARD, fg=COLOR_MUTED, font=FONT_SMALL)
        self.lbl_hotkey.pack(anchor="e")

        # ---------- 主体：左英雄列表 / 右控制面板 ----------
        body = ttk.Frame(root)
        body.grid(row=1, column=0, sticky="nsew", padx=10)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        self._build_hero_list(body)
        self._build_controls(body)

        # ---------- 日志 ----------
        logf = ttk.LabelFrame(root, text="运行日志")
        logf.grid(row=2, column=0, sticky="ew", padx=10, pady=(6, 4))
        logf.columnconfigure(0, weight=1)
        self.log_text = tk.Text(logf, height=6, font=("Consolas", 9), bg="#1f2430", fg="#d5dae3",
                                insertbackground="#d5dae3", bd=0, padx=8, pady=6, wrap="word")
        self.log_text.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        sb = ttk.Scrollbar(logf, orient="vertical", command=self.log_text.yview)
        sb.grid(row=0, column=1, sticky="ns", pady=6)
        self.log_text.configure(yscrollcommand=sb.set, state="disabled")
        self.log_text.tag_configure("warn", foreground="#ff8b7a")
        self.log_text.tag_configure("ok", foreground="#8fe388")

        bar = tk.Frame(root, bg=COLOR_BG)
        bar.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 8))
        self.lbl_status = tk.Label(bar, text="就绪", bg=COLOR_BG, fg=COLOR_MUTED, font=FONT_SMALL)
        self.lbl_status.pack(side="left")

        self.var_top = tk.BooleanVar(value=bool(self.cfg.get("always_on_top", False)))
        ttk.Checkbutton(bar, text="窗口置顶", variable=self.var_top,
                        command=self._apply_topmost).pack(side="right", padx=(6, 2))
        ttk.Button(bar, text="打开配置", width=9,
                   command=lambda: core.open_in_explorer(core.CONFIG_PATH.parent)).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="打开模板", width=9,
                   command=lambda: core.open_in_explorer(core.TEMPLATE_DIR)).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="重载音乐", width=9,
                   command=self.reload_music).pack(side="right")

    def _build_hero_list(self, parent):
        box = ttk.LabelFrame(parent, text="英雄列表（双击即播放）")
        box.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        box.columnconfigure(0, weight=1)
        box.rowconfigure(2, weight=1)

        sbar = ttk.Frame(box)
        sbar.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 2))
        sbar.columnconfigure(1, weight=1)
        ttk.Label(sbar, text="搜索").grid(row=0, column=0, padx=(0, 6))
        self.search_var = tk.StringVar()
        ent = ttk.Entry(sbar, textvariable=self.search_var)
        ent.grid(row=0, column=1, sticky="ew")
        self.search_var.trace_add("write", lambda *_: self._refresh_tree())
        ttk.Button(sbar, text="清空", width=5,
                   command=lambda: self.search_var.set("")).grid(row=0, column=2, padx=(6, 0))

        cols = ("role", "hero", "music")
        self.tree = ttk.Treeview(box, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("role", text="定位")
        self.tree.heading("hero", text="英雄")
        self.tree.heading("music", text="音乐")
        self.tree.column("role", width=64, anchor="center", stretch=False)
        self.tree.column("hero", width=240, anchor="w")
        self.tree.column("music", width=110, anchor="center", stretch=False)
        self.tree.grid(row=2, column=0, sticky="nsew", padx=(8, 0))
        self.tree.tag_configure("playing", background="#dff3dc")
        self.tree.tag_configure("nomusic", foreground="#9aa1ab")
        self.tree.bind("<Double-1>", self._on_tree_double)
        self.tree.bind("<Return>", self._on_tree_double)
        vsb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        vsb.grid(row=2, column=1, sticky="ns", padx=(0, 8))
        self.tree.configure(yscrollcommand=vsb.set)

        btns = ttk.Frame(box)
        btns.grid(row=3, column=0, columnspan=2, sticky="ew", padx=8, pady=6)
        ttk.Button(btns, text="▶ 播放所选", style="Accent.TButton",
                   command=self.play_selected).pack(side="left")
        ttk.Button(btns, text="■ 停止", command=self.stop_music).pack(side="left", padx=6)
        ttk.Button(btns, text="打开 music 文件夹",
                   command=lambda: core.open_in_explorer(core.MUSIC_DIR)).pack(side="right")

    def _build_controls(self, parent):
        side = ScrollableFrame(parent, width=352)
        side.grid(row=0, column=1, sticky="ns")
        side = side.inner

        # ---- 播放控制 ----
        pf = ttk.LabelFrame(side, text="播放")
        pf.pack(fill="x", pady=(0, 6))
        row = ttk.Frame(pf)
        row.pack(fill="x", padx=8, pady=(6, 0))
        ttk.Label(row, text="音量").pack(side="left")
        self.vol_var = tk.IntVar(value=int(self.cfg.get("volume", 65)))
        # 先创建标签：ttk.Scale 的 command 在 set() 时就会触发
        self.lbl_vol = ttk.Label(row, text=f"{self.vol_var.get()}", width=3)
        self.vol_scale = ttk.Scale(row, from_=0, to=100, orient="horizontal",
                                   command=self._on_volume, length=150)
        self.vol_scale.set(self.vol_var.get())
        self.vol_scale.pack(side="left", padx=6)
        self.lbl_vol.pack(side="left")

        row2 = ttk.Frame(pf)
        row2.pack(fill="x", padx=8, pady=(4, 6))
        self.var_loop = tk.BooleanVar(value=bool(self.cfg.get("loop", True)))
        ttk.Checkbutton(row2, text="循环播放", variable=self.var_loop,
                        command=self._on_loop).pack(side="left")
        self.btn_pause = ttk.Button(row2, text="⏸ 暂停", width=8, command=self.toggle_pause)
        self.btn_pause.pack(side="right")

        # ---- 自动识别 ----
        af = ttk.LabelFrame(side, text="自动识别（看屏幕认英雄）")
        af.pack(fill="x", pady=(0, 6))
        self.var_enabled = tk.BooleanVar(value=bool(self.cfg.get("enabled", True)))
        ttk.Checkbutton(af, text="启用自动识别", variable=self.var_enabled,
                        command=self._on_enabled).pack(anchor="w", padx=8)
        self.var_fg = tk.BooleanVar(value=bool(self.cfg.get("only_foreground", True)))
        ttk.Checkbutton(af, text="仅游戏在前台时识别", variable=self.var_fg,
                        command=self._on_fg).pack(anchor="w", padx=8)

        grid = ttk.Frame(af)
        grid.pack(fill="x", padx=8, pady=(2, 2))
        ttk.Label(grid, text="阈值", font=FONT_SMALL).grid(row=0, column=0, sticky="w")
        self.var_thr = tk.DoubleVar(value=float(self.cfg.get("threshold", 0.72)))
        ttk.Spinbox(grid, from_=0.3, to=0.99, increment=0.01, width=5, textvariable=self.var_thr,
                    command=self._on_detect_params).grid(row=0, column=1, padx=(3, 8))
        ttk.Label(grid, text="帧", font=FONT_SMALL).grid(row=0, column=2, sticky="w")
        self.var_frames = tk.IntVar(value=int(self.cfg.get("stable_frames", 3)))
        ttk.Spinbox(grid, from_=1, to=20, width=3, textvariable=self.var_frames,
                    command=self._on_detect_params).grid(row=0, column=3, padx=(3, 8))
        ttk.Label(grid, text="间隔", font=FONT_SMALL).grid(row=0, column=4, sticky="w")
        self.var_interval = tk.IntVar(value=int(self.cfg.get("interval_ms", 260)))
        ttk.Spinbox(grid, from_=80, to=3000, increment=20, width=6, textvariable=self.var_interval,
                    command=self._on_detect_params).grid(row=0, column=5, padx=(3, 0))

        self.lbl_region = ttk.Label(af, text="识别区域：（未设置）", style="Muted.TLabel")
        self.lbl_region.pack(anchor="w", padx=8, pady=(2, 0))

        # 按钮用等宽列：窗口变窄时自动收缩，不会把整体布局撑宽
        r1 = ttk.Frame(af)
        r1.pack(fill="x", padx=8, pady=(4, 0))
        for i in range(2):
            r1.columnconfigure(i, weight=1, uniform="btn")
        ttk.Button(r1, text="① 框选区域", command=self.capture_region)\
            .grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Button(r1, text="② 采集模板", command=self.capture_template_region)\
            .grid(row=0, column=1, sticky="ew", padx=(3, 0))

        r2 = ttk.Frame(af)
        r2.pack(fill="x", padx=8, pady=(4, 0))
        for i in range(3):
            r2.columnconfigure(i, weight=1, uniform="btn")
        ttk.Button(r2, text="精细框选", command=self.capture_template_drag)\
            .grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Button(r2, text="测试识别", command=self.test_recognition)\
            .grid(row=0, column=1, sticky="ew", padx=3)
        ttk.Button(r2, text="清除模板", command=self.clear_template)\
            .grid(row=0, column=2, sticky="ew", padx=(3, 0))

        self.lbl_tpl = ttk.Label(af, text="模板：（无）", style="Muted.TLabel",
                                 wraplength=330, justify="left")
        self.lbl_tpl.pack(anchor="w", padx=8, pady=(4, 8))

    # ------------------------------------------------------------------
    # 日志
    # ------------------------------------------------------------------
    def _log_from_thread(self, text: str):
        self.events.put({"type": "log", "text": text})

    def _append_log(self, text: str, tag: str | None = None):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text + "\n", tag or ())
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > 500:
            self.log_text.delete("1.0", "100.0")

    # ------------------------------------------------------------------
    # 事件泵
    # ------------------------------------------------------------------
    def _pump(self):
        if self._closing:
            return
        try:
            for _ in range(50):
                ev = self.events.get_nowait()
                self._handle_event(ev)
        except queue.Empty:
            pass
        self._tick += 1
        if self._tick % 25 == 0:
            self.lib.maybe_refresh()
            self._refresh_tree(keep_selection=True)
            self._refresh_music_state()
        if self._tick % 10 == 0:
            self._refresh_rec_status()
        if self._tick % 50 == 0:
            self._refresh_hotkey_label()
        try:
            self._pump_id = self.root.after(120, self._pump)
        except tk.TclError:
            self._pump_id = None

    def _handle_event(self, ev: dict):
        kind = ev.get("type")
        if kind == "log":
            text = ev["text"]
            tag = None
            if any(w in text for w in ("失败", "没有找到", "错误", "异常", "认不出")):
                tag = "warn"
            elif any(w in text for w in ("播放", "已保存", "已设置", "识别到")):
                tag = "ok"
            self._append_log(text, tag)
        elif kind == "hero":
            hero_id = ev.get("hero_id")
            hero = HERO_BY_ID.get(hero_id)
            if hero:
                self._append_log(f"[{time.strftime('%H:%M:%S')}] 识别到英雄：{hero.cn}（相似度 {ev.get('score', 0):.2f}）", "ok")
                self.play_for_hero(hero_id, "自动识别")
        elif kind == "status":
            self._ow_running = bool(ev.get("ow_running"))
            self._ow_foreground = bool(ev.get("foreground"))
            self._refresh_ow_status()
        elif kind == "error":
            self._append_log(f"[{time.strftime('%H:%M:%S')}] {ev.get('message')}", "warn")
        elif kind == "hotkey":
            self._handle_hotkey(ev.get("action"))

    def _refresh_ow_status(self):
        if self._ow_foreground:
            self.lbl_ow.config(text="守望先锋：前台 ●", fg="#1e8449")
        elif self._ow_running:
            self.lbl_ow.config(text="守望先锋：后台运行", fg=COLOR_MUTED)
        else:
            self.lbl_ow.config(text="守望先锋：未运行", fg=COLOR_MUTED)

    def _refresh_hotkey_label(self):
        try:
            total = len([s for s in self.cfg.get("hotkeys", {}).values()
                         if core.parse_hotkey(s)[1]])
            ok = len(self.hotkeys._registered)
            if total == 0:
                self.lbl_hotkey.config(text="热键：未设置", fg=COLOR_MUTED)
            elif ok >= total:
                self.lbl_hotkey.config(text=f"热键：{ok} 个已生效", fg="#1e8449")
            else:
                self.lbl_hotkey.config(text=f"热键：{ok}/{total} 生效（有键位冲突）", fg="#b45309")
        except Exception:
            pass

    def _refresh_rec_status(self):
        if not self.cfg.get("enabled", True):
            self.lbl_rec.config(text="自动识别：已关闭", fg=COLOR_MUTED)
        elif not self.cfg.get("region"):
            self.lbl_rec.config(text="自动识别：未设置区域", fg="#b45309")
        elif self.matcher.count() == 0:
            self.lbl_rec.config(text="自动识别：无模板", fg="#b45309")
        elif self._ow_foreground:
            self.lbl_rec.config(text=f"自动识别：运行中（{self.matcher.count()} 张模板）", fg="#1e8449")
        else:
            self.lbl_rec.config(text=f"自动识别：待机（{self.matcher.count()} 张模板）", fg=COLOR_MUTED)
    # ------------------------------------------------------------------
    # 英雄列表
    # ------------------------------------------------------------------
    def _refresh_tree(self, keep_selection=False):
        selected = self.tree.selection()
        keyword = core.normalize(self.search_var.get())
        self.tree.delete(*self.tree.get_children())
        for hero in HEROES:
            if keyword and keyword not in core.normalize(hero.cn) and keyword not in core.normalize(hero.en) \
                    and keyword not in hero.keys and keyword not in core.normalize(hero.id):
                continue
            tracks = self.lib.tracks_for(hero)
            music = f"✔ {len(tracks)} 首" if tracks else "—"
            tags = []
            if self.current_hero and hero.id == self.current_hero.id:
                tags.append("playing")
            if not tracks:
                tags.append("nomusic")
            self.tree.insert("", "end", iid=hero.id,
                             values=(hero.role, f"{hero.cn} / {hero.en}", music),
                             tags=tuple(tags))
        if keep_selection and selected:
            for iid in selected:
                if self.tree.exists(iid):
                    self.tree.selection_set(iid)
        if self.current_hero and self.tree.exists(self.current_hero.id):
            self.tree.see(self.current_hero.id)

    def _select_in_tree(self, hero_id):
        if self.tree.exists(hero_id):
            self.tree.selection_set(hero_id)
            self.tree.see(hero_id)

    def _on_tree_double(self, _event=None):
        self.play_selected()

    def play_selected(self):
        sel = self.tree.selection()
        if not sel:
            self.lbl_status.config(text="请先在列表里选一个英雄")
            return
        self.play_for_hero(sel[0], "手动选择")

    # ------------------------------------------------------------------
    # 播放
    # ------------------------------------------------------------------
    def play_for_hero(self, hero_id: str, source: str = ""):
        hero = HERO_BY_ID.get(hero_id)
        if not hero:
            return
        self.current_hero = hero
        self.lbl_hero.config(text=f"{hero.cn}")
        self.lbl_status.config(text=f"当前英雄：{hero.cn} / {hero.en}（{source}）")
        self._select_in_tree(hero.id)
        self._refresh_tree(keep_selection=True)
        if source in ("手动选择", "热键切换"):
            # 手动优先：告诉识别线程"当前就是他"，避免同一个人重复触发换歌
            self.detector.current = hero.id
            self.detector.reset_stability()

        tracks = self.lib.tracks_for(hero)
        if not tracks:
            self.lbl_track.config(text=f"♪ 没找到音乐：请把文件命名为 music\\{hero.cn}.mp3 或 music\\{hero.en}.mp3")
            core.log(f"没有找到 {hero.cn} 的音乐文件，请放到 {core.MUSIC_DIR}，"
                     f"命名为 {hero.cn}.mp3 或 {hero.en}.mp3（也可以建 {hero.cn} 文件夹）")
            return
        if len(tracks) > 1:
            pool = [p for p in tracks if p != self.last_track] or tracks
            track = pool[int(time.time() * 1000) % len(pool)]
        else:
            track = tracks[0]
        self.last_track = track
        ok = self.player.play(track, hero.cn, loop=self.var_loop.get())
        if ok:
            self.lbl_track.config(text=f"♪ {track.name}")
            self._update_pause_btn()
        else:
            self.lbl_track.config(text=f"♪ 播放失败：{track.name}")

    def stop_music(self):
        self.player.stop()
        self.lbl_track.config(text="♪ 已停止")
        self._update_pause_btn()

    def _update_pause_btn(self):
        self.btn_pause.config(text="▶ 继续" if self.player.paused else "⏸ 暂停")

    def toggle_pause(self):
        if self.player.current is None:
            self.play_selected()
            return
        if self.player.pause():
            self._update_pause_btn()
            self.lbl_track.config(text=("♪ 已暂停：" if self.player.paused else "♪ ") + self.player.current.name)

    def _on_volume(self, value):
        vol = float(value)
        self.player.set_volume(vol)
        if hasattr(self, "lbl_vol"):
            self.lbl_vol.config(text=f"{int(round(vol))}")
        self.cfg["volume"] = int(round(vol))

    def _on_loop(self):
        self.player.loop = bool(self.var_loop.get())
        self.cfg["loop"] = bool(self.var_loop.get())

    def _on_enabled(self):
        self.cfg["enabled"] = bool(self.var_enabled.get())
        self.detector.reset_stability()
        core.log(f"自动识别已{'开启' if self.cfg['enabled'] else '关闭'}")

    def _on_fg(self):
        self.cfg["only_foreground"] = bool(self.var_fg.get())

    def _on_detect_params(self):
        try:
            self.cfg["threshold"] = max(0.3, min(0.99, float(self.var_thr.get())))
            self.cfg["stable_frames"] = max(1, int(self.var_frames.get()))
            self.cfg["interval_ms"] = max(80, int(self.var_interval.get()))
        except (tk.TclError, ValueError):
            pass

    def _apply_topmost(self):
        self.cfg["always_on_top"] = bool(self.var_top.get())
        try:
            self.root.attributes("-topmost", bool(self.var_top.get()))
        except tk.TclError:
            pass

    def _refresh_music_state(self):
        self._refresh_tree(keep_selection=True)
        count = len(self.lib.all_files())
        self.lbl_status.config(text=f"音乐文件 {count} 个 · 模板 {self.matcher.count()} 张"
                                    f" · 阈值 {float(self.cfg.get('threshold', 0.72)):.2f}")

    def reload_music(self):
        self.lib.refresh()
        self._refresh_tree(keep_selection=True)
        core.log(f"已重新扫描音乐文件夹，共 {len(self.lib.all_files())} 个文件")

    def _refresh_region_label(self):
        region = self.cfg.get("region")
        if region:
            x, y, w, h = region
            self.lbl_region.config(text=f"识别区域：({x}, {y})  {w}×{h}")
        else:
            self.lbl_region.config(text="识别区域：（未设置）")

    def _refresh_template_label(self):
        names = []
        for hid in self.matcher.heroes():
            hero = HERO_BY_ID.get(hid)
            names.append(hero.cn if hero else hid)
        text = f"模板：{len(names)} 个英雄 / 共 {self.matcher.count()} 张"
        if names:
            preview = "、".join(names[:8]) + ("…" if len(names) > 8 else "")
            text += f"\n{preview}"
        else:
            text += "\n（先框选区域，再给英雄采集模板）"
        self.lbl_tpl.config(text=text)

    # ------------------------------------------------------------------
    # 截图
    # ------------------------------------------------------------------
    def _delayed_shot(self, mode: str, delay: int = 3):
        if self._shot_busy:
            self.lbl_status.config(text="截图进行中，请稍候…")
            return
        if np is None:
            messagebox.showerror("缺少 numpy", "自动识别需要 numpy：pip install numpy", parent=self.root)
            return
        self._shot_busy = True
        self._pending_mode = mode
        if self.var_top.get():
            self.root.attributes("-topmost", False)
        core.log(f"{delay} 秒后截图，请马上切回《守望先锋》画面（Alt+Tab）……")

        def tick(left):
            if left <= 0:
                self.root.withdraw()
                self.root.after(300, self._do_shot)
                return
            self.lbl_status.config(text=f"{left} 秒后截图，请切回游戏画面…")
            self.root.after(1000, tick, left - 1)

        tick(delay)

    def _do_shot(self):
        mode = self._pending_mode
        frame = None
        try:
            sw, sh = self.screen.screen_size()
            frame = self.screen.grab_rgb(0, 0, sw, sh)
        except Exception as exc:
            core.log(f"截屏失败：{exc}")
        finally:
            self.root.deiconify()
            if self.var_top.get():
                self.root.attributes("-topmost", True)
            self._shot_busy = False
        if frame is None:
            core.log("截屏失败：拿不到画面（独占全屏可能导致黑屏，建议游戏用『全屏窗口化』）")
            return
        self._last_shot = frame
        if mode == "region":
            ScreenSelect(self.root, frame, self._on_region_selected,
                         "框选识别区域", "把左下角的英雄头像框进来（鼠标左键拖动，回车确定）")
        elif mode == "template_drag":
            ScreenSelect(self.root, frame, self._on_template_dragged,
                         "采集英雄模板", "框住英雄头像（尽量只框头像，别带血条/大招数字）")
        elif mode == "template_region":
            region = self.cfg.get("region")
            if not region:
                core.log("请先『框选识别区域』，再采集模板。")
                return
            x, y, w, h = region
            if y + h > frame.shape[0] or x + w > frame.shape[1]:
                core.log("识别区域超出屏幕范围，请重新框选。")
                return
            self._on_template_dragged(x, y, w, h)

    def capture_region(self):
        self._delayed_shot("region")

    def capture_template_region(self):
        if not self.current_hero:
            messagebox.showinfo("先选英雄", "请先在左边列表里选一个英雄（或在游戏里识别出英雄），\n再采集它的模板。",
                                parent=self.root)
            return
        if not self.cfg.get("region"):
            messagebox.showinfo("先框选区域", "请先点『① 框选识别区域』，框住英雄头像的位置。", parent=self.root)
            return
        self._delayed_shot("template_region")

    def capture_template_drag(self):
        if not self.current_hero:
            messagebox.showinfo("先选英雄", "请先在左边列表里选一个英雄，再采集它的模板。", parent=self.root)
            return
        self._delayed_shot("template_drag")

    def _on_region_selected(self, x, y, w, h):
        self.cfg["region"] = [int(x), int(y), int(w), int(h)]
        self._refresh_region_label()
        core.save_config(self.cfg)
        core.log(f"识别区域已设置为 ({x}, {y})，大小 {w}×{h}")
        self._refresh_rec_status()
        self.test_recognition(quiet=True)

    def _on_template_dragged(self, x, y, w, h):
        hero = self.current_hero
        if hero is None or self._last_shot is None:
            core.log("采集失败：没有选中英雄或没有截图")
            return
        crop = self._last_shot[y:y + h, x:x + w]
        if crop.size == 0:
            core.log("采集失败：选区为空")
            return
        path = core.TEMPLATE_DIR / f"{hero.id}.png"
        n = 2
        while path.exists():
            path = core.TEMPLATE_DIR / f"{hero.id}_{n}.png"
            n += 1
        try:
            core.write_png(path, crop)
        except Exception as exc:
            core.log(f"模板保存失败：{exc}")
            return
        self.matcher.load()
        self._refresh_template_label()
        self._refresh_rec_status()
        core.log(f"已保存 {hero.cn} 的模板：{path.name}（{w}×{h}）")

    def clear_template(self):
        hero = self.current_hero
        if not hero:
            return
        removed = 0
        for path in core.TEMPLATE_DIR.glob(f"{hero.id}*.png"):
            try:
                if path.stem.split("_")[0] == hero.id:
                    path.unlink()
                    removed += 1
            except OSError:
                pass
        self.matcher.load()
        self._refresh_template_label()
        core.log(f"已清除 {hero.cn} 的 {removed} 张模板")

    def test_recognition(self, quiet=False):
        if not self.cfg.get("region"):
            if not quiet:
                messagebox.showinfo("还没区域", "请先框选识别区域。", parent=self.root)
            return
        if self.matcher.count() == 0:
            if not quiet:
                messagebox.showinfo("还没模板", "请先给至少一个英雄采集模板。", parent=self.root)
            return
        res = self.detector.analyze_once()
        if res.get("error"):
            core.log(f"测试失败：{res['error']}")
            return
        scores = sorted(res.get("scores", {}).items(), key=lambda kv: -kv[1])[:5]
        if not scores:
            core.log("测试结果：没有可比对的模板")
            return
        text = "，".join(f"{HERO_BY_ID[k].cn} {v:.2f}" for k, v in scores if k in HERO_BY_ID)
        self._append_log(f"[{time.strftime('%H:%M:%S')}] 测试识别 → {text}（阈值 {float(self.cfg.get('threshold', 0.72)):.2f}）")
        best_id, best_score = scores[0]
        if best_score < float(self.cfg.get("threshold", 0.72)):
            self._append_log("  最高分低于阈值，可以降低阈值，或重新采集模板/区域。", "warn")

    # ------------------------------------------------------------------
    # 热键
    # ------------------------------------------------------------------
    def _on_hotkey(self, action: str):
        self.events.put({"type": "hotkey", "action": action})

    def _handle_hotkey(self, action):
        if action == "stop":
            self.stop_music()
        elif action == "pause":
            self.toggle_pause()
        elif action in ("next", "prev"):
            pool = [h.id for h in self.lib.heroes_with_music()] or [h.id for h in HEROES]
            if not pool:
                return
            if self.current_hero and self.current_hero.id in pool:
                idx = (pool.index(self.current_hero.id) + (1 if action == "next" else -1)) % len(pool)
            else:
                idx = 0 if action == "next" else len(pool) - 1
            self.play_for_hero(pool[idx], "热键切换")

    # ------------------------------------------------------------------
    # 退出
    # ------------------------------------------------------------------
    def on_close(self):
        self._closing = True
        if self._pump_id:
            try:
                self.root.after_cancel(self._pump_id)
            except tk.TclError:
                pass
        try:
            self._on_detect_params()
            core.save_config(self.cfg)
        except Exception:
            pass
        try:
            self.detector.stop()
            self.hotkeys.stop()
            self.player.close()
        except Exception:
            pass
        self.root.after(80, self.root.destroy)


def main():
    # pythonw（双击启动）没有控制台，把 stdout/stderr 落到 run.log，出问题能查
    if sys.stdout is None or sys.stderr is None:
        try:
            _logfile = open(core.APP_DIR / "run.log", "a", encoding="utf-8", buffering=1)
            sys.stdout = sys.stdout or _logfile
            sys.stderr = sys.stderr or _logfile
        except Exception:
            pass
    core.enable_dpi_awareness()
    root = tk.Tk()
    root.report_callback_exception = lambda exc, val, tb: core.log(f"界面异常：{val}")
    try:
        dpi = core.system_dpi()
        root.tk.call("tk", "scaling", dpi / 72.0)
    except Exception:
        pass
    try:
        app = App(root)  # noqa: F841
    except Exception:
        traceback.print_exc()
        messagebox.showerror("启动失败", traceback.format_exc())
        return 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())


