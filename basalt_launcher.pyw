"""Basalt 啟動器：選模型、port、顯卡（可複選）後啟動 basalt serve。

每個啟動的伺服器開在自己的主控台視窗裡（跟 run-basalt-*.cmd 一樣），
啟動器負責組指令、檢查 port、顯示顯卡狀態與執行中的伺服器。
設定存在 %USERPROFILE%\\.basalt_launcher\\settings.json。
"""
import json
import os
import re
import shlex
import struct
import subprocess
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
import webbrowser
from tkinter import filedialog, font as tkfont, messagebox, simpledialog, ttk

REPO = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL_DIRS = [os.path.join(REPO, "Model", "Basalt")]
STATE_DIR = os.path.join(os.path.expanduser("~"), ".basalt_launcher")
SETTINGS_FILE = os.path.join(STATE_DIR, "settings.json")
NO_WINDOW = 0x08000000

# 依檔名套用的預設額外參數（第一個符合的生效；之後改過的會依模型記住）
PRESETS = [
    ("Q4_K_P-MTP", "--ple-io direct --drafter mtp --spec 4"),
    ("Q4_K_P", "--ple-io direct"),
]
GPU_MODES = [
    ("peer", "peer：主卡跑全部層，其他卡協助"),
    ("split", "split：層數分到各卡"),
    ("tensor", "tensor：張量平行"),
    ("pool", "pool：每張卡一份副本"),
]


# ---------------------------------------------------------------- 系統查詢
def run_quiet(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           creationflags=NO_WINDOW, encoding="utf-8", errors="replace")
        return r.stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def query_gpus():
    out = run_quiet(["nvidia-smi",
                     "--query-gpu=index,name,memory.total,memory.used,utilization.gpu,temperature.gpu",
                     "--format=csv,noheader,nounits"])
    gpus = []
    for line in out.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 6 or not parts[0].isdigit():
            continue

        def num(s):
            try:
                return float(s)
            except ValueError:
                return None
        gpus.append({"index": int(parts[0]), "name": parts[1].replace("NVIDIA GeForce ", ""),
                     "total": num(parts[2]), "used": num(parts[3]),
                     "util": num(parts[4]), "temp": num(parts[5])})
    return gpus


def listeners():
    """{port: pid} of TCP listeners."""
    out = run_quiet(["netstat", "-ano", "-p", "TCP"])
    result = {}
    for line in out.splitlines():
        cols = line.split()
        if len(cols) >= 5 and cols[3].upper() == "LISTENING":
            m = re.search(r":(\d+)$", cols[1])
            if m and cols[4].isdigit():
                result.setdefault(int(m.group(1)), int(cols[4]))
    return result


def check_health(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError, ValueError):
        return None


def kill_tree(pid):
    run_quiet(["taskkill", "/T", "/F", "/PID", str(pid)])


def find_engines():
    tags = []
    for d in os.listdir(REPO):
        m = re.fullmatch(r"engine_(v\d+\.\d+\.\d+)", d)
        if m and os.path.isfile(os.path.join(engine_root(m.group(1)), "bin", "basalt.exe")):
            tags.append(m.group(1))
    tags.sort(key=lambda t: tuple(int(x) for x in t[1:].split(".")), reverse=True)
    return tags


def engine_root(tag):
    return os.path.join(REPO, f"engine_{tag}", f"basalt-{tag}-windows-x64")


def default_engine():
    try:
        with open(os.path.join(REPO, "engine-version.txt"), encoding="utf-8") as f:
            tag = f.read().strip()
        if re.fullmatch(r"v\d+\.\d+\.\d+", tag):
            return tag
    except OSError:
        pass
    return None


def scan_models(dirs):
    found = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for root, _subdirs, files in os.walk(d):
            for f in files:
                if f.lower().endswith(".basalt"):
                    found.append(os.path.join(root, f))
    return sorted(set(found), key=lambda p: os.path.basename(p).lower())


def basalt_sections(path):
    """.basalt 檔頭裡的區段名稱（64 KiB 檔頭：magic BASALTMF、version、n_sections，之後每筆 128 bytes、名稱 64 bytes）。
    讀不到或不是 .basalt 檔就回傳 None。"""
    try:
        with open(path, "rb") as f:
            head = f.read(64 * 1024)
    except OSError:
        return None
    if len(head) < 64 or head[:8] != b"BASALTMF":
        return None
    n = int.from_bytes(head[12:16], "little")
    names = []
    for i in range(min(n, (len(head) - 64) // 128)):
        raw = head[64 + i * 128: 64 + i * 128 + 64]
        names.append(raw.split(b"\0", 1)[0].decode("utf-8", "replace"))
    return names


def basalt_vision(path):
    """模型檔內的視覺模組區段（vision/mmproj），沒有就回傳 None。"""
    names = basalt_sections(path) or []
    return next((n for n in names if n == "vision/mmproj"), None) or \
        next((n for n in names if n.startswith("vision/")), None)


BASALT_DRAFTERS = [    # (代號, 顯示名稱, 模型檔裡代表它的區段)
    ("mtp", "MTP", "mtp/dense"),
    ("dflash2", "DFlash 2", "dflash2"),
    ("dspark", "DSpark", "dspark/gguf"),
]


BASALT_DRAFT_PARAMS = [  # (參數, 格子標籤, 只在勾了哪個草稿模型時顯示；None = 任一個)
    ("--spec", "spec", None),                    # 驗證視窗：一次最多猜幾個 token
    ("--mtp-window", "mtp-window", "mtp"),       # MTP 看最後幾格 context
    ("--draft-experts", "draft-experts", "dspark"),
]


def basalt_drafters(path):
    """模型檔內的草稿模型（推測解碼用）：[(代號, 顯示名稱, 區段)]"""
    names = set(basalt_sections(path) or [])
    return [d for d in BASALT_DRAFTERS if d[2] in names]


_META_CACHE = {}


def basalt_meta(path):
    """.basalt 檔：各區段大小 {名稱: bytes} 與模型 metadata（meta 區段 JSON 裡的 gguf_kv）。讀不到回傳 None。"""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (path, st.st_mtime_ns, st.st_size)
    if key not in _META_CACHE:
        out = None
        try:
            with open(path, "rb") as f:
                head = f.read(64 * 1024)
                if head[:8] == b"BASALTMF":
                    secs, where = {}, {}
                    for i in range(min(int.from_bytes(head[12:16], "little"), (len(head) - 64) // 128)):
                        e = head[64 + i * 128: 64 + (i + 1) * 128]
                        name = e[:64].split(b"\0", 1)[0].decode("utf-8", "replace")
                        where[name], secs[name] = struct.unpack("<QQ", e[64:80])
                    kv = {}
                    if "meta" in secs and secs["meta"] < 256 * MiB:
                        f.seek(where["meta"])
                        meta = json.loads(f.read(secs["meta"]).decode("utf-8", "replace"))
                        kv = (meta.get("gguf_kv") if isinstance(meta, dict) else None) or {}
                    out = {"sections": secs, "kv": kv if isinstance(kv, dict) else {}}
        except (OSError, ValueError, struct.error):
            out = None
        _META_CACHE[key] = out
    return _META_CACHE[key]


def basalt_vram(path, args):
    """Basalt 啟動後的 VRAM 用法（MiB）：一定在 VRAM 的權重（dense、head、hc、用得到的草稿模型、GPU 上的視覺模組）、
    專家總量（快取吃掉剩下的 VRAM）、max-context 的 KV（隨對話變長從快取借）、保留量（--vram-reserve-mib，預設 700）。"""
    m = basalt_meta(path)
    if not m or "experts" not in m["sections"]:
        return None
    secs, kv = m["sections"], m["kv"]
    vision, drafter = _opt(args, ("--vision",)), _opt(args, ("--drafter",))
    spec_off = _opt(args, ("--spec",)) == "0"
    resident = 0
    for name, size in secs.items():
        if name.endswith(".index") or name.startswith("tokenizer/") or name in ("experts", "experts.layout", "gguf",
                                                                                "meta"):
            continue
        if name.startswith("vision/"):
            if name != "vision/mmproj" or vision in (None, "cpu", "off"):
                continue
        elif name.startswith("mtp/"):
            if spec_off or drafter == "dflash2":
                continue
        elif name.startswith("dflash"):
            if spec_off or drafter != "dflash2":
                continue
        elif name.startswith("dspark") and spec_off:
            continue
        resident += size
    arch = kv.get("general.architecture") or ""
    ctx = _opt(args, ("--max-context",)) or ""
    n_ctx = int(ctx) if ctx.isdigit() else int(kv.get(f"{arch}.context_length") or 32768)
    b = KV_BYTES.get(_opt(args, ("--kv",)) or "fp16", 2)
    kv_full = sum(n_ctx * (k + v) * b for _il, k, v, _swa in kv_shape(kv)["layers"])
    reserve = _opt(args, ("--vram-reserve-mib",)) or ""
    return {"resident": resident / MiB, "experts": secs["experts"] / MiB, "kv": kv_full / MiB, "kv_base": 0.0,
            "reserve": float(reserve) if reserve.isdigit() else 700.0}


def pop_flag(tokens, flag):
    """從參數列拿掉 flag 和它的值：回傳 (值或 None, 剩下的參數)"""
    value, out, i = None, [], 0
    while i < len(tokens):
        if tokens[i] == flag:
            value = tokens[i + 1] if i + 1 < len(tokens) else ""
            i += 2
            continue
        out.append(tokens[i])
        i += 1
    return value, out


def covers(folder, path):
    """folder 本身或它底下的路徑（掃描含子資料夾，所以已涵蓋）"""
    f, p = os.path.normcase(os.path.normpath(folder)), os.path.normcase(os.path.normpath(path))
    return p == f or p.startswith(f.rstrip(os.sep) + os.sep)


def quote(a):
    return f'"{a}"' if (not a or re.search(r'[\s&|<>^()]', a)) and not a.startswith('"') else a


# ---------------------------------------------------------------- 介面語言
LANGS = [("zh_TW", "繁體中文"), ("en", "English"), ("ja", "日本語"), ("ko", "한국어")]
UI_FONTS = {"zh_TW": ("Microsoft JhengHei UI", "Microsoft JhengHei"),
            "en": ("Segoe UI",),
            "ja": ("Yu Gothic UI", "Meiryo UI", "MS UI Gothic"),
            "ko": ("Malgun Gothic",)}
_lang = "zh_TW"
_shown = {}      # 畫面上的字串 → (繁中原文, 參數)，切換語言時拿來換字


def cur_lang():
    return _lang


def set_lang(code):
    global _lang
    _lang = code if code in dict(LANGS) else "zh_TW"


def default_lang():
    """第一次開啟時跟著 Windows 顯示語言：中文 → 繁中、日文、韓文，其他 → 英文。"""
    try:
        import ctypes
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except (AttributeError, OSError):
        return "zh_TW"
    return {0x04: "zh_TW", 0x11: "ja", 0x12: "ko"}.get(primary, "en")


def T(text, **kw):
    """介面字串：繁中原文當 key 查 TR（英, 日, 韓），沒有翻譯就用原文；kw 套進 {name}。"""
    row = TR.get(text) if _lang != "zh_TW" else None
    out = row[("en", "ja", "ko").index(_lang)] if row else text
    if kw:
        out = out.format(**kw)
    if len(_shown) < 50000:
        _shown[out] = (text, kw)
    return out


def retranslate(shown):
    """畫面上目前的字串換成目前的語言（只認得 T() 產生過的，其他原樣）。"""
    hit = _shown.get(shown)
    return T(hit[0], **hit[1]) if hit else shown


# ---------------------------------------------------------------- 外觀：配色、系統圖示
PAGE_BG = "#eef1f5"      # 頁面底色（卡片之間）
CARD_BG = "#ffffff"      # 卡片
CARD_LINE = "#dce2ea"    # 卡片外框、分隔線
HOVER_BG = "#f5f7fa"     # 區塊標題列滑過
TEXT_FG = "#1f2328"
DIM_FG = "#687385"
ICON_FG = "#3d4652"
OFF_FG = "#a3acb8"       # 停用、閒置
OK_FG = "#1a7f37"
WARN_FG = "#b26a00"
BAD_FG = "#cf222e"
TRACK_BG = "#e7ebf0"     # 量表底槽
STATUS_FG = {"ok": OK_FG, "busy": WARN_FG, "bad": BAD_FG, "off": OFF_FG}   # 執行中清單的狀態燈
CONSOLE = dict(background="#1c2330", foreground="#d7dee8", insertbackground="#d7dee8",
               selectbackground="#3a4a63", relief="flat", borderwidth=0, highlightthickness=0, padx=10, pady=8)

# Windows 內建圖示字型（Win11 Segoe Fluent Icons / Win10 Segoe MDL2 Assets）的字碼
GLYPHS = {
    "model": "\uEE94", "net": "\uE839", "gpu": "\uE950", "args": "\uE9E9", "cmd": "\uE756", "running": "\uE9D9",
    "folder": "\uE838", "folder_add": "\uE8F4", "remove": "\uE738", "refresh": "\uE72C", "save": "\uE74E",
    "copy": "\uE8C8", "stop": "\uE71A", "web": "\uE774", "power": "\uE7E8", "undo": "\uE7A7",
    "all": "\uE8B3", "none": "\uE8E6", "check_on": "\uE73D", "check_off": "\uE739", "temp": "\uE9CA",
    "warn": "\uE7BA", "lang": "\uE775", "down": "\uE70D", "right": "\uE76C",
    "robot": "\uE99A", "fire": "\uECAD", "layers": "\uE81E", "presets": "\uE734", "delete": "\uE74D",
}


def mix(c1, c2, t):
    """兩個 #rrggbb 顏色混合：t=0 → c1，t=1 → c2。"""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def _cover(w, h, inside, ss=4):
    """超取樣算每個像素被形狀蓋住的比例（0–255），給圓點、圓角方塊用。"""
    out = bytearray(w * h)
    full = ss * ss
    offs = [(i + 0.5) / ss for i in range(ss)]
    for y in range(h):
        for x in range(w):
            hit = sum(1 for oy in offs for ox in offs if inside(x + ox, y + oy))
            out[y * w + x] = hit * 255 // full
    return bytes(out)


class Icons:
    """把系統圖示字型畫成彩色 PNG 小圖（純標準庫：ctypes GDI + zlib）。
    字型不存在或畫失敗就回傳 None，介面照樣只顯示文字。"""

    def __init__(self, root):
        self.root = root
        have = set(tkfont.families(root))
        self.family = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in have), None)
        self.cache = {}
        self._gdi = None

    def get(self, name, size=16, color=ICON_FG):
        key = (name, size, color)
        if key not in self.cache:
            img = None
            try:
                if name == "dot":
                    r = size * 0.32
                    c = size / 2
                    img = self._photo(size, size, _cover(size, size, lambda x, y: (x - c) ** 2 + (y - c) ** 2 <= r * r),
                                      color)
                elif self.family and name in GLYPHS:
                    alpha = self._glyph(GLYPHS[name], size)
                    img = self._photo(size, size, alpha, color) if alpha else None
            except Exception:       # noqa: BLE001  圖示只是裝飾，任何失敗都退回純文字
                img = None
            self.cache[key] = img
        return self.cache[key]

    def button(self, name, size=16):
        """ttk.Button 的圖示參數：一般深灰、停用時淡灰；沒有圖示就是空的（只顯示文字）。"""
        on, off = self.get(name, size), self.get(name, size, OFF_FG)
        return {"image": (on, "disabled", off), "compound": "left"} if on and off else {}

    def logo(self, name, size, color):
        """圓角色塊 + 白色圖示（標題列左上角）。"""
        key = ("logo", name, size, color)
        if key not in self.cache:
            img = None
            try:
                r, n = size * 0.24, size
                def inside(x, y):
                    dx = max(r - x, 0, x - (n - r))
                    dy = max(r - y, 0, y - (n - r))
                    return dx * dx + dy * dy <= r * r
                tile = _cover(n, n, inside)
                glyph = self._glyph(GLYPHS[name], round(size * 0.58)) if self.family and name in GLYPHS else None
                g = bytearray(n * n)
                if glyph:
                    gs = round(size * 0.58)
                    o = (n - gs) // 2
                    for y in range(gs):
                        g[(y + o) * n + o:(y + o) * n + o + gs] = glyph[y * gs:(y + 1) * gs]
                base = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
                px = bytearray(n * n * 4)
                for i in range(n * n):
                    t = g[i] / 255
                    px[i * 4:i * 4 + 3] = bytes(round(c + (255 - c) * t) for c in base)
                    px[i * 4 + 3] = tile[i]
                img = self._png(n, n, px)
            except Exception:       # noqa: BLE001
                img = None
            self.cache[key] = img
        return self.cache[key]

    def _glyph(self, ch, size):
        import ctypes
        from ctypes import wintypes as wt
        if self._gdi is None:
            gdi, user = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")   # 自己的函式表，不影響別處的 argtypes
            H = ctypes.c_void_p
            gdi.CreateCompatibleDC.restype = H
            gdi.CreateCompatibleDC.argtypes = [H]
            gdi.CreateDIBSection.restype = H
            gdi.CreateDIBSection.argtypes = [H, H, wt.UINT, ctypes.POINTER(H), H, wt.DWORD]
            gdi.CreateFontW.restype = H
            gdi.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wt.DWORD] * 8 + [wt.LPCWSTR]
            gdi.SelectObject.restype = H
            gdi.SelectObject.argtypes = [H, H]
            gdi.DeleteObject.argtypes = [H]
            gdi.DeleteDC.argtypes = [H]
            gdi.SetTextColor.argtypes = [H, wt.DWORD]
            gdi.SetBkMode.argtypes = [H, ctypes.c_int]
            gdi.GetGlyphIndicesW.argtypes = [H, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.WORD), wt.DWORD]
            user.DrawTextW.argtypes = [H, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.RECT), wt.UINT]

            class BIH(ctypes.Structure):
                _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                            ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                            ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                            ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]
            self._gdi = (gdi, user, BIH)
        gdi, user, BIH = self._gdi
        hdc = gdi.CreateCompatibleDC(None)
        hdr = BIH(ctypes.sizeof(BIH), size, -size, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        hbm = gdi.CreateDIBSection(hdc, ctypes.addressof(hdr), 0, ctypes.byref(bits), None, 0)
        font = gdi.CreateFontW(-size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0, self.family)   # 4 = 灰階反鋸齒
        try:
            if not (hdc and hbm and font and bits):
                return None
            old_b, old_f = gdi.SelectObject(hdc, hbm), gdi.SelectObject(hdc, font)
            idx = wt.WORD()
            gdi.GetGlyphIndicesW(hdc, ch, 1, ctypes.byref(idx), 1)        # 字型裡沒有這個圖示 → 0xFFFF
            raw = None
            if idx.value != 0xFFFF:
                gdi.SetTextColor(hdc, 0xFFFFFF)
                gdi.SetBkMode(hdc, 1)
                rc = wt.RECT(0, 0, size, size)
                user.DrawTextW(hdc, ch, 1, ctypes.byref(rc), 0x125)        # 置中、單行、不裁切
                gdi.GdiFlush()
                raw = ctypes.string_at(bits, size * size * 4)[1::4]       # 灰階：B=G=R，取一個通道當透明度
            gdi.SelectObject(hdc, old_f)
            gdi.SelectObject(hdc, old_b)
            return raw
        finally:
            for h in (font, hbm):
                if h:
                    gdi.DeleteObject(h)
            if hdc:
                gdi.DeleteDC(hdc)

    def _photo(self, w, h, alpha, color):
        rgb = bytes(int(color[i:i + 2], 16) for i in (1, 3, 5))
        px = bytearray(rgb + b"\0") * (w * h)
        px[3::4] = alpha
        return self._png(w, h, px)

    def _png(self, w, h, px):
        import base64
        import struct
        import zlib
        raw = b"".join(b"\0" + bytes(px[y * w * 4:(y + 1) * w * 4]) for y in range(h))

        def chunk(tag, data):
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
        return tk.PhotoImage(master=self.root, data=base64.b64encode(png).decode("ascii"), format="png")


def setup_look(app, accent):
    """全域配色與 ttk 樣式：頁面淡灰、卡片白底、一個強調色（每個啟動器不同）。"""
    app.accent = accent
    app.accent_tint = mix(accent, "#ffffff", 0.9)
    app.configure(background=PAGE_BG)
    st = ttk.Style(app)
    try:
        st.theme_use("vista")
    except tk.TclError:
        pass
    f = str(app.ui_font)
    app.option_add("*Font", f)
    st.configure(".", font=f, background=CARD_BG)
    st.configure("TLabel", foreground=TEXT_FG)
    st.configure("Page.TFrame", background=PAGE_BG)
    st.configure("Ok.TLabel", foreground=OK_FG)
    st.configure("Bad.TLabel", foreground=BAD_FG)
    st.configure("Warn.TLabel", foreground=WARN_FG)
    st.configure("Dim.TLabel", foreground=DIM_FG)
    st.configure("Title.TLabel", font=str(app.title_font), foreground=TEXT_FG)
    st.configure("Sec.TLabel", font=str(app.sec_font), foreground=TEXT_FG)
    st.configure("Empty.TLabel", foreground=OFF_FG)
    for suffix, bg in (("", CARD_BG), ("H", HOVER_BG)):        # 區塊標題列：一般 / 滑過
        st.configure(f"SecBar{suffix}.TFrame", background=bg)
        st.configure(f"SecBar{suffix}.TLabel", background=bg)
        st.configure(f"SecT{suffix}.TLabel", background=bg, font=str(app.sec_font), foreground=TEXT_FG)
        st.configure(f"Note{suffix}.TLabel", background=bg, foreground=DIM_FG)
    st.configure("Run.TLabel", background=mix(OK_FG, "#ffffff", 0.88), foreground=OK_FG, padding=(10, 3),
                 font=str(app.sec_font))
    st.configure("Idle.TLabel", background="#edf0f4", foreground=DIM_FG, padding=(10, 3), font=str(app.sec_font))
    st.configure("Treeview", rowheight=app.ui_font.metrics("linespace") + 10)
    st.configure("Big.TButton", font=str(app.big_font), padding=(18, 6))
    for cls in ("TCombobox", "TSpinbox"):   # 滾輪用來捲頁面，不再順手改到下拉選單或 Port 的值
        app.unbind_class(cls, "<MouseWheel>")
    for k, v in (("background", CARD_BG), ("relief", "flat"), ("borderWidth", 0), ("highlightThickness", 1),
                 ("highlightBackground", CARD_LINE), ("highlightColor", accent),
                 ("selectBackground", app.accent_tint), ("selectForeground", TEXT_FG)):
        app.option_add(f"*Listbox.{k}", v)
    app.icons = Icons(app)


def make_header(app, title, subtitle, logo):
    """頂端標題列（不隨頁面捲動）：圖示、名稱、說明、執行中數量、介面語言。"""
    bar = ttk.Frame(app, padding=(16, 10, 16, 10))
    bar.pack(side="top", fill="x")
    tk.Frame(app, height=1, background=CARD_LINE).pack(side="top", fill="x")
    bar.columnconfigure(1, weight=1)
    img = app.icons.logo(logo, 40, app.accent)
    icons = [i for i in (app.icons.logo(logo, n, app.accent) for n in (16, 24, 32, 48, 64)) if i]
    if icons:                                   # 視窗左上角與工作列的圖示（要留著參照，不然會被回收）
        app._win_icons = icons
        try:
            app.iconphoto(True, *icons)
        except tk.TclError:
            pass
    ttk.Label(bar, image=img or "").grid(row=0, column=0, rowspan=2, padx=(0, 12))
    ttk.Label(bar, text=title, style="Title.TLabel", font=app.title_font).grid(row=0, column=1, sticky="sw")
    ttk.Label(bar, text=subtitle, style="Dim.TLabel").grid(row=1, column=1, sticky="nw")
    app.run_pill = ttk.Label(bar, style="Idle.TLabel", compound="left", font=app.sec_font)
    app.run_pill.grid(row=0, column=2, rowspan=2, padx=(12, 18))
    ttk.Label(bar, text=T("語言 Language"), image=app.icons.get("lang", 16) or "", compound="left").grid(
        row=0, column=3, rowspan=2, padx=(0, 6))
    app.lang_cb = ttk.Combobox(bar, state="readonly", width=10, values=[n for _c, n in LANGS])
    app.lang_cb.current([c for c, _n in LANGS].index(cur_lang()))
    app.lang_cb.grid(row=0, column=4, rowspan=2)
    app.lang_cb.bind("<<ComboboxSelected>>", app._on_lang)
    set_running(app, 0)
    return bar


def set_running(app, n):
    """標題列的「N 個執行中」膠囊：有在跑是綠色，沒有是灰色。"""
    color = OK_FG if n else OFF_FG
    app.run_pill.configure(text=T("{n} 個執行中", n=n), style="Run.TLabel" if n else "Idle.TLabel",
                           image=app.icons.get("dot", 12, color) or "")


def paint_cmd(t):
    """指令預覽上色：參數名稱、執行檔、說明行。"""
    t.tag_configure("flag", foreground="#7cc7ff")
    t.tag_configure("exe", foreground="#f3c77a")
    t.tag_configure("note", foreground="#8d9aae")
    for tag in ("flag", "exe", "note"):
        t.tag_remove(tag, "1.0", "end")
    for n, line in enumerate(t.get("1.0", "end-1c").split("\n"), 1):
        if " --" not in line and not line.lstrip().startswith("-"):
            t.tag_add("note", f"{n}.0", f"{n}.end")
            continue
        m = re.match(r'\s*("[^"]+\.exe"|\S+\.exe)', line, re.I)
        if m:
            t.tag_add("exe", f"{n}.{m.start(1)}", f"{n}.{m.end(1)}")
        for m in re.finditer(r'(?<![\w"\\:.])--?[A-Za-z][\w.-]*', line):
            t.tag_add("flag", f"{n}.{m.start()}", f"{n}.{m.end()}")


def build_gpu_cards(app, gpus, keep, detail):
    """顯卡卡片排成一列（超過 4 張換行），回傳 {index: (勾選變數, 卡片)}。"""
    frame = app.gpu_frame
    for c in range(8):
        frame.columnconfigure(c, weight=0, uniform="")
    cols = min(4, max(1, len(gpus)))
    for c in range(cols):
        frame.columnconfigure(c, weight=1, uniform="gpu")
    rows = {}
    for r, g in enumerate(gpus):
        var = tk.BooleanVar(value=g["index"] in keep)
        card = GpuCard(frame, app, f"GPU {g['index']}", detail(g), var, app._on_gpu_change)
        card.grid(row=r // cols, column=r % cols, sticky="ew", padx=(0 if r % cols == 0 else 8, 0),
                  pady=(0 if r < cols else 8, 0))
        rows[g["index"]] = (var, card)
    return rows


# ---------------------------------------------------------------- 可捲動頁面 / 可收合卡片
class ScrollPage(ttk.Frame):
    """整個視窗內容可捲動。內容比視窗矮時撐滿高度，最後一個區塊（執行中清單）照舊跟著視窗長高。"""

    def __init__(self, master):
        super().__init__(master, style="Page.TFrame")
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=PAGE_BG, yscrollincrement=1)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.body = ttk.Frame(self.canvas, padding=12, style="Page.TFrame")
        self._win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self._size = None
        self._pending = None
        self._settle = None
        self._retries = 0
        self._wheel = 0.0
        self._dead = False
        self.canvas.bind("<Configure>", self.sync)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self.bind_all("<<TraverseIn>>", self._on_traverse, add="+")

    def watch(self):
        """區塊長高、變矮時重算捲動範圍（版面建好後呼叫一次）。"""
        for w in self.body.winfo_children():
            w.bind("<Configure>", self.sync, add="+")
            w.bind("<Unmap>", self.sync, add="+")      # 被擠到沒空間時 grid 直接把它藏起來，不會有 Configure
        self.sync()

    def _on_destroy(self, e):
        if e.widget is self:                  # 關視窗時取消還沒跑的重算，免得 Tk 報 invalid command name
            self._dead = True
            for attr in ("_pending", "_settle"):
                if getattr(self, attr) is not None:
                    self.after_cancel(getattr(self, attr))
                    setattr(self, attr, None)

    def sync(self, _e=None):
        if self._pending is None and not self._dead:
            self._pending = self.after_idle(self._sync)

    def _sync(self):
        self._pending = None
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        need = self.body.winfo_reqheight()
        size = (cw, max(need, ch))
        if size != self._size:
            self._size = size
            self.canvas.itemconfigure(self._win, width=size[0], height=size[1])
            self.canvas.configure(scrollregion=(0, 0) + size)
        if need > ch + 1:
            self.vbar.grid()
        else:
            self.vbar.grid_remove()
            self.canvas.yview_moveto(0)
        if self._settle is None and not self._dead:
            self._settle = self.after(80, self._settle_check)

    def _settle_check(self):
        """連續展開幾個區塊時，Tk 可能先跑完 _sync 才算好新的高度，或畫布沒把新高度套到內容上；
        稍後再對一次，不對就重套（最多連續 5 次，免得視窗最小化之類的情況一直重試）。"""
        self._settle = None
        if not self._size:
            return
        want = max(self.body.winfo_reqheight(), self.canvas.winfo_height())
        stale = self._size[1] != want
        unapplied = self.body.winfo_ismapped() and abs(self.body.winfo_height() - self._size[1]) > 1
        if (stale or unapplied) and self._retries < 5:
            self._retries += 1
            self._size = None                 # 強制重新設定畫布上的內容大小
            self.sync()
        else:                                 # 對了，或重試用完（下次有變動再試）
            self._retries = 0

    def fit(self):
        """初始視窗剛好裝下內容；比螢幕工作區域（扣掉工作列）高就以它為上限、其餘用捲動，並把視窗放進螢幕內。"""
        top = self.winfo_toplevel()
        top.update_idletasks()
        x0, y0, x1, y1 = 0, 0, top.winfo_screenwidth(), top.winfo_screenheight() - 48
        try:
            import ctypes
            from ctypes import wintypes
            rc = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rc), 0):  # SPI_GETWORKAREA
                x0, y0, x1, y1 = rc.left, rc.top, rc.right, rc.bottom
        except (AttributeError, OSError):
            pass
        chrome = 40                                   # 標題列 + 邊框
        other = top.winfo_reqheight() - self.winfo_reqheight()      # 頁面以外的部分（頂端標題列）
        self.canvas.configure(width=self.body.winfo_reqwidth(),
                              height=min(self.body.winfo_reqheight(), y1 - y0 - chrome - other))
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight() + chrome
        top.geometry(f"+{max(x0, x0 + (x1 - x0 - w) // 2)}+{max(y0, y0 + (y1 - y0 - h) // 2)}")

    def widen(self):
        """內容變寬（例如換成字比較長的語言）時把視窗加寬，右邊不會被切掉。"""
        top = self.winfo_toplevel()
        top.update_idletasks()
        need = self.body.winfo_reqwidth() + (self.vbar.winfo_width() if self.vbar.winfo_ismapped() else 0)
        for w in top.pack_slaves():
            if w is not self:
                need = max(need, w.winfo_reqwidth())
        if top.winfo_width() < need:
            top.geometry(f"{need}x{top.winfo_height()}")

    def _inside(self, w):
        while w is not None:
            if w is self:
                return True
            w = w.master
        return False

    def _on_wheel(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):      # 下拉選單的彈出清單等 Tk 內部視窗
            return
        if w is None or not self._inside(w):
            return
        x = w
        while x is not None and x is not self.body:
            if isinstance(x, (tk.Text, tk.Listbox, ttk.Treeview)):
                first, last = x.yview()
                if first > 0.0 or last < 1.0:  # 內容超出時讓它自己捲
                    return
                break
            x = x.master
        self._wheel += -e.delta * 0.4        # 一格滾輪 = 48 px；觸控板的小 delta 會累積
        step = int(self._wheel)
        if step:
            self._wheel -= step
            self.canvas.yview_scroll(step, "units")

    def _on_traverse(self, e):
        """Tab 切換到畫面外的欄位時，自動捲過去。"""
        w = e.widget
        if not isinstance(w, tk.Misc) or not self._inside(w) or self._size is None:
            return
        total, ch = self._size[1], self.canvas.winfo_height()
        if total <= ch:
            return
        y = w.winfo_rooty() - self.body.winfo_rooty()
        top = self.canvas.canvasy(0)
        if y < top:
            self.canvas.yview_moveto(y / total)
        elif y + w.winfo_height() > top + ch:
            self.canvas.yview_moveto(min(y, y + w.winfo_height() - ch) / total)


class Card(tk.Frame):
    """白底細框的卡片容器。"""

    def __init__(self, master, **kw):
        super().__init__(master, background=CARD_BG, highlightthickness=1, highlightbackground=CARD_LINE,
                         highlightcolor=CARD_LINE, borderwidth=0, **kw)


class Section(Card):
    """可收合的卡片區塊：標題列（圖示、名稱、收合時的摘要、⌄ / ›）點一下切換，內容放在 .body。"""

    def __init__(self, master, title, on_toggle=None, padding=10, icon=None, icons=None, accent=ICON_FG, font=None):
        super().__init__(master)
        self.title = title.strip()
        self.is_open = True
        self._on_toggle = on_toggle
        self._sticky = None
        self._note = ""
        self._hover = False
        self.head = ttk.Frame(self, style="SecBar.TFrame", padding=(12, 7, 12, 7), cursor="hand2", takefocus=1)
        self.head.grid(row=0, column=0, sticky="ew")
        self.head.columnconfigure(1, weight=1)
        img = icons.get(icon, 18, accent) if icons and icon else None
        self.icon = ttk.Label(self.head, image=img or "", style="SecBar.TLabel", cursor="hand2")
        self.icon.grid(row=0, column=0, padx=(0, 8) if img else 0)
        self.label = ttk.Label(self.head, style="SecT.TLabel", cursor="hand2", **({"font": font} if font else {}))
        self.label.grid(row=0, column=1, sticky="w")
        self.note = ttk.Label(self.head, style="Note.TLabel", cursor="hand2")
        self.note.grid(row=0, column=2, sticky="e", padx=(12, 8))
        self._chev = (icons.get("down", 14, DIM_FG), icons.get("right", 14, DIM_FG)) if icons else (None, None)
        self.chev = ttk.Label(self.head, style="SecBar.TLabel", cursor="hand2")
        self.chev.grid(row=0, column=3, sticky="e")
        self.rule = tk.Frame(self, height=1, background=CARD_LINE)
        self.rule.grid(row=1, column=0, sticky="ew")
        self.body = ttk.Frame(self, padding=(padding + 4, padding, padding + 4, padding + 2))
        self.body.grid(row=2, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        for w in (self.head, self.icon, self.label, self.note, self.chev):
            w.bind("<Button-1>", lambda e: self.toggle())
            w.bind("<Enter>", lambda e: self._set_hover(True))
            w.bind("<Leave>", self._on_leave)
        self.head.bind("<space>", lambda e: self.toggle())
        self.head.bind("<Return>", lambda e: self.toggle())
        self.head.bind("<FocusIn>", lambda e: self._set_hover(True))      # Tab 到標題列時看得出來
        self.head.bind("<FocusOut>", lambda e: self._set_hover(False))
        self._show()

    def _on_leave(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            w = None
        if w not in (self.head, self.icon, self.label, self.note, self.chev):
            self._set_hover(False)

    def _set_hover(self, on):
        if on != self._hover:
            self._hover = on
            s = "H" if on else ""
            self.head.configure(style=f"SecBar{s}.TFrame")
            self.icon.configure(style=f"SecBar{s}.TLabel")
            self.chev.configure(style=f"SecBar{s}.TLabel")
            self.label.configure(style=f"SecT{s}.TLabel")
            self.note.configure(style=f"Note{s}.TLabel")

    def _show(self):
        self.label.configure(text=self.title)
        img = self._chev[0 if self.is_open else 1]
        self.chev.configure(image=img or "", text="" if img else ("⯆" if self.is_open else "⯈"))
        self.note.configure(text="" if self.is_open else self._note)

    def set_note(self, text):
        """收合時標題列右邊顯示的摘要（例如目前的模型、Port）。"""
        if text != self._note:
            self._note = text
            if not self.is_open:
                self.note.configure(text=text)

    def toggle(self):
        self.set_open(not self.is_open)

    def set_open(self, on):
        if on == self.is_open:
            return
        self.is_open = on
        sticky = self.grid_info().get("sticky", "")
        if on:
            self.rule.grid()
            self.body.grid()
            if self._sticky is not None:
                self.grid_configure(sticky=self._sticky)
        else:
            self.rule.grid_remove()
            self.body.grid_remove()
            self._sticky = sticky
            if "s" in sticky:                # 會撐高的區塊收合時不要留一個空框
                self.grid_configure(sticky=sticky.replace("s", ""))
        self._show()
        if self._on_toggle:
            self._on_toggle()


class AccentButton(tk.Button):
    """主要動作按鈕：強調色底、白字；滑過變深，停用時變灰。"""

    def __init__(self, master, accent, **kw):
        self._colors = (accent, mix(accent, "#000000", 0.18), "#c5ccd6")
        super().__init__(master, background=accent, foreground="#ffffff", activebackground=self._colors[1],
                         activeforeground="#ffffff", disabledforeground="#f4f6f9", relief="flat", borderwidth=0,
                         highlightthickness=2, highlightbackground=CARD_BG, highlightcolor=mix(accent, "#ffffff", 0.5),
                         cursor="hand2", **kw)
        self._in = False
        self.bind("<Enter>", lambda e: self._paint(True), add="+")
        self.bind("<Leave>", lambda e: self._paint(False), add="+")

    def configure(self, cnf=None, **kw):
        out = super().configure(cnf, **kw)
        if "state" in kw or (isinstance(cnf, dict) and "state" in cnf):
            self._paint(self._in)
        return out

    config = configure

    def _paint(self, inside):
        self._in = inside
        off = str(self.cget("state")) == "disabled"
        bg = self._colors[2] if off else self._colors[1] if inside else self._colors[0]
        super().configure(background=bg, cursor="arrow" if off else "hand2")


class GpuCard(tk.Canvas):
    """一張顯卡的圖像化卡片：勾選、型號、VRAM 與使用率量表、溫度、正在用它的伺服器。點一下或空白鍵切換勾選。"""

    def __init__(self, master, app, title, detail, var, on_change):
        self.app, self.title, self.detail, self.var, self.on_change = app, title, detail, var, on_change
        self.g = {}
        self.users = ""
        self.badge = None            # (文字, 實心?)
        self.plan = None             # 啟動後的 VRAM 預估 {"add": MiB, "level": ok/warn/bad, "text": 說明}
        self._hover = False
        super().__init__(master, width=190, height=self._layout()["h"], background=CARD_BG,
                         highlightthickness=0, borderwidth=0, takefocus=1, cursor="hand2")
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self._click)
        self.bind("<space>", self._click)
        self.bind("<FocusIn>", lambda e: self.redraw())
        self.bind("<FocusOut>", lambda e: self.redraw())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))

    def _layout(self):
        L = self.app.ui_font.metrics("linespace")
        S = self.app.small_font.metrics("linespace")
        y = {"pad": 12}
        y["r1"] = 12 + L // 2                 # GPU n、勾選、徽章
        y["r2"] = y["r1"] + L                 # 型號
        y["r3"] = y["r2"] + L // 2 + 8 + S // 2   # VRAM
        y["b1"] = y["r3"] + S // 2 + 3        # VRAM 量表
        y["rp"] = y["b1"] + 6 + 5 + S // 2    # 啟動後的 VRAM 預估
        y["r4"] = y["rp"] + S // 2 + 8 + S // 2    # 使用率、溫度
        y["b2"] = y["r4"] + S // 2 + 3        # 使用率量表
        y["r5"] = y["b2"] + 6 + 7 + S // 2    # 誰在用
        y["h"] = y["r5"] + S // 2 + 10
        return y

    def _click(self, _e=None):
        self.var.set(not self.var.get())
        self.on_change()
        return "break"

    def _set_hover(self, on):
        self._hover = on
        self.redraw()

    def show(self, g, users, badge):
        self.g, self.users, self.badge = g, users, badge
        self.redraw()

    def redraw(self):
        self.delete("all")
        y = self._layout()
        if int(self["height"]) != y["h"]:
            self.configure(height=y["h"])
        w = max(self.winfo_width(), int(self["width"]))
        on = bool(self.var.get())
        acc = self.app.accent
        ui, small, bold = self.app.ui_font, self.app.small_font, self.app.sec_font
        line = acc if on else ("#b9c3cf" if self._hover else CARD_LINE)
        self.create_rectangle(1, 1, w - 1, y["h"] - 1, fill=self.app.accent_tint if on else CARD_BG,
                              outline=line, width=2 if on else 1)
        if self.focus_get() is self:
            self.create_rectangle(4, 4, w - 4, y["h"] - 4, outline=mix(acc, "#ffffff", 0.35), dash=(2, 2))
        x = 14
        img = self.app.icons.get("check_on" if on else "check_off", 18, acc if on else DIM_FG)
        if img:
            self.create_image(x + 9, y["r1"], image=img)
        else:
            self.create_text(x, y["r1"], text="☑" if on else "☐", anchor="w", font=ui, fill=acc if on else DIM_FG)
        self.create_text(x + 26, y["r1"], text=self.title, anchor="w", font=bold, fill=TEXT_FG)
        if self.badge:
            text, solid = self.badge
            tw = small.measure(text)
            bx1, bh = w - 12, small.metrics("linespace") + 4
            self.create_rectangle(bx1 - tw - 14, y["r1"] - bh // 2, bx1, y["r1"] + bh // 2,
                                  fill=acc if solid else CARD_BG, outline=acc)
            self.create_text(bx1 - 7, y["r1"], text=text, anchor="e", font=small, fill="#ffffff" if solid else acc)
        self.create_text(x + 26, y["r2"], text=self.detail, anchor="w", font=small, fill=DIM_FG)
        g = self.g
        used, total = g.get("used"), g.get("total")
        self.create_text(x, y["r3"], text="VRAM", anchor="w", font=small, fill=DIM_FG)
        if used is not None and total:
            self.create_text(w - 14, y["r3"], text=f"{used / 1024:.1f} / {total / 1024:.1f} GiB", anchor="e",
                             font=small, fill=TEXT_FG)
        frac = (used / total) if used is not None and total else None
        self._bar(x, y["b1"], w - 14, frac, acc)
        plan = self.plan if on else None
        if plan and frac is not None:            # 預估：量表上淡色延伸到啟動後的用量，超過就在尾端標紅
            color = {"ok": acc, "warn": WARN_FG, "bad": BAD_FG}[plan["level"]]
            after = (used + plan["add"]) / total
            x0 = x + round((w - 14 - x) * min(frac, 1.0))
            x1 = x + round((w - 14 - x) * min(after, 1.0))
            if x1 > x0:
                self.create_rectangle(x0, y["b1"], x1, y["b1"] + 6, fill=mix(color, "#ffffff", 0.5), outline="")
            if after > 1.0:
                self.create_rectangle(w - 17, y["b1"] - 2, w - 14, y["b1"] + 8, fill=BAD_FG, outline="")
            self.create_text(x, y["rp"], text=elide(small, plan["text"], w - 14 - x), anchor="w", font=small,
                             fill={"ok": OK_FG, "warn": WARN_FG, "bad": BAD_FG}[plan["level"]])
        util = g.get("util")
        self.create_text(x, y["r4"], text=T("使用率 {util}%", util=f"{util:.0f}") if util is not None else "",
                         anchor="w", font=small, fill=DIM_FG)
        temp = g.get("temp")
        if temp is not None:
            tc = BAD_FG if temp >= 85 else WARN_FG if temp >= 70 else TEXT_FG
            tx = w - 14 - small.measure(f"{temp:.0f}°C")
            self.create_text(w - 14, y["r4"], text=f"{temp:.0f}°C", anchor="e", font=small, fill=tc)
            ti = self.app.icons.get("temp", 14, tc)
            if ti:
                self.create_image(tx - 9, y["r4"], image=ti)
        self._bar(x, y["b2"], w - 14, (util / 100) if util is not None else None, OK_FG)
        if self.users:
            d = self.app.icons.get("dot", 12, OK_FG)
            if d:
                self.create_image(x + 5, y["r5"], image=d)
            self.create_text(x + 14, y["r5"], text=elide(small, self.users, w - 28 - x), anchor="w", font=small,
                             fill=OK_FG)

    def _bar(self, x0, top, x1, frac, color):
        self.create_rectangle(x0, top, x1, top + 6, fill=TRACK_BG, outline="")
        if frac:
            self.create_rectangle(x0, top, x0 + max(2, round((x1 - x0) * min(frac, 1.0))), top + 6,
                                  fill=color, outline="")

# ---------------------------------------------------------------- 三種伺服器：互相偵測、用到哪張卡、即時狀態
ENGINE_NAMES = {"llama": "llama.cpp", "basalt": "Basalt", "strata": "Strata"}
ENGINE_SHORT = {"llama": "llama", "basalt": "Basalt", "strata": "Strata"}


def set_app_id(name):
    """工作列把這個啟動器當成獨立的程式：用自己的圖示，不跟其他 pythonw 視窗疊在一起。要在開視窗前呼叫。"""
    try:
        import ctypes
        ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(name))
    except (OSError, AttributeError):
        pass


def _cmd_arg(cl, *names):
    """命令列裡某個參數的值（--flag 值 或 --flag=值，值可以有引號）。"""
    for name in names:
        m = re.search(r"(?:^|\s)" + re.escape(name) + r"[\s=]+(\"[^\"]*\"|\S+)", cl)
        if m:
            return m.group(1).strip('"')
    return None


def gpu_pids():
    """{pid: {GPU 編號}}：nvidia-smi 看到哪些程序開在哪張卡上。"""
    index = {}
    for line in run_quiet(["nvidia-smi", "--query-gpu=index,uuid", "--format=csv,noheader"]).splitlines():
        a = [x.strip() for x in line.split(",")]
        if len(a) == 2 and a[0].isdigit():
            index[a[1]] = int(a[0])
    out = {}
    for line in run_quiet(["nvidia-smi", "--query-compute-apps=pid,gpu_uuid", "--format=csv,noheader"]).splitlines():
        a = [x.strip() for x in line.split(",")]
        if len(a) == 2 and a[0].isdigit() and a[1] in index:
            out.setdefault(int(a[0]), set()).add(index[a[1]])
    return out


def _server_of(p, procs):
    """一個程序是不是 llama-server / Basalt / Strata 伺服器：是就回傳 {engine, port, gpu, model}。"""
    name, cl = (p.get("n") or "").lower(), p.get("c") or ""
    if name == "llama-server.exe":
        port = _cmd_arg(cl, "--port")
        return {"engine": "llama", "port": int(port) if port and port.isdigit() else 8080, "gpu": "?",
                "model": _cmd_arg(cl, "--alias", "-a") or os.path.basename(_cmd_arg(cl, "--model", "-m") or "?")}
    if name == "basalt.exe" and re.search(r"basalt\.exe\"?\s+serve\b", cl, re.I):
        port = _cmd_arg(cl, "--port")
        return {"engine": "basalt", "port": int(port) if port and port.isdigit() else 8080,
                "gpu": _cmd_arg(cl, "--gpu") or "0",
                "model": os.path.basename(_cmd_arg(cl, "--model") or _cmd_arg(cl, "--config") or "?")}
    if name in ("python.exe", "pythonw.exe") and re.search(r"serve[\\/.]server", cl) \
            and re.search(r"--engine[\s=]+\"?strata", cl):
        parent = procs.get(p.get("p"))
        if parent and re.search(r"serve[\\/.]server", parent.get("c") or ""):
            return None                   # venv 的 python.exe 會再開一個真正的 python：只算最外層那個
        cfg, port, gpu = _cmd_arg(cl, "--config"), _cmd_arg(cl, "--port"), _cmd_arg(cl, "--gpu")
        if cfg and (not port or not gpu):
            try:
                with open(cfg, encoding="utf-8-sig") as f:
                    c = json.load(f)
                port = port or str(c.get("port") or 8080)
                g = c.get("gpu", 0)
                gpu = gpu or (",".join(map(str, g)) if isinstance(g, list) else str(g))
            except (OSError, ValueError, AttributeError):
                pass
        return {"engine": "strata", "port": int(port) if port and str(port).isdigit() else 8080,
                "gpu": gpu or "?", "model": os.path.basename(cfg or "?")}
    return None


def engine_servers():
    """執行中的 llama-server、Basalt、Strata（不論是誰開的）：[{engine, pid, port, gpu, model}]。
    GPU 以 nvidia-smi 看到的為準：伺服器本身或它的子孫程序開在哪幾張卡就算哪幾張；看不到才用命令列的參數。"""
    ps = ("Get-CimInstance Win32_Process | ForEach-Object { if ($_.Name -match "
          "'^(llama-server|basalt|python|pythonw)\\.exe$') { [pscustomobject]@{n=$_.Name; i=$_.ProcessId; "
          "p=$_.ParentProcessId; c=$_.CommandLine} } else { [pscustomobject]@{i=$_.ProcessId; p=$_.ParentProcessId} } }"
          " | ConvertTo-Json -Compress")
    out = run_quiet(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=20)
    try:
        data = json.loads(out) if out.strip() else []
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    kids, procs = {}, {}
    for p in data:
        if isinstance(p, dict) and isinstance(p.get("i"), int):
            kids.setdefault(p.get("p"), []).append(p["i"])
            if p.get("n"):
                procs[p["i"]] = p
    on_gpu = gpu_pids() if procs else {}
    found, seen = [], set()
    for pid, p in sorted(procs.items()):
        s = _server_of(p, procs)
        if not s or (s["engine"], s["port"]) in seen:
            continue
        seen.add((s["engine"], s["port"]))
        gpus, todo, done = set(), [pid], set()
        while todo:                                  # 伺服器和它所有子孫程序用到的卡
            q = todo.pop()
            if q in done:
                continue
            done.add(q)
            gpus |= on_gpu.get(q, set())
            todo += kids.get(q, [])
        if gpus:
            s["gpu"] = ",".join(map(str, sorted(gpus)))
        s["pid"] = pid
        found.append(s)
    return found


def _get_json(port, path, timeout=1.5):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError, ValueError):
        return None


def server_stats(port, engine, prev=None):
    """伺服器現在在做什麼（三種引擎都有 /slots；Basalt、Strata 另外看 /status）：
    {"busy": 處理中的槽數, "slots": 總槽數, "tok_s": 生成速度或 None, "ctx": 用掉的 context, "n_ctx": 上限,
     "queued": 排隊數, "hit": 專家在 VRAM 的命中率或 None}。llama.cpp 沒給速度，用兩次輪詢之間多生成幾個 token 來算。"""
    slots = _get_json(port, "/slots")
    if not isinstance(slots, list):
        return None
    now = time.time()
    st = {"busy": 0, "slots": 0, "tok_s": None, "ctx": 0, "n_ctx": 0, "queued": 0, "hit": None, "_dec": {}}
    rate, have_rate = 0.0, False
    for s in slots:
        if not isinstance(s, dict):
            continue
        st["slots"] += 1
        busy = bool(s.get("is_processing"))
        st["busy"] += busy
        nt = s.get("next_token")
        nt = nt[0] if isinstance(nt, list) and nt and isinstance(nt[0], dict) else {}
        dec = nt.get("n_decoded") or 0
        used = s.get("ctx_used")
        if not isinstance(used, (int, float)):
            used = (s.get("n_prompt_tokens") or 0) + (dec if busy else 0)
        n_ctx = s.get("n_ctx") or 0
        if used >= st["ctx"]:
            st["ctx"], st["n_ctx"] = int(used), n_ctx or st["n_ctx"]
        st["n_ctx"] = st["n_ctx"] or n_ctx
        if isinstance(s.get("tok_s"), (int, float)):          # Basalt 直接給速度
            if busy:
                rate += s["tok_s"]
                have_rate = True
        elif busy:
            sid, task = s.get("id"), s.get("id_task")
            st["_dec"][sid] = (now, task, dec)
            old = (prev or {}).get("_dec", {}).get(sid)
            if old and old[1] == task and dec >= old[2] and now - old[0] > 0.5:
                rate += (dec - old[2]) / (now - old[0])
                have_rate = True
        hit = s.get("hit")
        if isinstance(hit, dict) and isinstance(hit.get("vram"), (int, float)):
            st["hit"] = hit["vram"] + (hit.get("peer") or 0)
    if engine in ("basalt", "strata"):
        s2 = _get_json(port, "/status")
        if isinstance(s2, dict):
            st["queued"] = s2.get("queued") or 0
            if engine == "strata" and s2.get("busy"):
                st["busy"] = max(st["busy"], 1)
                if isinstance(s2.get("tokens_per_s"), (int, float)):
                    rate, have_rate = s2["tokens_per_s"], True
    st["tok_s"] = rate if have_rate else None
    return st


def fmt_tokens(n):
    return f"{n / 1000:.0f}k" if n >= 10000 else f"{n / 1000:.1f}k" if n >= 1000 else str(int(n))


def activity_text(st):
    """執行中清單「活動」「Context」兩欄的文字。"""
    if not st:
        return "", ""
    if st["busy"]:
        act = f"{st['tok_s']:.1f} tok/s" if st.get("tok_s") else T("處理中")
        if st["slots"] > 1:
            act += f"  ({st['busy']}/{st['slots']})"
    else:
        act = T("閒置")
    if st.get("queued"):
        act += "  " + T("排隊 {n}", n=st["queued"])
    if st.get("hit") is not None:
        act += "  " + T("專家命中 {p}%", p=f"{min(st['hit'], 1) * 100:.0f}")
    ctx = ""
    if st.get("n_ctx"):
        ctx = f"{fmt_tokens(st['ctx'])} / {fmt_tokens(st['n_ctx'])}  {st['ctx'] * 100 // st['n_ctx']}%"
    return act, ctx


class Poller(threading.Thread):
    """背景輪詢：顯卡、監聽中的 port、三種伺服器的程序（每 6 秒）、各 port 的健康與即時狀態（每 3 秒）。"""

    def __init__(self, engine):
        super().__init__(daemon=True)
        self.engine = engine
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.watch_ports = set()
        self.data = None
        self._last_procs = 0.0
        self._procs = []
        self._stats = {}

    def run(self):
        while True:
            gpus = query_gpus()
            listen = listeners()
            if time.time() - self._last_procs > 6:
                self._procs = engine_servers()
                self._last_procs = time.time()
            with self.lock:
                engines = {p: self.engine for p in self.watch_ports}
            engines.update({s["port"]: s["engine"] for s in self._procs})
            health = {p: check_health(p) for p in engines if p in listen}
            stats = {}
            for p, h in health.items():
                if h == 200:
                    st = server_stats(p, engines[p], self._stats.get(p))
                    if st:
                        stats[p] = st
            self._stats = stats
            with self.lock:
                self.data = {"gpus": gpus, "listen": listen, "health": health, "stats": stats,
                             "procs": [s for s in self._procs if s["engine"] == self.engine],
                             "others": [s for s in self._procs if s["engine"] != self.engine]}
            self.wake.wait(3)
            self.wake.clear()

    def poke(self, procs=False):
        if procs:
            self._last_procs = 0.0
        self.wake.set()


# ---------------------------------------------------------------- VRAM 預估：GGUF 檔頭、KV cache
_GGUF_FMT = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
_GGUF_CACHE = {}
MiB = 1024 * 1024


def _gguf_one(path):
    """一個 GGUF 檔的檔頭：{"kv": metadata（小的數字陣列也讀，字串陣列跳過；"__n_tensors" = 張量數）,
    "tensors": {名稱: (bytes, 形狀)}}。讀不到就是空的。"""
    try:
        st = os.stat(path)
    except OSError:
        return {"kv": {}, "tensors": {}}
    key = (path, st.st_mtime_ns, st.st_size)
    if key in _GGUF_CACHE:
        return _GGUF_CACHE[key]
    kv, infos = {}, []
    try:
        with open(path, "rb", buffering=1 << 20) as f:
            if f.read(4) != b"GGUF":
                raise ValueError
            f.read(4)
            nt, nkv = struct.unpack("<QQ", f.read(16))
            kv["__n_tensors"] = nt

            def rstr():
                n, = struct.unpack("<Q", f.read(8))
                return f.read(n).decode("utf-8", "replace")

            def rval(t):
                if t == 8:
                    return rstr()
                if t == 9:
                    it, n = struct.unpack("<IQ", f.read(12))
                    if it in _GGUF_FMT and n <= 4096:              # 每層一個值的陣列（KV heads、滑動視窗…）
                        return list(struct.unpack("<" + _GGUF_FMT[it] * n, f.read(struct.calcsize(_GGUF_FMT[it]) * n)))
                    if it == 8:
                        for _ in range(n):
                            k, = struct.unpack("<Q", f.read(8))
                            f.seek(k, 1)
                    elif it in _GGUF_FMT:
                        f.seek(struct.calcsize(_GGUF_FMT[it]) * n, 1)
                    else:
                        for _ in range(n):
                            rval(it)
                    return None
                fmt = "<" + _GGUF_FMT[t]
                return struct.unpack(fmt, f.read(struct.calcsize(fmt)))[0]
            for _ in range(nkv):
                k = rstr()
                t, = struct.unpack("<I", f.read(4))
                kv[k] = rval(t)
            for _ in range(nt):
                name = rstr()
                nd, = struct.unpack("<I", f.read(4))
                dims = list(struct.unpack("<" + "Q" * nd, f.read(8 * nd)))
                _t, off = struct.unpack("<IQ", f.read(12))
                infos.append((off, name, dims))
            align = kv.get("general.alignment") if isinstance(kv.get("general.alignment"), int) else 32
            start = -(-f.tell() // align) * align
    except (OSError, ValueError, KeyError, struct.error):
        infos = []
    tensors = {}
    infos.sort()
    for i, (off, name, dims) in enumerate(infos):            # 大小 = 下一個張量的位移 - 自己的位移
        end = infos[i + 1][0] if i + 1 < len(infos) else st.st_size - start
        tensors[name] = (max(0, end - off), dims)
    _GGUF_CACHE[key] = info = {"kv": kv, "tensors": tensors}
    return info


def gguf_info(path):
    """GGUF 模型的 metadata 和全部張量（分片模型 -00001-of-0000N 會把每一片的張量加在一起）。"""
    m = re.search(r"-00001-of-(\d{5})\.gguf$", path or "", re.I)
    parts = [path[:m.start()] + f"-{i:05d}-of-{m.group(1)}.gguf" for i in range(1, int(m.group(1)) + 1)] \
        if m else [path]
    kv, tensors = {}, {}
    for i, p in enumerate(parts):
        one = _gguf_one(p)
        if i == 0:
            kv = one["kv"]
        tensors.update(one["tensors"])
    return {"kv": kv, "tensors": tensors}


def fmt_ctx(v):
    """context 長度的慣用寫法：262144 → 256K、8192 → 8K；0 或空白回傳空字串。"""
    v = str(v or "").strip()
    if not v.isdigit() or int(v) == 0:
        return ""
    n = int(v)
    return f"{n // 1024}K" if n >= 1024 and n % 1024 == 0 else str(n)


def _opts(args, names):
    """參數列裡某個參數每一次出現的值（--flag 值 或 --flag=值）。"""
    out = []
    for i, a in enumerate(args):
        a = str(a)
        for n in names:
            if a == n and i + 1 < len(args):
                out.append(str(args[i + 1]).strip('"'))
            elif a.startswith(n + "="):
                out.append(a[len(n) + 1:].strip('"'))
    return out


def _opt(args, names):
    """參數最後一次出現的值；沒有回傳 None。"""
    vals = _opts(args, names)
    return vals[-1] if vals else None


KV_BYTES = {"f32": 4,"f16": 2, "fp16": 2, "bf16": 2, "f8_e4m3": 1, "fp8": 1, "q8_0": 34 / 32, "int8": 1056 / 1024,
            "q4_0": 18 / 32, "q4_1": 20 / 32, "iq4_nl": 18 / 32, "q5_0": 22 / 32, "q5_1": 24 / 32, "nvfp4": 9 / 16,
            "k8v4": 816 / 1024, "k8v5": 880 / 1024}


def kv_shape(kv):
    """從模型 metadata 算 KV cache 的形狀：
    {"layers": [(層, 每 token 的 K 元素數, V 元素數, 是否滑動視窗層)], "window": 視窗長度,
     "rec": [(層, 每個序列的循環狀態 bytes)]}。混合架構（每隔幾層才一層全注意力）、MLA、SWA 都算進去。"""
    arch = kv.get("general.architecture") or ""

    def g(k, d=None):
        v = kv.get(f"{arch}.{k}")
        return d if v is None else v
    n_layer = int(g("block_count", 0) or 0)
    nextn = g("nextn_predict_layers", 0)
    n_main = n_layer - (nextn if isinstance(nextn, int) and 0 < nextn < n_layer else 0)
    n_head = g("attention.head_count", 0)
    n_head = max(n_head) if isinstance(n_head, list) and n_head else n_head if isinstance(n_head, int) else 0
    hkv = g("attention.head_count_kv")
    emb = g("embedding_length", 0) or 0
    hd = emb // n_head if n_head else 0
    kl, vl = g("attention.key_length", hd) or hd, g("attention.value_length", hd) or hd
    lora = g("attention.kv_lora_rank")
    rope = g("rope.dimension_count", 64) or 64
    rec_flags = g("attention.recurrent_layers")
    interval = g("full_attention_interval")
    window = g("attention.sliding_window", 0) or 0
    pattern = g("attention.sliding_window_pattern")
    inner, state = g("ssm.inner_size", 0) or 0, g("ssm.state_size", 0) or 0
    groups, conv = g("ssm.group_count", 1) or 1, g("ssm.conv_kernel", 4) or 4
    rec_bytes = ((conv - 1) * (inner + 2 * groups * state) + state * inner) * 4 if inner and state else 0
    layers, rec = [], []
    for i in range(n_main):
        heads = hkv[i] if isinstance(hkv, list) and i < len(hkv) else hkv if isinstance(hkv, int) else n_head
        if isinstance(rec_flags, list) and i < len(rec_flags):
            recurrent = bool(rec_flags[i])
        elif isinstance(interval, int) and interval > 0:
            recurrent = (i + 1) % interval != 0
        else:
            recurrent = heads == 0 and rec_bytes > 0
        if recurrent:
            rec.append((i, rec_bytes))
            continue
        if not heads:
            continue
        if isinstance(pattern, list) and i < len(pattern):
            swa = bool(pattern[i]) and window > 0
        elif isinstance(pattern, int) and pattern > 1:
            swa = window > 0 and (i + 1) % pattern != 0
        else:
            swa = False
        if lora:
            layers.append((i, lora + rope, 0, swa))
        else:
            layers.append((i, heads * kl, heads * vl, swa))
    return {"layers": layers, "window": window, "rec": rec}


def gib(mib):
    return f"{max(0.0, mib) / 1024:.1f}"


def elide(font, text, width):
    """太長就從後面截掉加「…」，讓文字塞得進 width 像素。"""
    if width <= 0 or font.measure(text) <= width:
        return text
    while text and font.measure(text + "…") > width:
        text = text[:-1]
    return text + "…"


MOE_OVERHEAD = 900     # Basalt / Strata 每張主卡的 CUDA context、運算圖與暫存（實測單卡約 0.9 GiB）


def moe_plan(app, order, need, mode):
    """Basalt / Strata 這種「專家放 RAM、VRAM 剩多少就快取多少」的引擎：每張卡都會被用到只剩保留量。
    need = {"resident": 一定在 VRAM 的權重, "kv_base": 一開始就配的 KV, "kv": 長對話最多再借的 KV,
    "experts": 專家總量, "reserve": 保留量}（MiB）；mode = peer / split / tensor / pool。"""
    n = len(order)
    free = [app._free(g) for g in order]
    base = []
    for k in range(n):
        if mode == "pool":
            share = 1.0
        elif mode == "peer":
            share = 1.0 if k == 0 else 0.0
        else:
            share = 1.0 / n
        base.append((need["resident"] + need.get("kv_base", 0)) * share
                    + (MOE_OVERHEAD if k == 0 or mode != "peer" else MOE_OVERHEAD / 2))
    room = [f - need["reserve"] - b for f, b in zip(free, base)]
    cache = [max(0.0, r) for r in room]
    experts = max(need["experts"], 1)
    if mode == "pool":
        cache = [min(c, experts) for c in cache]
        pct = min(cache) / experts if cache else 0
    else:
        total = sum(cache)
        if total > experts:                              # 專家全放得下：不會用滿
            cache = [c * experts / total for c in cache]
        pct = min(1.0, total / experts)
    rows, worst = {}, "ok"
    for k, g in enumerate(order):
        if room[k] < 1024:
            level = "bad"
            text = T("剩 {free} GiB，不夠（至少要 {need} GiB）", free=gib(free[k]),
                     need=gib(base[k] + need["reserve"] + 1024))
        else:
            level = "warn" if pct < 0.3 else "ok"
            text = T("約 +{add} GiB，專家快取 {cache} GiB", add=gib(base[k] + cache[k]), cache=gib(cache[k]))
        rows[g] = {"add": base[k] + cache[k], "level": level, "text": text}
        worst = max(worst, level, key=["ok", "warn", "bad"].index)
    summary = T("預估：本體約 {base} GiB＋專家快取約 {cache} GiB，約 {pct}% 的專家在 VRAM（專家共 {experts} GiB）",
                base=gib(sum(base)), cache=gib(sum(cache)), pct=f"{pct * 100:.0f}", experts=gib(need["experts"]))
    if need.get("kv"):
        summary += T("；長對話時 KV 最多再佔 {kv} GiB", kv=gib(need["kv"]))
    if worst == "bad":
        summary += T("；VRAM 不夠，可能啟動失敗")
    elif worst == "warn":
        summary += T("；快取的專家少，速度會受 RAM／PCIe 限制")
    return {"gpus": rows, "summary": summary, "level": worst, "block": worst == "bad"}


# ---------------------------------------------------------------- 執行中清單、顯卡使用者、停止伺服器（三個啟動器共用）
def build_running(app, run):
    """執行中清單（三種引擎的伺服器都列，其他引擎的字淡一點）＋右邊的按鈕。"""
    cols = ("port", "engine", "status", "activity", "ctx", "gpu", "model", "pid", "src")
    app.tree = ttk.Treeview(run, columns=cols, show="tree headings", height=5, selectmode="browse")
    for c, t, w in (("port", "Port", 56), ("engine", T("引擎"), 78), ("status", T("狀態"), 100),
                    ("activity", T("活動"), 120), ("ctx", "Context", 120), ("gpu", "GPU", 56),
                    ("model", T("模型"), 210), ("pid", "PID", 62), ("src", T("來源"), 70)):
        app.tree.heading(c, text=t)
        app.tree.column(c, width=w, minwidth=40, anchor="w", stretch=(c == "model"))
    app.tree.grid(row=0, column=0, sticky="nsew")
    app.tree.column("#0", width=34, minwidth=34, stretch=False, anchor="center")   # 狀態燈
    app.tree.tag_configure("other", foreground=DIM_FG)
    app.empty = ttk.Label(run, text=T("目前沒有執行中的伺服器"), style="Empty.TLabel", compound="top",
                          image=app.icons.get("running", 28, OFF_FG) or "")
    app.empty.place(in_=app.tree, relx=0.5, rely=0.6, anchor="center")
    rb = ttk.Frame(run)
    rb.grid(row=0, column=1, sticky="n", padx=(8, 0))
    ttk.Button(rb, text=T("停止"), command=app._stop_selected, **app.icons.button("stop")).pack(fill="x")
    ttk.Button(rb, text=T("開啟網頁"), command=app._open_selected, **app.icons.button("web")).pack(fill="x", pady=4)
    ttk.Button(rb, text=T("全部停止"), command=app._stop_all, **app.icons.button("power")).pack(fill="x")


def build_fit_label(app, cmdf):
    """啟動列第二行：VRAM 預估的說明（太長自動換行，不把視窗撐寬）。"""
    app.fit_label = ttk.Label(cmdf, text="", style="Dim.TLabel", compound="left", wraplength=640, justify="left")
    app.fit_label.grid(row=1, column=0, columnspan=4, sticky="w", pady=(6, 0))

    def wrap(_e=None):     # 跟著看得到的頁面寬度換行（跟著自己的框會越撐越寬、縮不回來）
        w = app.page.canvas.winfo_width()
        if w > 1:
            app.fit_label.configure(wraplength=max(320, w - 120))
    app.page.canvas.bind("<Configure>", wrap, add="+")


class ServerMixin:
    """App 共用的方法：執行中清單（含其他引擎）、顯卡卡片上的使用者與 VRAM 預估、停止伺服器、啟動前確認。
    App 要有 engine、instances、poller、tree、empty、sections、gpu_rows、_gpu_badges()、_vram_plan()。"""

    def _all_instances(self):
        data = self.poller.data or {}
        result = {}
        for p in data.get("others", []):
            result[p["port"]] = {"pid": p["pid"], "gpu": p["gpu"], "model": p["model"], "src": "外部",
                                 "engine": p["engine"], "alive": True}
        mine = set()
        for p in data.get("procs", []):
            mine.add(p["port"])
            result[p["port"]] = {"pid": p["pid"], "gpu": p["gpu"], "model": p["model"], "src": "外部",
                                 "engine": self.engine, "alive": True}
        for port, inst in self.instances.items():
            rc = inst["proc"].poll()
            result[port] = {**result.get(port, {}), "pid": inst["pid"], "gpu": inst["gpu"],
                            "model": inst["model"], "src": "啟動器", "engine": self.engine, "alive": rc is None,
                            "rc": rc, "seen": port in mine, "age": time.time() - inst["started"]}
        return result

    def _status(self, port, inst, data):
        if not inst.get("alive", True):
            return T("已結束 rc={rc}", rc=inst.get('rc')), "off"
        if port not in data.get("listen", {}):
            if inst.get("src") == "啟動器" and not inst.get("seen") and inst.get("age", 0) > 15:
                return T("⚠ 已停止，看主控台"), "bad"
            return T("啟動中…"), "busy"
        h = data.get("health", {}).get(port)
        if h == 200:
            return T("✅ 就緒"), "ok"
        if h == 503:
            return T("⏳ 載入中"), "busy"
        return (f"HTTP {h}", "bad") if h else (T("⏳ 啟動中"), "busy")

    def _refresh_tree(self):
        data = self.poller.data or {}
        stats = data.get("stats", {})
        alive = others = 0
        current = set(self.tree.get_children())
        for port, inst in sorted(self._all_instances().items()):
            text, kind = self._status(port, inst, data)
            engine = inst.get("engine", self.engine)
            if kind != "off":
                if engine == self.engine:
                    alive += 1
                else:
                    others += 1
            act, ctx = activity_text(stats.get(port)) if kind == "ok" else ("", "")
            vals = (port, ENGINE_NAMES[engine], text, act, ctx, inst["gpu"], inst["model"], inst["pid"],
                    T(inst["src"]) if inst.get("src") else "")
            iid = str(port)
            img = self.icons.get("dot", 12, STATUS_FG[kind]) or ""
            tags = () if engine == self.engine else ("other",)
            if iid in current:
                self.tree.item(iid, values=vals, image=img, tags=tags)
                current.discard(iid)
            else:
                self.tree.insert("", "end", iid=iid, values=vals, image=img, tags=tags)
        for iid in current:
            self.tree.delete(iid)
        set_running(self, alive)
        note = T("{n} 個執行中", n=alive)
        if others:
            note += "  ·  " + T("其他引擎 {n} 個", n=others)
        self.sections["running"].set_note(note)
        if self.tree.get_children():
            self.empty.place_forget()
        else:
            self.empty.place(in_=self.tree, relx=0.5, rely=0.6, anchor="center")
        if getattr(self, "presets", None):
            self.presets.update_status()

    def _selected_port(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _stop_selected(self):
        port = self._selected_port()
        if port is None:
            return
        inst = self._all_instances().get(port)
        if inst and inst.get("alive", True):
            name = ENGINE_NAMES[inst.get("engine", self.engine)]
            if not messagebox.askyesno(T("停止"), T("停止 port {port} 的 {engine}（PID {pid}）？",
                                                    port=port, engine=name, pid=inst["pid"])):
                return
            kill_tree(inst["pid"])
        self.instances.pop(port, None)
        self.poller.poke(procs=True)
        self.after(800, self._refresh_tree)

    def _stop_all(self):
        """只停這個引擎的伺服器（其他引擎的請用「停止」一個一個停）。"""
        insts = {p: i for p, i in self._all_instances().items()
                 if i.get("alive", True) and i.get("engine", self.engine) == self.engine}
        if not insts:
            return
        if not messagebox.askyesno(T("全部停止"), T("停止所有執行中的 {engine}？\nPort: {ports}",
                                                    engine=ENGINE_NAMES[self.engine],
                                                    ports=", ".join(map(str, sorted(insts))))):
            return
        for i in insts.values():
            kill_tree(i["pid"])
        self.instances.clear()
        self.poller.poke(procs=True)
        self.after(800, self._refresh_tree)

    def _open_selected(self):
        port = self._selected_port()
        if port:
            webbrowser.open(f"http://127.0.0.1:{port}/")

    def _gpu_users(self):
        """{GPU: [(引擎, port)]}：每張卡上正在跑的伺服器（三種引擎都算）。"""
        users = {}
        for port, inst in sorted(self._all_instances().items()):
            if inst.get("alive", True):
                for g in sorted(set(re.findall(r"\d+", str(inst["gpu"]))), key=int):
                    users.setdefault(int(g), []).append((inst.get("engine", self.engine), port))
        return users

    @staticmethod
    def _users_text(users):
        by = {}
        for engine, port in users:
            by.setdefault(ENGINE_SHORT[engine], []).append(port)
        return "  ·  ".join(f"{name} :" + ", :".join(map(str, ports)) for name, ports in by.items())

    def _free(self, g):
        """這張卡現在剩多少 VRAM（MiB）。"""
        info = (getattr(self, "gpu_live", None) or {}).get(g) or {}
        total, used = info.get("total"), info.get("used")
        return max(0.0, total - used) if total is not None and used is not None else 0.0

    def _refresh_plan(self):
        """依目前設定與每張卡剩的 VRAM 算預估（_vram_plan 由各引擎自己算），並更新啟動列的說明。"""
        try:
            plan = self._vram_plan() if self.gpu_rows else None
        except Exception:  # noqa: BLE001  預估只是參考，算不出來就不顯示
            plan = None
        self._plan_cache = plan
        lbl = getattr(self, "fit_label", None)
        if lbl is not None:
            if plan and plan.get("summary"):
                lv = plan["level"]
                lbl.configure(text=plan["summary"], style={"ok": "Dim.TLabel", "warn": "Warn.TLabel",
                                                           "bad": "Bad.TLabel"}[lv],
                              image=self.icons.get("gpu" if lv == "ok" else "warn", 16,
                                                   {"ok": DIM_FG, "warn": WARN_FG, "bad": BAD_FG}[lv]) or "")
            else:
                lbl.configure(text="", image="")
        return plan

    def _paint_gpu_cards(self):
        badges = self._gpu_badges()
        plan = self._refresh_plan()
        for i, (_v, card) in self.gpu_rows.items():
            card.badge = badges.get(i)
            card.plan = plan["gpus"].get(i) if plan else None
            card.redraw()

    def _update_gpu_stats(self, gpus):
        self.gpu_live = {g["index"]: g for g in gpus}
        users = self._gpu_users()
        badges = self._gpu_badges()
        plan = self._refresh_plan()
        for g in gpus:
            row = self.gpu_rows.get(g["index"])
            if row:
                row[1].plan = plan["gpus"].get(g["index"]) if plan else None
                row[1].show(g, self._users_text(users.get(g["index"], [])), badges.get(g["index"]))

    def _confirm_gpus(self, gpus):
        """要用的卡上已經有伺服器在跑、或預估 VRAM 一定不夠：先問一聲。回傳 True = 繼續啟動。"""
        users = self._gpu_users()
        busy = [(g, users[g]) for g in gpus if g in users]
        if busy:
            who = "\n".join(f"GPU {g}: " + self._users_text(u) for g, u in busy)
            return messagebox.askyesno(T("顯卡已在使用"), T("這些顯卡上已經有伺服器在跑，VRAM 可能不夠：\n{who}\n\n仍要啟動嗎？",
                                                           who=who))
        plan = self._refresh_plan()
        if plan and plan.get("block"):
            return messagebox.askyesno(T("VRAM 可能不夠"), plan["summary"] + "\n\n" + T("仍要啟動嗎？"))
        return True


# ---------------------------------------------------------------- 常用組合（一鍵啟動）
class PresetBar:
    """把目前的設定（模型、顯卡、Port、參數）存成有名字的組合，之後一鍵啟動或只套用。存在 settings["presets"]。
    App 要提供 _snapshot()、_apply_snapshot(狀態) → 問題清單、_preset_summary(狀態)、_preset_model(狀態)。"""

    COLS = 3

    def __init__(self, app, parent):
        self.app = app
        parent.columnconfigure(0, weight=1)
        self.frame = ttk.Frame(parent)
        self.frame.grid(row=0, column=0, sticky="ew")
        bar = ttk.Frame(parent)
        bar.grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Button(bar, text=T("把目前設定存成組合…"), command=self.save, **app.icons.button("presets")).pack(side="left")
        ttk.Label(bar, text=T("（▶ 會先套用組合的設定，再照常檢查後啟動）"), style="Dim.TLabel").pack(side="left", padx=(10, 0))
        self.tiles = []
        self.render()

    @property
    def items(self):
        items = self.app.settings.get("presets")
        if not isinstance(items, list):
            items = self.app.settings["presets"] = []
        return items

    def render(self):
        for w in self.frame.winfo_children():
            w.destroy()
        self.tiles = []
        items = [p for p in self.items if isinstance(p, dict) and isinstance(p.get("state"), dict)]
        self._note()
        for c in range(self.COLS):
            self.frame.columnconfigure(c, weight=0, uniform="")
        if not items:
            ttk.Label(self.frame, text=T("還沒有組合。設定好模型、顯卡和 Port 後，按下面的按鈕存起來。"),
                      style="Dim.TLabel").grid(row=0, column=0, sticky="w")
            return
        for c in range(self.COLS):
            self.frame.columnconfigure(c, weight=1, uniform="preset")
        for k, p in enumerate(items):
            tile = Card(self.frame)
            tile.grid(row=k // self.COLS, column=k % self.COLS, sticky="nsew",
                      padx=(0 if k % self.COLS == 0 else 8, 0), pady=(0 if k < self.COLS else 8, 0))
            inner = ttk.Frame(tile, padding=(10, 8, 10, 8))
            inner.pack(fill="both", expand=True)
            inner.columnconfigure(1, weight=1)
            dot = ttk.Label(inner, image=self.app.icons.get("dot", 12, OFF_FG) or "")
            dot.grid(row=0, column=0, sticky="w", padx=(0, 4))
            ttk.Label(inner, text=p.get("name", "?"), font=self.app.sec_font).grid(row=0, column=1, sticky="w")
            info = ttk.Label(inner, text=self.app._preset_summary(p["state"]), style="Dim.TLabel", wraplength=240)
            info.grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 6))
            inner.bind("<Configure>", lambda e, w=info: w.configure(wraplength=max(120, e.width - 20)), add="+")
            btns = ttk.Frame(inner)
            btns.grid(row=2, column=0, columnspan=2, sticky="w")
            AccentButton(btns, self.app.accent, text=T("▶ 啟動"), font=self.app.sec_font, padx=12, pady=1,
                         command=lambda i=k: self.launch(i)).pack(side="left")
            ttk.Button(btns, text=T("套用"), command=lambda i=k: self.apply(i),
                       **self.app.icons.button("undo")).pack(side="left", padx=(6, 0))
            ttk.Button(btns, text=T("刪除"), command=lambda i=k: self.delete(i),
                       **self.app.icons.button("delete")).pack(side="left", padx=(6, 0))
            self.tiles.append((dot, p))
        self.update_status()

    def _note(self):
        sec = self.app.sections.get("presets")
        n = len(self.tiles) or len([p for p in self.items if isinstance(p, dict) and isinstance(p.get("state"), dict)])
        if sec:
            sec.set_note(T("{n} 組", n=n) if n else "")

    def update_status(self):
        """組合的 Port 上正在跑同一個模型就亮綠燈（啟動中黃燈）。"""
        self._note()
        if not self.tiles:
            return
        insts = self.app._all_instances()
        data = self.app.poller.data or {}
        for dot, p in self.tiles:
            port = str(p["state"].get("port", ""))
            inst = insts.get(int(port)) if port.isdigit() else None
            kind = "off"
            want = self.app._preset_model(p["state"])
            if inst and inst.get("engine", self.app.engine) == self.app.engine and inst.get("alive", True) and want \
                    and (inst["model"] == want or os.path.splitext(want)[0] in str(inst["model"])):
                kind = self.app._status(int(port), inst, data)[1]
            dot.configure(image=self.app.icons.get("dot", 12, STATUS_FG[kind]) or "")

    def save(self):
        state = self.app._snapshot()
        name = simpledialog.askstring(T("儲存組合"), T("組合名稱："), parent=self.app,
                                      initialvalue=self.app._preset_summary(state).split("  ·  ")[0])
        if not name or not name.strip():
            return
        name = name.strip()
        items = self.items
        old = next((i for i, p in enumerate(items) if isinstance(p, dict) and p.get("name") == name), None)
        if old is not None:
            if not messagebox.askyesno(T("儲存組合"), T("已經有「{name}」了，要用目前的設定覆蓋嗎？", name=name)):
                return
            items[old] = {"name": name, "state": state}
        else:
            items.append({"name": name, "state": state})
        self.app._save_settings()
        self.render()

    def apply(self, i):
        """套用組合到畫面上；有問題（模型或顯卡不見了）就說明並回傳 False。"""
        items = self.items
        if not 0 <= i < len(items):
            return False
        problems = self.app._apply_snapshot(items[i]["state"])
        if problems:
            messagebox.showwarning(T("套用組合"), T("「{name}」有些設定沒辦法套用：", name=items[i].get("name", "?"))
                                   + "\n" + "\n".join(problems))
            return False
        return True

    def launch(self, i):
        if self.apply(i):
            self.app._start()

    def delete(self, i):
        items = self.items
        if 0 <= i < len(items) and messagebox.askyesno(
                T("刪除"), T("刪除組合「{name}」？（伺服器不會被停止）", name=items[i].get("name", "?"))):
            items.pop(i)
            self.app._save_settings()
            self.render()


def gpu_select(app, gpus, main):
    """套用組合時勾選顯卡、設定主卡；回傳不存在的卡。"""
    missing = [g for g in gpus if g not in app.gpu_rows]
    for i, (v, _c) in app.gpu_rows.items():
        v.set(i in gpus)
    app._on_gpu_change()
    if main and str(main) in [str(g) for g in app._selected_gpus()]:
        app.main_var.set(str(main))
    return missing


# ---------------------------------------------------------------- 介面
class App(ServerMixin, tk.Tk):
    def __init__(self):
        set_app_id("LocalAI.BasaltLauncher")     # 工作列用自己的圖示
        super().__init__()
        self.engine = "basalt"
        self.minsize(820, 360)
        self.settings = self._load_settings()
        set_lang(self.settings.get("lang") or default_lang())
        self.title(T("Basalt 啟動器"))
        self.instances = {}  # port -> {proc, model, gpu, started}
        self.gpu_rows = {}   # index -> (var, label)
        self.models = []
        self.poller = Poller(self.engine)

        fam = "Microsoft JhengHei UI"
        self.ui_font = tkfont.Font(self, family=fam, size=10)
        self.big_font = tkfont.Font(self, family=fam, size=11, weight="bold")
        self.small_font = tkfont.Font(self, family=fam, size=9)
        self.sec_font = tkfont.Font(self, family=fam, size=10, weight="bold")
        self.title_font = tkfont.Font(self, family=fam, size=15, weight="bold")
        self._fonts = [self.ui_font, self.big_font, self.small_font, self.sec_font, self.title_font]
        self.head_font = tkfont.Font(self, family=fam, size=10, weight="bold")
        self._fonts.append(self.head_font)
        self._apply_fonts()                            # 字型跟著語言換（韓文、日文才不會缺字）
        setup_look(self, "#c2410c")               # 配色、系統圖示、ttk 樣式
        ttk.Style(self).configure("Head.TLabel", font=str(self.head_font))

        self._build()
        self._load_engines()
        self._show_folders()
        self._rescan_models()
        self._restore()
        self.page.fit()
        self.poller.start()
        self.after(300, self._tick)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        self._save_settings()
        if getattr(self, "_tick_id", None):
            self.after_cancel(self._tick_id)
        self.destroy()

    # ---------- 設定檔
    def _load_settings(self):
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save_settings(self):
        s = self.settings
        s.update({"engine": self.engine_var.get(), "model": self._model_path(),
                  "port": self.port_var.get(), "host": self.host_var.get(),
                  "gpus": [i for i, (v, _l) in self.gpu_rows.items() if v.get()],
                  "main_gpu": self.main_var.get(), "gpu_mode": self.mode_var.get(),
                  "vision": self.vision_var.get(), "vision_on": self.vision_on_var.get(), "ctx": self.ctx_var.get(), "kv": self.kv_var.get(),
                  "ram_reserve": self.ram_var.get()})
        if self._model_path():
            s.setdefault("extras", {})[os.path.basename(self._model_path())] = self.extra_var.get()
            if self.draft_found:
                s.setdefault("drafters", {})[os.path.basename(self._model_path())] = \
                    [k for k, _l, _sec in self.draft_found if self.draft_vars.get(k) and self.draft_vars[k].get()]
                s.setdefault("draft_params", {})[os.path.basename(self._model_path())] = \
                    {f: v.get().strip() for f, v in self.draft_param_vars.items() if v.get().strip()}
        s["collapsed"] = [k for k, sec in self.sections.items() if not sec.is_open]
        s["lang"] = cur_lang()
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(s, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    # ---------- 版面
    def _section(self, key, title, row, sticky="ew", pady=(10, 0)):
        sec = Section(self.page.body, title, on_toggle=self.page.sync, icon=key, icons=self.icons,
                      accent=self.accent, font=self.sec_font)
        sec.grid(row=row, column=0, sticky=sticky, pady=pady)
        if key in self.settings.get("collapsed", []):
            sec.set_open(False)
        self.sections[key] = sec
        return sec.body

    def _on_lang(self, _e=None):
        code = LANGS[self.lang_cb.current()][0]
        if code != cur_lang():
            set_lang(code)
            self.settings["lang"] = code
            self._apply_fonts()
            self._retranslate()

    def _apply_fonts(self):
        have = set(tkfont.families(self))
        family = next((f for f in UI_FONTS[cur_lang()] if f in have), None)
        if family:
            for f in self._fonts:
                f.configure(family=family)

    def _retranslate(self):
        """切換語言：畫面上由 T() 產生的字換成新語言，會隨狀態變動的部分重畫一次。"""
        self.title(T("Basalt 啟動器"))
        todo = [self]
        while todo:
            w = todo.pop()
            todo.extend(w.winfo_children())
            if isinstance(w, Section):
                w.title = retranslate(w.title)
                w._show()
            elif isinstance(w, ttk.Treeview):
                for c in w["columns"]:
                    w.heading(c, text=retranslate(str(w.heading(c, "text"))))
            elif isinstance(w, ttk.Combobox):
                vals = list(self.tk.splitlist(w.cget("values")))
                new = [retranslate(str(v)) for v in vals]
                if new != vals:
                    i = w.current()
                    w.configure(values=new)
                    if i >= 0:
                        w.current(i)
            else:
                try:
                    t = str(w.cget("text"))
                except tk.TclError:
                    continue
                n = retranslate(t) if t else t
                if n != t:
                    w.configure(text=n)
        self._show_folders()
        self._refresh_preview()
        self._update_port_status()
        if self.poller.data:
            self._update_gpu_stats(self.poller.data["gpus"])
        self._refresh_tree()
        self.presets.render()
        self._fit_mode_cb()
        self.page.widen()

    def _fit_mode_cb(self):
        """多卡模式選單寬度跟著目前語言最長的說明（英日韓通常比繁中長）。"""
        zero = self.ui_font.measure("0") or 7
        widest = max(self.ui_font.measure(str(v)) for v in self.tk.splitlist(self.mode_cb.cget("values")))
        self.mode_cb.configure(width=max(12, widest // zero + 3))

    def _build(self):
        make_header(self, T("Basalt 啟動器"), T("本機 Basalt 推論伺服器啟動與管理"), "fire")
        self.page = ScrollPage(self)
        self.page.pack(fill="both", expand=True)
        self.sections = {}
        outer = self.page.body
        outer.columnconfigure(0, weight=1)

        # 引擎 + 模型
        self.presets = PresetBar(self, self._section("presets", T("常用組合"), 0, pady=0))
        box = self._section("model", T("模型"), 1)
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text=T("引擎版本")).grid(row=0, column=0, sticky="w")
        self.engine_var = tk.StringVar()
        self.engine_cb = ttk.Combobox(box, textvariable=self.engine_var, state="readonly", width=12)
        self.engine_cb.grid(row=0, column=1, sticky="w", pady=2)
        self.engine_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh_preview())

        ttk.Label(box, text=T("模型資料夾")).grid(row=1, column=0, sticky="nw", pady=(4, 0))
        self.folder_list = tk.Listbox(box, height=3, activestyle="none", exportselection=False)
        self.folder_list.grid(row=1, column=1, sticky="ew", pady=(4, 2))
        fb = ttk.Frame(box)
        fb.grid(row=1, column=2, columnspan=2, sticky="nw", pady=(4, 0))
        ttk.Button(fb, text=T("新增資料夾…"), command=self._add_folder, **self.icons.button("folder_add")).pack(fill="x", padx=(6, 0))
        ttk.Button(fb, text=T("移除"), command=self._remove_folder, **self.icons.button("remove")).pack(fill="x", padx=(6, 0), pady=(2, 0))
        ttk.Label(box, text=T("（含子資料夾；清單會記住，下次開啟自動掃描）"), style="Dim.TLabel").grid(
            row=2, column=1, columnspan=3, sticky="w")

        ttk.Label(box, text=T("模型")).grid(row=3, column=0, sticky="w")
        self.model_var = tk.StringVar()
        self.model_cb = ttk.Combobox(box, textvariable=self.model_var, state="readonly", height=20)
        self.model_cb.grid(row=3, column=1, sticky="ew", pady=2)
        self.model_cb.bind("<<ComboboxSelected>>", lambda e: self._on_model())
        ttk.Button(box, text=T("瀏覽…"), command=self._browse_model, **self.icons.button("folder")).grid(row=3, column=2, padx=(6, 0))
        ttk.Button(box, text=T("重新掃描"), command=self._rescan_models, **self.icons.button("refresh")).grid(row=3, column=3, padx=(6, 0))
        self.model_info = ttk.Label(box, text="", style="Dim.TLabel")
        self.model_info.grid(row=4, column=1, columnspan=3, sticky="w")

        ttk.Label(box, text=T("視覺模組")).grid(row=5, column=0, sticky="w", pady=(4, 0))
        vrow = ttk.Frame(box)
        vrow.grid(row=5, column=1, columnspan=3, sticky="w", pady=(4, 0))
        self.vision_on_var = tk.BooleanVar(value=True)
        self.vision_chk = ttk.Checkbutton(vrow, text="", variable=self.vision_on_var,
                                          command=self._refresh_preview)
        self.vision_status = ttk.Label(vrow, text=T("（先選模型）"), style="Dim.TLabel")
        self.vision_status.pack(side="left")
        self.vision_found = None

        ttk.Label(box, text=T("草稿模型")).grid(row=6, column=0, sticky="w", pady=(2, 0))
        self.draft_frame = ttk.Frame(box)
        self.draft_frame.grid(row=6, column=1, columnspan=3, sticky="w", pady=(2, 0))
        ttk.Label(self.draft_frame, text=T("（先選模型）"), style="Dim.TLabel").pack(side="left")
        self.draft_found = []      # [(代號, 顯示名稱, 區段)]
        self.draft_vars = {}
        self.draft_param_vars = {flag: tk.StringVar() for flag, _l, _c in BASALT_DRAFT_PARAMS}
        for v in self.draft_param_vars.values():
            v.trace_add("write", lambda *a: self._refresh_preview())

        # 網路
        net = self._section("net", T("網路"), 2)
        ttk.Label(net, text="Port").grid(row=0, column=0, sticky="w")
        self.port_var = tk.StringVar(value="8080")
        sp = ttk.Spinbox(net, from_=1, to=65535, textvariable=self.port_var, width=8)
        sp.grid(row=0, column=1, sticky="w", padx=(6, 10))
        quick = ttk.Frame(net)
        quick.grid(row=0, column=2, sticky="w")
        self.port_btns = {}
        for p in (8080, 8081, 8082, 8083):
            b = ttk.Radiobutton(quick, text=str(p), value=str(p), variable=self.port_var, style="Toolbutton",
                                compound="left", image=self.icons.get("dot", 12, OFF_FG) or "")
            b.pack(side="left", padx=1)
            self.port_btns[p] = b
        self.port_status = ttk.Label(net, text="")
        self.port_status.grid(row=0, column=3, sticky="w", padx=(10, 0))
        ttk.Label(net, text=T("監聽位址")).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.host_var = tk.StringVar(value="127.0.0.1")
        hc = ttk.Combobox(net, textvariable=self.host_var, values=["127.0.0.1", "0.0.0.0"], width=12)
        hc.grid(row=1, column=1, sticky="w", padx=(6, 10), pady=(6, 0))
        ttk.Label(net, text=T("0.0.0.0 = 區網其他裝置也能連（建議在額外參數加 --api-key）"),
                  style="Dim.TLabel").grid(row=1, column=2, columnspan=2, sticky="w", pady=(6, 0))
        self.port_var.trace_add("write", lambda *a: (self._update_port_status(), self._refresh_preview()))
        self.host_var.trace_add("write", lambda *a: self._refresh_preview())

        # 顯卡
        gbox = self._section("gpu", T("顯卡（可複選）"), 3)
        gbox.columnconfigure(0, weight=1)
        self.gpu_frame = ttk.Frame(gbox)
        self.gpu_frame.grid(row=0, column=0, columnspan=4, sticky="ew")
        bar = ttk.Frame(gbox)
        bar.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(8, 0))
        ttk.Button(bar, text=T("全選"), command=lambda: self._select_gpus(True), **self.icons.button("all")).pack(side="left")
        ttk.Button(bar, text=T("全不選"), command=lambda: self._select_gpus(False), **self.icons.button("none")).pack(side="left", padx=4)
        ttk.Button(bar, text=T("重新偵測"), command=self._rebuild_gpus, **self.icons.button("refresh")).pack(side="left")
        ttk.Label(bar, text=T("主卡")).pack(side="left", padx=(20, 4))
        self.main_var = tk.StringVar()
        self.main_cb = ttk.Combobox(bar, textvariable=self.main_var, state="readonly", width=6)
        self.main_cb.pack(side="left")
        self.main_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh_preview())
        ttk.Label(bar, text=T("多卡模式")).pack(side="left", padx=(16, 4))
        self.mode_var = tk.StringVar(value="peer")
        self.mode_cb = ttk.Combobox(bar, state="readonly", width=30, values=[T(d) for _m, d in GPU_MODES])
        self.mode_cb.current(0)
        self._fit_mode_cb()
        self.mode_cb.pack(side="left")
        self.mode_cb.bind("<<ComboboxSelected>>",
                          lambda e: (self.mode_var.set(GPU_MODES[self.mode_cb.current()][0]),
                                     self._refresh_preview()))

        # 進階
        adv = self._section("args", T("引擎參數"), 4)
        adv.columnconfigure(7, weight=1)
        self.ctx_var = tk.StringVar(value="262144")
        self.kv_var = tk.StringVar(value="int8")
        self.vision_var = tk.StringVar(value="dynamic")
        self.ram_var = tk.StringVar(value="6144")
        self.extra_var = tk.StringVar()
        ttk.Label(adv, text="max-context").grid(row=0, column=0, sticky="w")
        ttk.Combobox(adv, textvariable=self.ctx_var, width=9,
                     values=["", "32768", "65536", "131072", "262144"]).grid(row=0, column=1, padx=(4, 12))
        ttk.Label(adv, text="kv").grid(row=0, column=2, sticky="w")
        ttk.Combobox(adv, textvariable=self.kv_var, width=6, values=["", "int8", "fp16"]).grid(
            row=0, column=3, padx=(4, 12))
        ttk.Label(adv, text=T("vision 模式")).grid(row=0, column=4, sticky="w")
        self.vision_mode_cb = ttk.Combobox(adv, textvariable=self.vision_var, width=8, state="readonly",
                                           values=["dynamic", "cpu"])
        self.vision_mode_cb.grid(row=0, column=5, padx=(4, 12))
        ttk.Label(adv, text="ram-reserve-mib").grid(row=0, column=6, sticky="w")
        ttk.Entry(adv, textvariable=self.ram_var, width=7).grid(row=0, column=7, sticky="w", padx=(4, 0))
        ttk.Label(adv, text=T("額外參數")).grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(adv, textvariable=self.extra_var).grid(row=1, column=1, columnspan=7, sticky="ew",
                                                          padx=(4, 0), pady=(8, 0))
        ttk.Label(adv, text=T("空白欄位 = 不傳該參數（用引擎預設）。例：--max-running 4  --prompt-cache 12  --api-key xxx"),
                  style="Dim.TLabel").grid(row=2, column=1, columnspan=7, sticky="w")
        for v in (self.ctx_var, self.kv_var, self.vision_var, self.ram_var, self.extra_var):
            v.trace_add("write", lambda *a: self._refresh_preview())

        # 指令預覽 + 按鈕
        pv = self._section("cmd", T("指令預覽"), 5)
        pv.columnconfigure(0, weight=1)
        self.preview = tk.Text(pv, height=4, wrap="word", font=("Consolas", 10), **CONSOLE)
        self.preview.grid(row=0, column=0, sticky="ew")

        launch = Card(outer)
        launch.grid(row=6, column=0, sticky="ew", pady=(10, 0))   # 啟動列不收合
        cmdf = ttk.Frame(launch, padding=(14, 10, 14, 10))
        cmdf.pack(fill="x")
        cmdf.columnconfigure(0, weight=1)
        self.problem = ttk.Label(cmdf, text="", style="Bad.TLabel", compound="left")
        self.problem.grid(row=0, column=0, sticky="w")
        ttk.Button(cmdf, text=T("另存為 .cmd…"), command=self._save_cmd, **self.icons.button("save")).grid(row=0, column=1, padx=4)
        ttk.Button(cmdf, text=T("複製指令"), command=self._copy_cmd, **self.icons.button("copy")).grid(row=0, column=2, padx=4)
        self.start_btn = AccentButton(cmdf, self.accent, text=T("▶ 啟動"), font=self.big_font, padx=22, pady=4,
                                      command=self._start)
        self.start_btn.grid(row=0, column=3, padx=(6, 0))
        build_fit_label(self, cmdf)

        # 執行中
        run = self._section("running", T("執行中的 Basalt"), 7, sticky="nsew")
        outer.rowconfigure(7, weight=1)
        run.columnconfigure(0, weight=1)
        run.rowconfigure(0, weight=1)
        build_running(self, run)
        self.page.watch()

    # ---------- 引擎 / 模型
    def _load_engines(self):
        tags = find_engines()
        self.engine_cb["values"] = tags
        want = self.settings.get("engine") or default_engine()
        if want in tags:
            self.engine_var.set(want)
        elif tags:
            self.engine_var.set(tags[0])

    # ---------- 模型資料夾（記在設定檔的 "folders"）
    def _folders(self):
        s = self.settings
        if "folders" not in s:   # 第一次：預設資料夾 + 舊版設定留下的資料夾/檔案
            old = [d for d in DEFAULT_MODEL_DIRS if os.path.isdir(d)] + s.get("model_dirs", []) + \
                  [os.path.dirname(p) for p in s.get("extra_models", [])]
            folders = []
            for d in old:
                d = os.path.normpath(d)
                if not any(covers(f, d) for f in folders):
                    folders = [f for f in folders if not covers(d, f)] + [d]
            s["folders"] = folders
            s.pop("model_dirs", None)
            s.pop("extra_models", None)
        return s["folders"]

    def _show_folders(self):
        self.folder_list.delete(0, "end")
        for d in self._folders():
            self.folder_list.insert("end", d if os.path.isdir(d) else d + T("    （找不到）"))
        if not self._folders():
            self.folder_list.insert("end", T("（還沒有資料夾：按「新增資料夾…」）"))

    def _last_dir(self):
        d = self.settings.get("last_dir")
        if d and os.path.isdir(d):
            return d
        return next((f for f in self._folders() if os.path.isdir(f)), os.path.expanduser("~"))

    def _add_folder(self, path=None):
        d = path or filedialog.askdirectory(title=T("選擇模型資料夾"), initialdir=self._last_dir(), mustexist=True)
        if not d:
            return
        d = os.path.normpath(d)
        self.settings["last_dir"] = d
        folders = self._folders()
        if not any(covers(f, d) for f in folders):
            self.settings["folders"] = [f for f in folders if not covers(d, f)] + [d]
        self._show_folders()
        self._rescan_models()
        self._save_settings()

    def _remove_folder(self):
        sel = self.folder_list.curselection()
        folders = self._folders()
        if not sel or sel[0] >= len(folders):
            return
        folders.pop(sel[0])
        self._show_folders()
        self._rescan_models()
        self._save_settings()

    def _rescan_models(self):
        before = self._model_path()
        current = before or self.settings.get("model")
        self.models = scan_models(self._folders())
        self.model_cb["values"] = [self._label(p) for p in self.models]
        if current in self.models:
            self.model_cb.current(self.models.index(current))
        elif self.models:
            self.model_cb.current(0)
        else:
            self.model_cb.set("")
        if self._model_path() != before:
            self._on_model()

    @staticmethod
    def _label(path):
        try:
            gb = os.path.getsize(path) / 1024 ** 3
            return f"{os.path.basename(path)}    ({gb:.1f} GiB)"
        except OSError:
            return os.path.basename(path)

    def _model_path(self):
        i = self.model_cb.current() if hasattr(self, "model_cb") else -1
        return self.models[i] if 0 <= i < len(self.models) else ""

    def _browse_model(self):
        p = filedialog.askopenfilename(title=T("選擇 .basalt 模型"), initialdir=self._last_dir(),
                                       filetypes=[("Basalt model", "*.basalt"), ("All files", "*.*")])
        if not p:
            return
        p = os.path.normpath(p)
        self.settings["model"] = p          # 選的檔案所在資料夾會加進清單，並選到這個檔
        self.model_cb.set("")
        self._add_folder(os.path.dirname(p))

    def _on_model(self):
        path = self._model_path()
        name = os.path.basename(path)
        saved = self.settings.get("extras", {})
        if name in saved:
            self.extra_var.set(saved[name])
        else:
            self.extra_var.set(next((flags for key, flags in PRESETS if key in name), ""))
        self.model_info.configure(text=path)
        self._show_vision(path)
        self._show_drafters(path)
        self._refresh_preview()

    def _show_drafters(self, path):
        """模型檔內有 MTP / DFlash 2 / DSpark 就各顯示一個勾選框，都沒有就寫「沒找到」。
        額外參數裡的 --drafter 會被拿出來改成勾選狀態。"""
        for w in self.draft_frame.winfo_children():
            w.destroy()
        self.draft_vars = {}
        self.draft_found = basalt_drafters(path) if path else []
        name = os.path.basename(path)
        keys = [k for k, _l, _s in self.draft_found]
        for v in self.draft_param_vars.values():
            v.set("")
        if not self.draft_found:
            ttk.Label(self.draft_frame, text=T("沒找到") if path else T("（先選模型）"),
                      style="Bad.TLabel" if path else "Dim.TLabel").pack(side="left")
            return
        # 額外參數裡的 --drafter / --spec / --mtp-window / --draft-experts 搬到勾選框和參數格
        try:
            toks = shlex.split(self.extra_var.get(), posix=False)
        except ValueError:
            toks = None
        want, popped = None, {}
        if toks is not None:
            want, rest = pop_flag(toks, "--drafter")
            for flag, _l, _c in BASALT_DRAFT_PARAMS:
                val, rest = pop_flag(rest, flag)
                if val is not None:
                    popped[flag] = val
            if rest != toks:
                self.extra_var.set(" ".join(rest))
        saved = self.settings.get("drafters", {}).get(name)
        if isinstance(saved, list):
            on = set(saved)
        elif want in ("mtp", "dflash2"):
            on = {want}
        elif popped.get("--spec") in ("0", "1"):
            on = set()
        else:
            on = set(keys)                     # 預設：找到的都勾
        params = self.settings.get("draft_params", {}).get(name)
        if not isinstance(params, dict):
            params = {f: v for f, v in popped.items() if not (f == "--spec" and v in ("0", "1"))}
        for flag, var in self.draft_param_vars.items():
            var.set(params.get(flag, ""))
        for key, label, sec in self.draft_found:
            var = tk.BooleanVar(value=key in on)
            self.draft_vars[key] = var
            ttk.Checkbutton(self.draft_frame, text=T("{label}（{detail}）", label=label, detail=sec), variable=var,
                            command=self._on_draft_change).pack(side="left", padx=(0, 14))
        # 勾選後面的參數格（有勾才顯示）
        self.draft_param_frame = ttk.Frame(self.draft_frame)
        self.draft_param_cells = []
        for flag, label, cond in BASALT_DRAFT_PARAMS:
            cell = ttk.Frame(self.draft_param_frame)
            ttk.Label(cell, text=label).pack(side="left")
            ttk.Entry(cell, textvariable=self.draft_param_vars[flag], width=6).pack(side="left", padx=(3, 10))
            self.draft_param_cells.append((cond, cell))
        self.draft_param_hint = ttk.Label(self.draft_param_frame, text=T("（空白 = 引擎預設）"), style="Dim.TLabel")
        self._on_draft_change()

    def _on_draft_change(self):
        """有勾草稿模型才在後面顯示參數格；MTP / DSpark 專用的格子只在勾它時出現"""
        frame = getattr(self, "draft_param_frame", None)
        if frame is not None and frame.winfo_exists():
            on = {k for k, v in self.draft_vars.items() if v.get()}
            for _cond, cell in self.draft_param_cells:
                cell.pack_forget()
            self.draft_param_hint.pack_forget()
            if on:
                for cond, cell in self.draft_param_cells:
                    if cond is None or cond in on:
                        cell.pack(side="left")
                self.draft_param_hint.pack(side="left")
                frame.pack(side="left", padx=(6, 0))
            else:
                frame.pack_forget()
        self._refresh_preview()

    def _drafter_args(self, extra):
        """依勾選與參數格回傳 (草稿參數, 處理過的額外參數)"""
        keys = [k for k, _l, _s in self.draft_found]
        if not keys:
            return [], extra
        extra = pop_flag(extra, "--drafter")[1]
        for flag, _l, _c in BASALT_DRAFT_PARAMS:
            extra = pop_flag(extra, flag)[1]
        on = [k for k in keys if self.draft_vars.get(k) and self.draft_vars[k].get()]
        if not on:                              # 全部不勾 = 關掉推測解碼
            return ["--spec", "0"], extra
        args = []
        if "mtp" in keys and "dflash2" in keys and len(on) == 1 and on[0] in ("mtp", "dflash2"):
            args += ["--drafter", on[0]]        # 都勾：不指定，讓引擎自己挑（預設 dmtp / dflash2）
        for flag, _l, cond in BASALT_DRAFT_PARAMS:
            val = self.draft_param_vars[flag].get().strip()
            if val and (cond is None or cond in on):
                args += [flag, val]
        return args, extra

    def _show_vision(self, path):
        """有找到視覺模組就顯示勾選框（預設勾），沒找到就寫「沒找到」。"""
        self.vision_found = basalt_vision(path) if path else None
        if self.vision_found:
            self.vision_chk.configure(text=T("使用（模型檔內含 {name}）", name=self.vision_found))
            if not self.vision_chk.winfo_manager():
                self.vision_chk.pack(side="left", before=self.vision_status)
            self.vision_status.configure(text="", style="TLabel")
            self.vision_mode_cb.configure(state="readonly")
        else:
            self.vision_chk.pack_forget()
            self.vision_status.configure(text=T("沒找到") if path else T("（先選模型）"), style="Bad.TLabel" if path else "Dim.TLabel")
            self.vision_mode_cb.configure(state="disabled")

    def _vision_enabled(self):
        return bool(self.vision_found) and self.vision_on_var.get()

    # ---------- 顯卡
    def _rebuild_gpus(self):
        keep = {i for i, (v, _l) in self.gpu_rows.items() if v.get()} or set(self.settings.get("gpus", []))
        for w in self.gpu_frame.winfo_children():
            w.destroy()
        self.gpu_rows = {}
        gpus = query_gpus()
        if not gpus:
            ttk.Label(self.gpu_frame, text=T("找不到 NVIDIA 顯卡（nvidia-smi 沒有回應）"),
                      style="Bad.TLabel").grid(row=0, column=0, sticky="w")
        self.gpu_rows = build_gpu_cards(self, gpus, keep, lambda g: g["name"])
        self._update_gpu_stats(gpus)
        self._on_gpu_change()

    def _select_gpus(self, on):
        for v, _l in self.gpu_rows.values():
            v.set(on)
        self._on_gpu_change()

    def _selected_gpus(self):
        return sorted(i for i, (v, _l) in self.gpu_rows.items() if v.get())

    def _on_gpu_change(self):
        sel = self._selected_gpus()
        self.main_cb["values"] = [str(i) for i in sel]
        if self.main_var.get() not in [str(i) for i in sel]:
            self.main_var.set(str(sel[0]) if sel else "")
        multi = len(sel) > 1
        self.main_cb.configure(state="readonly" if multi else "disabled")
        self.mode_cb.configure(state="readonly" if multi else "disabled")
        self._refresh_preview()

    def _gpu_badges(self):
        """顯卡卡片右上角的標記：主卡實心，其他依順序。"""
        order = [int(x) for x in self._gpu_arg().split(",") if x]
        if len(order) < 2:
            return {}
        return {g: (T("主卡"), True) if k == 0 else (f"#{k + 1}", False) for k, g in enumerate(order)}

    def _update_notes(self):
        """收合的區塊在標題列右邊顯示目前的選擇。"""
        notes = {"model": os.path.basename(self._model_path() or ""),
                 "net": f"{self.host_var.get().strip()}:{self.port_var.get().strip()}",
                 "gpu": ("GPU " + self._gpu_arg().replace(",", ", ")) if self._gpu_arg() else "",
                 "args": f"max-context {self.ctx_var.get().strip()}" if self.ctx_var.get().strip() else ""}
        for k, text in notes.items():
            if k in self.sections:
                self.sections[k].set_note(text)

    # ---------- 指令
    def _gpu_arg(self):
        sel = self._selected_gpus()
        if not sel:
            return ""
        main = int(self.main_var.get()) if self.main_var.get().isdigit() else sel[0]
        order = [main] + [g for g in sel if g != main]
        return ",".join(str(g) for g in order)

    def _command(self):
        """回傳 (root, args, problems)"""
        problems = []
        tag = self.engine_var.get()
        root = engine_root(tag) if tag else ""
        exe = os.path.join(root, "bin", "basalt.exe")
        py = os.path.join(root, ".venv", "Scripts", "python.exe")
        if not tag or not os.path.isfile(exe):
            problems.append(T("找不到引擎 basalt.exe"))
        elif not os.path.isfile(py):
            problems.append(T("引擎缺少 .venv\\Scripts\\python.exe"))
        model = self._model_path()
        if not model:
            problems.append(T("請選模型"))
        port = self.port_var.get().strip()
        if not (port.isdigit() and 1 <= int(port) <= 65535):
            problems.append(T("Port 要是 1–65535"))
        gpu = self._gpu_arg()
        if not gpu:
            problems.append(T("至少勾一張顯卡"))
        args = [exe, "serve", "--python", py, "--model", model,
                "--host", self.host_var.get().strip() or "127.0.0.1", "--port", port, "--gpu", gpu]
        if "," in gpu:
            args += ["--gpu-mode", self.mode_var.get()]
        if self._vision_enabled():
            args += ["--vision", self.vision_var.get() or "dynamic"]
        for flag, var in (("--max-context", self.ctx_var), ("--kv", self.kv_var),
                          ("--ram-reserve-mib", self.ram_var)):
            if var.get().strip():
                args += [flag, var.get().strip()]
        try:
            extra = shlex.split(self.extra_var.get(), posix=False)
        except ValueError:
            extra = []
            problems.append(T("額外參數的引號沒有成對"))
        draft, extra = self._drafter_args(extra)
        args += draft + extra
        return root, args, problems

    def _command_text(self, args):
        return " ".join(quote(a) for a in args)

    def _refresh_preview(self):
        if not hasattr(self, "preview"):
            return
        _root, args, problems = self._command()
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", self._command_text(args))
        paint_cmd(self.preview)
        self.preview.configure(state="disabled")
        self.problem.configure(text=T("；").join(problems),
                               image=(self.icons.get("warn", 16, BAD_FG) or "") if problems else "")
        self.start_btn.configure(state="disabled" if problems else "normal")
        self._paint_gpu_cards()
        self._update_notes()

    def _script(self, root, args):
        gpu = self._gpu_arg()
        port = self.port_var.get().strip()
        name = os.path.basename(self._model_path())
        plan = [args[0], "--gpu-plan", "--gpu", gpu] + (["--gpu-mode", self.mode_var.get()] if "," in gpu else [])
        esc = lambda s: s.replace("%", "%%")  # noqa: E731
        lines = [
            "@echo off",
            "chcp 65001 >nul",
            "setlocal",
            f"title Basalt :{port}  GPU {gpu}  {esc(name)}",
            f"rem generated by basalt_launcher.pyw  {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"cd /d {quote(root)} || (echo [launcher] cannot cd to engine & pause & exit /b 5)",
            "echo [launcher] engine:",
            f"{quote(args[0])} --version",
            "echo [launcher] gpu plan:",
            esc(self._command_text(plan)),
            f"echo [launcher] model {esc(name)} - loading (first load can take minutes)",
            f"echo [launcher] API http://127.0.0.1:{port}/v1/models   health http://127.0.0.1:{port}/health",
            esc(self._command_text(args)),
            'set "RC=%ERRORLEVEL%"',
            "echo [launcher] server exited rc=%RC%",
            "pause",
            "exit /b %RC%",
        ]
        return "\r\n".join(lines) + "\r\n"

    def _copy_cmd(self):
        _root, args, _p = self._command()
        self.clipboard_clear()
        self.clipboard_append(self._command_text(args))

    def _save_cmd(self):
        root, args, problems = self._command()
        if problems:
            messagebox.showwarning(T("Basalt 啟動器"), "\n".join(problems))
            return
        model = re.sub(r"\.basalt$", "", os.path.basename(self._model_path()))
        default = f"run-basalt-GPU{self._gpu_arg().replace(',', '+')}-{model}-{self.port_var.get()}.cmd"
        p = filedialog.asksaveasfilename(initialdir=REPO, initialfile=default, defaultextension=".cmd",
                                         filetypes=[("Batch", "*.cmd")])
        if p:
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(self._script(root, args))

    # ---------- 啟動 / 停止
    def _start(self):
        root, args, problems = self._command()
        if problems:
            messagebox.showwarning(T("Basalt 啟動器"), "\n".join(problems))
            return
        port = int(self.port_var.get())
        owner = listeners().get(port)
        if owner:
            if not messagebox.askyesno(T("Port 已被佔用"),
                                       T("Port {port} 目前被 PID {owner} 佔用。\n要先強制結束它（含子程序）再啟動嗎？", port=port, owner=owner)):
                return
            kill_tree(owner)
            for _ in range(30):
                if port not in listeners():
                    break
                time.sleep(0.5)
            else:
                messagebox.showerror(T("Basalt 啟動器"), T("Port {port} 還是被佔用，沒有啟動。", port=port))
                return
        if not self._confirm_gpus(self._selected_gpus()):
            return

        os.makedirs(STATE_DIR, exist_ok=True)
        script = os.path.join(STATE_DIR, f"launch-{port}.cmd")
        with open(script, "w", encoding="utf-8", newline="") as f:
            f.write(self._script(root, args))
        proc = subprocess.Popen(["cmd.exe", "/c", script], cwd=root,
                                creationflags=subprocess.CREATE_NEW_CONSOLE)
        self.instances[port] = {"proc": proc, "pid": proc.pid, "gpu": self._gpu_arg(),
                                "model": os.path.basename(self._model_path()), "started": time.time()}
        with self.poller.lock:
            self.poller.watch_ports.add(port)
        self._save_settings()
        self.poller.poke(procs=True)
        self._refresh_tree()

    # ---------- 狀態更新
    def _update_port_status(self):
        p = self.port_var.get().strip()
        data = self.poller.data or {}
        for q, b in self.port_btns.items():           # 常用 Port 的小燈：綠 = 空閒、紅 = 佔用、灰 = 還不知道
            color = OFF_FG if not data else BAD_FG if q in data.get("listen", {}) else OK_FG
            b.configure(image=self.icons.get("dot", 12, color) or "")
        if not p.isdigit():
            self.port_status.configure(text="", style="TLabel")
            return
        owner = data.get("listen", {}).get(int(p))
        if owner:
            self.port_status.configure(text=T("● 已被 PID {owner} 佔用（啟動時會問要不要結束它）", owner=owner), style="Bad.TLabel")
        else:
            self.port_status.configure(text=T("● 空閒"), style="Ok.TLabel")

    def _tick(self):
        data = self.poller.data
        if data:
            if not self.gpu_rows and data["gpus"]:
                self._rebuild_gpus()
            self._update_gpu_stats(data["gpus"])
            self._update_port_status()
            self._refresh_tree()
        elif not self.gpu_rows and not getattr(self, "_gpu_init", False):
            self._gpu_init = True
            self._rebuild_gpus()
        self._tick_id = self.after(1000, self._tick)

    # ---------- VRAM 預估、常用組合
    def _vram_plan(self):
        order = [int(x) for x in self._gpu_arg().split(",") if x]
        path = self._model_path()
        if not order or not path:
            return None
        _root, args, _p = self._command()
        need = basalt_vram(path, args)
        return moe_plan(self, order, need, self.mode_var.get() if len(order) > 1 else "peer") if need else None

    def _snapshot(self):
        return {"engine": self.engine_var.get(), "model": self._model_path(), "port": self.port_var.get(),
                "host": self.host_var.get(), "gpus": self._selected_gpus(), "main_gpu": self.main_var.get(),
                "gpu_mode": self.mode_var.get(), "vision": self.vision_var.get(),
                "vision_on": self.vision_on_var.get(), "ctx": self.ctx_var.get(), "kv": self.kv_var.get(),
                "ram_reserve": self.ram_var.get(), "extra": self.extra_var.get(),
                "drafters": [k for k, _l, _s in self.draft_found if self.draft_vars.get(k) and self.draft_vars[k].get()],
                "draft_params": {f: v.get().strip() for f, v in self.draft_param_vars.items() if v.get().strip()}}

    def _apply_snapshot(self, s):
        problems = []
        model = s.get("model") or ""
        if model and model not in self.models and os.path.isfile(model):
            self.settings["model"] = model                # 加資料夾後會選到這個檔
            self.model_cb.set("")
            self._add_folder(os.path.dirname(model))
        if model and model in self.models:
            name = os.path.basename(model)
            self.settings.setdefault("extras", {})[name] = s.get("extra", "")
            if isinstance(s.get("drafters"), list) and basalt_drafters(model):
                self.settings.setdefault("drafters", {})[name] = list(s["drafters"])
                self.settings.setdefault("draft_params", {})[name] = dict(s.get("draft_params") or {})
            self.model_cb.current(self.models.index(model))
            self._on_model()
        else:
            problems.append(T("找不到模型：{name}", name=model or "?"))
        if s.get("engine") in list(self.engine_cb["values"]):
            self.engine_var.set(s["engine"])
        elif s.get("engine"):
            problems.append(T("找不到引擎版本 {tag}", tag=s["engine"]))
        for key, var in (("port", self.port_var), ("host", self.host_var), ("vision", self.vision_var),
                         ("ctx", self.ctx_var), ("kv", self.kv_var), ("ram_reserve", self.ram_var)):
            if key in s:
                var.set(s[key])
        if "vision_on" in s:
            self.vision_on_var.set(bool(s["vision_on"]))
        for i, (m, _d) in enumerate(GPU_MODES):
            if m == s.get("gpu_mode"):
                self.mode_cb.current(i)
                self.mode_var.set(m)
        missing = gpu_select(self, list(s.get("gpus") or []), s.get("main_gpu"))
        if missing:
            problems.append(T("找不到 GPU {gpus}", gpus=", ".join(map(str, missing))))
        self._refresh_preview()
        return problems

    def _preset_model(self, s):
        return os.path.basename(s.get("model") or "")

    def _preset_summary(self, s):
        gpus, main = list(s.get("gpus") or []), str(s.get("main_gpu") or "")
        order = [int(main)] + [g for g in gpus if str(g) != main] if main.isdigit() and int(main) in gpus else gpus
        name = re.sub(r"\.basalt$", "", self._preset_model(s)) or "?"
        parts = [name, ("GPU " + ",".join(map(str, order))) if order else T("沒有顯卡"), f":{s.get('port', '?')}"]
        if fmt_ctx(s.get("ctx")):
            parts.append("ctx " + fmt_ctx(s.get("ctx")))
        return "  ·  ".join(parts)

    def _restore(self):
        s = self.settings
        model = s.get("model")
        if model in self.models:
            self.model_cb.current(self.models.index(model))
            self._on_model()
        for key, var in (("port", self.port_var), ("host", self.host_var), ("vision", self.vision_var),
                         ("ctx", self.ctx_var), ("kv", self.kv_var), ("ram_reserve", self.ram_var)):
            if key in s:
                var.set(s[key])
        if self.vision_var.get() not in ("dynamic", "cpu"):   # 舊設定的 "off" 改由勾選框表示
            self.vision_on_var.set(self.vision_var.get() != "off")
            self.vision_var.set("dynamic")
        if "vision_on" in s:
            self.vision_on_var.set(bool(s["vision_on"]))
        mode = s.get("gpu_mode")
        for i, (m, _d) in enumerate(GPU_MODES):
            if m == mode:
                self.mode_cb.current(i)
                self.mode_var.set(m)
        self._rebuild_gpus()
        if s.get("main_gpu") in [str(i) for i in self._selected_gpus()]:
            self.main_var.set(s["main_gpu"])
        self._refresh_preview()


# ---------------------------------------------------------------- 翻譯表（繁中原文 → 英, 日, 韓）
TR = {
    "常用組合": ("Presets", "よく使う組み合わせ", "자주 쓰는 조합"),
    "把目前設定存成組合…": ("Save current settings as preset…", "現在の設定を組み合わせとして保存…", "현재 설정을 조합으로 저장…"),
    "（▶ 會先套用組合的設定，再照常檢查後啟動）": ("(▶ applies the preset, then starts after the usual checks)", "（▶ は組み合わせの設定を適用してから、通常どおり確認して起動します）", "(▶는 조합 설정을 적용한 뒤 평소처럼 확인하고 시작합니다)"),
    "{n} 組": ("{n} presets", "{n} 件", "{n}개"),
    "還沒有組合。設定好模型、顯卡和 Port 後，按下面的按鈕存起來。": ("No presets yet. Set up the model, GPUs and port, then save them with the button below.", "組み合わせはまだありません。モデル・GPU・Port を設定したら、下のボタンで保存します。", "아직 조합이 없습니다. 모델, GPU, Port를 설정한 뒤 아래 버튼으로 저장하세요."),
    "套用": ("Apply", "適用", "적용"),
    "刪除": ("Delete", "削除", "삭제"),
    "儲存組合": ("Save preset", "組み合わせを保存", "조합 저장"),
    "組合名稱：": ("Preset name:", "組み合わせの名前：", "조합 이름:"),
    "已經有「{name}」了，要用目前的設定覆蓋嗎？": ("“{name}” already exists. Overwrite it with the current settings?", "「{name}」は既にあります。現在の設定で上書きしますか？", "“{name}”이(가) 이미 있습니다. 현재 설정으로 덮어쓸까요?"),
    "套用組合": ("Apply preset", "組み合わせを適用", "조합 적용"),
    "「{name}」有些設定沒辦法套用：": ("Some settings of “{name}” could not be applied:", "「{name}」の一部の設定を適用できませんでした：", "“{name}”의 일부 설정을 적용하지 못했습니다:"),
    "刪除組合「{name}」？（伺服器不會被停止）": ("Delete preset “{name}”? (Running servers are not stopped)", "組み合わせ「{name}」を削除しますか？（サーバーは停止しません）", "조합 “{name}”을(를) 삭제할까요? (서버는 중지되지 않습니다)"),
    "找不到模型：{name}": ("Model not found: {name}", "モデルが見つかりません：{name}", "모델을 찾을 수 없음: {name}"),
    "找不到 GPU {gpus}": ("GPU {gpus} not found", "GPU {gpus} が見つかりません", "GPU {gpus}을(를) 찾을 수 없음"),
    "沒有顯卡": ("no GPU", "GPU なし", "GPU 없음"),
    "引擎": ("Engine", "エンジン", "엔진"),
    "活動": ("Activity", "動作", "활동"),
    "處理中": ("Processing", "処理中", "처리 중"),
    "閒置": ("Idle", "アイドル", "대기"),
    "排隊 {n}": ("{n} queued", "待ち {n}", "대기열 {n}"),
    "專家命中 {p}%": ("Expert hit {p}%", "エキスパート命中 {p}%", "전문가 적중 {p}%"),
    "其他引擎 {n} 個": ("{n} on other engines", "他のエンジン {n} 件", "다른 엔진 {n}개"),
    "停止 port {port} 的 {engine}（PID {pid}）？": ("Stop {engine} on port {port} (PID {pid})?", "port {port} の {engine}（PID {pid}）を停止しますか？", "port {port}의 {engine}(PID {pid})를 중지할까요?"),
    "停止所有執行中的 {engine}？\nPort: {ports}": ("Stop all running {engine} servers?\nPort: {ports}", "実行中の {engine} をすべて停止しますか？\nPort: {ports}", "실행 중인 {engine}을(를) 모두 중지할까요?\nPort: {ports}"),
    "這些顯卡上已經有伺服器在跑，VRAM 可能不夠：\n{who}\n\n仍要啟動嗎？": ("Servers are already running on these GPUs; VRAM may not be enough:\n{who}\n\nStart anyway?", "これらの GPU では既にサーバーが動作中です。VRAM が足りない可能性があります：\n{who}\n\nそれでも起動しますか？", "이 GPU들에서 이미 서버가 실행 중입니다. VRAM이 부족할 수 있습니다:\n{who}\n\n그래도 시작할까요?"),
    "VRAM 可能不夠": ("VRAM may not be enough", "VRAM が足りない可能性", "VRAM 부족 가능성"),
    "仍要啟動嗎？": ("Start anyway?", "それでも起動しますか？", "그래도 시작할까요?"),
    "剩 {free} GiB，不夠（至少要 {need} GiB）": ("{free} GiB free, not enough (needs {need} GiB)", "空き {free} GiB、不足（{need} GiB 以上必要）", "남은 {free} GiB, 부족 (최소 {need} GiB 필요)"),
    "約 +{add} GiB，專家快取 {cache} GiB": ("≈ +{add} GiB, expert cache {cache} GiB", "約 +{add} GiB、エキスパートキャッシュ {cache} GiB", "약 +{add} GiB, 전문가 캐시 {cache} GiB"),
    "預估：本體約 {base} GiB＋專家快取約 {cache} GiB，約 {pct}% 的專家在 VRAM（專家共 {experts} GiB）": ("Estimate: core ≈ {base} GiB + expert cache ≈ {cache} GiB, about {pct}% of the experts in VRAM (experts total {experts} GiB)", "予測：本体 約 {base} GiB＋エキスパートキャッシュ 約 {cache} GiB、エキスパートの約 {pct}% が VRAM に載ります（エキスパート合計 {experts} GiB）", "예상: 본체 약 {base} GiB + 전문가 캐시 약 {cache} GiB, 전문가의 약 {pct}%가 VRAM에 있음 (전문가 합계 {experts} GiB)"),
    "；長對話時 KV 最多再佔 {kv} GiB": ("; long chats can use up to {kv} GiB more for KV", "；長い会話では KV がさらに最大 {kv} GiB 使います", "; 긴 대화에서는 KV가 최대 {kv} GiB 더 사용"),
    "；VRAM 不夠，可能啟動失敗": ("; not enough VRAM, the start may fail", "；VRAM が足りず、起動に失敗する可能性があります", "; VRAM이 부족해 시작에 실패할 수 있습니다"),
    "；快取的專家少，速度會受 RAM／PCIe 限制": ("; few experts cached, speed will be limited by RAM/PCIe", "；キャッシュできるエキスパートが少なく、速度は RAM／PCIe に制限されます", "; 캐시되는 전문가가 적어 속도가 RAM/PCIe에 제한됩니다"),
    "找不到引擎版本 {tag}": ("Engine version {tag} not found", "エンジンのバージョン {tag} が見つかりません", "엔진 버전 {tag}을(를) 찾을 수 없음"),
    "本機 Basalt 推論伺服器啟動與管理": ("Launch and manage local Basalt inference servers", "ローカル Basalt 推論サーバーの起動と管理", "로컬 Basalt 추론 서버 실행 및 관리"),
    "{n} 個執行中": ("{n} running", "{n} 件実行中", "{n}개 실행 중"),
    "目前沒有執行中的伺服器": ("No servers running", "実行中のサーバーはありません", "실행 중인 서버가 없습니다"),
    "    （找不到）": ("    (not found)", "    （見つかりません）", "    (찾을 수 없음)"),
    "0.0.0.0 = 區網其他裝置也能連（建議在額外參數加 --api-key）": ("0.0.0.0 = reachable from other LAN devices (add --api-key to Extra args)", "0.0.0.0 = LAN 内の他の機器からも接続可（追加引数に --api-key を推奨）", "0.0.0.0 = LAN의 다른 기기에서도 접속 가능 (추가 인수에 --api-key 권장)"),
    "Basalt 啟動器": ("Basalt Launcher", "Basalt ランチャー", "Basalt 런처"),
    "GPU {gpus} 上已經有 Basalt 在跑，VRAM 可能不夠。\n仍要啟動嗎？": ("Basalt is already running on GPU {gpus}; VRAM may not be enough.\nStart anyway?", "GPU {gpus} では既に Basalt が動作中です。VRAM が足りない可能性があります。\nそれでも起動しますか？", "GPU {gpus}에서 이미 Basalt가 실행 중입니다. VRAM이 부족할 수 있습니다.\n그래도 시작할까요?"),
    "Port {port} 目前被 PID {owner} 佔用。\n要先強制結束它（含子程序）再啟動嗎？": ("Port {port} is in use by PID {owner}.\nForce-kill it (with its child processes) and then start?", "Port {port} は PID {owner} が使用中です。\n強制終了（子プロセスを含む）してから起動しますか？", "Port {port}을(를) PID {owner}이(가) 사용 중입니다.\n강제 종료(하위 프로세스 포함)한 뒤 시작할까요?"),
    "Port {port} 還是被佔用，沒有啟動。": ("Port {port} is still in use; not started.", "Port {port} はまだ使用中のため、起動しませんでした。", "Port {port}이(가) 아직 사용 중이라 시작하지 않았습니다."),
    "Port 已被佔用": ("Port in use", "Port 使用中", "Port 사용 중"),
    "Port 要是 1–65535": ("Port must be 1–65535", "Port は 1–65535 で指定してください", "Port는 1–65535 사이여야 합니다"),
    "peer：主卡跑全部層，其他卡協助": ("peer: main GPU runs all layers, others assist", "peer：メイン GPU が全層を担当、他は補助", "peer: 메인 GPU가 전체 레이어, 나머지는 보조"),
    "pool：每張卡一份副本": ("pool: one replica per GPU", "pool：GPU ごとに 1 つのレプリカ", "pool: GPU마다 복제본 1개"),
    "split：層數分到各卡": ("split: layers spread across GPUs", "split：層を各 GPU に分割", "split: 레이어를 각 GPU에 분할"),
    "tensor：張量平行": ("tensor: tensor parallel", "tensor：テンソル並列", "tensor: 텐서 병렬"),
    "vision 模式": ("vision mode", "vision モード", "vision 모드"),
    "{label}（{detail}）": ("{label} ({detail})", "{label}（{detail}）", "{label} ({detail})"),
    "⏳ 啟動中": ("⏳ Starting", "⏳ 起動中", "⏳ 시작 중"),
    "⏳ 載入中": ("⏳ Loading", "⏳ 読み込み中", "⏳ 로딩 중"),
    "▶ 啟動": ("▶ Start", "▶ 起動", "▶ 시작"),
    "● 已被 PID {owner} 佔用（啟動時會問要不要結束它）": ("● In use by PID {owner} (you'll be asked to stop it on start)", "● PID {owner} が使用中（起動時に終了するか確認します）", "● PID {owner}이(가) 사용 중 (시작할 때 종료 여부를 묻습니다)"),
    "● 空閒": ("● Free", "● 空き", "● 사용 가능"),
    "⚠ 已停止，看主控台": ("⚠ Stopped, see console", "⚠ 停止。コンソールを確認", "⚠ 중지됨, 콘솔 확인"),
    "✅ 就緒": ("✅ Ready", "✅ 準備完了", "✅ 준비됨"),
    "主卡": ("Main GPU", "メイン GPU", "메인 GPU"),
    "使用率 {util}%": ("Util {util}%", "使用率 {util}%", "사용률 {util}%"),
    "使用（模型檔內含 {name}）": ("Use (built into model file: {name})", "使用（モデルファイルに {name} を内蔵）", "사용 (모델 파일에 {name} 포함)"),
    "來源": ("Source", "起動元", "출처"),
    "停止": ("Stop", "停止", "중지"),
    "停止 port {port} 的 Basalt（PID {pid}）？": ("Stop Basalt on port {port} (PID {pid})?", "port {port} の Basalt（PID {pid}）を停止しますか？", "port {port}의 Basalt(PID {pid})를 중지할까요?"),
    "停止所有執行中的 Basalt？\nPort: {ports}": ("Stop all running Basalt servers?\nPort: {ports}", "実行中の Basalt をすべて停止しますか？\nPort: {ports}", "실행 중인 Basalt를 모두 중지할까요?\nPort: {ports}"),
    "全不選": ("Select none", "全解除", "전체 해제"),
    "全選": ("Select all", "全選択", "전체 선택"),
    "全部停止": ("Stop all", "すべて停止", "모두 중지"),
    "另存為 .cmd…": ("Save as .cmd…", ".cmd として保存…", ".cmd로 저장…"),
    "啟動中…": ("Starting…", "起動中…", "시작 중…"),
    "啟動器": ("Launcher", "ランチャー", "런처"),
    "執行中的 Basalt": ("Running Basalt", "実行中の Basalt", "실행 중인 Basalt"),
    "外部": ("External", "外部", "외부"),
    "多卡模式": ("Multi-GPU mode", "マルチ GPU モード", "멀티 GPU 모드"),
    "已結束 rc={rc}": ("Exited rc={rc}", "終了 rc={rc}", "종료됨 rc={rc}"),
    "引擎參數": ("Engine args", "エンジン引数", "엔진 인수"),
    "引擎版本": ("Engine version", "エンジンのバージョン", "엔진 버전"),
    "引擎缺少 .venv\\Scripts\\python.exe": ("Engine is missing .venv\\Scripts\\python.exe", "エンジンに .venv\\Scripts\\python.exe がありません", "엔진에 .venv\\Scripts\\python.exe가 없습니다"),
    "找不到 NVIDIA 顯卡（nvidia-smi 沒有回應）": ("No NVIDIA GPU found (nvidia-smi did not respond)", "NVIDIA GPU が見つかりません（nvidia-smi が応答しません）", "NVIDIA GPU를 찾을 수 없습니다 (nvidia-smi 응답 없음)"),
    "找不到引擎 basalt.exe": ("Engine basalt.exe not found", "エンジン basalt.exe が見つかりません", "엔진 basalt.exe를 찾을 수 없습니다"),
    "指令預覽": ("Command preview", "コマンドのプレビュー", "명령 미리보기"),
    "新增資料夾…": ("Add folder…", "フォルダーを追加…", "폴더 추가…"),
    "模型": ("Model", "モデル", "모델"),
    "模型資料夾": ("Model folders", "モデルフォルダー", "모델 폴더"),
    "沒找到": ("Not found", "見つかりません", "없음"),
    "瀏覽…": ("Browse…", "参照…", "찾아보기…"),
    "狀態": ("Status", "状態", "상태"),
    "監聽位址": ("Listen address", "待ち受けアドレス", "수신 주소"),
    "移除": ("Remove", "削除", "제거"),
    "空白欄位 = 不傳該參數（用引擎預設）。例：--max-running 4  --prompt-cache 12  --api-key xxx": ("Blank fields are not passed (engine default). e.g. --max-running 4  --prompt-cache 12  --api-key xxx", "空欄の項目は渡しません（エンジンの既定値）。例：--max-running 4  --prompt-cache 12  --api-key xxx", "빈 칸은 전달하지 않습니다 (엔진 기본값). 예: --max-running 4  --prompt-cache 12  --api-key xxx"),
    "網路": ("Network", "ネットワーク", "네트워크"),
    "至少勾一張顯卡": ("Select at least one GPU", "GPU を 1 枚以上選択してください", "GPU를 하나 이상 선택하세요"),
    "草稿模型": ("Draft model", "ドラフトモデル", "드래프트 모델"),
    "複製指令": ("Copy command", "コマンドをコピー", "명령 복사"),
    "視覺模組": ("Vision module", "ビジョンモジュール", "비전 모듈"),
    "語言 Language": ("Language", "言語 Language", "언어 Language"),
    "請選模型": ("Select a model", "モデルを選択してください", "모델을 선택하세요"),
    "選擇 .basalt 模型": ("Choose a .basalt model", ".basalt モデルを選択", ".basalt 모델 선택"),
    "選擇模型資料夾": ("Choose a model folder", "モデルフォルダーを選択", "모델 폴더 선택"),
    "重新偵測": ("Re-detect", "再検出", "다시 감지"),
    "重新掃描": ("Rescan", "再スキャン", "다시 검색"),
    "開啟網頁": ("Open web UI", "Web を開く", "웹 열기"),
    "額外參數": ("Extra args", "追加引数", "추가 인수"),
    "額外參數的引號沒有成對": ("Unbalanced quotes in Extra args", "追加引数の引用符が対になっていません", "추가 인수의 따옴표 짝이 맞지 않습니다"),
    "顯卡已在使用": ("GPU already in use", "GPU は使用中", "GPU 사용 중"),
    "顯卡（可複選）": ("GPUs (multi-select)", "GPU（複数選択可）", "GPU (복수 선택 가능)"),
    "（先選模型）": ("(select a model first)", "（先にモデルを選択）", "(먼저 모델 선택)"),
    "（含子資料夾；清單會記住，下次開啟自動掃描）": ("(subfolders included; the list is remembered and rescanned next launch)", "（サブフォルダーを含む。一覧は保存され、次回起動時に自動スキャン）", "(하위 폴더 포함, 목록은 저장되어 다음 실행 시 자동 검색)"),
    "（空白 = 引擎預設）": ("(blank = engine default)", "（空欄 = エンジンの既定値）", "(비우면 엔진 기본값)"),
    "（還沒有資料夾：按「新增資料夾…」）": ("(No folders yet: click “Add folder…”)", "（フォルダーがまだありません：「フォルダーを追加…」を押してください）", "(아직 폴더가 없습니다: '폴더 추가…'를 누르세요)"),
    "；": ("; ", "；", "; "),
}


if __name__ == "__main__":
    App().mainloop()
