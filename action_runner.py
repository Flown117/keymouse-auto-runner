#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
键鼠动作自动执行器（tkinter 可视化界面，无第三方依赖）

用法：
    python action_runner.py

操作步骤：
    1. 在右侧“添加动作”中选择动作类型并填写参数，点“添加动作”；
       可连续添加多个动作，在左侧“动作序列”中用“上移 / 下移 / 删除选中 / 清空全部”调整。
    2. 设置“运行前延迟”，点“运行”。
    3. 窗口自动最小化，延迟结束后按顺序执行所有动作。
    4. 执行完毕窗口自动恢复并弹出提示。期间可以从任务栏恢复窗口点“停止”，
       当前动作完成后中断（正在输入的长文本会先输完）。

动作类型：
    等待、输入文本、按键、组合键、批量输入(空格分隔，自动 Tab)、
    批量输入(从记事本导入，自动 Tab)、鼠标移动到、鼠标相对移动、
    鼠标点击、鼠标拖拽、滚轮滚动。

依赖同目录下的 simulate_keyboard.py 和 simulate_mouse.py。
"""

import ctypes
import os
import sys
import threading
import time
from queue import Empty, Queue

import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from simulate_keyboard import hotkey, press_key, type_text
from simulate_mouse import click, drag, get_position, move_rel, move_to, scroll

# ---------- 主题配色 ----------
BG = "#f1f5f9"
CARD = "#ffffff"
BORDER = "#e2e8f0"
TEXT = "#1e293b"
MUTED = "#64748b"
PRIMARY = "#2563eb"
PRIMARY_DARK = "#1d4ed8"
PRIMARY_LIGHT = "#dbeafe"
HEADER_BG = "#0f172a"
HEADER_SUB = "#94a3b8"
SUCCESS = "#16a34a"
WARNING = "#d97706"
DANGER = "#dc2626"

# (动作 id, 显示名, [(字段名, 标签, 默认值, 类型), ...])
ACTION_SPECS = [
    ("wait", "等待", [
        ("seconds", "秒数", "1", float),
    ]),
    ("type_text", "输入文本", [
        ("text", "文本", "Hello, 世界！", str),
        ("interval", "字符间隔(秒)", "0.02", float),
    ]),
    ("batch_type", "批量输入(空格分隔，自动Tab)", [
        ("data", "数据(空格或换行分隔)", "", "multiline"),
        ("interval", "字符间隔(秒)", "0.01", float),
        ("tab_last", "最后一项后按Tab(1/0)", "0", int),
    ]),
    ("batch_file", "批量输入(从记事本导入，自动Tab)", [
        ("path", "数据文件(记事本 txt)", "", "file"),
        ("interval", "字符间隔(秒)", "0.01", float),
        ("tab_last", "最后一项后按Tab(1/0)", "0", int),
    ]),
    ("press_key", "按键", [
        ("key", "键名(如 enter / a / f5)", "enter", str),
        ("presses", "次数", "1", int),
        ("interval", "间隔(秒)", "0", float),
    ]),
    ("hotkey", "组合键", [
        ("keys", "按键(用 + 或逗号分隔，如 ctrl+v)", "ctrl+v", str),
    ]),
    ("move_to", "鼠标移动到", [
        ("x", "X", "500", float),
        ("y", "Y", "300", float),
        ("duration", "耗时(秒)", "0.3", float),
    ]),
    ("move_rel", "鼠标相对移动", [
        ("dx", "ΔX", "100", float),
        ("dy", "ΔY", "0", float),
        ("duration", "耗时(秒)", "0.3", float),
    ]),
    ("click", "鼠标点击", [
        ("button", "按键(left/right/middle)", "left", str),
        ("clicks", "次数", "1", int),
        ("x", "X(留空=当前位置)", "", "opt_float"),
        ("y", "Y(留空=当前位置)", "", "opt_float"),
    ]),
    ("drag", "鼠标拖拽", [
        ("from_x", "起点X", "100", float),
        ("from_y", "起点Y", "100", float),
        ("to_x", "终点X", "400", float),
        ("to_y", "终点Y", "300", float),
        ("duration", "耗时(秒)", "0.5", float),
    ]),
    ("scroll", "滚轮滚动", [
        ("clicks", "格数(正=上滚, 负=下滚)", "2", int),
        ("x", "X(留空=当前位置)", "", "opt_float"),
        ("y", "Y(留空=当前位置)", "", "opt_float"),
    ]),
]

ACTION_DESCRIPTIONS = {
    "wait": "停顿指定秒数（可被“停止”打断）",
    "type_text": "向当前窗口逐字输入文本，支持中文",
    "batch_type": "按空格或换行切分数据，项间按 Tab",
    "batch_file": "读取 txt 数据，逐项输入，项间按 Tab",
    "press_key": "按下并释放单个按键，可设置次数；可点击虚拟键盘选择",
    "hotkey": "同时按下多个键，如 ctrl+v",
    "move_to": "把鼠标平滑移动到指定坐标，可直接获取屏幕坐标",
    "move_rel": "以当前位置为起点相对移动，可直接获取两点换算位移",
    "click": "点击指定坐标或当前位置，可直接获取屏幕坐标",
    "drag": "从起点按住并拖动到终点，可直接获取起点和终点",
    "scroll": "正数向上滚动，负数向下滚动；可指定滚动位置",
}

# 需要坐标的鼠标动作：(需要的坐标点数, 提示)
MOUSE_PICK_ACTIONS = {
    "move_to": (1, "点击屏幕上的目标位置"),
    "click": (1, "点击屏幕上的点击位置"),
    "move_rel": (2, "依次点击起点和终点，自动换算相对位移"),
    "drag": (2, "依次点击拖拽起点和终点"),
    "scroll": (1, "点击屏幕上的滚动位置"),
}

# 虚拟键盘布局：(键帽文字, 填写的键名)
KEYBOARD_ROWS = [
    [("Esc", "esc"), ("F1", "f1"), ("F2", "f2"), ("F3", "f3"),
     ("F4", "f4"), ("F5", "f5"), ("F6", "f6"), ("F7", "f7"),
     ("F8", "f8"), ("F9", "f9"), ("F10", "f10"), ("F11", "f11"),
     ("F12", "f12"), ("PrtSc", "printscreen"), ("ScrLk", "scrolllock"),
     ("Pause", "pause")],
    [("`", "`"), ("1", "1"), ("2", "2"), ("3", "3"), ("4", "4"),
     ("5", "5"), ("6", "6"), ("7", "7"), ("8", "8"), ("9", "9"),
     ("0", "0"), ("-", "-"), ("=", "="), ("Backspace", "backspace")],
    [("Tab", "tab"), ("q", "q"), ("w", "w"), ("e", "e"), ("r", "r"),
     ("t", "t"), ("y", "y"), ("u", "u"), ("i", "i"), ("o", "o"),
     ("p", "p"), ("[", "["), ("]", "]"), ("\\", "\\")],
    [("Caps", "capslock"), ("a", "a"), ("s", "s"), ("d", "d"),
     ("f", "f"), ("g", "g"), ("h", "h"), ("j", "j"), ("k", "k"),
     ("l", "l"), (";", ";"), ("'", "'"), ("Enter", "enter")],
    [("Shift", "shift"), ("z", "z"), ("x", "x"), ("c", "c"),
     ("v", "v"), ("b", "b"), ("n", "n"), ("m", "m"), (",", ","),
     (".", "."), ("/", "/"), ("Shift", "shift")],
    [("Ctrl", "ctrl"), ("Win", "win"), ("Alt", "alt"),
     ("Space", "space"), ("Alt", "alt"), ("Win", "win"),
     ("Menu", "menu"), ("Ctrl", "ctrl")],
    [("Ins", "insert"), ("Home", "home"), ("PgUp", "pageup"),
     ("Del", "delete"), ("End", "end"), ("PgDn", "pagedown"),
     ("↑", "up"), ("↓", "down"), ("←", "left"), ("→", "right")],
]


def _fmt_num(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _read_text_file(path):
    """读取记事本 txt 文件，自动识别 UTF-8 / UTF-16 / GBK 编码。"""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _preview_items(items, limit=3, width=40):
    preview = " ".join(items[:limit])
    if len(preview) > width:
        preview = preview[:width] + "…"
    elif len(items) > limit:
        preview += "…"
    return preview


def _make_summary(aid, p):
    """生成显示在动作列表“参数”列里的简短描述。"""
    if aid == "wait":
        return f"等待 {_fmt_num(p['seconds'])} 秒"
    if aid == "type_text":
        return f"{p['text']!r}（间隔 {_fmt_num(p['interval'])}s）"
    if aid in ("batch_type", "batch_file"):
        items = p["items"]
        tab_note = "每项后按 Tab" if p["tab_last"] else "项间按 Tab"
        prefix = (f"文件 {os.path.basename(p['source'])}，" if aid == "batch_file"
                  else "")
        return (f"{prefix}{len(items)} 项：{_preview_items(items)}"
                f"（间隔 {_fmt_num(p['interval'])}s，{tab_note}）")
    if aid == "press_key":
        return f"{p['key']} ×{p['presses']}（间隔 {_fmt_num(p['interval'])}s）"
    if aid == "hotkey":
        return " + ".join(p["keys"])
    if aid == "move_to":
        return f"→ ({_fmt_num(p['x'])}, {_fmt_num(p['y'])})，耗时 {_fmt_num(p['duration'])}s"
    if aid == "move_rel":
        return f"相对 ({_fmt_num(p['dx'])}, {_fmt_num(p['dy'])})，耗时 {_fmt_num(p['duration'])}s"
    if aid == "click":
        if p["x"] is None and p["y"] is None:
            where = "当前位置"
        else:
            where = f"({p['x']}, {p['y']})"
        return f"{p['button']} ×{p['clicks']} @ {where}"
    if aid == "drag":
        return (f"({_fmt_num(p['from_x'])}, {_fmt_num(p['from_y'])}) → "
                f"({_fmt_num(p['to_x'])}, {_fmt_num(p['to_y'])})，耗时 {_fmt_num(p['duration'])}s")
    if aid == "scroll":
        if p.get("x") is None and p.get("y") is None:
            where = "当前位置"
        else:
            where = f"({_fmt_num(p.get('x'))}, {_fmt_num(p.get('y'))})"
        return f"{p['clicks']} 格 @ {where}"
    return str(p)


class CoordinatePicker:
    """全屏半透明坐标拾取遮罩：左键选点，右键撤销/删除/完成。"""

    def __init__(self, app, need=1, point_labels=None, hint=""):
        self.app = app
        self.root = app.root
        self.need = max(1, int(need))
        self.point_labels = list(point_labels or [])
        self.hint = hint
        self.points = []          # (屏幕 X, 屏幕 Y, 遮罩内 X, 遮罩内 Y)
        self.result = None
        self.top = None
        self.canvas = None
        self.menu = None
        self.vx = self.vy = self.vw = self.vh = 0
        self._cross_h = self._cross_v = self._coord_text = None
        self._status_item = None

    def pick(self):
        self._build()
        self.root.wait_window(self.top)
        return self.result

    # ---------- 构建遮罩 ----------
    def _build(self):
        vx, vy, vw, vh = self.app._virtual_screen_bounds()
        self.vx, self.vy, self.vw, self.vh = vx, vy, vw, vh
        px = self.app._px

        top = tk.Toplevel(self.root)
        self.top = top
        top.withdraw()
        top.overrideredirect(True)
        top.configure(bg="#0b1220")
        try:
            top.attributes("-topmost", True)
        except tk.TclError:
            pass
        try:
            top.attributes("-alpha", 0.45)
        except tk.TclError:
            pass
        top.geometry(f"{vw}x{vh}+{vx}+{vy}")

        canvas = tk.Canvas(top, bg="#0b1220", highlightthickness=0, bd=0,
                           cursor="crosshair")
        self.canvas = canvas
        canvas.pack(fill="both", expand=True)

        labels = " / ".join(self.point_labels)
        title = f"直接获取坐标　需要 {self.need} 个点"
        if labels:
            title += f"（{labels}）"
        canvas.create_text(vw // 2, px(24), text=title, fill="#ffffff",
                           font=self.app.f_section, anchor="n")
        if self.hint:
            canvas.create_text(vw // 2, px(60), text=self.hint,
                               fill="#cbd5e1", font=self.app.f_small,
                               anchor="n")
        canvas.create_text(
            vw // 2, px(88),
            text="左键点击添加坐标　·　右键菜单：撤销 / 删除 / 完成　·　"
                 "Enter 完成　·　Esc 取消",
            fill="#94a3b8", font=self.app.f_small, anchor="n")

        self._cross_h = canvas.create_line(
            0, 0, vw, 0, fill="#60a5fa", dash=(6, 4), width=1, state="hidden")
        self._cross_v = canvas.create_line(
            0, 0, 0, vh, fill="#60a5fa", dash=(6, 4), width=1, state="hidden")
        self._coord_text = canvas.create_text(
            0, 0, text="", fill="#38bdf8", font=self.app.f_small_bold,
            anchor="nw", state="hidden")
        self._status_item = canvas.create_text(
            vw // 2, vh - px(36), text="请用左键点击添加坐标",
            fill="#fde68a", font=self.app.f_body_bold, anchor="s")

        canvas.bind("<Button-1>", self._on_left)
        canvas.bind("<Button-3>", self._on_right)
        canvas.bind("<Motion>", self._on_motion)
        canvas.bind("<Leave>", self._on_leave)
        top.bind("<Escape>", lambda _e: self._cancel())
        top.bind("<Return>", lambda _e: self._finish())
        top.bind("<BackSpace>", lambda _e: self._undo())

        top.deiconify()
        top.lift()
        top.focus_force()
        try:
            top.grab_set()
        except tk.TclError:
            pass
        canvas.focus_set()
        self._draw_points()

    # ---------- 绘制 ----------
    def _draw_points(self):
        c = self.canvas
        if c is None:
            return
        px = self.app._px
        c.delete("marker")
        r = px(11)
        for i, (sx, sy, lx, ly) in enumerate(self.points):
            c.create_oval(lx - r, ly - r, lx + r, ly + r,
                          fill="#facc15", outline="#ffffff", width=px(2),
                          tags="marker")
            c.create_text(lx, ly, text=str(i + 1), fill="#0f172a",
                          font=self.app.f_small_bold, tags="marker")
            label = (self.point_labels[i] if i < len(self.point_labels)
                     else f"点{i + 1}")
            c.create_text(lx + r + px(8), ly, anchor="w",
                          text=f"{label} ({sx}, {sy})", fill="#ffffff",
                          font=self.app.f_small_bold, tags="marker")
        c.tag_raise("marker")

    def _set_status(self, text):
        if self._status_item is not None and self.canvas is not None:
            self.canvas.itemconfigure(self._status_item, text=text)

    def _on_motion(self, event):
        if self.canvas is None:
            return
        c = self.canvas
        c.coords(self._cross_h, 0, event.y, self.vw, event.y)
        c.coords(self._cross_v, event.x, 0, event.x, self.vh)
        c.itemconfigure(self._cross_h, state="normal")
        c.itemconfigure(self._cross_v, state="normal")
        c.coords(self._coord_text, event.x + self.app._px(16),
                 event.y + self.app._px(18))
        c.itemconfigure(
            self._coord_text, state="normal",
            text=f"({self.vx + event.x}, {self.vy + event.y})")

    def _on_leave(self, _event):
        if self.canvas is None:
            return
        self.canvas.itemconfigure(self._cross_h, state="hidden")
        self.canvas.itemconfigure(self._cross_v, state="hidden")
        self.canvas.itemconfigure(self._coord_text, state="hidden")

    # ---------- 选点与菜单 ----------
    def _on_left(self, event):
        if self.top is None:
            return
        if len(self.points) >= self.need:
            self._set_status(
                f"已选满 {self.need} 个点，请右键“完成”（可先撤销/删除）")
            return
        sx, sy = self.vx + event.x, self.vy + event.y
        self.points.append((sx, sy, event.x, event.y))
        self._draw_points()
        if len(self.points) >= self.need:
            self._set_status(
                f"坐标已选好，请右键“完成”（或按 Enter）")
        else:
            self._set_status(
                f"已选 {len(self.points)}/{self.need} 个点，继续左键点击")

    def _near_point(self, lx, ly):
        threshold = self.app._px(20)
        best = None
        best_d = threshold * threshold
        for i, (_sx, _sy, px, py) in enumerate(self.points):
            d = (px - lx) ** 2 + (py - ly) ** 2
            if d <= best_d:
                best_d = d
                best = i
        return best

    def _build_menu(self, target_index=None):
        menu = tk.Menu(self.top, tearoff=0)
        has = bool(self.points)
        menu.add_command(label="撤销", command=self._undo,
                         state="normal" if has else "disabled")
        if target_index is not None:
            menu.add_command(
                label=f"删除点 {target_index + 1}",
                command=lambda i=target_index: self._delete(i),
                state="normal")
        else:
            menu.add_command(
                label="删除最后一点",
                command=lambda: self._delete(len(self.points) - 1),
                state="normal" if has else "disabled")
        menu.add_separator()
        menu.add_command(label="完成", command=self._finish,
                         state="normal" if len(self.points) >= self.need
                         else "disabled")
        menu.add_command(label="取消", command=self._cancel)
        return menu

    def _on_right(self, event):
        if self.top is None:
            return
        target = self._near_point(event.x, event.y)
        menu = self._build_menu(target)
        self.menu = menu
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass

    def _undo(self):
        if not self.points:
            self._set_status("没有可撤销的坐标点")
            return
        self.points.pop()
        self._draw_points()
        self._set_status(
            f"已撤销，当前已选 {len(self.points)}/{self.need} 个点")

    def _delete(self, index):
        if 0 <= index < len(self.points):
            self.points.pop(index)
            self._draw_points()
            self._set_status(
                f"已删除，当前已选 {len(self.points)}/{self.need} 个点")

    def _finish(self):
        if self.top is None:
            return
        if len(self.points) < self.need:
            self._set_status(
                f"还需要 {self.need - len(self.points)} 个坐标点")
            return
        self.result = [(sx, sy) for sx, sy, _lx, _ly in self.points[:self.need]]
        self._close()

    def _cancel(self):
        self.result = None
        self._close()

    def _close(self):
        top = self.top
        self.top = None
        if top is None:
            return
        try:
            top.grab_release()
        except tk.TclError:
            pass
        try:
            top.destroy()
        except tk.TclError:
            pass


class App:
    def __init__(self, root):
        self.root = root
        self.actions = []               # [{"action": id, "params": {...}}, ...]
        self.running = False
        self.stop_event = threading.Event()
        self.result_queue = Queue()
        self._after_id = None
        self.param_vars = {}
        self.text_widgets = {}
        self.status_var = tk.StringVar(value="就绪：请添加要执行的动作")

        self.label_to_id = {label: aid for aid, label, _ in ACTION_SPECS}
        self.id_to_label = {aid: label for aid, label, _ in ACTION_SPECS}
        self.spec_by_id = {aid: fields for aid, _, fields in ACTION_SPECS}

        self._build_ui()
        self._on_type_changed()
        self._refresh_tree()

    # ---------- 主题与窗口 ----------
    def _init_fonts(self):
        families = set(tkfont.families(self.root))
        family = "Arial"
        for cand in ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC",
                     "Noto Sans CJK SC", "Segoe UI", "Arial"):
            if cand in families:
                family = cand
                break
        self.font_family = family
        self.f_body = (family, 10)
        self.f_body_bold = (family, 10, "bold")
        self.f_small = (family, 9)
        self.f_small_bold = (family, 9, "bold")
        self.f_title = (family, 18, "bold")
        self.f_section = (family, 12, "bold")
        # 按系统 DPI 缩放固定像素尺寸（字号已由 Tk 按 DPI 缩放）
        try:
            tk_scaling = float(self.root.tk.call("tk", "scaling"))
        except (tk.TclError, ValueError):
            tk_scaling = 1.3333
        self.ui_scale = max(1.0, tk_scaling / 1.3333)

    def _px(self, n):
        return int(round(n * self.ui_scale))

    def _setup_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        # 主按钮（添加动作）
        style.configure(
            "Primary.TButton", font=self.f_body_bold,
            foreground="#ffffff", background=PRIMARY,
            bordercolor=PRIMARY, lightcolor=PRIMARY, darkcolor=PRIMARY,
            borderwidth=0, focuscolor=PRIMARY,
            padding=(self._px(14), self._px(8)))
        style.map(
            "Primary.TButton",
            background=[("disabled", "#cbd5e1"), ("pressed", "#1e3a8a"),
                        ("active", PRIMARY_DARK)],
            foreground=[("disabled", "#94a3b8")],
            bordercolor=[("disabled", "#cbd5e1"), ("active", PRIMARY_DARK)],
            lightcolor=[("disabled", "#cbd5e1"), ("active", PRIMARY_DARK)],
            darkcolor=[("disabled", "#cbd5e1"), ("active", PRIMARY_DARK)])

        # 次级按钮（列表操作、浏览）
        style.configure(
            "Secondary.TButton", font=self.f_body,
            foreground=TEXT, background=CARD,
            bordercolor="#cbd5e1", lightcolor=CARD, darkcolor=CARD,
            borderwidth=1, focuscolor=CARD,
            padding=(self._px(10), self._px(5)))
        style.map(
            "Secondary.TButton",
            background=[("disabled", "#f8fafc"), ("pressed", "#e2e8f0"),
                        ("active", "#f1f5f9")],
            foreground=[("disabled", "#94a3b8")],
            bordercolor=[("disabled", "#e2e8f0")],
            lightcolor=[("disabled", "#f8fafc"), ("active", "#f1f5f9")],
            darkcolor=[("disabled", "#f8fafc"), ("active", "#f1f5f9")])

        # 虚拟键盘上的键帽按钮
        style.configure(
            "Key.TButton", font=self.f_small_bold,
            foreground=TEXT, background="#f8fafc",
            bordercolor="#cbd5e1", lightcolor="#f8fafc",
            darkcolor="#f8fafc", borderwidth=1, focuscolor="#f8fafc",
            padding=(self._px(4), self._px(4)))
        style.map(
            "Key.TButton",
            background=[("pressed", PRIMARY_LIGHT), ("active", "#eef2ff")],
            foreground=[("active", PRIMARY_DARK)],
            bordercolor=[("active", PRIMARY)])

        # 危险按钮（清空全部）
        style.configure(
            "Danger.TButton", font=self.f_body,
            foreground=DANGER, background=CARD,
            bordercolor="#fecaca", lightcolor=CARD, darkcolor=CARD,
            borderwidth=1, focuscolor=CARD,
            padding=(self._px(10), self._px(5)))
        style.map(
            "Danger.TButton",
            background=[("disabled", "#f8fafc"), ("pressed", "#fee2e2"),
                        ("active", "#fef2f2")],
            foreground=[("disabled", "#94a3b8")],
            bordercolor=[("disabled", "#e2e8f0")],
            lightcolor=[("disabled", "#f8fafc"), ("active", "#fef2f2")],
            darkcolor=[("disabled", "#f8fafc"), ("active", "#fef2f2")])

        # 顶部运行 / 停止按钮
        style.configure(
            "HeaderRun.TButton", font=self.f_body_bold,
            foreground="#ffffff", background=SUCCESS,
            bordercolor=SUCCESS, lightcolor=SUCCESS, darkcolor=SUCCESS,
            borderwidth=0, focuscolor=SUCCESS,
            padding=(self._px(18), self._px(9)))
        style.map(
            "HeaderRun.TButton",
            background=[("disabled", "#1e293b"), ("pressed", "#166534"),
                        ("active", "#15803d")],
            foreground=[("disabled", "#475569")],
            bordercolor=[("disabled", "#1e293b"), ("active", "#15803d")],
            lightcolor=[("disabled", "#1e293b"), ("active", "#15803d")],
            darkcolor=[("disabled", "#1e293b"), ("active", "#15803d")])

        style.configure(
            "HeaderStop.TButton", font=self.f_body_bold,
            foreground="#e2e8f0", background="#334155",
            bordercolor="#334155", lightcolor="#334155", darkcolor="#334155",
            borderwidth=0, focuscolor="#334155",
            padding=(self._px(16), self._px(9)))
        style.map(
            "HeaderStop.TButton",
            background=[("disabled", "#1e293b"), ("pressed", "#b91c1c"),
                        ("active", DANGER)],
            foreground=[("disabled", "#475569"), ("active", "#ffffff")],
            bordercolor=[("disabled", "#1e293b"), ("active", DANGER)],
            lightcolor=[("disabled", "#1e293b"), ("active", DANGER)],
            darkcolor=[("disabled", "#1e293b"), ("active", DANGER)])

        # 输入框 / 下拉框
        style.configure(
            "Modern.TEntry", fieldbackground=CARD, foreground=TEXT,
            insertcolor=TEXT, bordercolor="#cbd5e1", lightcolor="#cbd5e1",
            darkcolor="#cbd5e1", borderwidth=1,
            padding=(self._px(8), self._px(5)))
        style.map(
            "Modern.TEntry",
            bordercolor=[("focus", PRIMARY)],
            lightcolor=[("focus", PRIMARY)],
            darkcolor=[("focus", PRIMARY)],
            fieldbackground=[("disabled", "#f8fafc")])

        style.configure(
            "Modern.TCombobox", fieldbackground=CARD, foreground=TEXT,
            background=CARD, arrowcolor=MUTED, bordercolor="#cbd5e1",
            lightcolor="#cbd5e1", darkcolor="#cbd5e1", borderwidth=1,
            padding=(self._px(8), self._px(5)), arrowsize=self._px(14))
        style.map(
            "Modern.TCombobox",
            fieldbackground=[("readonly", CARD)],
            foreground=[("readonly", TEXT)],
            selectbackground=[("readonly", CARD)],
            selectforeground=[("readonly", TEXT)],
            bordercolor=[("focus", PRIMARY)],
            lightcolor=[("focus", PRIMARY)],
            darkcolor=[("focus", PRIMARY)],
            arrowcolor=[("active", PRIMARY)])

        # 动作列表
        style.layout("Modern.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure(
            "Modern.Treeview", background=CARD, fieldbackground=CARD,
            foreground=TEXT, font=self.f_body, rowheight=self._px(32),
            borderwidth=0)
        style.configure(
            "Modern.Treeview.Heading", background="#f8fafc", foreground=MUTED,
            font=self.f_small_bold, borderwidth=0, relief="flat",
            padding=(self._px(10), self._px(8)))
        style.map(
            "Modern.Treeview.Heading",
            background=[("active", "#eef2f7")])
        style.map(
            "Modern.Treeview",
            background=[("selected", PRIMARY_LIGHT)],
            foreground=[("selected", "#1e3a8a")])

        # 滚动条
        style.configure(
            "Modern.Vertical.TScrollbar", troughcolor=CARD,
            background="#cbd5e1", bordercolor=CARD,
            lightcolor="#cbd5e1", darkcolor="#cbd5e1",
            arrowcolor=MUTED, arrowsize=self._px(13), gripcount=0)
        style.map(
            "Modern.Vertical.TScrollbar",
            background=[("active", "#94a3b8"), ("pressed", "#64748b")])

        # 下拉列表选项外观
        self.root.option_add("*TCombobox*Listbox.font", self.f_body)
        self.root.option_add("*TCombobox*Listbox.background", CARD)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", PRIMARY)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

    def _setup_window_geometry(self):
        self.root.title("键鼠动作自动执行器")
        self.root.configure(bg=BG)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w = max(self._px(900), min(self._px(1140), sw - self._px(40)))
        h = max(self._px(640), min(self._px(780), sh - self._px(80)))
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - self._px(20))
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(min(self._px(1020), w), min(self._px(720), h))

    def _setup_icon(self):
        """用 PhotoImage 画一个简单的蓝色键盘图标。"""
        try:
            img = tk.PhotoImage(width=32, height=32)
            img.put(PRIMARY, to=(0, 0, 32, 32))
            for row in range(3):
                for col in range(5):
                    x = 5 + col * 5
                    y = 7 + row * 7
                    img.put("#ffffff", to=(x, y, x + 3, y + 3))
            img.put("#ffffff", to=(10, 27, 22, 30))
            self.root.iconphoto(True, img)
            self._icon_image = img
        except Exception:
            pass

    # ---------- 界面 ----------
    def _build_ui(self):
        self._init_fonts()
        self._setup_styles()
        self._setup_window_geometry()
        self._build_header()
        self._build_statusbar()
        self._setup_icon()

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=self._px(16),
                  pady=(self._px(12), self._px(10)))
        self._build_toolbar(body)

        main = tk.Frame(body, bg=BG)
        main.pack(fill="both", expand=True, pady=(self._px(10), 0))
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=0, minsize=self._px(384))
        main.rowconfigure(0, weight=1)
        self._build_list_card(main)
        self._build_add_card(main)

    def _make_card(self, parent):
        card = tk.Frame(parent, bg=CARD, highlightbackground=BORDER,
                        highlightthickness=1)
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=self._px(16), pady=self._px(14))
        return card, inner

    def _build_header(self):
        header = tk.Frame(self.root, bg=HEADER_BG)
        header.pack(side="top", fill="x")
        inner = tk.Frame(header, bg=HEADER_BG)
        inner.pack(fill="x", padx=self._px(20), pady=self._px(16))

        accent = tk.Frame(inner, bg="#3b82f6", width=self._px(5),
                          height=self._px(46))
        accent.pack(side="left", padx=(0, self._px(14)))
        accent.pack_propagate(False)

        titles = tk.Frame(inner, bg=HEADER_BG)
        titles.pack(side="left")
        tk.Label(titles, text="键鼠动作自动执行器", bg=HEADER_BG,
                 fg="#ffffff", font=self.f_title).pack(anchor="w")
        tk.Label(titles, text="可视化编排 · 自动最小化运行 · 文字 / 组合键 / 鼠标 / 批量导入",
                 bg=HEADER_BG, fg=HEADER_SUB, font=self.f_small).pack(
            anchor="w", pady=(self._px(3), 0))

        actions = tk.Frame(inner, bg=HEADER_BG)
        actions.pack(side="right")
        self.run_btn = ttk.Button(actions, text="▶  运行", style="HeaderRun.TButton",
                                  command=self._on_run, cursor="hand2")
        self.run_btn.pack(side="right")
        self.stop_btn = ttk.Button(actions, text="■  停止", style="HeaderStop.TButton",
                                   command=self._on_stop, state="disabled",
                                   cursor="hand2")
        self.stop_btn.pack(side="right", padx=(0, self._px(10)))

    def _build_statusbar(self):
        bar = tk.Frame(self.root, bg=CARD)
        bar.pack(side="bottom", fill="x")
        tk.Frame(bar, bg=BORDER, height=1).pack(side="top", fill="x")
        inner = tk.Frame(bar, bg=CARD)
        inner.pack(fill="x", padx=self._px(20), pady=self._px(7))
        self.status_dot = tk.Label(inner, text="●", bg=CARD, fg=SUCCESS,
                                   font=self.f_small)
        self.status_dot.pack(side="left", padx=(0, self._px(6)))
        tk.Label(inner, textvariable=self.status_var, bg=CARD, fg=TEXT,
                 font=self.f_small, anchor="w").pack(
            side="left", fill="x", expand=True)
        tk.Label(inner, text="提示：执行期间可从任务栏恢复窗口并停止",
                 bg=CARD, fg=MUTED, font=self.f_small).pack(side="right")

    def _build_toolbar(self, parent):
        card, inner = self._make_card(parent)
        card.pack(fill="x")
        tk.Label(inner, text="运行前延迟", bg=CARD, fg=MUTED,
                 font=self.f_small_bold).pack(side="left")
        self.delay_var = tk.StringVar(value="1")
        ttk.Entry(inner, textvariable=self.delay_var, width=6,
                  style="Modern.TEntry", font=self.f_body).pack(
            side="left", padx=(self._px(8), self._px(6)))
        tk.Label(inner, text="秒", bg=CARD, fg=MUTED,
                 font=self.f_small).pack(side="left")
        tk.Label(inner, text="点击“运行”后窗口自动最小化，随后开始向当前前台窗口发送操作",
                 bg=CARD, fg=MUTED, font=self.f_small).pack(side="right")

    def _build_list_card(self, parent):
        card, inner = self._make_card(parent)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, self._px(12)))

        head = tk.Frame(inner, bg=CARD)
        head.pack(fill="x")
        tk.Label(head, text="动作序列", bg=CARD, fg=TEXT,
                 font=self.f_section).pack(side="left")
        self.count_label = tk.Label(head, text="0 个动作", bg=CARD, fg=MUTED,
                                    font=self.f_small)
        self.count_label.pack(side="left", padx=(self._px(10), 0))

        ops = tk.Frame(head, bg=CARD)
        ops.pack(side="right")
        self.up_btn = ttk.Button(ops, text="↑ 上移", style="Secondary.TButton",
                                 command=lambda: self._on_move(-1), cursor="hand2")
        self.up_btn.pack(side="left", padx=(0, self._px(6)))
        self.down_btn = ttk.Button(ops, text="↓ 下移", style="Secondary.TButton",
                                   command=lambda: self._on_move(1), cursor="hand2")
        self.down_btn.pack(side="left", padx=(0, self._px(6)))
        self.del_btn = ttk.Button(ops, text="删除选中", style="Secondary.TButton",
                                  command=self._on_delete, cursor="hand2")
        self.del_btn.pack(side="left", padx=(0, self._px(6)))
        self.clear_btn = ttk.Button(ops, text="清空全部", style="Danger.TButton",
                                    command=self._on_clear, cursor="hand2")
        self.clear_btn.pack(side="left")

        holder = tk.Frame(inner, bg=CARD)
        holder.pack(fill="both", expand=True, pady=(self._px(12), 0))

        columns = ("no", "action", "params")
        self.tree = ttk.Treeview(holder, columns=columns, show="headings",
                                 selectmode="browse", height=12,
                                 style="Modern.Treeview")
        self.tree.heading("no", text="#")
        self.tree.heading("action", text="动作")
        self.tree.heading("params", text="参数")
        measure_font = tkfont.Font(root=self.root, font=self.f_body)
        action_width = max(measure_font.measure(label)
                           for _aid, label, _fields in ACTION_SPECS)
        self.tree.column("no", width=self._px(44), anchor="center",
                         stretch=False)
        self.tree.column("action", width=action_width + self._px(28),
                         anchor="w", stretch=False)
        self.tree.column("params", width=self._px(360), anchor="w")

        vsb = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview,
                            style="Modern.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="left", fill="y", padx=(self._px(4), 0))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update_op_state())

        self.empty_label = tk.Label(
            holder, text="还没有动作\n在右侧选择类型并添加第一个动作  →",
            bg=CARD, fg="#94a3b8", font=self.f_body, justify="center")

    def _build_add_card(self, parent):
        card, inner = self._make_card(parent)
        card.grid(row=0, column=1, sticky="nsew")

        tk.Label(inner, text="添加动作", bg=CARD, fg=TEXT,
                 font=self.f_section).pack(anchor="w")
        tk.Label(inner, text="选择动作类型并填写参数", bg=CARD, fg=MUTED,
                 font=self.f_small).pack(anchor="w",
                                         pady=(self._px(2), self._px(10)))
        tk.Label(inner, text="动作类型", bg=CARD, fg="#475569",
                 font=self.f_small_bold).pack(anchor="w")

        self.type_var = tk.StringVar(value="输入文本")
        self.type_combo = ttk.Combobox(
            inner, textvariable=self.type_var, state="readonly",
            values=[label for _, label, _ in ACTION_SPECS],
            style="Modern.TCombobox", font=self.f_body)
        self.type_combo.pack(fill="x",
                             pady=(self._px(4), self._px(4)))
        self.type_combo.bind("<<ComboboxSelected>>", self._on_type_changed)

        self.type_desc = tk.Label(inner, text="", bg=CARD, fg=MUTED,
                                  font=self.f_small, justify="left",
                                  anchor="w", wraplength=self._px(320))
        self.type_desc.pack(fill="x", pady=(0, self._px(8)))
        tk.Frame(inner, bg="#eef2f7", height=1).pack(
            fill="x", pady=(0, self._px(10)))

        self.param_frame = tk.Frame(inner, bg=CARD)
        self.param_frame.pack(fill="x")

        self.add_btn = ttk.Button(inner, text="＋ 添加动作",
                                  style="Primary.TButton",
                                  command=self._on_add, cursor="hand2")
        self.add_btn.pack(side="bottom", fill="x", pady=(self._px(10), 0))

    # ---------- 表单 ----------
    def _on_type_changed(self, event=None):
        """切换动作类型后，重建参数输入框。"""
        aid = self.label_to_id[self.type_var.get()]
        fields = self.spec_by_id[aid]
        if hasattr(self, "type_desc"):
            self.type_desc.config(text=ACTION_DESCRIPTIONS.get(aid, ""))
        for w in self.param_frame.winfo_children():
            w.destroy()
        self.param_vars = {}
        self.text_widgets = {}

        self.param_frame.columnconfigure(0, weight=1, uniform="field")
        self.param_frame.columnconfigure(1, weight=1, uniform="field")
        row = col = 0
        for key, label, default, typ in fields:
            full = (typ in ("multiline", "file")
                    or (aid == "press_key" and key == "key"))
            if full and col != 0:
                row += 1
                col = 0

            cell = tk.Frame(self.param_frame, bg=CARD)
            if full:
                cell.grid(row=row, column=0, columnspan=2, sticky="we",
                          pady=(0, self._px(8)))
            else:
                cell.grid(row=row, column=col, sticky="we",
                          padx=(0, self._px(8) if col == 0 else 0),
                          pady=(0, self._px(8)))

            tk.Label(cell, text=label, bg=CARD, fg="#475569",
                     font=self.f_small_bold, anchor="w").pack(
                fill="x", anchor="w", padx=1, pady=(0, self._px(3)))
            if typ == "multiline":
                wrap = tk.Frame(cell, bg=CARD,
                                highlightbackground="#cbd5e1",
                                highlightthickness=1, highlightcolor=PRIMARY)
                txt = tk.Text(wrap, height=4, wrap="word", font=self.f_body,
                              bg=CARD, fg=TEXT, relief="flat", bd=0,
                              insertbackground=TEXT, padx=self._px(8),
                              pady=self._px(6), undo=True)
                txt.pack(fill="both", expand=True)
                txt.insert("1.0", default)
                txt.bind("<FocusIn>",
                         lambda e, f=wrap: f.configure(highlightbackground=PRIMARY))
                txt.bind("<FocusOut>",
                         lambda e, f=wrap: f.configure(highlightbackground="#cbd5e1"))
                wrap.pack(fill="x")
                self.text_widgets[key] = txt
            elif typ == "file":
                holder = tk.Frame(cell, bg=CARD)
                holder.pack(fill="x")
                holder.columnconfigure(0, weight=1)
                var = tk.StringVar(value=default)
                ttk.Entry(holder, textvariable=var, style="Modern.TEntry",
                          font=self.f_body).grid(row=0, column=0, sticky="we")
                ttk.Button(holder, text="浏览…", style="Secondary.TButton",
                           command=lambda k=key: self._browse_file(k),
                           cursor="hand2").grid(row=0, column=1, sticky="e",
                                                padx=(self._px(6), 0))
                self.param_vars[key] = var
            elif aid == "press_key" and key == "key":
                holder = tk.Frame(cell, bg=CARD)
                holder.pack(fill="x")
                holder.columnconfigure(0, weight=1)
                var = tk.StringVar(value=default)
                ttk.Entry(holder, textvariable=var, style="Modern.TEntry",
                          font=self.f_body).grid(row=0, column=0, sticky="we")
                ttk.Button(holder, text="⌨ 键盘选择", style="Secondary.TButton",
                           command=lambda v=var: self._open_keyboard_dialog(v),
                           cursor="hand2").grid(row=0, column=1, sticky="e",
                                                padx=(self._px(6), 0))
                self.param_vars[key] = var
            else:
                var = tk.StringVar(value=default)
                ttk.Entry(cell, textvariable=var, style="Modern.TEntry",
                          font=self.f_body).pack(fill="x")
                self.param_vars[key] = var
            if full:
                row += 1
                col = 0
            else:
                col += 1
                if col == 2:
                    col = 0
                    row += 1

        if aid in MOUSE_PICK_ACTIONS:
            next_row = row + (1 if col != 0 else 0)
            ttk.Button(
                self.param_frame, text="📍 直接获取坐标",
                style="Secondary.TButton",
                command=lambda a=aid: self._pick_and_fill(a),
                cursor="hand2",
            ).grid(row=next_row, column=0, columnspan=2, sticky="we",
                   pady=(self._px(2), self._px(4)))

    def _browse_file(self, key):
        path = filedialog.askopenfilename(
            parent=self.root, title="选择数据文件（记事本 txt）",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if path and key in self.param_vars:
            self.param_vars[key].set(path)

    def _virtual_screen_bounds(self):
        """返回所有显示器组成的虚拟屏幕 (x, y, 宽, 高)。"""
        try:
            user32 = ctypes.windll.user32
            x = int(user32.GetSystemMetrics(76))
            y = int(user32.GetSystemMetrics(77))
            w = int(user32.GetSystemMetrics(78))
            h = int(user32.GetSystemMetrics(79))
            if w > 0 and h > 0:
                return x, y, w, h
        except Exception:
            pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _open_keyboard_dialog(self, key_var):
        """打开虚拟键盘，点击键帽即可把键名写入 key_var。"""
        top = tk.Toplevel(self.root)
        top.withdraw()
        top.title("虚拟键盘 - 选择按键")
        top.configure(bg=BG)
        top.resizable(False, False)
        try:
            top.transient(self.root)
        except tk.TclError:
            pass

        outer = tk.Frame(top, bg=BG)
        outer.pack(fill="both", expand=True, padx=self._px(14), pady=self._px(12))
        tk.Label(outer, text="虚拟键盘", bg=BG, fg=TEXT,
                 font=self.f_section).pack(anchor="w")
        tk.Label(outer, text="点击键帽即可把键名填入“键名”输入框。",
                 bg=BG, fg=MUTED, font=self.f_small).pack(
            anchor="w", pady=(self._px(2), self._px(10)))

        card = tk.Frame(outer, bg=CARD, highlightbackground=BORDER,
                        highlightthickness=1)
        card.pack(fill="both", expand=True)
        keys_frame = tk.Frame(card, bg=CARD)
        keys_frame.pack(padx=self._px(10), pady=self._px(10))

        def close():
            try:
                top.grab_release()
            except tk.TclError:
                pass
            try:
                top.destroy()
            except tk.TclError:
                pass

        def choose(value):
            key_var.set(value)
            close()

        special_width = {
            "Space": 20, "Backspace": 11, "Enter": 8,
            "Caps": 7, "Shift": 8, "Tab": 6,
        }
        for row in KEYBOARD_ROWS:
            row_frame = tk.Frame(keys_frame, bg=CARD)
            row_frame.pack(pady=self._px(3))
            for label, value in row:
                width = special_width.get(label, max(4, len(label) + 2))
                ttk.Button(
                    row_frame, text=label, style="Key.TButton", width=width,
                    takefocus=False, cursor="hand2",
                    command=lambda v=value: choose(v),
                ).pack(side="left", padx=self._px(2))

        footer = tk.Frame(outer, bg=BG)
        footer.pack(fill="x", pady=(self._px(10), 0))
        tk.Label(footer, text=f"当前键名：{key_var.get() or '（空）'}",
                 bg=BG, fg=MUTED, font=self.f_small).pack(side="left")
        ttk.Button(footer, text="取消", style="Secondary.TButton",
                   command=close, cursor="hand2").pack(side="right")

        top.protocol("WM_DELETE_WINDOW", close)
        top.bind("<Escape>", lambda _e: close())
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
        rw, rh = self.root.winfo_width(), self.root.winfo_height()
        x = max(0, min(rx + (rw - w) // 2, sw - w))
        y = max(0, min(ry + (rh - h) // 2, sh - h))
        top.geometry(f"+{x}+{y}")
        top.deiconify()
        top.lift()
        top.focus_force()
        try:
            top.grab_set()
        except tk.TclError:
            pass
        self.root.wait_window(top)
        try:
            self.root.lift()
            self.root.focus_force()
        except tk.TclError:
            pass

    def _pick_and_fill(self, aid):
        """全屏拾取坐标并把结果填进当前动作的参数输入框。"""
        spec = MOUSE_PICK_ACTIONS.get(aid)
        if spec is None:
            return
        need, hint = spec
        labels = ["起点", "终点"] if need == 2 else ["坐标点"]
        picker = CoordinatePicker(self, need=need, point_labels=labels, hint=hint)
        try:
            points = picker.pick()
        finally:
            try:
                self.root.lift()
                self.root.focus_force()
            except tk.TclError:
                pass
        if not points:
            self._set_status("已取消获取坐标", "warn")
            return
        try:
            if aid in ("move_to", "click", "scroll"):
                x, y = points[0]
                self.param_vars["x"].set(str(x))
                self.param_vars["y"].set(str(y))
                msg = f"已获取坐标 ({x}, {y})"
            elif aid == "move_rel":
                (x1, y1), (x2, y2) = points[0], points[1]
                dx, dy = x2 - x1, y2 - y1
                self.param_vars["dx"].set(str(dx))
                self.param_vars["dy"].set(str(dy))
                msg = (f"已获取位移 ΔX={dx}, ΔY={dy}"
                       f"（起点 {x1}, {y1} → 终点 {x2}, {y2}）")
            elif aid == "drag":
                (x1, y1), (x2, y2) = points[0], points[1]
                for k, v in (("from_x", x1), ("from_y", y1),
                             ("to_x", x2), ("to_y", y2)):
                    self.param_vars[k].set(str(v))
                msg = f"已获取起点 ({x1}, {y1}) 和终点 ({x2}, {y2})"
            else:
                return
        except (KeyError, IndexError):
            return
        self._set_status(msg, "ready")

    @staticmethod
    def _parse(typ, raw, label):
        raw = raw.strip()
        if typ is str:
            if raw == "":
                raise ValueError(f"“{label}”不能为空")
            return raw
        if typ == "opt_float":
            if raw == "":
                return None
            try:
                return float(raw)
            except ValueError:
                raise ValueError(f"“{label}”必须是数字，或留空") from None
        try:
            if typ is int:
                return int(raw)
            return float(raw)
        except ValueError:
            raise ValueError(f"“{label}”必须是数字") from None

    def _collect_action(self):
        aid = self.label_to_id[self.type_var.get()]
        params = {}
        for key, label, _default, typ in self.spec_by_id[aid]:
            if typ == "multiline":
                raw = self.text_widgets[key].get("1.0", "end-1c")
            else:
                raw = self.param_vars[key].get()
            if aid == "batch_type" and key == "data":
                items = raw.split()
                if not items:
                    raise ValueError("“数据”不能为空，请用空格或换行分隔多个数据")
                params["items"] = items
            elif aid == "batch_file" and key == "path":
                path = raw.strip()
                if not path:
                    raise ValueError("请先选择数据文件（记事本 txt）")
                if not os.path.isfile(path):
                    raise ValueError(f"找不到数据文件：{path}")
                try:
                    content = _read_text_file(path)
                except OSError as exc:
                    raise ValueError(f"读取数据文件失败：{exc}") from None
                items = content.split()
                if not items:
                    raise ValueError("数据文件中没有可用数据（请用空格或换行分隔）")
                params["items"] = items
                params["source"] = path
            else:
                params[key] = self._parse(typ, raw, label)
        if aid == "hotkey":
            keys = [k.strip() for k in params["keys"].replace("+", ",").split(",") if k.strip()]
            if not keys:
                raise ValueError("组合键不能为空")
            params["keys"] = keys
        if aid in ("batch_type", "batch_file") and params.get("tab_last") not in (0, 1):
            raise ValueError("“最后一项后按Tab”只能是 0 或 1")
        return {"action": aid, "params": params}

    def _on_add(self):
        try:
            act = self._collect_action()
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc), parent=self.root)
            return
        self.actions.append(act)
        self._refresh_tree(select_index=len(self.actions) - 1)
        self._set_status(
            f"已添加“{self.id_to_label[act['action']]}”，共 {len(self.actions)} 个动作",
            "ready")

    # ---------- 状态与列表 ----------
    def _set_status(self, text, kind="ready"):
        self.status_var.set(text)
        colors = {"ready": SUCCESS, "running": PRIMARY, "warn": WARNING,
                  "done": SUCCESS, "error": DANGER}
        if hasattr(self, "status_dot"):
            self.status_dot.config(fg=colors.get(kind, SUCCESS))

    def _update_op_state(self):
        if not hasattr(self, "up_btn"):
            return
        idx = self._selected_index()
        n = len(self.actions)
        self.up_btn.config(
            state="normal" if idx is not None and idx > 0 else "disabled")
        self.down_btn.config(
            state="normal" if idx is not None and idx < n - 1 else "disabled")
        self.del_btn.config(state="normal" if idx is not None else "disabled")
        self.clear_btn.config(state="normal" if n else "disabled")

    def _refresh_tree(self, select_index=None):
        self.tree.delete(*self.tree.get_children())
        for i, act in enumerate(self.actions):
            self.tree.insert(
                "", "end", iid=str(i),
                values=(i + 1, self.id_to_label[act["action"]],
                        _make_summary(act["action"], act["params"])))
        if hasattr(self, "count_label"):
            self.count_label.config(text=f"{len(self.actions)} 个动作")
        if hasattr(self, "empty_label"):
            if self.actions:
                self.empty_label.place_forget()
            else:
                self.empty_label.place(relx=0.5, rely=0.55, anchor="center")
        if select_index is not None and 0 <= select_index < len(self.actions):
            iid = str(select_index)
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)
        self._update_op_state()

    def _selected_index(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _on_move(self, delta):
        idx = self._selected_index()
        if idx is None:
            return
        j = idx + delta
        if not (0 <= j < len(self.actions)):
            return
        self.actions[idx], self.actions[j] = self.actions[j], self.actions[idx]
        self._refresh_tree(select_index=j)

    def _on_delete(self):
        idx = self._selected_index()
        if idx is None:
            return
        del self.actions[idx]
        self._refresh_tree(select_index=min(idx, len(self.actions) - 1) if self.actions else None)

    def _on_clear(self):
        if not self.actions:
            return
        if messagebox.askyesno("清空", "确定要清空所有动作吗？", parent=self.root):
            self.actions.clear()
            self._refresh_tree()

    # ---------- 运行控制 ----------
    def _on_run(self):
        if self.running:
            return
        if not self.actions:
            messagebox.showwarning("提示", "请先添加至少一个动作。", parent=self.root)
            return
        try:
            delay = float(self.delay_var.get().strip())
        except ValueError:
            messagebox.showerror("参数错误", "运行前延迟必须是数字。", parent=self.root)
            return
        if delay < 0:
            messagebox.showerror("参数错误", "运行前延迟不能为负数。", parent=self.root)
            return

        self.running = True
        self.stop_event.clear()
        self.run_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self._set_status("窗口即将最小化，准备执行……", "running")
        self.root.update_idletasks()
        self.root.iconify()
        self._after_id = self.root.after(int(delay * 1000), self._launch_worker)

    def _launch_worker(self):
        self._after_id = None
        if not self.running:
            return
        # 备份一份，避免执行期间列表被改动
        actions = [{"action": a["action"], "params": dict(a["params"])}
                   for a in self.actions]
        self.result_queue = Queue()
        threading.Thread(target=self._work, args=(actions,), daemon=True).start()
        self.root.after(100, self._poll)

    def _poll(self):
        if not self.running:
            return
        try:
            result = self.result_queue.get_nowait()
        except Empty:
            self.root.after(100, self._poll)
            return
        self._finish(result)

    def _work(self, actions):
        done = 0
        idx = 0
        try:
            for idx, act in enumerate(actions, 1):
                if self.stop_event.is_set():
                    self.result_queue.put(("stopped", done))
                    return
                self._execute_one(act)
                if self.stop_event.is_set():
                    self.result_queue.put(("stopped", done))
                    return
                done = idx
            self.result_queue.put(("ok", done))
        except Exception as exc:
            self.result_queue.put(
                ("error", idx, f"第 {idx} 个动作执行失败：\n{exc}"))

    def _execute_one(self, act):
        aid = act["action"]
        p = act["params"]
        if aid == "wait":
            self._sleep_stop(p["seconds"])
        elif aid == "type_text":
            type_text(p["text"], interval=p["interval"])
        elif aid in ("batch_type", "batch_file"):
            items = p["items"]
            for i, item in enumerate(items):
                if self.stop_event.is_set():
                    return
                type_text(item, interval=p["interval"])
                if i + 1 < len(items):
                    if self.stop_event.is_set():
                        return
                    press_key("tab")
                elif p["tab_last"]:
                    press_key("tab")
        elif aid == "press_key":
            press_key(p["key"], presses=p["presses"], interval=p["interval"])
        elif aid == "hotkey":
            hotkey(*p["keys"])
        elif aid == "move_to":
            move_to(p["x"], p["y"], duration=p["duration"])
        elif aid == "move_rel":
            move_rel(p["dx"], p["dy"], duration=p["duration"])
        elif aid == "click":
            click(button=p["button"], clicks=p["clicks"], x=p["x"], y=p["y"])
        elif aid == "drag":
            drag(p["from_x"], p["from_y"], p["to_x"], p["to_y"],
                 duration=p["duration"])
        elif aid == "scroll":
            if p.get("x") is not None or p.get("y") is not None:
                cx, cy = get_position()
                move_to(cx if p.get("x") is None else p["x"],
                        cy if p.get("y") is None else p["y"], duration=0.0)
            scroll(p["clicks"])
        else:
            raise ValueError(f"未知动作: {aid}")

    def _sleep_stop(self, seconds):
        """可被“停止”打断的等待。"""
        end = time.time() + max(0.0, float(seconds))
        while True:
            if self.stop_event.is_set():
                return
            remaining = end - time.time()
            if remaining <= 0:
                return
            time.sleep(min(0.05, remaining))

    def _on_stop(self):
        if not self.running:
            return
        self.stop_event.set()
        if self._after_id is not None:
            # 还在运行前延迟阶段：直接取消
            self.root.after_cancel(self._after_id)
            self._after_id = None
            self._finish(("stopped", 0))
        else:
            self._set_status("正在停止，当前动作结束后中断……", "warn")

    def _finish(self, result):
        self.running = False
        self.run_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
        except tk.TclError:
            return
        kind = result[0]
        if kind == "ok":
            self._set_status(f"完成 {result[1]} 个动作", "done")
            messagebox.showinfo("完成", f"已执行完 {result[1]} 个动作。", parent=self.root)
        elif kind == "stopped":
            self._set_status(f"已停止（完成 {result[1]} 个动作）", "warn")
            messagebox.showinfo("已停止", f"已停止，共完成 {result[1]} 个动作。", parent=self.root)
        else:
            self._set_status("执行出错", "error")
            messagebox.showerror("执行出错", result[2], parent=self.root)

    def _on_close(self):
        if self.running:
            if not messagebox.askyesno("退出", "动作还在执行，确定要退出吗？", parent=self.root):
                return
        self.stop_event.set()
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
        self.root.destroy()


def main():
    root = tk.Tk()
    app = App(root)
    root.protocol("WM_DELETE_WINDOW", app._on_close)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # 通过 pythonw 启动时没有控制台，弹窗提示启动失败
        import traceback
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("启动失败", f"{exc}\n\n{traceback.format_exc()}")
            r.destroy()
        except Exception:
            pass
        sys.exit(1)
