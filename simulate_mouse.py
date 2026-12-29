#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用 Windows 自带 API 模拟鼠标移动、点击、拖拽和滚轮（无需安装第三方库）。

用法示例：
    move_to(500, 300, duration=0.4)      # 平滑移动到屏幕坐标 (500, 300)
    move_to(500, 300, duration=0)        # 瞬间移动
    move_rel(100, -50, duration=0.3)     # 相对当前位置移动
    click()                              # 左键点一下（当前位置）
    click(x=500, y=300)                  # 先移过去再左键点击
    click(button="right")                # 右键点击
    click(clicks=2)                      # 双击
    drag(100, 100, 400, 300, duration=0.6)   # 按住左键从 (100,100) 拖到 (400,300)
    scroll(2)                            # 向上滚 2 格
    scroll(-3)                           # 向下滚 3 格
    get_position()                       # 读取当前鼠标坐标

直接运行 `python simulate_mouse.py` 会在倒计时后让鼠标沿一个圆圈平滑移动一圈，
不会执行任何点击，请在这 2 秒内把鼠标放在你方便观察的位置。

注意：
  * 移动通过 SetCursorPos 完成，坐标是屏幕像素坐标（已开启 DPI 感知）。
  * 点击/滚轮通过 SendInput 发送到当前光标位置所在的窗口，需前台窗口可接收。
  * 普通权限进程无法向管理员（提权）窗口注入输入。
  * 少数全屏游戏会屏蔽 SetCursorPos，此时移动可能无效（可改用 SendInput 相对移动）。
"""

import ctypes
import math
import sys
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000

WHEEL_DELTA = 120


def _enable_dpi_awareness():
    """让坐标与物理像素一致（高 DPI 缩放下不发虚）。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


_enable_dpi_awareness()


# ---------- Win32 结构体 ----------
class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


INPUT_MOUSE = 0
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
user32.GetCursorPos.restype = wintypes.BOOL


# ---------- 内部工具 ----------
def _mouse_input(dx=0, dy=0, data=0, flags=0):
    return INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(dx=dx, dy=dy, mouseData=data, dwFlags=flags, time=0, dwExtraInfo=None),
    )


def _send(*events):
    arr = (INPUT * len(events))(*events)
    sent = user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))
    if sent != len(events):
        raise ctypes.WinError(ctypes.get_last_error())


def _ease(t):
    """缓入缓出（ease-in-out cubic），0 ≤ t ≤ 1。"""
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


BUTTON_FLAGS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


# ---------- 对外接口 ----------
def get_position():
    """返回当前鼠标位置 (x, y)。"""
    pt = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(pt)):
        raise ctypes.WinError(ctypes.get_last_error())
    return pt.x, pt.y


def set_position(x, y):
    """瞬间把鼠标移到 (x, y)，不做平滑处理。"""
    if not user32.SetCursorPos(int(round(x)), int(round(y))):
        raise ctypes.WinError(ctypes.get_last_error())


def move_to(x, y, duration=0.3, steps=None):
    """
    把鼠标从当前位置平滑移动到屏幕坐标 (x, y)。
    duration 为移动耗时（秒），设为 0 则瞬间到达；
    steps 为中间位置数量，默认按 120 次/秒自动计算。
    """
    x0, y0 = get_position()
    if duration <= 0 or (x0 == x and y0 == y):
        set_position(x, y)
        return
    if steps is None:
        steps = max(10, int(duration * 120))
    t0 = time.perf_counter()
    for i in range(1, steps + 1):
        t = i / steps
        e = _ease(t)
        set_position(x0 + (x - x0) * e, y0 + (y - y0) * e)
        wait = t0 + duration * t - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
    set_position(x, y)


def move_rel(dx, dy, duration=0.3):
    """相对当前位置移动 (dx, dy) 像素。"""
    x0, y0 = get_position()
    move_to(x0 + dx, y0 + dy, duration=duration)


def click(button="left", clicks=1, interval=0.05,
          x=None, y=None, move_duration=0.2):
    """
    单击 / 双击 / 多击。
    button: "left" | "right" | "middle"；clicks: 点击次数；
    interval: 两次点击之间的间隔（秒）；x、y 不为 None 时先移动到该坐标。
    """
    if x is not None or y is not None:
        cx, cy = get_position()
        move_to(cx if x is None else x, cy if y is None else y, duration=move_duration)
    down, up = BUTTON_FLAGS[button]
    for i in range(clicks):
        _send(_mouse_input(flags=down))
        time.sleep(0.02)
        _send(_mouse_input(flags=up))
        if i + 1 < clicks:
            time.sleep(interval)


def drag(from_x, from_y, to_x, to_y, duration=0.5, button="left", steps=None):
    """
    按住鼠标按键从 (from_x, from_y) 拖到 (to_x, to_y)。
    duration 为拖拽耗时（秒）。
    """
    down, up = BUTTON_FLAGS[button]
    move_to(from_x, from_y, duration=0.0)
    time.sleep(0.05)
    _send(_mouse_input(flags=down))
    time.sleep(0.05)
    try:
        if steps is None:
            steps = max(10, int(duration * 120))
        t0 = time.perf_counter()
        for i in range(1, steps + 1):
            t = i / steps
            e = _ease(t)
            set_position(from_x + (to_x - from_x) * e, from_y + (to_y - from_y) * e)
            wait = t0 + duration * t - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        set_position(to_x, to_y)
        time.sleep(0.05)
    finally:
        _send(_mouse_input(flags=up))


def scroll(clicks, horizontal=False, interval=0.02):
    """
    滚动滚轮：clicks 为正向上/右滚，为负向下/左滚，每个单位是 1 格（120）。
    horizontal=True 时使用水平滚轮。
    """
    flag = MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL
    step = 1 if clicks > 0 else -1
    for _ in range(abs(int(clicks))):
        data = (step * WHEEL_DELTA) & 0xFFFFFFFF
        _send(_mouse_input(data=data, flags=flag))
        if interval:
            time.sleep(interval)


# ---------- 演示 ----------
def demo(delay=2):
    print(f"{delay} 秒后开始演示鼠标移动（不会点击），请把鼠标放好……")
    time.sleep(delay)
    cx, cy = get_position()
    radius = 100
    for i in range(33):
        ang = 2 * math.pi * i / 32
        move_to(cx + radius * math.cos(ang), cy + radius * math.sin(ang), duration=0.08)
    move_to(cx, cy, duration=0.3)
    print("演示结束。")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    demo()
