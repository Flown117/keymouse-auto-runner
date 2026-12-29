#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
用 Windows 自带的 SendInput API 模拟键盘输入（无需安装第三方库）。

用法示例：
    type_text("Hello, 世界！")          # 逐字符输入（支持中文 / emoji）
    press_key("enter")                 # 按一下回车
    press_key("a", presses=3)          # 连按 3 次 a
    hotkey("ctrl", "v")                # 快捷键：Ctrl + V
    hotkey("ctrl", "shift", "s")       # Ctrl + Shift + S

直接运行 `python simulate_keyboard.py` 会启动 3 秒倒计时演示，
请在这 3 秒内切换到记事本等目标窗口并放好光标。

注意：
  * 输入会发往当前前台窗口，所以必须先让目标窗口获得焦点。
  * 普通权限程序无法向管理员（提权）窗口注入输入，需要以相同权限运行。
"""

import ctypes
import sys
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_EXTENDEDKEY = 0x0001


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


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT


# ---------- 虚拟键码表 ----------
VK = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D,
    "shift": 0x10, "ctrl": 0x11, "alt": 0x12,
    "pause": 0x13, "capslock": 0x14, "esc": 0x1B, "space": 0x20,
    "pageup": 0x21, "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "printscreen": 0x2C, "insert": 0x2D, "delete": 0x2E,
    "win": 0x5B, "menu": 0x5D,
    "numlock": 0x90, "scrolllock": 0x91,
    "num*": 0x6A, "num+": 0x6B, "num-": 0x6D, "num/": 0x6F, "num.": 0x6E,
    "num0": 0x60, "num1": 0x61, "num2": 0x62, "num3": 0x63, "num4": 0x64,
    "num5": 0x65, "num6": 0x66, "num7": 0x67, "num8": 0x68, "num9": 0x69,
    # 支持 "ctrl+a" 这种字符串写法时用到的别名
    "control": 0x11, "escape": 0x1B, "return": 0x0D, "del": 0x2E,
    "ins": 0x2D, "pgup": 0x21, "pgdn": 0x22,
    # 主键盘区的符号键（美式键盘布局）
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD,
    "\\": 0xDC, ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE,
    "/": 0xBF,
}
VK.update({str(d): 0x30 + d for d in range(10)})
VK.update({chr(ord("a") + i): 0x41 + i for i in range(26)})
VK.update({f"f{i}": 0x70 + i - 1 for i in range(1, 13)})

# 方向键、编辑键等是“扩展键”，需要额外加 KEYEVENTF_EXTENDEDKEY
EXTENDED_KEYS = {
    "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
    "insert", "delete", "del", "ins", "pgup", "pgdn",
    "win", "menu", "printscreen", "numlock",
    "num*", "num+", "num-", "num/", "num.", "num0", "num1", "num2", "num3",
    "num4", "num5", "num6", "num7", "num8", "num9",
}


# ---------- 内部工具 ----------
def _key_input(vk=0, scan=0, flags=0):
    return INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None),
    )


def _send(*inputs):
    """把一组键盘事件一次性交给 SendInput；发送失败时抛 OSError。"""
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise ctypes.WinError(ctypes.get_last_error())


def _resolve_vk(name):
    key = name.lower().strip()
    if key in VK:
        return key, VK[key]
    if len(key) == 1:
        ch = key.upper()
        if "A" <= ch <= "Z" or "0" <= ch <= "9":
            return key, ord(ch)
    raise ValueError(f"不认识的按键名: {name!r}")


def _vk_event(name, key_up):
    key, vk = _resolve_vk(name)
    scan = user32.MapVirtualKeyW(vk, 0)  # 0 = MAPVK_VK_TO_VSC
    flags = KEYEVENTF_KEYUP if key_up else 0
    if key in EXTENDED_KEYS:
        flags |= KEYEVENTF_EXTENDEDKEY
    return _key_input(vk=vk, scan=scan, flags=flags)


# ---------- 对外接口 ----------
def type_text(text, interval=0.005):
    """
    逐字输入一段文本，支持中文、emoji 等任意 Unicode 字符。
    interval 是每个字符之间的间隔（秒），设为 0 则尽量快。
    """
    for ch in text:
        if ch == "\r":
            continue
        if ch == "\n":
            press_key("enter")
        elif ch == "\t":
            press_key("tab")
        else:
            # 每个字符按 UTF-16 码元发送，代理对（emoji）也能正确输入
            data = ch.encode("utf-16-le")
            for i in range(0, len(data), 2):
                code = int.from_bytes(data[i:i + 2], "little")
                _send(
                    _key_input(scan=code, flags=KEYEVENTF_UNICODE),
                    _key_input(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP),
                )
        if interval:
            time.sleep(interval)


def press_key(name, presses=1, interval=0.0):
    """
    按下并抬起一个键，例如 press_key("enter")、press_key("f5", presses=2)。
    可用的键名见 VK 表：a-z、0-9、f1-f12、enter、tab、esc、space、
    backspace、delete、方向键、home/end、pageup/pagedown、ctrl/shift/alt/win 等。
    """
    for _ in range(presses):
        _send(_vk_event(name, False), _vk_event(name, True))
        if interval:
            time.sleep(interval)


def hotkey(*keys):
    """
    模拟组合键：依次按下所有键，再逆序抬起。
    例：hotkey("ctrl", "v")、hotkey("ctrl", "shift", "s")、hotkey("alt", "tab")。
    """
    if not keys:
        return
    downs = [_vk_event(k, False) for k in keys]
    ups = [_vk_event(k, True) for k in reversed(keys)]
    _send(*downs)
    time.sleep(0.02)
    _send(*ups)


# ---------- 演示 ----------
def demo(delay=3):
    print(f"{delay} 秒后开始模拟输入，请切换到记事本等目标窗口并放好光标……")
    time.sleep(delay)

    type_text("Hello, 世界！这是用 Windows SendInput 模拟敲出来的。", interval=0.02)
    press_key("enter")
    time.sleep(0.3)

    type_text("下面演示快捷键：先选中一行再复制粘贴。", interval=0.02)
    press_key("enter")
    time.sleep(0.3)

    type_text("AAA-BBB-CCC")
    hotkey("shift", "home")       # 选中刚才这一行
    hotkey("ctrl", "c")           # 复制
    press_key("end")
    press_key("enter")
    hotkey("ctrl", "v")           # 粘贴
    press_key("enter")
    time.sleep(0.3)

    type_text("演示结束，按 Ctrl+Z 可以撤销。")
    print("完毕。")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    demo()
