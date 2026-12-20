# -*- coding: utf-8 -*-
"""
OWHeroMusic 核心模块
====================

把《守望先锋》里"当前使用的英雄"和"本地音乐"关联起来：

  * 音乐文件按英雄名字命名（music/源氏.mp3 / music/Genji.mp3 / music/源氏/xxx.mp3），
    想换歌只需要改文件名，程序不用动。
  * 英雄来源有两条路：
      1) 自动识别：截取屏幕上一小块区域（默认取左上角英雄头像），
         与 templates/<英雄id>.png 做归一化互相关模板匹配；
      2) 手动选择：界面上点、或按全局热键切换。
  * 播放使用 Windows 自带的 MCI（零第三方依赖），失败时回退到系统默认播放器。

本文件不依赖 tkinter，可单独导入做测试。依赖 numpy（仅自动识别需要）。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import re
import struct
import subprocess
import threading
import time
import unicodedata
import uuid
import zlib
from pathlib import Path

try:
    import numpy as np
except Exception:  # pragma: no cover - numpy 缺失时只影响自动识别
    np = None

# --------------------------------------------------------------------------
# 路径
# --------------------------------------------------------------------------
APP_DIR = Path(__file__).resolve().parent
MUSIC_DIR = APP_DIR / "music"
TEMPLATE_DIR = APP_DIR / "templates"
CONFIG_PATH = APP_DIR / "config.json"

AUDIO_EXTS = {".mp3", ".wav", ".wma", ".m4a", ".ogg", ".flac", ".aac", ".opus", ".ape"}
OW_PROCESS_NAMES = {"overwatch.exe", "overwatch launcher.exe"}

# --------------------------------------------------------------------------
# 日志
# --------------------------------------------------------------------------
_LOG_HANDLERS = []
_LOG_LOCK = threading.Lock()


def add_log_handler(fn):
    """注册日志回调 fn(text)。"""
    with _LOG_LOCK:
        _LOG_HANDLERS.append(fn)


def log(msg: str):
    text = f"[{time.strftime('%H:%M:%S')}] {msg}"
    with _LOG_LOCK:
        handlers = list(_LOG_HANDLERS)
    if not handlers:
        # pythonw 下 sys.stdout 是 None，直接 print 会抛异常
        try:
            print(text)
        except Exception:
            pass
        return
    for fn in handlers:
        try:
            fn(text)
        except Exception:
            pass


# --------------------------------------------------------------------------
# 英雄表
#   (内部id, 中文名, 英文名, 定位)
#   id 用于模板文件名和内部索引；中文/英文名用于匹配音乐文件名。
#   新英雄直接在下面加一行即可（界面上也能看到）。
# --------------------------------------------------------------------------
HERO_ROWS = [
    # ---------------- 重装 ----------------
    ("dva",          "D.Va",      "D.Va",          "重装"),
    ("doomfist",     "末日铁拳",  "Doomfist",      "重装"),
    ("hazard",       "哈扎德",    "Hazard",        "重装"),
    ("junkerqueen",  "容克女王",  "Junker Queen",  "重装"),
    ("mauga",        "毛加",      "Mauga",         "重装"),
    ("orisa",        "奥丽莎",    "Orisa",         "重装"),
    ("ramattra",     "拉玛刹",    "Ramattra",      "重装"),
    ("reinhardt",    "莱因哈特",  "Reinhardt",     "重装"),
    ("roadhog",      "路霸",      "Roadhog",       "重装"),
    ("sigma",        "西格玛",    "Sigma",         "重装"),
    ("winston",      "温斯顿",    "Winston",       "重装"),
    ("wreckingball", "破坏球",    "Wrecking Ball", "重装"),
    ("zarya",        "查莉娅",    "Zarya",         "重装"),
    # ---------------- 输出 ----------------
    ("ashe",         "艾什",      "Ashe",          "输出"),
    ("bastion",      "堡垒",      "Bastion",       "输出"),
    ("cassidy",      "卡西迪",    "Cassidy",       "输出"),
    ("echo",         "回声",      "Echo",          "输出"),
    ("freja",        "弗蕾娅",    "Freja",         "输出"),
    ("genji",        "源氏",      "Genji",         "输出"),
    ("hanzo",        "半藏",      "Hanzo",         "输出"),
    ("junkrat",      "狂鼠",      "Junkrat",       "输出"),
    ("mei",          "美",        "Mei",           "输出"),
    ("pharah",       "法老之鹰",  "Pharah",        "输出"),
    ("reaper",       "死神",      "Reaper",        "输出"),
    ("sojourn",      "索杰恩",    "Sojourn",       "输出"),
    ("soldier76",    "士兵：76",  "Soldier: 76",   "输出"),
    ("sombra",       "黑影",      "Sombra",        "输出"),
    ("symmetra",     "秩序之光",  "Symmetra",      "输出"),
    ("torbjorn",     "托比昂",    "Torbjörn",      "输出"),
    ("tracer",       "猎空",      "Tracer",        "输出"),
    ("venture",      "探奇",      "Venture",       "输出"),
    ("widowmaker",   "黑百合",    "Widowmaker",    "输出"),
    # ---------------- 支援 ----------------
    ("ana",          "安娜",      "Ana",           "支援"),
    ("baptiste",     "巴蒂斯特",  "Baptiste",      "支援"),
    ("brigitte",     "布里吉塔",  "Brigitte",      "支援"),
    ("illari",       "伊拉锐",    "Illari",        "支援"),
    ("juno",         "朱诺",      "Juno",          "支援"),
    ("kiriko",       "雾子",      "Kiriko",        "支援"),
    ("lifeweaver",   "生命之梭",  "Lifeweaver",    "支援"),
    ("lucio",        "卢西奥",    "Lúcio",         "支援"),
    ("mercy",        "天使",      "Mercy",         "支援"),
    ("moira",        "莫伊拉",    "Moira",         "支援"),
    ("wuyang",       "无漾",      "Wuyang",        "支援"),
    ("zenyatta",     "禅雅塔",    "Zenyatta",      "支援"),
]

# 别名 / 玩家常用外号 / 常见拼写，方便给音乐文件起名
EXTRA_ALIASES = {
    "dva":          ["dva", "d.va", "迪瓦", "dvaa"],
    "doomfist":     ["铁拳", "doom"],
    "hazard":       ["hazard"],
    "junkerqueen":  ["渣客女王", "jq", "junker"],
    "reinhardt":    ["大锤", "rein"],
    "roadhog":      ["猪", "hog"],
    "winston":      ["猩猩", "猴子"],
    "wreckingball": ["仓鼠", "球", "ball", "hammond"],
    "zarya":        ["毛妹"],
    "cassidy":      ["麦克雷", "mccree", "麦爹"],
    "soldier76":    ["士兵76", "76", "soldier76", "士兵：76"],
    "torbjorn":     ["托比昂", "torbjörn", "torb"],
    "lucio":        ["卢西奥", "lúcio", "dj"],
    "lifeweaver":   ["花男", "lw"],
    "tracer":       ["闪光", "猎空"],
    "widowmaker":   ["黑寡妇", "寡妇"],
    "mei":          ["小美"],
    "genji":        ["源", "源氏"],
    "hanzo":        ["半藏"],
    "pharah":       ["法鸡", "法老之鹰"],
    "reaper":       ["死神"],
    "junkrat":      ["老鼠", "狂鼠"],
    "symmetra":     ["三妹", "秩序之光"],
    "zenyatta":     ["和尚", "禅雅塔"],
    "moira":        ["莫伊拉"],
    "brigitte":     ["锤妹", "布里吉塔"],
    "baptiste":     ["巴蒂"],
    "kiriko":       ["雾子"],
    "juno":         ["朱诺"],
    "wuyang":       ["无漾"],
    "freja":        ["弗蕾雅"],
}


def normalize(text: str) -> str:
    """归一化名字：去重音、转小写、去掉空格和所有符号，只保留字母数字和汉字。

    >>> normalize('D.Va') == 'dva'
    >>> normalize('士兵：76') == '士兵76'
    >>> normalize('Torbjörn') == 'torbjorn'
    """
    s = unicodedata.normalize("NFKD", str(text))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    return re.sub(r"[^0-9a-z\u3400-\u9fff]", "", s)


class Hero:
    __slots__ = ("id", "cn", "en", "role", "aliases", "keys")

    def __init__(self, hero_id, cn, en, role):
        self.id = hero_id
        self.cn = cn
        self.en = en
        self.role = role
        aliases = list(EXTRA_ALIASES.get(hero_id, []))
        self.aliases = aliases
        keys = {normalize(hero_id), normalize(cn), normalize(en)}
        keys |= {normalize(a) for a in aliases}
        keys.discard("")
        self.keys = keys

    @property
    def display(self):
        if normalize(self.cn) == normalize(self.en):
            return f"{self.cn} ({self.role})"
        return f"{self.cn} / {self.en} ({self.role})"

    @property
    def short(self):
        return self.cn


HEROES = [Hero(*row) for row in HERO_ROWS]
HERO_BY_ID = {h.id: h for h in HEROES}
_ROLE_ORDER = {"重装": 0, "输出": 1, "支援": 2}
HEROES.sort(key=lambda h: (_ROLE_ORDER.get(h.role, 9), HERO_ROWS.index(next(r for r in HERO_ROWS if r[0] == h.id))))


def find_hero_by_key(key: str) -> "Hero | None":
    k = normalize(key)
    if not k:
        return None
    if k in HERO_BY_ID:
        return HERO_BY_ID[k]
    for hero in HEROES:
        if k in hero.keys:
            return hero
    return None


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "volume": 65,
    "loop": True,
    "enabled": True,
    "only_foreground": True,
    "always_on_top": False,
    "threshold": 0.72,
    "stable_frames": 3,
    "interval_ms": 260,
    "switch_cooldown": 1.5,
    # [x, y, w, h]，None 表示还没框选
    "region": None,
    "player_backend": "mci",      # mci / system
    "hotkeys": {
        # Ctrl+Alt+方向键、Ctrl+Alt+P 常被显卡驱动/截图软件占用，默认避开
        "next": "ctrl+alt+pagedown",
        "prev": "ctrl+alt+pageup",
        "pause": "ctrl+alt+space",
        "stop": "ctrl+alt+s",
    },
}


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
    if CONFIG_PATH.exists():
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k == "hotkeys" and isinstance(v, dict):
                        cfg["hotkeys"].update(v)
                    else:
                        cfg[k] = v
        except Exception as exc:
            log(f"配置文件读取失败，使用默认配置：{exc}")
    return cfg


def save_config(cfg: dict):
    try:
        CONFIG_PATH.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as exc:
        log(f"配置保存失败：{exc}")


def ensure_dirs():
    for d in (MUSIC_DIR, TEMPLATE_DIR):
        d.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------
# 音乐库
# --------------------------------------------------------------------------
class MusicLibrary:
    """按"英雄名"查找音乐文件。

    支持的命名方式（都不区分大小写，忽略空格和符号）：
        music/源氏.mp3
        music/Genji.mp3
        music/源氏@战斗音乐.mp3        <- 同一个英雄可以有很多首，随机播
        music/源氏/任意名字.mp3         <- 用文件夹归类也可以
    """

    def __init__(self, root: Path = MUSIC_DIR):
        self.root = Path(root)
        self._index = {}          # 归一化名字 -> [Path, ...]
        self._mtime = 0.0
        self.refresh()

    # -- 扫描 ------------------------------------------------------------
    def refresh(self):
        index = {}
        if self.root.exists():
            for entry in sorted(self.root.iterdir(), key=lambda p: p.name.lower()):
                try:
                    if entry.is_dir():
                        files = [
                            p for p in entry.rglob("*")
                            if p.is_file() and p.suffix.lower() in AUDIO_EXTS
                        ]
                        if files:
                            index.setdefault(normalize(entry.name), []).extend(files)
                    elif entry.is_file() and entry.suffix.lower() in AUDIO_EXTS:
                        self._add_file(index, entry)
                except OSError:
                    continue
        self._index = {k: sorted(set(v), key=lambda p: p.name.lower()) for k, v in index.items() if k}
        try:
            self._mtime = self.root.stat().st_mtime
        except OSError:
            self._mtime = 0.0

    @staticmethod
    def _add_file(index, path: Path):
        stem = path.stem
        # "源氏@战斗音乐" -> 主键 "源氏"，另外把全名也当键便于直接命中
        for part in (stem.split("@")[0], stem):
            key = normalize(part)
            if key:
                index.setdefault(key, []).append(path)

    def maybe_refresh(self):
        """音乐文件夹有变化时自动重扫。"""
        try:
            mtime = self.root.stat().st_mtime
        except OSError:
            return
        if mtime != self._mtime:
            self.refresh()

    # -- 查询 ------------------------------------------------------------
    def tracks_for(self, hero: "Hero | str") -> list:
        if isinstance(hero, str):
            hero = HERO_BY_ID.get(hero)
            if hero is None:
                hero = find_hero_by_key(hero)  # type: ignore[arg-type]
        if hero is None:
            return []
        found = []
        for key in hero.keys:
            found.extend(self._index.get(key, []))
        if not found:
            # 宽松匹配：文件名以英雄名开头（例如"源氏-战斗"归一化成"源氏战斗"）
            for key, paths in self._index.items():
                if len(key) >= 4 and key.startswith(normalize(hero.cn)) and len(normalize(hero.cn)) >= 2:
                    found.extend(paths)
        seen, result = set(), []
        for p in found:
            if p not in seen:
                seen.add(p)
                result.append(p)
        return result

    def heroes_with_music(self) -> list:
        return [h for h in HEROES if self.tracks_for(h)]

    def all_files(self) -> list:
        out = []
        for paths in self._index.values():
            out.extend(paths)
        return sorted(set(out), key=lambda p: p.name.lower())


# --------------------------------------------------------------------------
# 播放器（Windows MCI，零依赖）
# --------------------------------------------------------------------------
_MCI_TYPES = {
    ".mp3": "mpegvideo",
    ".wma": "mpegvideo",
    ".wmv": "mpegvideo",
    ".asf": "mpegvideo",
    ".wav": "waveaudio",
    ".m4a": "mpegvideo",
    ".aac": "mpegvideo",
}


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wt.DWORD),
        ("Data2", wt.WORD),
        ("Data3", wt.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str):
    u = uuid.UUID(text)
    g = _GUID()
    g.Data1 = u.time_low
    g.Data2 = u.time_mid
    g.Data3 = u.time_hi_version
    g.Data4 = (ctypes.c_ubyte * 8)(*u.bytes[8:])
    return g


class AppVolume:
    """用 WASAPI 的 ISimpleAudioVolume 控制"本程序"的音量。

    MCI 的 setaudio 只对部分格式有效（wav 就不支持），所以这里走 Windows
    音频会话接口：控制的是任务栏音量合成器里本程序的音量条，对任何格式都有效。

    接口对象只在专用线程里创建和使用（COM 单元要求），对外只暴露 set()。
    """

    CLSID_ENUM = _guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
    IID_ENUM = _guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
    IID_SESSION_MGR2 = _guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
    HRESULT = ctypes.c_long
    PV = ctypes.POINTER(ctypes.c_void_p)
    PG = ctypes.POINTER(_GUID)

    def __init__(self):
        self.available = False
        self._queue = queue.Queue(maxsize=32)
        self._ready = threading.Event()
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True, name="appvolume")
        self._thread.start()

    # -- 对外 ------------------------------------------------------------
    def set(self, percent: float):
        value = max(0.0, min(1.0, float(percent) / 100.0))
        try:
            while True:                     # 只保留最新值，拖动滑块时不堆积
                self._queue.get_nowait()
        except queue.Empty:
            pass
        try:
            self._queue.put_nowait(value)
        except queue.Full:
            pass

    def close(self):
        self._stop = True

    # -- 线程 ------------------------------------------------------------
    @staticmethod
    def _vfn(ptr, index):
        vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return vtbl[index]

    def _call(self, ptr, index, restype, argtypes, args):
        proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
        return proto(self._vfn(ptr, index))(ptr, *args)

    def _release(self, ptr):
        try:
            self._call(ptr, 2, ctypes.c_ulong, [], [])
        except Exception:
            pass

    def _open_session(self):
        ole32 = ctypes.WinDLL("ole32")
        hr = ole32.CoInitializeEx(None, 2)   # APARTMENTTHREADED
        if hr not in (0, 1):                 # S_OK / S_FALSE
            return None, None, None
        enum_ptr = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(self.CLSID_ENUM), None, 23,
            ctypes.byref(self.IID_ENUM), ctypes.byref(enum_ptr),
        )
        if hr != 0 or not enum_ptr.value:
            return None, None, (ole32, enum_ptr)
        dev = ctypes.c_void_p()
        hr = self._call(enum_ptr, 4, self.HRESULT, [ctypes.c_int, ctypes.c_int, self.PV],
                        [0, 0, ctypes.byref(dev)])
        if hr != 0 or not dev.value:
            return None, None, (ole32, enum_ptr)
        mgr = ctypes.c_void_p()
        hr = self._call(dev, 3, self.HRESULT,
                        [self.PG, ctypes.c_int, ctypes.c_void_p, self.PV],
                        [ctypes.byref(self.IID_SESSION_MGR2), 23, None, ctypes.byref(mgr)])
        if hr != 0 or not mgr.value:
            return None, None, (ole32, enum_ptr, dev)
        vol = ctypes.c_void_p()
        hr = self._call(mgr, 4, self.HRESULT, [self.PG, ctypes.c_int, self.PV],
                        [None, 0, ctypes.byref(vol)])
        if hr != 0 or not vol.value:
            return None, None, (ole32, enum_ptr, dev, mgr)
        return vol, (ole32, enum_ptr, dev, mgr), None

    def _run(self):
        vol = None
        keep = None
        try:
            vol, keep, _rest = self._open_session()
            self.available = bool(vol and vol.value)
        except Exception:
            self.available = False
        self._ready.set()
        try:
            while not self._stop:
                try:
                    value = self._queue.get(timeout=0.5)
                except queue.Empty:
                    continue
                if not (vol and vol.value):
                    continue
                try:
                    self._call(vol, 3, self.HRESULT, [ctypes.c_float, self.PG],
                               [ctypes.c_float(value), None])
                except Exception:
                    self.available = False
                    break
        finally:
            if vol:
                self._release(vol)
            for ptr in reversed(keep or ()):
                if ptr is not None:
                    self._release(ptr)


class Player:
    """基于 winmm.mciSendString 的播放器。

    * 支持 mp3 / wav / wma（MCI 原生），其他格式尝试一次后回退系统播放器；
    * 音量 0-100；支持循环（自己盯着播放状态重播，比 MCI 的 repeat 稳）。
    """

    ALIAS = "owheromusic"

    def __init__(self, backend: str = "mci"):
        self.backend = backend
        self.volume = 65.0
        self.loop = True
        self.current = None          # type: Path | None
        self.current_hero = None
        self.paused = False
        self._opened = False
        self._playing = False
        self._external = False       # 用系统播放器打开时，无法控制
        self._lock = threading.RLock()
        self._warned = set()
        self.appvolume = AppVolume()  # 精确音量（WASAPI）
        try:
            self._winmm = ctypes.WinDLL("winmm")
        except Exception:
            self._winmm = None
        self._monitor = threading.Thread(target=self._loop_watch, daemon=True)
        self._stop_flag = False
        self._monitor.start()
        self._apply_volume()

    # -- 底层 ------------------------------------------------------------
    def _mci(self, cmd: str):
        if self._winmm is None:
            return 1, "no winmm"
        buf = ctypes.create_unicode_buffer(1024)
        err = self._winmm.mciSendStringW(cmd, buf, 1023, None)
        return int(err), buf.value

    def _close(self):
        if self._opened:
            try:
                self._mci(f"stop {self.ALIAS}")
                self._mci(f"close {self.ALIAS}")
            except Exception:
                pass
        self._opened = False

    # -- 对外 ------------------------------------------------------------
    def play(self, path: Path, hero_label: str = "", loop: bool | None = None):
        with self._lock:
            path = Path(path)
            if loop is not None:
                self.loop = bool(loop)
            self._close()
            self.current = path
            self.current_hero = hero_label
            self.paused = False
            self._playing = False
            self._external = False

            if not path.exists():
                log(f"音乐文件不存在：{path}")
                return False

            if self.backend == "mci" and self._winmm is not None:
                ok = self._open_mci(path)
            else:
                ok = False

            if not ok:
                # 回退：交给系统默认播放器（用户说的"本地播放器"）
                try:
                    os.startfile(str(path))  # type: ignore[attr-defined]
                    self._external = True
                    self._playing = True
                    log(f"已用系统默认播放器打开：{path.name}（无法用本程序控制音量/暂停）")
                    return True
                except Exception as exc:
                    log(f"播放失败：{path.name} -> {exc}")
                    return False

            self._apply_volume()
            err, txt = self._mci(f"play {self.ALIAS}")
            if err:
                log(f"MCI 播放失败：{path.name} ({txt})")
                self._close()
                return False
            self._playing = True
            log(f"▶ 播放 {hero_label or '音乐'}：{path.name}")
            return True

    def _open_mci(self, path: Path) -> bool:
        ext = path.suffix.lower()
        typ = _MCI_TYPES.get(ext)
        quoted = f'"{path}"'
        attempts = []
        if typ:
            attempts.append(f'open {quoted} type {typ} alias {self.ALIAS}')
        attempts.append(f'open {quoted} alias {self.ALIAS}')
        for cmd in attempts:
            err, _txt = self._mci(cmd)
            if err == 0:
                self._opened = True
                return True
        if ext not in self._warned:
            self._warned.add(ext)
            log(f"提示：MCI 打不开 {ext} 格式，改用系统播放器（推荐把音乐转成 mp3）")
        return False

    def _apply_volume(self):
        """优先用 WASAPI 控制本程序音量；不可用时退回 MCI setaudio。"""
        av = self.appvolume
        if not (av._ready.is_set() and not av.available):
            av.set(self.volume)          # 未就绪时也会排队，就绪后自动生效
            return
        if not self._opened:
            return
        # MCI 音量范围 0-1000
        vol = max(0, min(1000, int(round(self.volume * 10))))
        err, _txt = self._mci(f"setaudio {self.ALIAS} volume to {vol}")
        if err and "volume" not in self._warned:
            self._warned.add("volume")
            log("提示：当前音频格式不支持音量调节（不影响播放）")

    def set_volume(self, value: float):
        self.volume = max(0.0, min(100.0, float(value)))
        with self._lock:
            self._apply_volume()

    def pause(self) -> bool:
        with self._lock:
            if not self._opened:
                return False
            if self.paused:
                self._mci(f"resume {self.ALIAS}")
                self.paused = False
            else:
                self._mci(f"pause {self.ALIAS}")
                self.paused = True
            return True

    def resume(self):
        with self._lock:
            if self._opened and self.paused:
                self._mci(f"resume {self.ALIAS}")
                self.paused = False

    def stop(self):
        with self._lock:
            self._close()
            self._playing = False
            self.paused = False
            self.current = None
            self._external = False

    def is_playing(self) -> bool:
        return self._playing and not self.paused

    # -- 循环监控 --------------------------------------------------------
    def _loop_watch(self):
        while not self._stop_flag:
            time.sleep(0.45)
            try:
                with self._lock:
                    if not (self.loop and self._playing and self._opened and not self.paused):
                        continue
                    err, mode = self._mci(f"status {self.ALIAS} mode")
                    if err == 0 and mode.strip() in ("stopped", "idle") and self.current:
                        self._mci(f"play {self.ALIAS}")
            except Exception:
                continue

    def close(self):
        self._stop_flag = True
        with self._lock:
            self._close()
            self._playing = False
        try:
            self.appvolume.close()
        except Exception:
            pass


# --------------------------------------------------------------------------
# 屏幕截取（GDI，零依赖）
# --------------------------------------------------------------------------
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


class Screen:
    """BitBlt 截屏，返回 numpy 数组（BGRA / RGB）。

    独占全屏的游戏可能截到黑屏，请把游戏设成"全屏窗口化"。
    """

    SRCCOPY = 0x00CC0020
    CAPTUREBLT = 0x40000000
    DIB_RGB_COLORS = 0

    def __init__(self):
        self.ok = np is not None
        try:
            self.user32 = ctypes.WinDLL("user32", use_last_error=True)
            self.gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        except Exception:
            self.user32 = self.gdi32 = None
            self.ok = False

    def screen_size(self):
        if not self.user32:
            return 1920, 1080
        return int(self.user32.GetSystemMetrics(0)), int(self.user32.GetSystemMetrics(1))

    def grab_bgra(self, x=0, y=0, w=None, h=None):
        """截取一块区域，返回 (h, w, 4) 的 uint8 数组（BGRA）。"""
        if not self.ok or self.gdi32 is None:
            return None
        sw, sh = self.screen_size()
        if w is None:
            w = sw
        if h is None:
            h = sh
        x = max(0, min(int(x), sw - 1))
        y = max(0, min(int(y), sh - 1))
        w = max(1, min(int(w), sw - x))
        h = max(1, min(int(h), sh - y))

        gdi, user = self.gdi32, self.user32
        hdc = user.GetDC(None)
        memdc = gdi.CreateCompatibleDC(hdc)
        hbmp = gdi.CreateCompatibleBitmap(hdc, w, h)
        old = gdi.SelectObject(memdc, hbmp)
        try:
            gdi.BitBlt(memdc, 0, 0, w, h, hdc, x, y, self.SRCCOPY | self.CAPTUREBLT)
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h       # 负数 = 从上到下
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0    # BI_RGB
            buf = np.empty((h, w, 4), np.uint8)
            ok = gdi.GetDIBits(
                memdc, hbmp, 0, h,
                buf.ctypes.data_as(ctypes.c_void_p),
                ctypes.byref(bmi), self.DIB_RGB_COLORS,
            )
            if not ok:
                return None
            return buf
        finally:
            try:
                gdi.SelectObject(memdc, old)
                gdi.DeleteObject(hbmp)
                gdi.DeleteDC(memdc)
                user.ReleaseDC(None, hdc)
            except Exception:
                pass

    def grab_rgb(self, x=0, y=0, w=None, h=None):
        arr = self.grab_bgra(x, y, w, h)
        if arr is None:
            return None
        return arr[:, :, [2, 1, 0]].copy()


# --------------------------------------------------------------------------
# 极简 PNG 读写（避免依赖 Pillow）
# --------------------------------------------------------------------------
def write_png(path, rgb) -> bool:
    """把 (h, w, 3) uint8 数组写成 PNG。"""
    if np is None or rgb is None:
        return False
    rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w = rgb.shape[:2]
    rows = np.zeros((h, w * 3 + 1), np.uint8)
    rows[:, 1:] = rgb.reshape(h, w * 3)
    raw = zlib.compress(rows.tobytes(), 6)

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", raw)
        + chunk(b"IEND", b"")
    )
    Path(path).write_bytes(png)
    return True


def read_png(path):
    """读取 8 位非隔行 PNG，返回 (h, w, C) uint8 数组。"""
    if np is None:
        return None
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("不是 PNG 文件")
    pos, idat = 8, bytearray()
    w = h = bitdepth = colortype = interlace = 0
    while pos + 8 <= len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bitdepth, colortype, _c, _f, interlace = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
    if bitdepth != 8 or interlace != 0:
        raise ValueError(f"不支持的 PNG：bitdepth={bitdepth} interlace={interlace}")
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(colortype)
    if channels is None:
        raise ValueError(f"不支持的 PNG 颜色类型：{colortype}")
    raw = zlib.decompress(bytes(idat))
    bpp = channels
    stride = w * bpp
    out = bytearray(h * stride)
    prev = bytearray(stride)

    def paeth(a, b, c):
        p = a + b - c
        pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
        if pa <= pb and pa <= pc:
            return a
        return b if pb <= pc else c

    p = 0
    for y in range(h):
        ft = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if ft == 0:
            pass
        elif ft == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ft == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ft == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + paeth(a, b, c)) & 0xFF
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return np.frombuffer(bytes(out), np.uint8).reshape(h, w, channels)


def to_gray(rgb):
    """RGB -> float32 灰度。"""
    if np is None or rgb is None:
        return None
    a = rgb.astype(np.float32)
    return a[:, :, 0] * 0.299 + a[:, :, 1] * 0.587 + a[:, :, 2] * 0.114


# --------------------------------------------------------------------------
# 模板匹配（归一化互相关，TM_CCOEFF_NORMED 等价）
# --------------------------------------------------------------------------
def auto_scale(w: int, h: int, limit: int = 420_000) -> int:
    """大区域降采样倍数，控制匹配耗时。"""
    s = 1
    while (w // s) * (h // s) > limit and s < 8:
        s += 1
    return s


def ncc_max(frame, tpl):
    """返回 (最高分, x, y)。frame/tpl 为 float32 灰度图。"""
    H, W = frame.shape
    h, w = tpl.shape
    if h > H or w > W or h < 3 or w < 3:
        return -1.0, -1, -1
    N = float(h * w)
    tf = tpl.astype(np.float64, copy=False)
    ts = float(tf.sum())
    ts2 = float((tf * tf).sum())
    tvar = ts2 - ts * ts / N
    if tvar <= 1e-6:
        return -1.0, -1, -1

    fh, fw = H + h - 1, W + w - 1
    F = np.fft.rfft2(frame.astype(np.float64, copy=False), s=(fh, fw))
    K = np.fft.rfft2(tf[::-1, ::-1], s=(fh, fw))
    corr = np.fft.irfft2(F * K, s=(fh, fw))[h - 1:H, w - 1:W]

    f = frame.astype(np.float64, copy=False)
    p1 = np.zeros((H + 1, W + 1), np.float64)
    p1[1:, 1:] = f.cumsum(0).cumsum(1)
    p2 = np.zeros((H + 1, W + 1), np.float64)
    p2[1:, 1:] = (f * f).cumsum(0).cumsum(1)

    def win(a):
        return a[h:, w:] - a[:-h, w:] - a[h:, :-w] + a[:-h, :-w]

    sx = win(p1)
    sx2 = win(p2)
    num = corr - sx * ts / N
    varx = sx2 - sx * sx / N
    den = np.sqrt(np.maximum(varx, 0.0) * tvar)
    with np.errstate(divide="ignore", invalid="ignore"):
        ncc = np.where(den > 1e-9, num / den, -1.0)
    idx = int(np.argmax(ncc))
    i, j = divmod(idx, ncc.shape[1])
    return float(ncc[i, j]), int(j), int(i)


class TemplateMatcher:
    """管理 templates/*.png，给一帧画面返回最可能的英雄。"""

    def __init__(self, template_dir: Path = TEMPLATE_DIR):
        self.dir = Path(template_dir)
        self.raw = {}       # hero_id -> [gray float32, ...]
        self._scale = 1
        self._scaled = {}   # hero_id -> [gray float32, ...]（按 _scale 降采样后）
        self._lock = threading.Lock()
        self.load()

    # -- 加载 ------------------------------------------------------------
    def load(self):
        found = {}
        if self.dir.exists() and np is not None:
            for path in sorted(self.dir.glob("*.png")):
                base = path.stem.split("_")[0].split("-")[0].strip()
                hero = HERO_BY_ID.get(base.lower()) or find_hero_by_key(base)
                if hero is None:
                    log(f"模板 {path.name} 认不出对应英雄，已跳过")
                    continue
                try:
                    arr = read_png(path)
                except Exception as exc:
                    log(f"模板 {path.name} 读取失败：{exc}")
                    continue
                if arr is None:
                    continue
                rgb = arr[:, :, :3] if arr.shape[2] >= 3 else np.dstack([arr] * 3)
                gray = to_gray(rgb)
                found.setdefault(hero.id, []).append(gray)
        with self._lock:
            self.raw = found
            self._scaled = {}
            self._scale = 1
        return found

    def heroes(self):
        return set(self.raw.keys())

    def count(self):
        return sum(len(v) for v in self.raw.values())

    # -- 匹配 ------------------------------------------------------------
    def _prepare(self, scale: int):
        if scale == self._scale and self._scaled:
            return
        scaled = {}
        for hero_id, arrs in self.raw.items():
            out = []
            for a in arrs:
                if scale <= 1:
                    out.append(a)
                else:
                    small = a[::scale, ::scale]
                    if small.shape[0] >= 6 and small.shape[1] >= 6:
                        out.append(np.ascontiguousarray(small))
            if out:
                scaled[hero_id] = out
        self._scaled = scaled
        self._scale = scale

    def analyze(self, frame_rgb):
        """返回 {'best': (hero_id, score, x, y) | None, 'scores': {hero_id: score}}"""
        if np is None or frame_rgb is None:
            return {"best": None, "scores": {}, "error": "numpy 缺失"}
        with self._lock:
            if not self.raw:
                return {"best": None, "scores": {}, "error": "没有模板"}
            h, w = frame_rgb.shape[:2]
            scale = auto_scale(w, h)
            self._prepare(scale)
            frame = to_gray(frame_rgb[::scale, ::scale])
            best = None
            scores = {}
            for hero_id, tpls in self._scaled.items():
                top = -1.0
                for tpl in tpls:
                    s, _x, _y = ncc_max(frame, tpl)
                    if s > top:
                        top = s
                scores[hero_id] = round(float(top), 4)
                if best is None or top > best[1]:
                    best = (hero_id, float(top))
            if best is None:
                return {"best": None, "scores": scores}
            return {"best": (best[0], best[1]), "scores": scores}

    def best(self, frame_rgb):
        res = self.analyze(frame_rgb)
        b = res.get("best")
        if not b:
            return None, -1.0
        return b[0], b[1]


# --------------------------------------------------------------------------
# 窗口 / 进程
# --------------------------------------------------------------------------
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def enable_dpi_awareness():
    """让截屏坐标与窗口坐标一致（必须先调用）。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
        return True
    except Exception:
        try:
            _user32.SetProcessDPIAware()
            return True
        except Exception:
            return False


def system_dpi() -> int:
    try:
        return int(_user32.GetDpiForSystem())
    except Exception:
        return 96


def _exe_of_pid(pid: int):
    if not pid:
        return None
    handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(1024)
        if _kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return Path(buf.value).name.lower()
    finally:
        _kernel32.CloseHandle(handle)
    return None


def foreground_exe():
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wt.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return _exe_of_pid(int(pid.value))


def is_ow_foreground() -> bool:
    try:
        exe = foreground_exe()
        return bool(exe) and exe in OW_PROCESS_NAMES
    except Exception:
        return False


_proc_cache = {"time": 0.0, "running": False}


def ow_running() -> bool:
    """守望先锋进程是否在运行（带缓存，避免频繁枚举）。"""
    now = time.time()
    if now - _proc_cache["time"] < 2.0:
        return _proc_cache["running"]
    running = False
    try:
        psapi = ctypes.WinDLL("psapi")
        arr = (wt.DWORD * 4096)()
        need = wt.DWORD(0)
        if psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(need)):
            total = need.value // ctypes.sizeof(wt.DWORD)
            for i in range(total):
                exe = _exe_of_pid(int(arr[i]))
                if exe and exe in OW_PROCESS_NAMES:
                    running = True
                    break
    except Exception:
        running = False
    _proc_cache["time"] = now
    _proc_cache["running"] = running
    return running


def open_in_explorer(path: Path):
    try:
        subprocess.Popen(["explorer", str(path)])
    except Exception as exc:
        log(f"打开文件夹失败：{exc}")


# --------------------------------------------------------------------------
# 全局热键
# --------------------------------------------------------------------------
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x0001, 0x0002, 0x0004, 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012

_VK_NAMES = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D, "esc": 0x1B,
    "escape": 0x1B, "space": 0x20, "pageup": 0x21, "pagedown": 0x22, "end": 0x23,
    "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "del": 0x2E, "num0": 0x60, "num1": 0x61,
    "num2": 0x62, "num3": 0x63, "num4": 0x64, "num5": 0x65, "num6": 0x66,
    "num7": 0x67, "num8": 0x68, "num9": 0x69, "multiply": 0x6A, "add": 0x6B,
    "subtract": 0x6D, "decimal": 0x6E, "divide": 0x6F,
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, "\\": 0xDC,
    ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF,
}


def parse_hotkey(spec: str):
    """'ctrl+alt+right' -> (修饰键, 虚拟键码)。失败返回 (0, None)。"""
    if not spec:
        return 0, None
    mods = MOD_NOREPEAT
    vk = None
    for part in str(spec).lower().replace(" ", "").split("+"):
        if not part:
            continue
        if part in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif part == "alt":
            mods |= MOD_ALT
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part in ("win", "super", "meta"):
            mods |= MOD_WIN
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", part):
            vk = 0x70 + int(part[1:]) - 1
        elif part in _VK_NAMES:
            vk = _VK_NAMES[part]
        else:
            return 0, None
    if vk is None:
        return 0, None
    return mods, vk


class HotkeyListener(threading.Thread):
    """注册若干全局热键；触发时回调 on_action(action_name)。

    on_action 运行在本线程，请只做线程安全的事情（例如丢一个队列）。
    """

    def __init__(self, bindings: dict, on_action):
        super().__init__(daemon=True, name="hotkeys")
        self.bindings = dict(bindings or {})
        self.on_action = on_action
        self.tid = 0
        self._stop_flag = False
        self._registered = {}
        self.ready = threading.Event()
        self.error = None
        self.total = 0

    def run(self):
        self.tid = threading.get_ident()
        msg = wt.MSG()
        _user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # 建好消息队列
        hid = 1
        self.total = 0
        for action, spec in self.bindings.items():
            mods, vk = parse_hotkey(spec)
            if vk is None:
                continue
            self.total += 1
            if _user32.RegisterHotKey(None, hid, mods, vk):
                self._registered[hid] = action
                hid += 1
            else:
                self.error = f"热键 {spec} 注册失败（可能被别的程序占用，可在 config.json 里改）"
                log(self.error)
        self.ready.set()
        try:
            while not self._stop_flag:
                ret = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret in (0, -1):
                    break
                if msg.message == WM_HOTKEY:
                    action = self._registered.get(int(msg.wParam))
                    if action:
                        try:
                            self.on_action(action)
                        except Exception as exc:
                            log(f"热键处理出错：{exc}")
        finally:
            for key in list(self._registered):
                _user32.UnregisterHotKey(None, key)
            self._registered.clear()

    def stop(self):
        self._stop_flag = True
        if self.tid:
            try:
                _user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)
            except Exception:
                pass


# --------------------------------------------------------------------------
# 自动识别线程
# --------------------------------------------------------------------------
class HeroDetector(threading.Thread):
    """后台截屏 + 模板匹配，识别到稳定英雄后通过 events 队列通知界面。"""

    def __init__(self, cfg: dict, matcher: TemplateMatcher, screen: Screen, events):
        super().__init__(daemon=True, name="detector")
        self.cfg = cfg
        self.matcher = matcher
        self.screen = screen
        self.events = events          # queue.Queue
        self._stop_flag = False
        self._stable_id = None
        self._stable_count = 0
        self._last_switch = 0.0
        self.current = None
        self.last_scores = {}

    def stop(self):
        self._stop_flag = True

    def emit(self, kind, **kw):
        kw["type"] = kind
        try:
            self.events.put_nowait(kw)
        except Exception:
            pass

    def reset_stability(self):
        self._stable_id = None
        self._stable_count = 0

    def analyze_once(self):
        """立即截一帧做匹配，返回 analyze() 结果。"""
        region = self.cfg.get("region")
        if not region:
            return {"best": None, "scores": {}, "error": "还没框选识别区域"}
        x, y, w, h = [int(v) for v in region]
        frame = self.screen.grab_rgb(x, y, w, h)
        if frame is None:
            return {"best": None, "scores": {}, "error": "截屏失败"}
        return self.matcher.analyze(frame)

    def run(self):
        last_status = 0.0
        while not self._stop_flag:
            try:
                interval = max(0.08, float(self.cfg.get("interval_ms", 260)) / 1000.0)
                if not self.cfg.get("enabled", True):
                    time.sleep(0.4)
                    continue

                now = time.time()
                if now - last_status > 1.0:
                    self.emit("status", ow_running=ow_running(), foreground=is_ow_foreground())
                    last_status = now

                if self.cfg.get("only_foreground", True) and not is_ow_foreground():
                    self.reset_stability()
                    time.sleep(0.35)
                    continue

                if not self.cfg.get("region"):
                    time.sleep(0.6)
                    continue

                if not self.matcher.raw:
                    time.sleep(0.6)
                    continue

                res = self.analyze_once()
                best = res.get("best")
                if not best:
                    self.reset_stability()
                    time.sleep(interval)
                    continue

                hero_id, score = best
                self.last_scores = res.get("scores", {})
                threshold = float(self.cfg.get("threshold", 0.72))
                need = max(1, int(self.cfg.get("stable_frames", 3)))

                if score < threshold:
                    self.reset_stability()
                else:
                    if hero_id == self._stable_id:
                        self._stable_count += 1
                    else:
                        self._stable_id = hero_id
                        self._stable_count = 1
                    if self._stable_count >= need and hero_id != self.current:
                        cooldown = float(self.cfg.get("switch_cooldown", 1.5))
                        if now - self._last_switch >= cooldown:
                            self.current = hero_id
                            self._last_switch = now
                            self.emit("hero", hero_id=hero_id, score=score, source="识别")
                time.sleep(interval)
            except Exception as exc:
                self.emit("error", message=f"识别线程异常：{exc}")
                time.sleep(0.8)


# --------------------------------------------------------------------------
# 自检（命令行：python owmusic.py）
# --------------------------------------------------------------------------
def _self_test():
    ensure_dirs()
    print("Python:", "OK")
    print("numpy:", np.__version__ if np is not None else "缺失")
    print(f"英雄数量: {len(HEROES)}")
    print(f"音乐文件: {len(MusicLibrary().all_files())} 个")
    print(f"模板数量: {TemplateMatcher().count()} 个")
    print("守望先锋进程:", ow_running())
    print("前台进程:", foreground_exe())

    # 播放器自检：生成一个 300ms 的 WAV 再播
    import math as _m
    import wave
    test_wav = APP_DIR / "_selftest.wav"
    with wave.open(str(test_wav), "w") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(22050)
        frames = bytearray()
        for i in range(int(22050 * 0.3)):
            v = int(3000 * _m.sin(2 * _m.pi * 440 * i / 22050))
            frames += struct.pack("<h", v)
        f.writeframes(bytes(frames))
    p = Player()
    ok = p.play(test_wav, "自检")
    time.sleep(0.15)
    err, mode = p._mci(f"status {Player.ALIAS} mode")
    print("播放测试:", "成功" if ok else "失败", "状态:", mode)
    p.close()
    time.sleep(0.1)
    try:
        test_wav.unlink()
    except OSError:
        pass

    # 匹配自检
    if np is not None:
        rng = np.random.default_rng(7)
        tpl = rng.integers(20, 235, (40, 40, 3), dtype=np.uint8)
        frame = rng.integers(20, 235, (120, 200, 3), dtype=np.uint8)
        frame[55:95, 130:170] = tpl
        s, x, y = ncc_max(to_gray(frame), to_gray(tpl))
        print(f"匹配自检: 分数={s:.3f} 位置=({x},{y}) 期望位置=(130,55)")


if __name__ == "__main__":
    _self_test()

