from __future__ import annotations

import colorsys
import hashlib
import io
import json
import math
import os
import re
import unicodedata
from collections import OrderedDict
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
except ImportError:  # pragma: no cover - allow server.py stdlib tools to boot without Pillow
    Image = ImageChops = ImageDraw = ImageFilter = ImageFont = ImageOps = None

try:
    from fontTools.ttLib import TTCollection, TTFont
except ImportError:  # pragma: no cover - optional fallback if fontTools is unavailable
    TTCollection = None
    TTFont = None

from library import (
    ASSETS,
    BUILTIN,
    ROOT,
    SLOT_PRESETS,
    VALID_SLOT_NAMES,
    atomic_write,
    data_dir,
    generated_dir,
    get_layout,
    normalize_layout,
    normalize_name,
    prune_generated_cache,
    resolve_builtin_asset,
    save,
    touch_cache_file,
    transaction,
    validate_save_name,
)

RENDERER_VERSION = "caption-v1"
MAX_CAPTION_CHARS = 20
SUPERSAMPLE = 3
FULLBLEED_MAX_ASPECT = 2.2

FONTS_DIR = ROOT / "assets" / "fonts"
FONTS_CONFIG = FONTS_DIR / "fonts.json"
TEMPLATES_PATH = ASSETS / "templates.json"

_CMAP_CACHE_MAX = 64
_PIL_FONT_CACHE_MAX = 96
_TTC_INDEX_CACHE_MAX = 64

BUILTIN_CANVAS = {
    "width": 320,
    "height": 320,
    "imageSize": 256,
    "imageX": 32,
    "imageY": 58,
}

BUILTIN_DEFAULTS = {
    "x": 160,
    "y": 54,
    "rotate": -8.0,
    "fontSize": 46,
    "color": "#7B4DFF",
    "strokeColor": "#FFFFFF",
    "strokeWidth": 11,
    "outerStrokeColor": "#2D1B4E",
    "outerStrokeWidth": 3,
    "curve": 0.14,
    "align": "center",
    "lineSpacing": 1.05,
}

# Preset color name -> (fill_hex, outer_stroke_hex)
COLOR_PRESETS = {
    "red": ("#FF3B5C", "#5C0B1E"),
    "orange": ("#FF7A1A", "#5E2300"),
    "pink": ("#FF5CA8", "#5E0F3A"),
    "purple": ("#8B4DFF", "#2D165E"),
    "blue": ("#2D8CFF", "#0E2B5C"),
    "green": ("#1FBD5E", "#0B4220"),
    "gold": ("#F59E0B", "#593100"),
    "yellow": ("#F5A623", "#593400"),
    "cyan": ("#0EA5B7", "#073E47"),
    "teal": ("#14B8A6", "#08423B"),
    "indigo": ("#5B5BFF", "#1C1866"),
    "dark": ("#2B2338", "#0E0A14"),
}

POSITION_PRESETS = {
    "top": {"x": 160, "y": 50, "rotate": -6.0, "fontSize": 46, "curve": 0.14, "align": "center", "imageX": 32, "imageY": 58, "imageSize": 256, "preferLines": [1]},
    "top-left": {"x": 108, "y": 54, "rotate": -12.0, "fontSize": 44, "curve": 0.12, "align": "center", "imageX": 42, "imageY": 58, "imageSize": 256, "preferLines": [1]},
    "top-right": {"x": 212, "y": 54, "rotate": 12.0, "fontSize": 44, "curve": 0.12, "align": "center", "imageX": 22, "imageY": 58, "imageSize": 256, "preferLines": [1]},
    "bottom": {"x": 160, "y": 266, "rotate": 0.0, "fontSize": 42, "curve": -0.10, "align": "center", "imageX": 32, "imageY": 14, "imageSize": 256, "preferLines": [2, 3]},
    "bottom-left": {"x": 110, "y": 262, "rotate": -8.0, "fontSize": 40, "curve": 0.06, "align": "center", "imageX": 42, "imageY": 16, "imageSize": 256, "preferLines": [1, 2]},
    "bottom-right": {"x": 210, "y": 262, "rotate": 8.0, "fontSize": 40, "curve": 0.06, "align": "center", "imageX": 22, "imageY": 16, "imageSize": 256, "preferLines": [1, 2]},
    "center": {"x": 160, "y": 160, "rotate": -8.0, "fontSize": 44, "curve": 0.10, "align": "center", "imageX": 32, "imageY": 32, "imageSize": 256, "preferLines": [1, 2, 3]},
}

FULLBLEED_POSITION_PRESETS = {
    "top": {"x": 160, "y": 48, "rotate": 0.0, "fontSize": 44, "curve": 0.06, "align": "center", "preferLines": [1, 2]},
    "top-left": {"x": 106, "y": 50, "rotate": -8.0, "fontSize": 42, "curve": 0.06, "align": "center", "preferLines": [1]},
    "top-right": {"x": 214, "y": 50, "rotate": 8.0, "fontSize": 42, "curve": 0.06, "align": "center", "preferLines": [1]},
    "bottom": {"x": 160, "y": 268, "rotate": 0.0, "fontSize": 42, "curve": -0.05, "align": "center", "preferLines": [1, 2, 3]},
    "bottom-left": {"x": 108, "y": 264, "rotate": -6.0, "fontSize": 40, "curve": 0.04, "align": "center", "preferLines": [1, 2]},
    "bottom-right": {"x": 212, "y": 264, "rotate": 6.0, "fontSize": 40, "curve": 0.04, "align": "center", "preferLines": [1, 2]},
    "center": {"x": 160, "y": 160, "rotate": -4.0, "fontSize": 44, "curve": 0.06, "align": "center", "preferLines": [1, 2, 3]},
}

VALID_POSITIONS = ("preset", *VALID_SLOT_NAMES)

NO_BREAK_BEFORE = set("！？。，、：；…）】」』》!?,.:;)]~～")
BREAK_AFTER_PREFERRED = set("！？。，、：；…!?,.:;·—-")
CJK_CLAUSE_END_PARTICLES = set("了啦呀啊吧嘛呢咯哦哈哇呗")
CJK_NO_DANGLING_END = set("这那也太真很好不别没都还再越最刚就才把被让给向从跟和与")
IGNORED_CODEPOINTS = frozenset({0xFE0E, 0xFE0F, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF})
HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_WINDIR_PREFIX_RE = re.compile(r"^%WINDIR%[/\\](.+)$", re.IGNORECASE)
_C_WINDOWS_PREFIX_RE = re.compile(r"^[cC]:[/\\][wW]indows[/\\](.+)$")
_SC_TOKEN_RE = re.compile(r"(?<![a-z])(sc|cn|hans|gb|chs)(?![a-z])")
_NON_SC_TOKEN_RE = re.compile(r"(?<![a-z])(tc|hk|tw|jp|kr|hant|cht|kana|hangul)(?![a-z])")
_BOLD_W_RE = re.compile(r"(?<![a-z0-9])w([6-9])(?![a-z0-9])")

_STATIC_SYSTEM_FALLBACKS = (
    "/Library/Fonts/SourceHanSansSC-Heavy.otf",
    "~/Library/Fonts/SourceHanSansSC-Heavy.otf",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Supplemental/PingFang.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
)

# Module-level caches keyed by file (mtime_ns, size) for fast repeat & cached calls
_templates_cache = {"sig": None, "data": None}
_fonts_cfg_cache = {"sig": None, "chain": None, "fingerprint": None, "sigs": None}
_cmap_cache: OrderedDict[tuple[str, int, int, int], frozenset[int]] = OrderedDict()
_pil_font_cache: OrderedDict[tuple[str, int, int, int, int], object] = OrderedDict()
_ttc_index_cache: OrderedDict[tuple[str, int, int], int] = OrderedDict()
_builtin_hash_cache: dict[str, tuple[str, int, int, str]] = {}


def _file_sig(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _lru_get(cache: OrderedDict, key):
    val = cache.get(key)
    if val is not None:
        cache.move_to_end(key)
    return val


def _lru_set(cache: OrderedDict, key, val, max_size: int) -> None:
    cache[key] = val
    cache.move_to_end(key)
    while len(cache) > max_size:
        cache.popitem(last=False)


def _get_slot_preset(slot_name: str, canvas_mode: str = "cutout") -> dict:
    mode = canvas_mode if canvas_mode in ("cutout", "fullbleed") else "cutout"
    local_map = FULLBLEED_POSITION_PRESETS if mode == "fullbleed" else POSITION_PRESETS
    base = dict(local_map.get(slot_name) or POSITION_PRESETS["top"])

    # Read SLOT_PRESETS from library (supports both nested {mode: {slot: ...}} and flat {slot: ...})
    if isinstance(SLOT_PRESETS, dict):
        mode_entry = SLOT_PRESETS.get(mode)
        if isinstance(mode_entry, dict) and isinstance(mode_entry.get(slot_name), dict):
            base.update(mode_entry[slot_name])
        elif isinstance(SLOT_PRESETS.get(slot_name), dict):
            slot_val = SLOT_PRESETS[slot_name]
            if isinstance(slot_val.get(mode), dict):
                base.update(slot_val[mode])
            else:
                base.update(slot_val)
    return base


def _load_templates() -> dict:
    sig = _file_sig(TEMPLATES_PATH)
    if sig is None:
        return {"canvas": dict(BUILTIN_CANVAS), "defaults": dict(BUILTIN_DEFAULTS), "stickers": {}}
    if _templates_cache["sig"] == sig and _templates_cache["data"] is not None:
        return _templates_cache["data"]
    try:
        doc = json.loads(TEMPLATES_PATH.read_text("utf-8"))
        if not isinstance(doc, dict):
            doc = {}
    except Exception:
        doc = {}
    merged = {
        "canvas": {**BUILTIN_CANVAS, **(doc.get("canvas") if isinstance(doc.get("canvas"), dict) else {})},
        "defaults": {**BUILTIN_DEFAULTS, **(doc.get("defaults") if isinstance(doc.get("defaults"), dict) else {})},
        "stickers": doc.get("stickers") if isinstance(doc.get("stickers"), dict) else {},
    }
    _templates_cache["sig"] = sig
    _templates_cache["data"] = merged
    return merged


def _windows_font_fallbacks() -> list[Path]:
    windir = os.environ.get("WINDIR", r"C:\Windows")
    fonts_dir = Path(windir) / "Fonts"
    return [
        fonts_dir / "msyhbd.ttc",
        fonts_dir / "msyh.ttc",
        fonts_dir / "simhei.ttf",
    ]


def _resolve_system_font_path(raw: str) -> list[Path]:
    text = raw.strip()
    windir = os.environ.get("WINDIR", r"C:\Windows")
    m = _WINDIR_PREFIX_RE.match(text)
    if m:
        rel_parts = re.split(r"[/\\]+", m.group(1))
        return [Path(windir, *rel_parts)]
    m_win = _C_WINDOWS_PREFIX_RE.match(text)
    if m_win:
        rel_parts = re.split(r"[/\\]+", m_win.group(1))
        return [Path(windir, *rel_parts)]

    p = Path(text).expanduser()
    candidates = [p]
    # On macOS, user-installed fonts may live in ~/Library/Fonts even if config specifies /Library/Fonts
    if text.startswith("/Library/Fonts/"):
        candidates.append(Path.home() / "Library" / "Fonts" / p.name)
    return candidates


def _score_ttc_face(names: list[str], weight_class: int | None = None) -> int:
    joined = " ".join(n for n in names if n).casefold()
    score = 0

    if _SC_TOKEN_RE.search(joined) or any(
        kw in joined for kw in ("yahei", "heiti sc", "pingfang sc", "simhei", "简体", "雅黑", "黑体", "中黑")
    ):
        score += 50
    if _NON_SC_TOKEN_RE.search(joined) or any(kw in joined for kw in ("traditional", "繁")):
        score -= 40
    if any(kw in joined for kw in ("ming", "song", "serif", "宋体", "明体")):
        score -= 10
    if any(n.startswith(".") for n in names if n) or "interface" in joined or " ui" in joined:
        score -= 5

    if weight_class is not None:
        if weight_class >= 800:
            score += 40
        elif weight_class >= 700:
            score += 35
        elif weight_class >= 600:
            score += 25
        elif weight_class >= 500:
            score += 15
        elif weight_class < 400:
            score -= 15

    if any(kw in joined for kw in ("heavy", "black", "extrabold", "ultrabold")):
        score += 30
    elif any(kw in joined for kw in ("bold", "粗")):
        score += 26
    elif any(kw in joined for kw in ("semibold", "demibold", "medium", "中黑", "中粗")):
        score += 16
    elif any(kw in joined for kw in ("light", "thin", "ultralight", "extralight", "细")):
        score -= 15

    w_match = _BOLD_W_RE.search(joined)
    if w_match:
        score += 10 + int(w_match.group(1))
    return score


def _select_ttc_face_index(font_path: Path) -> int:
    if font_path.suffix.lower() not in (".ttc", ".otc"):
        return 0
    sig = _file_sig(font_path) or (0, 0)
    key = (str(font_path), sig[0], sig[1])
    cached = _lru_get(_ttc_index_cache, key)
    if cached is not None:
        return cached

    best_idx = 0
    best_score = -10**9

    if TTCollection is not None:
        try:
            tc = TTCollection(str(font_path), lazy=True)
            try:
                for idx, tf in enumerate(tc.fonts):
                    names: list[str] = []
                    if "name" in tf:
                        for rec in tf["name"].names:
                            if rec.nameID in (1, 2, 4, 6, 16, 17):
                                try:
                                    s = rec.toUnicode()
                                    if s and s not in names:
                                        names.append(s)
                                except Exception:
                                    continue
                    weight_class = None
                    if "OS/2" in tf:
                        weight_class = getattr(tf["OS/2"], "usWeightClass", None)
                    sc = _score_ttc_face(names, weight_class)
                    if sc > best_score:
                        best_score = sc
                        best_idx = idx
            finally:
                tc.close()
            _lru_set(_ttc_index_cache, key, best_idx, _TTC_INDEX_CACHE_MAX)
            return best_idx
        except Exception:
            best_idx = 0
            best_score = -10**9

    if ImageFont is not None:
        for idx in range(24):
            try:
                f = ImageFont.truetype(str(font_path), size=24, index=idx)
            except OSError:
                break
            try:
                family, style = f.getname()
                names = [x for x in (family, style) if x]
            except Exception:
                names = []
            sc = _score_ttc_face(names, None)
            if sc > best_score:
                best_score = sc
                best_idx = idx

    _lru_set(_ttc_index_cache, key, best_idx, _TTC_INDEX_CACHE_MAX)
    return best_idx


def _load_font_chain() -> tuple[list[Path], list[list]]:
    cfg_sig = _file_sig(FONTS_CONFIG)
    if _fonts_cfg_cache["sig"] == cfg_sig and _fonts_cfg_cache["chain"] is not None:
        chain = _fonts_cfg_cache["chain"]
        prev_sigs = _fonts_cfg_cache["sigs"]
        cur_sigs = [_file_sig(p) for p in chain]
        if chain and all(s is not None for s in cur_sigs) and cur_sigs == prev_sigs:
            return chain, _fonts_cfg_cache["fingerprint"]

    raw_candidates: list[Path] = []
    if cfg_sig is not None:
        try:
            cfg = json.loads(FONTS_CONFIG.read_text("utf-8"))
            if isinstance(cfg, dict):
                for key in ("primary", "secondary"):
                    val = cfg.get(key)
                    if isinstance(val, str) and val.strip():
                        p = Path(val.strip())
                        raw_candidates.append(p if p.is_absolute() else (FONTS_DIR / p))
                sys_fb = cfg.get("systemFallbacks")
                if isinstance(sys_fb, list):
                    for item in sys_fb:
                        if isinstance(item, str) and item.strip():
                            raw_candidates.extend(_resolve_system_font_path(item.strip()))
        except Exception:
            pass

    for item in _STATIC_SYSTEM_FALLBACKS:
        raw_candidates.extend(_resolve_system_font_path(item))
    raw_candidates.extend(_windows_font_fallbacks())

    chain: list[Path] = []
    sigs: list[tuple[int, int]] = []
    seen: set[str] = set()
    for cand in raw_candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        key = str(resolved)
        if key in seen or not resolved.is_file():
            continue
        sig = _file_sig(resolved)
        if sig is None:
            continue
        seen.add(key)
        chain.append(resolved)
        sigs.append(sig)

    if not chain:
        raise RuntimeError("未找到可用的字体文件，请确认系统字体或 assets/fonts/ 配置")

    fingerprint = [
        [p.name, sig[1], sig[0], _select_ttc_face_index(p)]
        for p, sig in zip(chain[:4], sigs[:4])
    ]

    _fonts_cfg_cache["sig"] = cfg_sig
    _fonts_cfg_cache["chain"] = chain
    _fonts_cfg_cache["sigs"] = sigs
    _fonts_cfg_cache["fingerprint"] = fingerprint
    return chain, fingerprint


def _get_cmap(font_path: Path) -> frozenset[int]:
    sig = _file_sig(font_path) or (0, 0)
    face_index = _select_ttc_face_index(font_path)
    key = (str(font_path), sig[0], sig[1], face_index)
    cached = _lru_get(_cmap_cache, key)
    if cached is not None:
        return cached

    cps: frozenset[int] = frozenset()
    if TTFont is not None:
        try:
            path_str = str(font_path)
            suffix = font_path.suffix.lower()
            if suffix in (".ttc", ".otc") and TTCollection is not None:
                tc = TTCollection(path_str, lazy=True)
                try:
                    if tc.fonts:
                        idx = face_index if 0 <= face_index < len(tc.fonts) else 0
                        cmap = tc.fonts[idx].getBestCmap() or {}
                        cps = frozenset(cmap.keys())
                finally:
                    tc.close()
            else:
                tf = TTFont(path_str, lazy=True)
                try:
                    cmap = tf.getBestCmap() or {}
                    cps = frozenset(cmap.keys())
                finally:
                    tf.close()
        except Exception:
            cps = frozenset()
    _lru_set(_cmap_cache, key, cps, _CMAP_CACHE_MAX)
    return cps


def _get_pil_font(font_path: Path, size: int) -> ImageFont.FreeTypeFont:
    sig = _file_sig(font_path) or (0, 0)
    face_index = _select_ttc_face_index(font_path)
    key = (str(font_path), sig[0], sig[1], face_index, size)
    cached = _lru_get(_pil_font_cache, key)
    if cached is not None:
        return cached
    font = ImageFont.truetype(str(font_path), size=size, index=face_index)
    _lru_set(_pil_font_cache, key, font, _PIL_FONT_CACHE_MAX)
    return font


def _pick_font_for_char(ch: str, chain: list[Path], size: int) -> ImageFont.FreeTypeFont:
    if ch.isspace() or len(chain) == 1:
        return _get_pil_font(chain[0], size)
    cp = ord(ch)
    for path in chain:
        cmap = _get_cmap(path)
        if not cmap:
            if path == chain[0]:
                return _get_pil_font(path, size)
            continue
        if cp in cmap:
            return _get_pil_font(path, size)
    return _get_pil_font(chain[0], size)


def _is_disallowed_codepoint(cp: int) -> bool:
    # Surrogates, BMP Private Use Area, non-characters
    if 0xD800 <= cp <= 0xF8FF or 0xFDD0 <= cp <= 0xFDEF or (cp & 0xFFFF) in (0xFFFE, 0xFFFF):
        return True
    # Astral Emoji / Symbols / Pictographs / Flags / Skin tone modifiers
    if 0x1F000 <= cp <= 0x1FFFF:
        return True
    # Supplementary tags & Private Use Planes
    if cp >= 0xE0000:
        return True
    # BMP Dingbats & Emoji symbol blocks
    if 0x2600 <= cp <= 0x27BF:
        return True
    if 0x231A <= cp <= 0x231B or 0x23E9 <= cp <= 0x23FA or cp in (0x203C, 0x2049, 0x2B50, 0x2B55):
        return True
    return False


def _is_codepoint_supported(cp: int, cmaps: list[frozenset[int]], has_cmaps: bool) -> bool:
    if _is_disallowed_codepoint(cp):
        return False
    if has_cmaps:
        return any(cp in cm for cm in cmaps)
    # Fallback when fontTools is unavailable: allow BMP + CJK Extension Ideographs (B-H)
    return cp <= 0xFFFF or (0x20000 <= cp <= 0x323AF)


def _parse_hex_rgb(hex_str: str) -> tuple[int, int, int]:
    m = HEX_COLOR_RE.match(hex_str.strip())
    if not m:
        raise ValueError(f"无效颜色值：{hex_str}")
    digits = m.group(1)
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def _derive_outer_contour(fill_rgb: tuple[int, int, int]) -> str:
    r, g, b = (c / 255.0 for c in fill_rgb)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    out_v = max(0.14, min(0.32, v * 0.35))
    out_s = min(0.92, max(s * 0.95, 0.38 if s > 0.08 else s))
    or_, og_, ob_ = colorsys.hsv_to_rgb(h, out_s, out_v)
    return _rgb_to_hex((int(round(or_ * 255)), int(round(og_ * 255)), int(round(ob_ * 255))))


def _resolve_color(color_override, default_fill: str, default_outer: str | None) -> tuple[str, str]:
    if color_override is None or not str(color_override).strip():
        fill_rgb = _parse_hex_rgb(default_fill)
        fill_hex = _rgb_to_hex(fill_rgb)
        if default_outer and HEX_COLOR_RE.match(str(default_outer).strip()):
            outer_hex = _rgb_to_hex(_parse_hex_rgb(str(default_outer)))
        else:
            outer_hex = _derive_outer_contour(fill_rgb)
        return fill_hex, outer_hex
    raw = str(color_override).strip()
    preset = COLOR_PRESETS.get(raw.casefold())
    if preset is not None:
        return preset
    if HEX_COLOR_RE.match(raw):
        rgb = _parse_hex_rgb(raw)
        return _rgb_to_hex(rgb), _derive_outer_contour(rgb)
    names = "/".join(COLOR_PRESETS.keys())
    raise ValueError(f"不支持的颜色：{raw}，请传 #RRGGBB 或预设名（{names}）")


def _clean_text(raw: str, chain: list[Path] | None = None) -> str:
    if not isinstance(raw, str):
        raise ValueError("文案 text 必须是字符串")
    if not raw.strip():
        raise ValueError("文案 text 不能为空")

    text = unicodedata.normalize("NFC", raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")

    cmaps: list[frozenset[int]] = []
    has_cmaps = False
    if chain:
        cmaps = [_get_cmap(p) for p in chain]
        has_cmaps = any(bool(cm) for cm in cmaps)

    lines: list[str] = []
    for ln in text.split("\n"):
        kept: list[str] = []
        for ch in ln:
            cp = ord(ch)
            if cp in IGNORED_CODEPOINTS:
                continue
            cat = unicodedata.category(ch)
            if cat.startswith("C") or cat in ("Mn", "Me"):
                continue
            if cat.startswith("Z"):
                kept.append(" ")
                continue
            if _is_disallowed_codepoint(cp):
                continue
            if chain and not _is_codepoint_supported(cp, cmaps, has_cmaps):
                continue
            kept.append(ch)
        cleaned = re.sub(r" +", " ", "".join(kept)).strip()
        if cleaned:
            lines.append(cleaned)

    # Enforce at most 1 newline (max 2 manual lines)
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]

    norm = "\n".join(lines)
    if not norm:
        raise ValueError("文案不包含可渲染文字（请使用纯文字，勿仅传 Emoji）")
    if len(norm.replace("\n", "")) > MAX_CAPTION_CHARS:
        raise ValueError("配字不能超过 20 个字，请精简为 2–8 字短句")
    return norm


def _char_visual_weight(ch: str) -> float:
    if ch.isspace():
        return 0.35
    o = ord(ch)
    if o < 128:
        if ch.isupper() or ch.isdigit():
            return 0.64
        if ch in "ilIjtf1!|.,:;`'":
            return 0.36
        return 0.54
    if 0xFF01 <= o <= 0xFF60:
        return 0.85 if ch in "！？。，、" else 0.95
    return 1.0


def _line_visual_len(line: str) -> float:
    return sum(_char_visual_weight(ch) for ch in line)


def _split_line_balanced(line: str, target_lines: int) -> list[str]:
    if target_lines <= 1 or len(line) <= 2:
        return [line]
    weights = [_char_visual_weight(ch) for ch in line]
    total = sum(weights)

    if target_lines == 2:
        best_idx = None
        best_score = float("inf")
        prefix = 0.0
        for i in range(1, len(line)):
            prefix += weights[i - 1]
            left = line[:i].rstrip()
            right = line[i:].lstrip()
            if not left or not right:
                continue
            rem = total - prefix
            imbalance = abs(prefix - rem)
            if prefix < rem:
                imbalance += 0.18
            penalty = imbalance * 2.2
            prev_ch = line[i - 1]
            next_ch = line[i]
            if next_ch in NO_BREAK_BEFORE:
                penalty += 8.0
            if prev_ch.isspace() or next_ch.isspace():
                penalty -= 3.8
            elif prev_ch in BREAK_AFTER_PREFERRED:
                penalty -= 2.4
            elif prev_ch.isascii() and prev_ch.isalnum() and next_ch.isascii() and next_ch.isalnum():
                penalty += 3.5
            elif (prev_ch.isascii() and prev_ch.isalnum()) != (next_ch.isascii() and next_ch.isalnum()):
                penalty -= 0.4
            else:
                if prev_ch in CJK_CLAUSE_END_PARTICLES:
                    penalty -= 0.85
                if next_ch in CJK_CLAUSE_END_PARTICLES:
                    penalty += 1.4
                if prev_ch in CJK_NO_DANGLING_END:
                    penalty += 0.75
            if penalty < best_score:
                best_score = penalty
                best_idx = i
        if best_idx is None:
            return [line]
        return [line[:best_idx].rstrip(), line[best_idx:].lstrip()]

    target_first = total / 3.0
    best_idx = None
    best_score = float("inf")
    prefix = 0.0
    for i in range(1, len(line) - 1):
        prefix += weights[i - 1]
        left = line[:i].rstrip()
        right = line[i:].lstrip()
        if not left or len(right) < 2:
            continue
        penalty = abs(prefix - target_first) * 2.2
        prev_ch = line[i - 1]
        next_ch = line[i]
        if next_ch in NO_BREAK_BEFORE:
            penalty += 8.0
        if prev_ch.isspace() or next_ch.isspace():
            penalty -= 3.0
        elif prev_ch in BREAK_AFTER_PREFERRED:
            penalty -= 2.0
        elif prev_ch.isascii() and prev_ch.isalnum() and next_ch.isascii() and next_ch.isalnum():
            penalty += 3.5
        if penalty < best_score:
            best_score = penalty
            best_idx = i
    if best_idx is None:
        return _split_line_balanced(line, 2)
    return [line[:best_idx].rstrip(), *_split_line_balanced(line[best_idx:].lstrip(), 2)]


def _wrap_text(norm_text: str) -> list[str]:
    if "\n" in norm_text:
        return [ln for ln in norm_text.split("\n") if ln]
    vlen = _line_visual_len(norm_text)
    if vlen <= 5.5:
        return [norm_text]
    if vlen <= 13.5:
        return _split_line_balanced(norm_text, 2)
    return _split_line_balanced(norm_text, 3)


def _compute_placements(
    lines: list[str],
    chain: list[Path],
    font_size_px: int,
    curve: float,
    rotate_deg: float,
    line_spacing: float,
    stroke_pad_px: float,
):
    primary = _get_pil_font(chain[0], font_size_px)
    ascent, descent = primary.getmetrics()
    baseline_offset = (ascent - descent) * 0.5
    line_step = font_size_px * max(line_spacing, 0.95) * 1.10

    line_items = []
    max_line_w = 0.0
    for line in lines:
        chars = []
        total_w = 0.0
        for ch in line:
            font_obj = _pick_font_for_char(ch, chain, font_size_px)
            adv = float(font_obj.getlength(ch))
            if adv <= 0:
                adv = font_size_px * 0.5
            chars.append((ch, font_obj, adv))
            total_w += adv
        line_items.append((chars, total_w))
        if total_w > max_line_w:
            max_line_w = total_w

    R = None
    if abs(curve) > 1e-4 and max_line_w > font_size_px * 0.85:
        base_r = (1.45 * font_size_px) / abs(curve)
        min_r = (max_line_w * 0.5) / math.radians(28.0)
        R = max(base_r, min_r, font_size_px * 2.2)

    theta = math.radians(rotate_deg)
    cos_t = math.cos(theta)
    sin_t = math.sin(theta)

    placements = []
    min_x = float("inf")
    max_x = float("-inf")
    min_y = float("inf")
    max_y = float("-inf")

    num_lines = len(line_items)
    for li, (chars, total_w) in enumerate(line_items):
        ly = (li - (num_lines - 1) * 0.5) * line_step
        cursor = -total_w * 0.5
        for ch, font_obj, adv in chars:
            u = cursor + adv * 0.5
            cursor += adv
            if ch.isspace():
                continue
            if R is not None:
                if curve > 0:
                    r_k = max(R * 0.55, R - ly)
                    phi = u / r_k
                    cx = r_k * math.sin(phi)
                    cy = R - r_k * math.cos(phi)
                    local_angle = math.degrees(phi)
                else:
                    r_k = max(R * 0.55, R + ly)
                    phi = u / r_k
                    cx = r_k * math.sin(phi)
                    cy = -R + r_k * math.cos(phi)
                    local_angle = -math.degrees(phi)
            else:
                cx = u
                cy = ly
                local_angle = 0.0

            rx = cx * cos_t - cy * sin_t
            ry = cx * sin_t + cy * cos_t
            char_angle = rotate_deg + local_angle
            placements.append((ch, font_obj, adv, rx, ry, char_angle))

            ext_x = adv * 0.52 + stroke_pad_px
            ext_y = font_size_px * 0.56 + stroke_pad_px
            a_rad = math.radians(char_angle)
            rot_ex = abs(ext_x * math.cos(a_rad)) + abs(ext_y * math.sin(a_rad))
            rot_ey = abs(ext_x * math.sin(a_rad)) + abs(ext_y * math.cos(a_rad))
            min_x = min(min_x, rx - rot_ex)
            max_x = max(max_x, rx + rot_ex)
            min_y = min(min_y, ry - rot_ey)
            max_y = max(max_y, ry + rot_ey)

    if not placements:
        return [], (0.0, 0.0, 0.0, 0.0), baseline_offset
    return placements, (min_x, min_y, max_x, max_y), baseline_offset


def _scaled_strokes(font_size: float, ref_font_size: float, base_sw: float, base_ow: float) -> tuple[float, float]:
    ratio = min(1.15, font_size / max(ref_font_size, 1.0))
    if ratio >= 0.99:
        return float(base_sw), float(base_ow)
    sw = max(4.5, base_sw * (0.38 + 0.62 * ratio))
    ow = max(2.0, base_ow * (0.50 + 0.50 * ratio))
    return sw, ow


def _apply_mask_layer(dst: Image.Image, mask: Image.Image, rgb: tuple[int, int, int], alpha: int = 255) -> Image.Image:
    layer = Image.new("RGBA", dst.size, (*rgb, 0))
    if alpha < 255:
        scaled_mask = mask.point(lambda p: (p * alpha) // 255)
        layer.putalpha(scaled_mask)
    else:
        layer.putalpha(mask)
    return Image.alpha_composite(dst, layer)


def _render_text_patch(
    lines: list[str],
    chain: list[Path],
    target_font_size: float,
    ref_font_size: float,
    base_sw: float,
    base_ow: float,
    curve: float,
    rotate_deg: float,
    line_spacing: float,
    fill_rgb: tuple[int, int, int],
    stroke_rgb: tuple[int, int, int],
    outer_rgb: tuple[int, int, int],
    max_w_1x: float,
    max_h_1x: float,
) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """Render supersampled curved/rotated double-stroke caption text.

    Uses at most 2 placement passes (initial measurement + analytic scaling pass)
    and computes outer drop-shadow GaussianBlur at 1x resolution after downsampling.
    Returns (1x_rgba_patch, visual_bbox_in_patch).
    """
    # Pass 1: measure at target font size
    font_size = float(target_font_size)
    sw_1x, ow_1x = _scaled_strokes(font_size, ref_font_size, base_sw, base_ow)
    fs_px = max(12 * SUPERSAMPLE, int(round(font_size * SUPERSAMPLE)))
    sw_px = max(1, int(round(sw_1x * SUPERSAMPLE)))
    ow_px = max(1, int(round(ow_1x * SUPERSAMPLE)))
    pad_px = sw_px + ow_px

    placements, (mn_x, mn_y, mx_x, mx_y), baseline_off = _compute_placements(
        lines, chain, fs_px, curve, rotate_deg, line_spacing, pad_px
    )
    if not placements:
        empty = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        return empty, (0, 0, 1, 1)

    est_w_1x = (mx_x - mn_x) / SUPERSAMPLE
    est_h_1x = (mx_y - mn_y) / SUPERSAMPLE

    # Pass 2 (only if overflow): analytic linear scaling + single precise recomputation
    if est_w_1x > max_w_1x or est_h_1x > max_h_1x:
        scale_factor = min(
            max_w_1x / max(est_w_1x, 1.0),
            max_h_1x / max(est_h_1x, 1.0),
        ) * 0.96
        next_size = max(14.0, font_size * scale_factor)

        # Pure-arithmetic refinement for non-proportional stroke width floor
        sw_est, ow_est = _scaled_strokes(next_size, ref_font_size, base_sw, base_ow)
        pad_1x = pad_px / SUPERSAMPLE
        glyph_w = max(1.0, est_w_1x - 2.0 * pad_1x)
        glyph_h = max(1.0, est_h_1x - 2.0 * pad_1x)
        ratio = next_size / max(font_size, 1.0)
        new_pad_1x = sw_est + ow_est
        pred_w = glyph_w * ratio + 2.0 * new_pad_1x
        pred_h = glyph_h * ratio + 2.0 * new_pad_1x
        if pred_w > max_w_1x or pred_h > max_h_1x:
            corr = min(
                (max_w_1x - 2.0 * new_pad_1x) / max(glyph_w * ratio, 1.0),
                (max_h_1x - 2.0 * new_pad_1x) / max(glyph_h * ratio, 1.0),
            )
            if corr > 0:
                next_size = max(14.0, next_size * min(1.0, corr * 0.98))

        sw_1x, ow_1x = _scaled_strokes(next_size, ref_font_size, base_sw, base_ow)
        fs_px = max(12 * SUPERSAMPLE, int(round(next_size * SUPERSAMPLE)))
        sw_px = max(1, int(round(sw_1x * SUPERSAMPLE)))
        ow_px = max(1, int(round(ow_1x * SUPERSAMPLE)))
        pad_px = sw_px + ow_px
        placements, (mn_x, mn_y, mx_x, mx_y), baseline_off = _compute_placements(
            lines, chain, fs_px, curve, rotate_deg, line_spacing, pad_px
        )
        if not placements:
            empty = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
            return empty, (0, 0, 1, 1)

    extra_margin = pad_px + 8 * SUPERSAMPLE
    canvas_w = int(math.ceil(mx_x - mn_x + 2 * extra_margin))
    canvas_h = int(math.ceil(mx_y - mn_y + 2 * extra_margin))
    origin_x = extra_margin - mn_x
    origin_y = extra_margin - mn_y

    outer_mask = Image.new("L", (canvas_w, canvas_h), 0)
    white_mask = Image.new("L", (canvas_w, canvas_h), 0)
    fill_mask = Image.new("L", (canvas_w, canvas_h), 0)

    white_steps = sorted({max(1, int(round(sw_px * f))) for f in (0.35, 0.70, 1.0)})
    outer_sw = sw_px + ow_px

    for ch, font_obj, adv, rx, ry, char_angle in placements:
        patch_side = int(math.ceil(max(adv, fs_px * 1.45) + 2 * (outer_sw + 6 * SUPERSAMPLE)))
        if patch_side % 2 == 1:
            patch_side += 1
        pcx = patch_side // 2
        pcy = patch_side // 2
        anchor_y = pcy + baseline_off

        g_fill = Image.new("L", (patch_side, patch_side), 0)
        ImageDraw.Draw(g_fill).text((pcx, anchor_y), ch, font=font_obj, fill=255, anchor="ms")

        g_white = g_fill
        for step_sw in white_steps:
            tmp = Image.new("L", (patch_side, patch_side), 0)
            ImageDraw.Draw(tmp).text(
                (pcx, anchor_y), ch, font=font_obj, fill=255, anchor="ms", stroke_width=step_sw, stroke_fill=255
            )
            g_white = ImageChops.lighter(g_white, tmp)

        tmp_outer = Image.new("L", (patch_side, patch_side), 0)
        ImageDraw.Draw(tmp_outer).text(
            (pcx, anchor_y), ch, font=font_obj, fill=255, anchor="ms", stroke_width=outer_sw, stroke_fill=255
        )
        g_outer = ImageChops.lighter(g_white, tmp_outer)

        packed = Image.merge("RGB", (g_outer, g_white, g_fill))
        if abs(char_angle) > 0.05:
            packed = packed.rotate(-char_angle, resample=Image.Resampling.BICUBIC, expand=True)

        ro, rw, rf = packed.split()
        px0 = int(round(origin_x + rx - ro.width * 0.5))
        py0 = int(round(origin_y + ry - ro.height * 0.5))

        dst_x0 = max(0, px0)
        dst_y0 = max(0, py0)
        dst_x1 = min(canvas_w, px0 + ro.width)
        dst_y1 = min(canvas_h, py0 + ro.height)
        if dst_x1 <= dst_x0 or dst_y1 <= dst_y0:
            continue
        src_box = (dst_x0 - px0, dst_y0 - py0, dst_x1 - px0, dst_y1 - py0)
        dst_box = (dst_x0, dst_y0, dst_x1, dst_y1)

        outer_mask.paste(ImageChops.lighter(outer_mask.crop(dst_box), ro.crop(src_box)), dst_box)
        white_mask.paste(ImageChops.lighter(white_mask.crop(dst_box), rw.crop(src_box)), dst_box)
        fill_mask.paste(ImageChops.lighter(fill_mask.crop(dst_box), rf.crop(src_box)), dst_box)

    tight = outer_mask.getbbox()
    if not tight:
        empty = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        return empty, (0, 0, 1, 1)

    bx0, by0, bx1, by1 = tight
    # Crop tightly around crisp supersampled strokes (shadow is added at 1x)
    hi_pad = 3 * SUPERSAMPLE
    crop_x0 = max(0, bx0 - hi_pad)
    crop_y0 = max(0, by0 - hi_pad)
    crop_x1 = min(canvas_w, bx1 + hi_pad)
    crop_y1 = min(canvas_h, by1 + hi_pad)

    crop_w = crop_x1 - crop_x0
    crop_h = crop_y1 - crop_y0
    pad_r = (SUPERSAMPLE - (crop_w % SUPERSAMPLE)) % SUPERSAMPLE
    pad_b = (SUPERSAMPLE - (crop_h % SUPERSAMPLE)) % SUPERSAMPLE
    if crop_x1 + pad_r <= canvas_w:
        crop_x1 += pad_r
    else:
        crop_x0 = max(0, crop_x0 - pad_r)
    if crop_y1 + pad_b <= canvas_h:
        crop_y1 += pad_b
    else:
        crop_y0 = max(0, crop_y0 - pad_b)

    crop_box = (crop_x0, crop_y0, crop_x1, crop_y1)
    o_crop = outer_mask.crop(crop_box)
    w_crop = white_mask.crop(crop_box)
    f_crop = fill_mask.crop(crop_box)

    # Composite crisp double-stroke text at supersampled resolution, then downsample to 1x
    hi_text = Image.new("RGBA", o_crop.size, (0, 0, 0, 0))
    hi_text = _apply_mask_layer(hi_text, o_crop, outer_rgb, alpha=255)
    hi_text = _apply_mask_layer(hi_text, w_crop, stroke_rgb, alpha=255)
    hi_text = _apply_mask_layer(hi_text, f_crop, fill_rgb, alpha=255)

    lo_w = max(1, hi_text.width // SUPERSAMPLE)
    lo_h = max(1, hi_text.height // SUPERSAMPLE)
    lo_text = hi_text.resize((lo_w, lo_h), Image.Resampling.LANCZOS)
    lo_outer = o_crop.resize((lo_w, lo_h), Image.Resampling.LANCZOS)

    # Compute drop-shadow GaussianBlur at 1x resolution and alpha-composite text over shadow
    shadow_dx = 1
    shadow_dy = 3
    shadow_blur = 3
    shadow_pad = shadow_blur * 3 + max(abs(shadow_dx), abs(shadow_dy)) + 2
    out_w = lo_w + 2 * shadow_pad
    out_h = lo_h + 2 * shadow_pad

    padded_outer = Image.new("L", (out_w, out_h), 0)
    padded_outer.paste(lo_outer, (shadow_pad, shadow_pad))
    blurred = padded_outer.filter(ImageFilter.GaussianBlur(radius=shadow_blur))

    shadow_mask = Image.new("L", (out_w, out_h), 0)
    shadow_mask.paste(blurred, (shadow_dx, shadow_dy))
    shadow_rgb = (outer_rgb[0] // 2, outer_rgb[1] // 2, outer_rgb[2] // 2)

    lo_rgba = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    lo_rgba = _apply_mask_layer(lo_rgba, shadow_mask, shadow_rgb, alpha=90)
    text_canvas = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    text_canvas.paste(lo_text, (shadow_pad, shadow_pad))
    lo_rgba = Image.alpha_composite(lo_rgba, text_canvas)

    vis_x0 = shadow_pad + (bx0 - crop_x0) / SUPERSAMPLE
    vis_y0 = shadow_pad + (by0 - crop_y0) / SUPERSAMPLE
    vis_x1 = shadow_pad + (bx1 - crop_x0) / SUPERSAMPLE
    vis_y1 = shadow_pad + (by1 - crop_y0) / SUPERSAMPLE

    vis_w = vis_x1 - vis_x0
    vis_h = vis_y1 - vis_y0
    if vis_w > max_w_1x or vis_h > max_h_1x:
        s = min(max_w_1x / max(vis_w, 1.0), max_h_1x / max(vis_h, 1.0))
        new_w = max(1, int(round(lo_rgba.width * s)))
        new_h = max(1, int(round(lo_rgba.height * s)))
        lo_rgba = lo_rgba.resize((new_w, new_h), Image.Resampling.LANCZOS)
        vis_x0 *= s
        vis_y0 *= s
        vis_x1 *= s
        vis_y1 *= s

    return lo_rgba, (int(round(vis_x0)), int(round(vis_y0)), int(round(vis_x1)), int(round(vis_y1)))


def _load_base_sticker(db, raw_base: str) -> tuple[str, bytes | None, Path | None, str]:
    """Resolve base sticker name -> (resolved_name, raw_bytes_if_custom, builtin_path_if_builtin, sha256)."""
    name = normalize_name(raw_base)
    if not name:
        raise ValueError("请指定底图表情名 base")
    if name in BUILTIN:
        path = resolve_builtin_asset(BUILTIN[name])
        st = path.stat()
        cached = _builtin_hash_cache.get(name)
        if cached and cached[0] == str(path) and cached[1] == st.st_mtime_ns and cached[2] == st.st_size:
            return name, None, path, cached[3]
        data = path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        _builtin_hash_cache[name] = (str(path), st.st_mtime_ns, st.st_size, sha)
        return name, data, path, sha

    row = db.execute("SELECT image FROM stickers WHERE name=?", (name,)).fetchone()
    if not row:
        raise ValueError(f"未找到底图表情：{name}")
    data = row["image"]
    return name, data, None, hashlib.sha256(data).hexdigest()


def _fit_base_image(img: Image.Image, box_size: int) -> tuple[Image.Image, int, int]:
    """Fit any square or non-square cutout base sticker inside (box_size, box_size) preserving aspect ratio."""
    transposed = ImageOps.exif_transpose(img)
    rgba = transposed.convert("RGBA")
    w, h = rgba.size
    if w == box_size and h == box_size:
        return rgba, 0, 0
    scale = min(box_size / max(w, 1), box_size / max(h, 1))
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    resized = rgba.resize((nw, nh), Image.Resampling.LANCZOS)
    return resized, (box_size - nw) // 2, (box_size - nh) // 2


def _fit_fullbleed_image(img: Image.Image, max_side: int = 320, max_aspect: float = FULLBLEED_MAX_ASPECT) -> Image.Image:
    """Scale an opaque fullbleed image proportionally to max(w, h) = max_side with zero transparent borders.

    If aspect ratio exceeds max_aspect (2.2:1), gently center-crop to max_aspect so captions have room.
    """
    transposed = ImageOps.exif_transpose(img)
    rgba = transposed.convert("RGBA")
    w, h = rgba.size
    if w <= 0 or h <= 0:
        return Image.new("RGBA", (max_side, max_side), (255, 255, 255, 255))

    if w / h > max_aspect:
        new_w = max(1, int(round(h * max_aspect)))
        left = (w - new_w) // 2
        rgba = rgba.crop((left, 0, left + new_w, h))
        w, h = rgba.size
    elif h / w > max_aspect:
        new_h = max(1, int(round(w * max_aspect)))
        top = (h - new_h) // 2
        rgba = rgba.crop((0, top, w, top + new_h))
        w, h = rgba.size

    if w >= h:
        nw = max_side
        nh = max(1, int(round(h * max_side / w)))
    else:
        nh = max_side
        nw = max(1, int(round(w * max_side / h)))

    if (w, h) == (nw, nh):
        return rgba
    return rgba.resize((nw, nh), Image.Resampling.LANCZOS)


def _fallback_layout() -> dict:
    return {
        "canvasMode": "cutout",
        "defaultSlot": "top",
        "slots": {
            "top": _get_slot_preset("top", "cutout"),
            "bottom": _get_slot_preset("bottom", "cutout"),
        },
    }


def _coerce_template_layout(entry: dict | None, defaults: dict, canvas_cfg: dict) -> dict:
    """Normalize a templates.json sticker entry (either multi-slot or legacy flat format)."""
    if not isinstance(entry, dict) or not entry:
        return _fallback_layout()

    if isinstance(entry.get("slots"), dict) and entry["slots"]:
        mode = entry.get("canvasMode")
        if mode not in ("cutout", "fullbleed"):
            mode = "cutout"
        normalized = normalize_layout(entry)
        base_layout = dict(normalized) if isinstance(normalized, dict) else {}
        # Preserve extra styling fields from templates.json (e.g. strokeColor, strokeWidth, lineSpacing)
        merged = {**entry, **base_layout}
        merged["canvasMode"] = mode
        if not isinstance(merged.get("slots"), dict) or not merged["slots"]:
            merged["slots"] = _fallback_layout()["slots"]
        if merged.get("defaultSlot") not in merged["slots"]:
            merged["defaultSlot"] = next(iter(merged["slots"]))
        return merged

    # Legacy flat template entry -> wrap as single primary slot
    mode = entry.get("canvasMode") if entry.get("canvasMode") in ("cutout", "fullbleed") else "cutout"
    y_val = float(entry.get("y", defaults["y"]))
    slot_name = "bottom" if y_val >= 200 else "top"
    slot_cfg = {
        **_get_slot_preset(slot_name, mode),
        "x": float(entry.get("x", defaults["x"])),
        "y": y_val,
        "rotate": float(entry.get("rotate", defaults["rotate"])),
        "fontSize": float(entry.get("fontSize", defaults["fontSize"])),
        "curve": float(entry.get("curve", defaults["curve"])),
        "align": str(entry.get("align", defaults["align"])),
        "imageSize": int(entry.get("imageSize", canvas_cfg["imageSize"])),
        "imageX": int(entry.get("imageX", canvas_cfg["imageX"])),
        "imageY": int(entry.get("imageY", canvas_cfg["imageY"])),
        "preferLines": [1, 2, 3],
    }
    out = {
        "canvasMode": mode,
        "defaultSlot": slot_name,
        "slots": {slot_name: slot_cfg},
    }
    for k in ("color", "strokeColor", "strokeWidth", "outerStrokeColor", "outerStrokeWidth", "lineSpacing"):
        if k in entry:
            out[k] = entry[k]
    return out


def _resolve_layout(db, resolved_base: str, tpl: dict) -> dict:
    """Resolve layout priority: 1) custom DB layout, 2) built-in templates.json, 3) fallback defaults."""
    if resolved_base not in BUILTIN:
        custom_layout = get_layout(db, resolved_base)
        normalized = normalize_layout(custom_layout) if custom_layout is not None else None
        if isinstance(normalized, dict) and isinstance(normalized.get("slots"), dict) and normalized["slots"]:
            return normalized
        return _fallback_layout()

    entry = tpl["stickers"].get(resolved_base)
    if isinstance(entry, dict) and entry:
        return _coerce_template_layout(entry, tpl["defaults"], tpl["canvas"])
    return _fallback_layout()


def _select_slot(layout: dict, requested_slot: str | None, line_count: int) -> tuple[str, dict]:
    canvas_mode = layout.get("canvasMode")
    if canvas_mode not in ("cutout", "fullbleed"):
        canvas_mode = "cutout"
    layout_slots = layout.get("slots") if isinstance(layout.get("slots"), dict) else {}

    if requested_slot is not None:
        if requested_slot not in VALID_SLOT_NAMES:
            raise ValueError(f"不支持的槽位：{requested_slot}，可选值：{', '.join(VALID_SLOT_NAMES)}")
        preset = _get_slot_preset(requested_slot, canvas_mode)
        override = layout_slots.get(requested_slot)
        if isinstance(override, dict):
            return requested_slot, {**preset, **override}
        return requested_slot, preset

    # Auto-select based on defaultSlot and preferLines
    default_slot = layout.get("defaultSlot")
    selected: str | None = None

    if isinstance(default_slot, str) and isinstance(layout_slots.get(default_slot), dict):
        pref = layout_slots[default_slot].get("preferLines")
        if isinstance(pref, (list, tuple)) and line_count in pref:
            selected = default_slot

    if selected is None:
        for sname, scfg in layout_slots.items():
            if isinstance(scfg, dict):
                pref = scfg.get("preferLines")
                if isinstance(pref, (list, tuple)) and line_count in pref:
                    selected = sname
                    break

    if selected is None:
        if isinstance(default_slot, str) and default_slot in layout_slots:
            selected = default_slot
        elif layout_slots:
            selected = next(iter(layout_slots))
        else:
            selected = "top"

    preset = _get_slot_preset(selected, canvas_mode)
    scfg = layout_slots.get(selected)
    if isinstance(scfg, dict):
        return selected, {**preset, **scfg}
    return selected, preset


def compose_sticker(
    db,
    base: str,
    text: str,
    slot: str | None = None,
    position: str | None = None,
    color: str | None = None,
    rotate: float | None = None,
    font_size: int | None = None,
    curve: float | None = None,
    save_as: str | None = None,
) -> dict:
    if Image is None:
        raise RuntimeError(
            "动态嵌字需要 Pillow 支持，但当前 Python 环境未安装 Pillow。"
            "请运行 `uv venv .venv && uv pip install --python .venv/bin/python3 pillow fonttools`"
            "（或 `python3 -m pip install pillow fonttools`）安装插件依赖。"
        )

    resolved_base, raw_bytes, builtin_path, base_sha = _load_base_sticker(db, base)
    chain, font_fp = _load_font_chain()
    norm_text = _clean_text(text, chain=chain)

    # Validate explicit slot / legacy position override
    req_slot: str | None = None
    raw_slot = slot if (slot is not None and str(slot).strip()) else position
    if raw_slot is not None and str(raw_slot).strip():
        cand = str(raw_slot).strip().casefold()
        if cand != "preset":
            if cand not in VALID_SLOT_NAMES:
                raise ValueError(f"不支持的位置槽位：{raw_slot}，可选值：{', '.join(VALID_POSITIONS)}")
            req_slot = cand

    if rotate is not None:
        rotate = float(rotate)
        if not math.isfinite(rotate) or abs(rotate) > 180.0:
            raise ValueError("rotate 需为 -180 到 180 之间的数值")
    if font_size is not None:
        font_size = int(font_size)
        if not 14 <= font_size <= 96:
            raise ValueError("font_size 需在 14 到 96 之间")
    if curve is not None:
        curve = float(curve)
        if not math.isfinite(curve) or abs(curve) > 0.5:
            raise ValueError("curve 需在 -0.5 到 0.5 之间")

    lines = _wrap_text(norm_text)
    tpl = _load_templates()
    canvas_cfg = tpl["canvas"]
    defaults = tpl["defaults"]

    layout = _resolve_layout(db, resolved_base, tpl)
    canvas_mode = layout.get("canvasMode")
    if canvas_mode not in ("cutout", "fullbleed"):
        canvas_mode = "cutout"
    selected_slot, slot_cfg = _select_slot(layout, req_slot, len(lines))

    # Merge style layers: defaults -> layout top-level -> selected slot
    style = dict(defaults)
    for k in (
        "color",
        "strokeColor",
        "strokeWidth",
        "outerStrokeColor",
        "outerStrokeWidth",
        "lineSpacing",
        "fontSize",
        "align",
        "imageSize",
        "imageX",
        "imageY",
    ):
        if k in layout and layout[k] is not None:
            style[k] = layout[k]

    # If layout customized color without explicit outerStrokeColor, clear default outer so it derives cleanly
    if layout.get("color") and not layout.get("outerStrokeColor"):
        style["outerStrokeColor"] = None

    for k in (
        "x",
        "y",
        "rotate",
        "curve",
        "fontSize",
        "align",
        "imageSize",
        "imageX",
        "imageY",
        "color",
        "strokeColor",
        "strokeWidth",
        "outerStrokeColor",
        "outerStrokeWidth",
        "lineSpacing",
    ):
        if k in slot_cfg and slot_cfg[k] is not None:
            style[k] = slot_cfg[k]

    if slot_cfg.get("color") and not slot_cfg.get("outerStrokeColor"):
        style["outerStrokeColor"] = None

    ref_w = int(canvas_cfg["width"])
    ref_h = int(canvas_cfg["height"])
    image_size = int(style.get("imageSize", canvas_cfg["imageSize"]))
    image_x = int(style.get("imageX", canvas_cfg["imageX"]))
    image_y = int(style.get("imageY", canvas_cfg["imageY"]))

    slot_x = float(style["x"])
    slot_y = float(style["y"])
    eff_rotate = float(style["rotate"]) if rotate is None else rotate
    eff_curve = float(style["curve"]) if curve is None else curve
    align = str(style.get("align", "center"))

    fill_hex, outer_hex = _resolve_color(color, str(style["color"]), style.get("outerStrokeColor"))
    stroke_hex = _rgb_to_hex(_parse_hex_rgb(str(style["strokeColor"])))

    ref_font_size = float(style["fontSize"])
    eff_font_size = float(font_size) if font_size is not None else ref_font_size
    explicit_font_size = font_size is not None

    base_sw = float(style["strokeWidth"])
    base_ow = float(style["outerStrokeWidth"])
    line_spacing = float(style["lineSpacing"])

    resolved_params = {
        "canvas": [ref_w, ref_h, image_size, image_x, image_y],
        "x": round(slot_x, 2),
        "y": round(slot_y, 2),
        "rotate": round(eff_rotate, 2),
        "curve": round(eff_curve, 4),
        "fontSize": round(eff_font_size, 2),
        "explicitFontSize": explicit_font_size,
        "refFontSize": round(ref_font_size, 2),
        "color": fill_hex,
        "strokeColor": stroke_hex,
        "strokeWidth": round(base_sw, 2),
        "outerStrokeColor": outer_hex,
        "outerStrokeWidth": round(base_ow, 2),
        "align": align,
        "lineSpacing": round(line_spacing, 3),
    }

    digest_payload = json.dumps(
        {
            "v": RENDERER_VERSION,
            "base_sha": base_sha,
            "text": norm_text,
            "canvas_mode": canvas_mode,
            "slot": selected_slot,
            "params": resolved_params,
            "fonts": font_fp,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    digest = hashlib.sha256(digest_payload).hexdigest()
    out_dir = generated_dir()
    out_path = out_dir / f"{digest[:16]}.png"

    cached = out_path.is_file() and out_path.stat().st_size > 0
    png_bytes: bytes | None = None

    # Pre-validate save_as BEFORE rendering or writing files, without holding a SQLite write lock
    saved_name = None
    existing_bytes: bytes | None = None
    if save_as is not None and str(save_as).strip():
        saved_name = validate_save_name(db, str(save_as), check_conflict=False)
        existing = db.execute("SELECT image FROM stickers WHERE name=?", (saved_name,)).fetchone()
        if existing is not None:
            existing_bytes = existing["image"]
            if cached:
                png_bytes = out_path.read_bytes()
                if existing_bytes != png_bytes:
                    raise ValueError("已存在同名的其他图片，请换个名字")

    if cached:
        touch_cache_file(out_path)
    else:
        if raw_bytes is not None:
            src_img = Image.open(io.BytesIO(raw_bytes))
        else:
            src_img = Image.open(builtin_path)

        with src_img:
            if canvas_mode == "fullbleed":
                max_side = max(ref_w, ref_h)
                canvas = _fit_fullbleed_image(src_img, max_side=max_side, max_aspect=FULLBLEED_MAX_ASPECT)
                canvas_w, canvas_h = canvas.size
                x = slot_x * (canvas_w / 320.0)
                y = slot_y * (canvas_h / 320.0)
                safe_margin = max(4, min(6, min(canvas_w, canvas_h) // 24))
                max_w_1x = float(canvas_w - 2 * safe_margin)
                if len(lines) <= 2 and selected_slot != "center":
                    max_h_1x = float(canvas_h) * (0.42 if len(lines) == 2 else 0.34)
                else:
                    max_h_1x = float(canvas_h - 2 * safe_margin) * 0.56
            else:
                canvas_w, canvas_h = ref_w, ref_h
                canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
                fitted, dx, dy = _fit_base_image(src_img, image_size)
                base_layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
                base_layer.paste(fitted, (image_x + dx, image_y + dy))
                canvas = Image.alpha_composite(canvas, base_layer)
                x = slot_x * (canvas_w / 320.0)
                y = slot_y * (canvas_h / 320.0)
                safe_margin = 6
                max_w_1x = float(canvas_w - 2 * safe_margin)
                if len(lines) <= 2 and selected_slot != "center":
                    max_h_1x = float(canvas_h) * (0.39 if len(lines) == 2 else 0.32)
                else:
                    max_h_1x = float(canvas_h - 2 * safe_margin) * 0.56

        target_fs = eff_font_size
        if not explicit_font_size:
            if len(lines) == 2:
                target_fs = max(22.0, eff_font_size * 0.84)
            elif len(lines) >= 3:
                target_fs = max(18.0, eff_font_size * 0.70)
            if canvas_mode == "fullbleed":
                dim_ratio = min(canvas_w, canvas_h) / 320.0
                if dim_ratio < 0.85:
                    target_fs = max(16.0, target_fs * max(0.70, dim_ratio))

        text_patch, (vx0, vy0, vx1, vy1) = _render_text_patch(
            lines=lines,
            chain=chain,
            target_font_size=target_fs,
            ref_font_size=ref_font_size,
            base_sw=base_sw,
            base_ow=base_ow,
            curve=eff_curve,
            rotate_deg=eff_rotate,
            line_spacing=line_spacing,
            fill_rgb=_parse_hex_rgb(fill_hex),
            stroke_rgb=_parse_hex_rgb(stroke_hex),
            outer_rgb=_parse_hex_rgb(outer_hex),
            max_w_1x=max_w_1x,
            max_h_1x=max_h_1x,
        )

        vis_w = vx1 - vx0
        vis_h = vy1 - vy0
        if align == "left":
            dest_vx0 = int(round(x))
        elif align == "right":
            dest_vx0 = int(round(x - vis_w))
        else:
            dest_vx0 = int(round(x - vis_w * 0.5))
        dest_vy0 = int(round(y - vis_h * 0.5))

        dest_vx0 = max(safe_margin, min(canvas_w - safe_margin - vis_w, dest_vx0))
        dest_vy0 = max(safe_margin, min(canvas_h - safe_margin - vis_h, dest_vy0))

        paste_x = dest_vx0 - vx0
        paste_y = dest_vy0 - vy0

        text_layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        sx0 = max(0, -paste_x)
        sy0 = max(0, -paste_y)
        sx1 = min(text_patch.width, canvas_w - paste_x)
        sy1 = min(text_patch.height, canvas_h - paste_y)
        if sx1 > sx0 and sy1 > sy0:
            text_layer.paste(text_patch.crop((sx0, sy0, sx1, sy1)), (paste_x + sx0, paste_y + sy0))
        canvas = Image.alpha_composite(canvas, text_layer)

        buf = io.BytesIO()
        canvas.save(buf, format="PNG", compress_level=6)
        png_bytes = buf.getvalue()
        if existing_bytes is not None and existing_bytes != png_bytes:
            raise ValueError("已存在同名的其他图片，请换个名字")
        atomic_write(out_path, png_bytes, immutable=True)
        prune_generated_cache(out_path.parent)

    if saved_name is not None:
        if png_bytes is None:
            png_bytes = out_path.read_bytes()
        keywords_text = f"{resolved_base} {norm_text.replace(chr(10), ' ')}"
        with transaction(db):
            save(db, saved_name, "现场造梗", keywords_text, png_bytes)

    uri = out_path.as_uri()
    return {
        "base": resolved_base,
        "text": norm_text,
        "slot": selected_slot,
        "canvas_mode": canvas_mode,
        "cached": cached,
        "saved_as": saved_name,
        "original": uri,
        "reply": f"![agy-meme · 表情]({uri})",
    }


make_sticker = compose_sticker
