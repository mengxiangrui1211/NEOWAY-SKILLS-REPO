# -*- coding: utf-8 -*-
"""
N25 FOTA 差分包打包 GUI 工具

用法：双击运行 FOTA打包工具.bat（或 python fota_gui.py）
流程：拖入旧版本文件 / 新版本文件 -> 自动解析文件名 -> 填写输出包名 -> 点 Start 打包
"""

import json
import os
import queue
import subprocess
import sys
import threading

# ---- 启动自检日志（写到系统临时目录，便于排查闪退）----
BOOT_LOG = os.path.join(os.environ.get("TEMP", "."), "fota_gui_boot.log")


def blog(msg):
    try:
        with open(BOOT_LOG, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


try:
    with open(BOOT_LOG, "w", encoding="utf-8") as f:
        f.write("=== boot ===\npy=%s\ncwd=%s\n" % (sys.executable, os.getcwd()))
except Exception:
    pass

blog("1. stdlib imported")


def _fatal_hook(t, v, tb):
    """兜底：任何未捕获异常都写日志并弹窗，绝不无声退出。"""
    import traceback
    msg = "".join(traceback.format_exception(t, v, tb))
    blog("FATAL: " + msg)
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "N25 FOTA 打包工具 - 启动失败", 0x10)
    except Exception:
        pass


sys.excepthook = _fatal_hook

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    blog("1b. tkinter OK")
except Exception:
    blog("1b. tkinter MISSING")
    import ctypes
    import traceback
    ctypes.windll.user32.MessageBoxW(
        0,
        "当前 Python 缺少 tkinter（GUI 组件）。\n"
        "请重新安装 Python 3.x，安装时勾选 \"tcl/tk and IDLE\"。\n\n"
        + traceback.format_exc(),
        "N25 FOTA 打包工具 - 启动失败", 0x10)
    sys.exit(1)

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _HAS_DND = True
    blog("2. tkinterdnd2 OK")
except Exception:
    _HAS_DND = False
    import traceback
    blog("2. tkinterdnd2 FAIL: " + traceback.format_exc().replace("\n", " | "))

TOOL_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(TOOL_DIR, "fota_gui_config.json")

# ---------------- 主题配色 ----------------
BG = "#16181d"
PANEL = "#1c2027"
CARD = "#232833"
CARD_HL = "#2c3a52"
BORDER = "#333a45"
FG = "#e6edf3"
FG_DIM = "#8b949e"
ACCENT = "#58a6ff"
GREEN = "#3fb950"
YELLOW = "#d29922"
RED = "#f85149"

DEFAULT_CFG = {
    "mode": "base",                 # base=底板本  app=APP版本
    "creator": "fota_creator2.exe",
    "offset": "0x10000",
    "chunk": "32",
    "out_dir": "",
    "prefix_base": "N25-R04-STDOPEN_NIC",
    "prefix_app": "N25-R04-STDOPEN_NIC_APP",
}


def load_cfg():
    cfg = dict(DEFAULT_CFG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_cfg(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def split_versions(old_path, new_path):
    """从两个文件名中解析出版本号片段，用于自动命名输出包。"""
    o = os.path.splitext(os.path.basename(old_path))[0]
    n = os.path.splitext(os.path.basename(new_path))[0]

    i = 0
    while i < min(len(o), len(n)) and o[i] == n[i]:
        i += 1
    pre = o[:i]

    j = 0
    limit = min(len(o), len(n)) - i
    while j < limit and o[len(o) - 1 - j] == n[len(n) - 1 - j]:
        j += 1

    om = o[i:len(o) - j] if j else o[i:]
    nm = n[i:len(n) - j] if j else n[i:]

    if om and nm:
        # 把公共前缀末尾的数字/字母还给版本号（APP-10 / APP-19 -> 10 / 19）
        while pre and pre[-1].isalnum():
            om = pre[-1] + om
            nm = pre[-1] + nm
            pre = pre[:-1]
        stem = pre.rstrip("-_ ")
        return om, nm, stem

    if not om and not nm:
        # 文件名完全一致：用父目录名区分
        do = os.path.basename(os.path.dirname(old_path))
        dn = os.path.basename(os.path.dirname(new_path))
        return (do or "old"), (dn or "new"), ""

    return (pre + om), (pre + nm), ""


def suggest_pack_name(old_path, new_path, mode, cfg):
    if not old_path or not new_path:
        return ""
    ov, nv, stem = split_versions(old_path, new_path)
    prefix = stem or (cfg["prefix_app"] if mode == "app" else cfg["prefix_base"])
    return "{}_{}-{}.pack".format(prefix, ov, nv)


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_cfg()
        self.old_path = ""
        self.new_path = ""
        self.proc = None
        self.q = queue.Queue()

        root.title("N25 FOTA 打包工具")
        root.geometry("900x760")
        root.minsize(820, 700)
        root.configure(bg=BG)
        self._init_style()

        self.mode_var = tk.StringVar(value=self.cfg.get("mode", "base"))
        self.creator_var = tk.StringVar(value=self.cfg.get("creator", "fota_creator2.exe"))
        self.offset_var = tk.StringVar(value=self.cfg.get("offset", "0x10000"))
        self.chunk_var = tk.StringVar(value=self.cfg.get("chunk", "32"))
        self.outdir_var = tk.StringVar(value=self.cfg.get("out_dir", ""))
        self.name_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="就绪")

        self._build_ui()

        # 命令实时刷新：任一参数变化时自动重新生成命令预览
        for _v in (self.name_var, self.outdir_var, self.offset_var, self.chunk_var):
            _v.trace_add("write", lambda * _a: self._refresh_cmd())

        self._drain_log()

    # ---------------- 样式 ----------------
    def _init_style(self):
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("TFrame", background=BG)
        st.configure("Panel.TFrame", background=PANEL)
        st.configure("TLabel", background=BG, foreground=FG, font=("Microsoft YaHei UI", 10))
        st.configure("Dim.TLabel", background=BG, foreground=FG_DIM, font=("Microsoft YaHei UI", 9))
        st.configure("Card.TFrame", background=CARD)
        st.configure("TEntry", fieldbackground=PANEL, foreground=FG, insertcolor=FG,
                     bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, padding=4)
        st.configure("TRadiobutton", background=BG, foreground=FG,
                     font=("Microsoft YaHei UI", 10))
        st.map("TRadiobutton", background=[("active", BG)], foreground=[("active", ACCENT)])
        st.configure("TCheckbutton", background=BG, foreground=FG)

    # ---------------- 界面 ----------------
    def _build_ui(self):
        pad = {"padx": 14, "pady": 6}

        head = tk.Frame(self.root, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(head, text="N25 FOTA 差分包打包工具", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 15, "bold")).pack(side="left")
        tk.Label(head, text="拖入文件 → 自动识别 → 一键打包", bg=BG, fg=FG_DIM,
                 font=("Microsoft YaHei UI", 9)).pack(side="left", padx=12, pady=(4, 0))

        # ---- 文件拖放区 ----
        files = tk.Frame(self.root, bg=BG)
        files.pack(fill="x", **pad)
        self.old_card = self._make_drop_card(files, "旧版本文件 (Old)", "把旧版本 .lod 拖到这里", "old")
        self.old_card.pack(side="left", fill="both", expand=True, padx=(0, 7))
        self.new_card = self._make_drop_card(files, "新版本文件 (New)", "把新版本 .lod 拖到这里", "new")
        self.new_card.pack(side="left", fill="both", expand=True, padx=(7, 0))

        if not _HAS_DND:
            tk.Label(self.root, text="提示：未检测到 tkinterdnd2 拖拽组件，请点击下方“选择文件”按钮选取文件",
                     bg=BG, fg=YELLOW, font=("Microsoft YaHei UI", 9)).pack(padx=14, anchor="w")

        # ---- 输出设置 ----
        out = tk.LabelFrame(self.root, text=" 输出设置 ", bg=PANEL, fg=ACCENT,
                            font=("Microsoft YaHei UI", 10, "bold"), bd=1, relief="solid")
        out.pack(fill="x", **pad)
        out.columnconfigure(1, weight=1)

        row0 = tk.Frame(out, bg=PANEL)
        row0.grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 2))
        tk.Label(row0, text="包类型:", bg=PANEL, fg=FG, font=("Microsoft YaHei UI", 10)).pack(side="left")
        ttk.Radiobutton(row0, text="底板本", value="base", variable=self.mode_var,
                        command=self._on_mode_change).pack(side="left", padx=(10, 0))
        ttk.Radiobutton(row0, text="APP 版本", value="app", variable=self.mode_var,
                        command=self._on_mode_change).pack(side="left", padx=(10, 0))
        self.ver_label = tk.Label(row0, text="", bg=PANEL, fg=FG_DIM, font=("Microsoft YaHei UI", 9))
        self.ver_label.pack(side="left", padx=16)

        tk.Label(out, text="输出包名:", bg=PANEL, fg=FG,
                 font=("Microsoft YaHei UI", 10)).grid(row=1, column=0, sticky="w", padx=10, pady=4)
        e = ttk.Entry(out, textvariable=self.name_var, font=("Consolas", 10))
        e.grid(row=1, column=1, sticky="ew", padx=6, pady=4)
        self._btn(out, "自动生成", self._auto_name).grid(row=1, column=2, padx=(6, 10), pady=4)

        tk.Label(out, text="输出目录:", bg=PANEL, fg=FG,
                 font=("Microsoft YaHei UI", 10)).grid(row=2, column=0, sticky="w", padx=10, pady=4)
        ttk.Entry(out, textvariable=self.outdir_var, font=("Consolas", 10)).grid(
            row=2, column=1, sticky="ew", padx=6, pady=4)
        self._btn(out, "浏览", self._pick_outdir).grid(row=2, column=2, padx=(6, 10), pady=4)

        tk.Label(out, text="留空则默认输出到「新版本文件」所在目录", bg=PANEL, fg=FG_DIM,
                 font=("Microsoft YaHei UI", 9)).grid(row=3, column=1, sticky="w", padx=6, pady=(0, 8))

        # ---- 参数（默认值） ----
        par = tk.LabelFrame(self.root, text=" 打包参数（已填默认值，可修改） ", bg=PANEL, fg=ACCENT,
                            font=("Microsoft YaHei UI", 10, "bold"), bd=1, relief="solid")
        par.pack(fill="x", **pad)

        tk.Label(par, text="打包工具:", bg=PANEL, fg=FG, font=("Microsoft YaHei UI", 10)).grid(
            row=0, column=0, sticky="w", padx=10, pady=(8, 4))
        tools = tk.Frame(par, bg=PANEL)
        tools.grid(row=0, column=1, columnspan=3, sticky="w", padx=4)
        ttk.Radiobutton(tools, text="fota_creator2.exe", value="fota_creator2.exe",
                        variable=self.creator_var, command=self._refresh_cmd).pack(side="left")
        ttk.Radiobutton(tools, text="fota_creator1.exe", value="fota_creator1.exe",
                        variable=self.creator_var, command=self._refresh_cmd).pack(side="left", padx=(12, 0))

        tk.Label(par, text="偏移地址:", bg=PANEL, fg=FG, font=("Microsoft YaHei UI", 10)).grid(
            row=1, column=0, sticky="w", padx=10, pady=6)
        ttk.Entry(par, textvariable=self.offset_var, width=14, font=("Consolas", 10)).grid(
            row=1, column=1, sticky="w", padx=4)

        tk.Label(par, text="分包大小:", bg=PANEL, fg=FG, font=("Microsoft YaHei UI", 10)).grid(
            row=1, column=2, sticky="w", padx=(18, 0))
        ttk.Entry(par, textvariable=self.chunk_var, width=10, font=("Consolas", 10)).grid(
            row=1, column=3, sticky="w", padx=4)

        tk.Label(par, text="默认值 0x10000 / 32，与你手工输入的命令一致，一般无需修改",
                 bg=PANEL, fg=FG_DIM, font=("Microsoft YaHei UI", 9)).grid(
            row=2, column=1, columnspan=3, sticky="w", padx=4, pady=(0, 8))

        # ---- 命令预览 ----
        cmd_box = tk.LabelFrame(self.root, text=" 生成的命令 ", bg=PANEL, fg=ACCENT,
                                font=("Microsoft YaHei UI", 10, "bold"), bd=1, relief="solid")
        cmd_box.pack(fill="x", **pad)
        self.cmd_text = tk.Text(cmd_box, height=3, bg="#0d1117", fg=GREEN, insertbackground=FG,
                                font=("Consolas", 10), relief="flat", wrap="word",
                                highlightthickness=1, highlightbackground=BORDER)
        self.cmd_text.pack(fill="x", padx=10, pady=8)
        self.cmd_text.configure(state="disabled")

        # ---- 按钮 ----
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=14, pady=(2, 6))
        self.start_btn = tk.Button(bar, text="Start 开始打包", command=self._start, bg=GREEN, fg="#0d1117",
                                   activebackground="#46c75b", activeforeground="#0d1117",
                                   font=("Microsoft YaHei UI", 11, "bold"),
                                   relief="flat", padx=22, pady=8, cursor="hand2")
        self.start_btn.pack(side="left")
        self._btn(bar, "复制命令", self._copy_cmd).pack(side="left", padx=8)
        self._btn(bar, "重新生成命令", self._refresh_cmd).pack(side="left")
        self._btn(bar, "打开输出目录", self._open_outdir).pack(side="left", padx=(8, 0))
        self._btn(bar, "清空", self._clear_all).pack(side="right")
        tk.Label(bar, textvariable=self.status_var, bg=BG, fg=FG_DIM,
                 font=("Microsoft YaHei UI", 9)).pack(side="right", padx=12)

        # ---- 日志 ----
        log_box = tk.LabelFrame(self.root, text=" 执行日志 ", bg=PANEL, fg=ACCENT,
                                font=("Microsoft YaHei UI", 10, "bold"), bd=1, relief="solid")
        log_box.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        log_head = tk.Frame(log_box, bg=PANEL)
        log_head.pack(fill="x", padx=8, pady=(6, 0))
        tk.Label(log_head, text="打包过程输出与结果信息", bg=PANEL, fg=FG_DIM,
                 font=("Microsoft YaHei UI", 9)).pack(side="left")
        self._btn(log_head, "清空日志", self._clear_log).pack(side="right")
        self.log = tk.Text(log_box, bg="#0d1117", fg=FG, insertbackground=FG,
                           font=("Consolas", 10), relief="flat",
                           highlightthickness=1, highlightbackground=BORDER)
        sb = tk.Scrollbar(self.log, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True, padx=8, pady=8)
        self.log.tag_config("ok", foreground=GREEN)
        self.log.tag_config("err", foreground=RED)
        self.log.tag_config("cmd", foreground=ACCENT)

        self._log("工具目录: %s" % TOOL_DIR)
        self._log("拖拽支持: %s" % ("已启用" if _HAS_DND else "未启用（请用“选择文件”按钮）"))

    def _btn(self, parent, text, cmd):
        return tk.Button(parent, text=text, command=cmd, bg=CARD, fg=FG,
                         activebackground=CARD_HL, activeforeground=FG,
                         relief="flat", padx=12, pady=4, cursor="hand2",
                         font=("Microsoft YaHei UI", 9))

    def _make_drop_card(self, parent, title, hint, kind):
        card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        top = tk.Frame(card, bg=CARD)
        top.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(top, text=title, bg=CARD, fg=ACCENT,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")

        name_lbl = tk.Label(card, text="（未选择文件）", bg=CARD, fg=FG_DIM, wraplength=360,
                            justify="left", font=("Microsoft YaHei UI", 10))
        name_lbl.pack(fill="x", padx=10, pady=(10, 2))
        path_lbl = tk.Label(card, text=hint, bg=CARD, fg=FG_DIM, wraplength=360,
                            justify="left", font=("Microsoft YaHei UI", 8))
        path_lbl.pack(fill="x", padx=10, pady=(0, 8))

        btns = tk.Frame(card, bg=CARD)
        btns.pack(fill="x", padx=10, pady=(0, 10))
        self._btn(btns, "选择文件", lambda k=kind: self._pick_file(k)).pack(side="left")
        self._btn(btns, "清除", lambda k=kind: self._set_file(k, "")).pack(side="left", padx=6)

        refs = {"name": name_lbl, "path": path_lbl, "frame": card}

        if kind == "old":
            self.old_refs = refs
        else:
            self.new_refs = refs

        if _HAS_DND:
            for w in (card, top, name_lbl, path_lbl):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<DropEnter>>", lambda e, r=refs: self._on_enter(r))
                w.dnd_bind("<<DropLeave>>", lambda e, r=refs: self._on_leave(r))
                w.dnd_bind("<<Drop>>", lambda e, k=kind: self._on_drop(k, e.data))
        return card

    # ---------------- 拖放 ----------------
    def _on_enter(self, refs):
        refs["frame"].configure(highlightbackground=ACCENT, bg=CARD_HL)

    def _on_leave(self, refs):
        refs["frame"].configure(highlightbackground=BORDER, bg=CARD)

    def _on_drop(self, kind, data):
        try:
            paths = list(self.root.tk.splitlist(data))
        except Exception:
            paths = [data]
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            return
        if len(paths) >= 2 and not self.old_path and not self.new_path:
            self._set_file("old", paths[0])
            self._set_file("new", paths[1])
            return
        self._set_file(kind, paths[0])
        if len(paths) >= 2:
            other = "new" if kind == "old" else "old"
            if not (self.old_path if other == "old" else self.new_path):
                self._set_file(other, paths[1])

    def _set_file(self, kind, path):
        refs = self.old_refs if kind == "old" else self.new_refs
        if kind == "old":
            self.old_path = path
        else:
            self.new_path = path
        if path:
            refs["name"].configure(text=os.path.basename(path), fg=FG)
            refs["path"].configure(text=path, fg=FG_DIM)
        else:
            refs["name"].configure(text="（未选择文件）", fg=FG_DIM)
            refs["path"].configure(text="把文件拖到这里，或点击“选择文件”", fg=FG_DIM)
        self._after_files()

    def _after_files(self):
        if self.old_path and self.new_path:
            ov, nv, _ = split_versions(self.old_path, self.new_path)
            self.ver_label.configure(text="识别版本: %s → %s" % (ov, nv))
            if not self.name_var.get().strip():
                self._auto_name()
            if not self.outdir_var.get().strip():
                self.outdir_var.set(os.path.dirname(self.new_path))
        self._refresh_cmd()

    def _pick_file(self, kind):
        p = filedialog.askopenfilename(
            title="选择%s版本文件" % ("旧" if kind == "old" else "新"),
            initialdir=TOOL_DIR,
            filetypes=[("固件文件", "*.lod *.bin *.pack *.img"), ("所有文件", "*.*")])
        if p:
            self._set_file(kind, p)

    def _pick_outdir(self):
        d = filedialog.askdirectory(title="选择输出目录", initialdir=TOOL_DIR)
        if d:
            self.outdir_var.set(d)

    def _on_mode_change(self):
        self._auto_name(force=True)
        self._refresh_cmd()

    def _auto_name(self, force=False):
        if not (self.old_path and self.new_path):
            return
        if force or not self.name_var.get().strip():
            self.name_var.set(suggest_pack_name(self.old_path, self.new_path,
                                                self.mode_var.get(), self.cfg))
            self._refresh_cmd()

    def _clear_all(self):
        self._set_file("old", "")
        self._set_file("new", "")
        self.name_var.set("")
        self.ver_label.configure(text="")
        self._refresh_cmd()

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self._log("日志已清空")

    # ---------------- 命令 ----------------
    def _out_path(self):
        name = self.name_var.get().strip()
        if not name:
            return ""
        if os.path.isabs(name) or (os.path.dirname(name) and os.path.isdir(os.path.dirname(name))):
            return os.path.abspath(name)
        base = self.outdir_var.get().strip() or (os.path.dirname(self.new_path) if self.new_path else TOOL_DIR)
        return os.path.join(base, name)

    def _rel(self, p):
        """文件在工具目录内则返回纯文件名/相对路径，否则返回绝对路径。"""
        p = os.path.abspath(p)
        try:
            r = os.path.relpath(p, TOOL_DIR)
        except ValueError:
            return p
        if r.startswith(".."):
            return p
        return r.replace("/", "\\")

    def _pair_warning(self):
        """检查新旧文件命名结构是否一致，不一致返回警告文案。"""
        if not (self.old_path and self.new_path):
            return None
        o = os.path.splitext(os.path.basename(self.old_path))[0]
        n = os.path.splitext(os.path.basename(self.new_path))[0]
        try:
            ov, nv, _ = split_versions(self.old_path, self.new_path)
        except Exception:
            return None
        if ov and nv:
            bad = False
            a = ov.rstrip("-_ ")
            b = nv.rstrip("-_ ")
            # 情形1：版本号片段不对称（如 '19T-N25-EU-NIC' vs '19T1'），典型的新旧固件混搭
            if ("-" in a or "_" in a or "-" in b or "_" in b) and a != b:
                bad = True
            # 情形2：去掉版本号后剩余部分不一致
            elif o.replace(ov, "", 1) != n.replace(nv, "", 1):
                bad = True
            if bad:
                return ("新旧文件命名结构不一致，可能不是同一组固件：\n"
                        "  旧: %s\n  新: %s\n\n"
                        "这样打包会报 base address mismatch。\n"
                        "请确认两个文件是同一系列（例如同为底板本，或同为 APP 版本）。") % (o, n)
        return None

    def _build_cmd(self):
        if not (self.old_path and self.new_path):
            return None, "请先选择旧版本文件和新版本文件"
        out = self._out_path()
        if not out:
            return None, "请填写输出包名"
        off = self.offset_var.get().strip() or DEFAULT_CFG["offset"]
        chunk = self.chunk_var.get().strip() or DEFAULT_CFG["chunk"]
        exe = os.path.join(TOOL_DIR, self.creator_var.get())
        if not os.path.isfile(exe):
            return None, "找不到 %s" % exe
        arg = "%s,%s,%s,%s" % (self._rel(self.old_path), self._rel(self.new_path), off, chunk)
        return [self._rel(exe), "--lod", arg, self._rel(out)], None

    def _refresh_cmd(self):
        cmd, err = self._build_cmd()
        self.cmd_text.configure(state="normal")
        self.cmd_text.delete("1.0", "end")
        if cmd:
            disp = '"%s" --lod "%s" "%s"' % (cmd[0], cmd[2], cmd[3])
            self.cmd_text.insert("1.0", disp)
        else:
            self.cmd_text.insert("1.0", err or "")
        self.cmd_text.configure(state="disabled")

    def _copy_cmd(self):
        cmd, err = self._build_cmd()
        if not cmd:
            messagebox.showwarning("提示", err or "命令尚未就绪")
            return
        txt = '"%s" --lod "%s" "%s"' % (cmd[0], cmd[2], cmd[3])
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        self.status_var.set("命令已复制")

    # ---------------- 执行 ----------------
    def _start(self):
        if self.proc is not None:
            messagebox.showinfo("提示", "正在打包中，请等待完成")
            return
        cmd, err = self._build_cmd()
        if not cmd:
            messagebox.showwarning("无法开始", err or "参数不完整")
            return
        warn = self._pair_warning()
        if warn and not messagebox.askyesno("文件匹配检查", warn + "\n\n仍要继续打包吗？"):
            self.status_var.set("已取消")
            return
        out = cmd[3]
        outdir = os.path.dirname(out)
        try:
            if outdir and not os.path.isdir(outdir):
                os.makedirs(outdir, exist_ok=True)
        except Exception as e:
            messagebox.showerror("错误", "无法创建输出目录:\n%s" % e)
            return

        self.cfg.update({
            "mode": self.mode_var.get(),
            "creator": self.creator_var.get(),
            "offset": self.offset_var.get().strip(),
            "chunk": self.chunk_var.get().strip(),
            "out_dir": self.outdir_var.get().strip(),
        })
        save_cfg(self.cfg)

        self.start_btn.configure(state="disabled", bg=BORDER, fg=FG_DIM)
        self.status_var.set("打包中...")
        self._log("> " + " ".join('"%s"' % c for c in cmd), "cmd")

        def run():
            try:
                p = subprocess.Popen(cmd, cwd=TOOL_DIR, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True,
                                     encoding="utf-8", errors="replace",
                                     creationflags=0x08000000)  # CREATE_NO_WINDOW
                self.proc = p
                buf = []
                for line in p.stdout:
                    self.q.put(("line", line.rstrip()))
                    buf.append(line.rstrip())
                p.wait()
                tail = "\n".join([x for x in buf if x.strip()][-8:])
                self.q.put(("done", p.returncode, out, tail))
            except Exception as e:
                self.q.put(("error", str(e)))

        threading.Thread(target=run, daemon=True).start()

    def _drain_log(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == "line":
                    self._log(item[1])
                elif item[0] == "done":
                    code, out, tail = item[1], item[2], item[3]
                    self.proc = None
                    self.start_btn.configure(state="normal", bg=GREEN, fg="#0d1117")
                    if code == 0:
                        size = os.path.getsize(out) if os.path.isfile(out) else 0
                        self._log("打包完成: %s (%.1f KB)" % (out, size / 1024.0), "ok")
                        self.status_var.set("完成 (退出码 0)")
                        messagebox.showinfo("完成", "FOTA 包已生成:\n%s" % out)
                    else:
                        self._log("打包失败，退出码: %s" % code, "err")
                        self.status_var.set("失败 (退出码 %s)" % code)
                        hint = ""
                        if "mismatch" in tail.lower():
                            hint = ("\n\n可能原因：新旧文件不是同一组固件（基址不匹配）。\n"
                                    "请确认两者是同一系列（同为底板本或同为 APP 版本）。")
                        msg = "打包失败，退出码 %s%s\n\n--- 工具输出 ---\n%s" % (code, hint, tail or "(无输出)")
                        messagebox.showerror("失败", msg)
                elif item[0] == "error":
                    self.proc = None
                    self.start_btn.configure(state="normal", bg=GREEN, fg="#0d1117")
                    self._log("执行异常: %s" % item[1], "err")
                    self.status_var.set("执行异常")
                    messagebox.showerror("错误", item[1])
        except queue.Empty:
            pass
        self.root.after(120, self._drain_log)

    def _log(self, text, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _open_outdir(self):
        d = self.outdir_var.get().strip() or (os.path.dirname(self.new_path) if self.new_path else TOOL_DIR)
        if os.path.isdir(d):
            os.startfile(d)
        else:
            messagebox.showwarning("提示", "目录不存在: %s" % d)


def hide_console():
    """用 python.exe 启动时隐藏控制台窗口（pythonw.exe 在本机 G 盘加密环境下读取脚本异常）。"""
    if os.name != "nt":
        return
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


def main():
    blog("3. main() enter")
    hide_console()
    if _HAS_DND:
        root = TkinterDnD.Tk()
    else:
        root = tk.Tk()
    blog("4. Tk root created")
    App(root)
    blog("5. App built")
    # 按实际内容自适应窗口大小（修复高 DPI 缩放下日志区被挤出窗口的问题）
    try:
        root.update_idletasks()
        req_w, req_h = root.winfo_reqwidth(), root.winfo_reqheight()
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w = max(900, min(req_w + 20, sw - 40))
        h = max(760, min(req_h + 20, sh - 60))
        root.geometry("%dx%d+%d+%d" % (w, h, max(0, (sw - w) // 2), max(0, (sh - h) // 2)))
        root.minsize(820, 700)
        root.update_idletasks()
    except Exception:
        pass
    # 置顶 0.7 秒并抢焦点，确保窗口弹出时不会被其他应用挡住
    try:
        root.update_idletasks()
        root.attributes("-topmost", True)
        root.lift()
        root.focus_force()
        root.after(700, lambda: root.attributes("-topmost", False))
    except Exception:
        pass
    root.mainloop()
    blog("6. mainloop exited")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        msg = traceback.format_exc()
        blog("CRASH: " + msg)
        try:
            with open(os.path.join(TOOL_DIR, "fota_gui_error.log"), "w", encoding="utf-8") as f:
                f.write(msg)
        except Exception:
            pass
        try:
            root_err = tk.Tk()
            root_err.withdraw()
            messagebox.showerror("启动失败", msg)
        except Exception:
            pass
