from __future__ import annotations

import base64
import colorsys
import contextlib
import hashlib
import io
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets/sticker"
CLAUDE_ASSETS = ROOT / "assets/claude"

BUILTIN_PACK_HAKIMI = "内置 · 哈基米"
BUILTIN_PACK_CLAUDE = "内置 · Claude"
UNCLASSIFIED_PACK = "未分类图包"
GITHUB_LATEST_RELEASE_URL = "https://api.github.com/repos/Aster-Sirius-gemigemi/agy-meme/releases/latest"
UPDATE_CHECK_TTL_SEC = 24 * 3600


def _load_claude_builtin() -> list[dict]:
    manifest = CLAUDE_ASSETS / "manifest.json"
    if not manifest.is_file():
        return []
    try:
        items = json.loads(manifest.read_text("utf-8"))
        out = []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and it.get("name") and it.get("file"):
                    out.append(
                        dict(
                            name=str(it["name"]),
                            filename=str(it["file"]),
                            emoji=str(it.get("emoji") or ""),
                            category=str(it.get("category") or "日常"),
                            keywords=str(it.get("keywords") or ""),
                            pack=BUILTIN_PACK_CLAUDE,
                        )
                    )
        return out
    except Exception:
        return []


CLAUDE_BASE: list[dict] = _load_claude_builtin()
CLAUDE_BUILTIN: dict[str, dict] = {s["name"]: s for s in CLAUDE_BASE}

MAX_IMAGE = 16 * 1024 * 1024
MAX_IMAGE_NO_PREVIEW = 8 * 1024 * 1024
MAX_PACK = 256 * 1024 * 1024
MAX_PACK_STICKERS = 2048
MAX_PACK_MANIFEST = 8 * 1024 * 1024
MAX_PACK_PREVIEW = 256 * 1024
MAX_PREVIEW_BYTES = 15 * 1024
GENERATED_MAX_FILES = 1500
GENERATED_MAX_BYTES = 120 * 1024 * 1024

VALID_SLOT_NAMES = (
    "top",
    "top-left",
    "top-right",
    "bottom",
    "bottom-left",
    "bottom-right",
    "center",
)
VALID_CANVAS_MODES = ("cutout", "fullbleed")
VALID_ALIGNS = ("left", "center", "right")

TOKEN_BRACKET_RE = re.compile(r"^\[表情[:：]\s*(.+?)\s*\]$")
NAME_RE = re.compile(r"[^:\[\]\s\x00-\x1f]{1,40}")
_HEX_COLOR_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_KW_SPLIT_RE = re.compile(r"[、,，/|\s;；]+")

_COLOR_PRESETS: dict[str, tuple[str, str]] = {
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

SLOT_PRESETS: dict[str, dict[str, dict]] = {
    "cutout": {
        "top": {
            "x": 160,
            "y": 50,
            "rotate": -6.0,
            "fontSize": 46,
            "curve": 0.14,
            "align": "center",
            "imageX": 32,
            "imageY": 58,
            "imageSize": 256,
            "preferLines": [1],
        },
        "top-left": {
            "x": 108,
            "y": 54,
            "rotate": -12.0,
            "fontSize": 44,
            "curve": 0.12,
            "align": "center",
            "imageX": 42,
            "imageY": 58,
            "imageSize": 252,
            "preferLines": [1],
        },
        "top-right": {
            "x": 212,
            "y": 54,
            "rotate": 12.0,
            "fontSize": 44,
            "curve": 0.12,
            "align": "center",
            "imageX": 22,
            "imageY": 58,
            "imageSize": 252,
            "preferLines": [1],
        },
        "bottom": {
            "x": 160,
            "y": 266,
            "rotate": 0.0,
            "fontSize": 44,
            "curve": -0.10,
            "align": "center",
            "imageX": 32,
            "imageY": 14,
            "imageSize": 252,
            "preferLines": [2],
        },
        "bottom-left": {
            "x": 110,
            "y": 262,
            "rotate": -8.0,
            "fontSize": 42,
            "curve": 0.06,
            "align": "center",
            "imageX": 42,
            "imageY": 16,
            "imageSize": 250,
            "preferLines": [1, 2],
        },
        "bottom-right": {
            "x": 210,
            "y": 262,
            "rotate": 8.0,
            "fontSize": 42,
            "curve": 0.06,
            "align": "center",
            "imageX": 22,
            "imageY": 16,
            "imageSize": 250,
            "preferLines": [1, 2],
        },
        "center": {
            "x": 160,
            "y": 160,
            "rotate": -8.0,
            "fontSize": 46,
            "curve": 0.10,
            "align": "center",
            "imageX": 32,
            "imageY": 32,
            "imageSize": 256,
            "preferLines": [1, 2],
        },
    },
    "fullbleed": {
        "top": {
            "x": 160,
            "y": 44,
            "rotate": 0.0,
            "fontSize": 44,
            "curve": 0.04,
            "align": "center",
            "imageX": 0,
            "imageY": 0,
            "imageSize": 320,
            "preferLines": [1],
        },
        "top-left": {
            "x": 106,
            "y": 46,
            "rotate": -5.0,
            "fontSize": 42,
            "curve": 0.04,
            "align": "center",
            "imageX": 0,
            "imageY": 0,
            "imageSize": 320,
            "preferLines": [1],
        },
        "top-right": {
            "x": 214,
            "y": 46,
            "rotate": 5.0,
            "fontSize": 42,
            "curve": 0.04,
            "align": "center",
            "imageX": 0,
            "imageY": 0,
            "imageSize": 320,
            "preferLines": [1],
        },
        "bottom": {
            "x": 160,
            "y": 274,
            "rotate": 0.0,
            "fontSize": 44,
            "curve": -0.04,
            "align": "center",
            "imageX": 0,
            "imageY": 0,
            "imageSize": 320,
            "preferLines": [2],
        },
        "bottom-left": {
            "x": 106,
            "y": 272,
            "rotate": -4.0,
            "fontSize": 42,
            "curve": 0.0,
            "align": "center",
            "imageX": 0,
            "imageY": 0,
            "imageSize": 320,
            "preferLines": [1, 2],
        },
        "bottom-right": {
            "x": 214,
            "y": 272,
            "rotate": 4.0,
            "fontSize": 42,
            "curve": 0.0,
            "align": "center",
            "imageX": 0,
            "imageY": 0,
            "imageSize": 320,
            "preferLines": [1, 2],
        },
        "center": {
            "x": 160,
            "y": 160,
            "rotate": -4.0,
            "fontSize": 46,
            "curve": 0.05,
            "align": "center",
            "imageX": 0,
            "imageY": 0,
            "imageSize": 320,
            "preferLines": [1, 2],
        },
    },
}

_POPULAR_FALLBACK_NAMES = ("元气招手", "礼貌微笑", "闭眼大笑", "深度思考", "举手敬礼")


def resolve_data_dir() -> Path:
    env_dir = os.getenv("PLUGIN_DATA")
    if env_dir and env_dir.strip():
        return Path(env_dir.strip()).expanduser().resolve()
    home = Path.home()
    if (home / ".gemini" / "antigravity").is_dir():
        return (home / ".gemini" / "antigravity" / "plugin_data" / "agy-meme").resolve()
    return (home / ".gemini" / "config" / "agy-meme-data").resolve()


DATA = resolve_data_dir()
_INITIAL_DATA = DATA

BASE = json.loads((ASSETS / "stickers_index.json").read_text("utf-8"))
BUILTIN = {row["name"]: row for row in BASE}


def data_dir() -> Path:
    if DATA != _INITIAL_DATA:
        return Path(DATA)
    return resolve_data_dir()


def generated_dir() -> Path:
    return data_dir() / "generated"


def _copy_slot_preset(canvas_mode: str, slot_name: str) -> dict:
    mode = canvas_mode if canvas_mode in SLOT_PRESETS else "cutout"
    name = slot_name if slot_name in SLOT_PRESETS[mode] else "top"
    preset = dict(SLOT_PRESETS[mode][name])
    preset["preferLines"] = list(preset["preferLines"])
    return preset


def _parse_hex_rgb(hex_str: str) -> tuple[int, int, int]:
    m = _HEX_COLOR_RE.match(hex_str.strip())
    if not m:
        raise ValueError(f"无效颜色值：{hex_str}")
    digits = m.group(1)
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    return (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(round(rgb[0])))),
        max(0, min(255, int(round(rgb[1])))),
        max(0, min(255, int(round(rgb[2])))),
    )


def _derive_outer_stroke(fill_hex: str) -> str:
    r, g, b = _parse_hex_rgb(fill_hex)
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    out_v = max(0.14, min(0.32, v * 0.35))
    out_s = min(0.92, max(s * 0.95, 0.38 if s > 0.08 else s))
    or_, og_, ob_ = colorsys.hsv_to_rgb(h, out_s, out_v)
    return _rgb_to_hex((or_ * 255.0, og_ * 255.0, ob_ * 255.0))


def _resolve_color_pair(raw: str) -> tuple[str, str]:
    text = str(raw).strip()
    if not text:
        raise ValueError("颜色值不能为空")
    preset = _COLOR_PRESETS.get(text.casefold())
    if preset is not None:
        return preset
    if _HEX_COLOR_RE.match(text):
        fill_hex = _rgb_to_hex(_parse_hex_rgb(text))
        return fill_hex, _derive_outer_stroke(fill_hex)
    raise ValueError(f"无效颜色值：{raw}，请使用 #RRGGBB 或常用颜色名")


def _try_normalize_hex(raw) -> str | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    preset = _COLOR_PRESETS.get(text.casefold())
    if preset is not None:
        return preset[0]
    if _HEX_COLOR_RE.match(text):
        return _rgb_to_hex(_parse_hex_rgb(text))
    return None


def _parse_slot_names(raw) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        items = [part.strip() for part in re.split(r"[,，\s]+", raw.strip()) if part.strip()]
    elif isinstance(raw, (list, tuple)):
        items = [str(part).strip() for part in raw if str(part).strip()]
    else:
        raise ValueError("slots 需为槽位名称列表")
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        key = item.casefold()
        if key not in VALID_SLOT_NAMES:
            raise ValueError(
                f"不支持的槽位名：{item}，可选：{', '.join(VALID_SLOT_NAMES)}"
            )
        if key not in seen:
            seen.add(key)
            result.append(key)
    return result


def _assign_default_prefer_lines(slots: dict[str, dict], default_slot: str) -> None:
    names = list(slots.keys())
    if not names:
        return
    if len(names) == 1:
        slots[names[0]]["preferLines"] = [1, 2]
        return
    primary = default_slot if default_slot in slots else names[0]
    slots[primary]["preferLines"] = [1]
    secondary_assigned = False
    for sn in names:
        if sn == primary:
            continue
        if not secondary_assigned:
            slots[sn]["preferLines"] = [2]
            secondary_assigned = True


def _normalize_slot_entry(canvas_mode: str, slot_name: str, raw: dict) -> dict:
    base = _copy_slot_preset(canvas_mode, slot_name)

    def _num(key: str, lo: float, hi: float, as_int: bool = False):
        val = raw.get(key)
        if val is None or isinstance(val, bool):
            return base[key]
        try:
            fval = float(val)
        except (TypeError, ValueError):
            return base[key]
        if not math.isfinite(fval):
            return base[key]
        fval = max(lo, min(hi, fval))
        return int(round(fval)) if as_int else round(fval, 4)

    align = str(raw.get("align") or base["align"]).strip().casefold()
    if align not in VALID_ALIGNS:
        align = base["align"]

    raw_pref = raw.get("preferLines")
    prefer_lines: list[int] = []
    if isinstance(raw_pref, (list, tuple)):
        for item in raw_pref:
            if isinstance(item, bool):
                continue
            try:
                ival = int(item)
            except (TypeError, ValueError):
                continue
            if 1 <= ival <= 3 and ival not in prefer_lines:
                prefer_lines.append(ival)
    if not prefer_lines:
        prefer_lines = list(base["preferLines"])

    image_size = _num("imageSize", 64, 320, as_int=True)
    max_img_pos = max(0, 320 - image_size)
    image_x = _num("imageX", 0, max_img_pos, as_int=True)
    image_y = _num("imageY", 0, max_img_pos, as_int=True)

    return {
        "x": _num("x", 0, 320),
        "y": _num("y", 0, 320),
        "rotate": _num("rotate", -180, 180),
        "fontSize": _num("fontSize", 14, 96),
        "curve": _num("curve", -0.5, 0.5),
        "align": align,
        "imageX": image_x,
        "imageY": image_y,
        "imageSize": image_size,
        "preferLines": prefer_lines,
    }


def _default_fallback_layout(
    canvas_mode: str = "cutout",
    color: str = "#7B4DFF",
    outer_stroke_color: str = "#2D1B4E",
    preferred_slots: list[str] | None = None,
) -> dict:
    mode = canvas_mode if canvas_mode in VALID_CANVAS_MODES else "cutout"
    slot_names = preferred_slots if preferred_slots else ["top", "bottom"]
    slots = {sn: _copy_slot_preset(mode, sn) for sn in slot_names}
    default_slot = slot_names[0]
    _assign_default_prefer_lines(slots, default_slot)
    return {
        "canvasMode": mode,
        "defaultSlot": default_slot,
        "color": color,
        "outerStrokeColor": outer_stroke_color,
        "slots": slots,
    }


def normalize_layout(raw) -> dict | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        try:
            doc = json.loads(text)
        except Exception:
            return None
    elif isinstance(raw, dict):
        doc = raw
    else:
        return None

    if not isinstance(doc, dict) or not doc:
        return None

    raw_mode = str(doc.get("canvasMode") or "cutout").strip().casefold()
    canvas_mode = raw_mode if raw_mode in VALID_CANVAS_MODES else "cutout"

    color = _try_normalize_hex(doc.get("color")) or "#7B4DFF"
    outer_stroke = _try_normalize_hex(doc.get("outerStrokeColor")) or _derive_outer_stroke(color)

    raw_slots = doc.get("slots")
    if isinstance(raw_slots, dict):
        normalized_slots: dict[str, dict] = {}
        for k, v in raw_slots.items():
            if not isinstance(k, str) or not isinstance(v, dict):
                continue
            sn = k.strip().casefold()
            if sn not in VALID_SLOT_NAMES:
                continue
            normalized_slots[sn] = _normalize_slot_entry(canvas_mode, sn, v)
        if not normalized_slots:
            return None
        raw_default = str(doc.get("defaultSlot") or "").strip().casefold()
        default_slot = raw_default if raw_default in normalized_slots else next(iter(normalized_slots))
        return {
            "canvasMode": canvas_mode,
            "defaultSlot": default_slot,
            "color": color,
            "outerStrokeColor": outer_stroke,
            "slots": normalized_slots,
        }

    # Legacy flat layout dict support
    recognized_flat_keys = {
        "x",
        "y",
        "rotate",
        "fontSize",
        "curve",
        "align",
        "color",
        "outerStrokeColor",
        "imageX",
        "imageY",
        "imageSize",
        "canvasMode",
        "defaultSlot",
        "preferLines",
    }
    if not any(k in doc for k in recognized_flat_keys):
        return None

    raw_default = str(doc.get("defaultSlot") or "").strip().casefold()
    if raw_default in VALID_SLOT_NAMES:
        slot_name = raw_default
    else:
        y_val = doc.get("y")
        try:
            slot_name = "bottom" if y_val is not None and float(y_val) >= 190.0 else "top"
        except (TypeError, ValueError):
            slot_name = "top"

    slot_data = _normalize_slot_entry(canvas_mode, slot_name, doc)
    if "preferLines" not in doc:
        slot_data["preferLines"] = [1, 2]

    return {
        "canvasMode": canvas_mode,
        "defaultSlot": slot_name,
        "color": color,
        "outerStrokeColor": outer_stroke,
        "slots": {slot_name: slot_data},
    }


def _pick_vivid_color_from_hue(hue: float | None, brightness_bias: str = "mid") -> tuple[str, str]:
    if hue is None:
        if brightness_bias == "dark":
            fill_hex = "#FF9F1C"
        elif brightness_bias == "bright":
            fill_hex = "#6D3BFF"
        else:
            fill_hex = "#7B4DFF"
        return fill_hex, _derive_outer_stroke(fill_hex)

    # Shift to a split-complementary / high-contrast vivid hue
    shifted_h = (hue + 0.42) % 1.0
    if brightness_bias == "dark":
        sat, val = 0.80, 0.96
    elif brightness_bias == "bright":
        sat, val = 0.85, 0.78
    else:
        sat, val = 0.80, 0.90

    # Slightly deepen yellow-green band so white inner stroke + fill keep crisp readability
    if 0.13 <= shifted_h <= 0.24:
        sat = min(0.92, sat + 0.08)
        val = min(val, 0.84)

    r, g, b = colorsys.hsv_to_rgb(shifted_h, sat, val)
    fill_hex = _rgb_to_hex((r * 255.0, g * 255.0, b * 255.0))
    return fill_hex, _derive_outer_stroke(fill_hex)


def detect_initial_layout(
    image_bytes: bytes,
    preferred_slots: list[str] | None = None,
    color: str | None = None,
    canvas_mode: str | None = None,
) -> dict:
    forced_mode: str | None = None
    if canvas_mode is not None and str(canvas_mode).strip():
        cm = str(canvas_mode).strip().casefold()
        if cm not in VALID_CANVAS_MODES:
            raise ValueError(
                f"不支持的画布模式：{canvas_mode}，可选：{', '.join(VALID_CANVAS_MODES)}"
            )
        forced_mode = cm

    forced_slots = _parse_slot_names(preferred_slots)
    forced_color = (
        _resolve_color_pair(color) if color is not None and str(color).strip() else None
    )

    try:
        from PIL import Image, ImageOps
    except ImportError:
        fill_hex, outer_hex = forced_color or ("#7B4DFF", "#2D1B4E")
        return _default_fallback_layout(
            canvas_mode=forced_mode or "cutout",
            color=fill_hex,
            outer_stroke_color=outer_hex,
            preferred_slots=forced_slots or None,
        )

    try:
        with Image.open(io.BytesIO(image_bytes)) as im:
            im = ImageOps.exif_transpose(im)
            small = im.convert("RGBA").resize((64, 64), Image.Resampling.BILINEAR)
            raw = small.tobytes()
    except Exception:
        fill_hex, outer_hex = forced_color or ("#7B4DFF", "#2D1B4E")
        return _default_fallback_layout(
            canvas_mode=forced_mode or "cutout",
            color=fill_hex,
            outer_stroke_color=outer_hex,
            preferred_slots=forced_slots or None,
        )

    # 1. Inspect 4x4 corner patches alpha mean to detect cutout vs fullbleed
    corner_alpha_sum = 0
    for cy0 in (0, 60):
        for cx0 in (0, 60):
            for y in range(cy0, cy0 + 4):
                row_off = y * 64 * 4
                for x in range(cx0, cx0 + 4):
                    corner_alpha_sum += raw[row_off + x * 4 + 3]
    corner_alpha_mean = corner_alpha_sum / 64.0
    detected_mode = "cutout" if corner_alpha_mean < 200.0 else "fullbleed"
    mode = forced_mode or detected_mode

    detected_slots: dict[str, dict] = {}
    default_slot = "top"
    fill_hex, outer_hex = ("#7B4DFF", "#2D1B4E")

    if mode == "cutout":
        sum_w = 0.0
        sum_x = 0.0
        sum_y = 0.0
        min_x, min_y = 63, 63
        max_x, max_y = 0, 0
        hue_cos = 0.0
        hue_sin = 0.0
        hue_weight = 0.0

        for y in range(64):
            row_off = y * 64 * 4
            for x in range(64):
                off = row_off + x * 4
                a = raw[off + 3]
                if a < 32:
                    continue
                w = a / 255.0
                sum_w += w
                sum_x += x * w
                sum_y += y * w
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
                if a >= 64:
                    r = raw[off] / 255.0
                    g = raw[off + 1] / 255.0
                    b = raw[off + 2] / 255.0
                    h, s, v = colorsys.rgb_to_hsv(r, g, b)
                    if s >= 0.20 and 0.15 <= v <= 0.95:
                        hw = s * w
                        angle = h * 2.0 * math.pi
                        hue_cos += math.cos(angle) * hw
                        hue_sin += math.sin(angle) * hw
                        hue_weight += hw

        if sum_w > 0.0:
            cx = (sum_x / sum_w) / 63.0
            cy = (sum_y / sum_w) / 63.0
            top_margin = min_y / 64.0
            bottom_margin = (63 - max_y) / 64.0
        else:
            cx, cy = 0.5, 0.5
            top_margin, bottom_margin = 0.15, 0.15

        if cx > 0.56:
            if cy < 0.42 and bottom_margin > top_margin + 0.08:
                primary_slot, secondary_slot = "bottom-left", "top"
            else:
                primary_slot, secondary_slot = "top-left", "bottom"
        elif cx < 0.44:
            if cy < 0.42 and bottom_margin > top_margin + 0.08:
                primary_slot, secondary_slot = "bottom-right", "top"
            else:
                primary_slot, secondary_slot = "top-right", "bottom"
        else:
            if cy < 0.42 or bottom_margin > top_margin + 0.12:
                primary_slot, secondary_slot = "bottom", "top"
            else:
                primary_slot, secondary_slot = "top", "bottom"

        # Counter-shift imageX / imageY safely within canvas bounds
        h_shift = int(round((0.5 - cx) * 18.0))
        for idx, sn in enumerate((primary_slot, secondary_slot)):
            slot_cfg = _copy_slot_preset("cutout", sn)
            img_size = int(slot_cfg["imageSize"])
            max_pos = 320 - img_size
            ix = int(slot_cfg["imageX"])
            iy = int(slot_cfg["imageY"])

            if "left" in sn:
                ix = max(24, min(max_pos, ix + max(0, h_shift // 2) + 4))
            elif "right" in sn:
                ix = max(0, min(max_pos - 16, ix + min(0, h_shift // 2) - 4))
            else:
                ix = max(12, min(max_pos - 12, ix + max(-8, min(8, h_shift))))

            if sn.startswith("top"):
                extra_y = -6 if top_margin > 0.22 else (4 if top_margin < 0.06 else 0)
                iy = max(46, min(max_pos, iy + extra_y))
            elif sn.startswith("bottom"):
                extra_y = 4 if bottom_margin > 0.22 else (-4 if bottom_margin < 0.06 else 0)
                iy = max(6, min(min(28, max_pos), iy + extra_y))

            slot_cfg["imageX"] = ix
            slot_cfg["imageY"] = iy
            slot_cfg["preferLines"] = [1] if idx == 0 else [2]
            detected_slots[sn] = slot_cfg

        default_slot = primary_slot
        dom_hue = (
            (math.atan2(hue_sin, hue_cos) / (2.0 * math.pi)) % 1.0
            if hue_weight > 1.0
            else None
        )
        fill_hex, outer_hex = _pick_vivid_color_from_hue(dom_hue, "mid")
    else:
        # Fullbleed: compare top 25% vs bottom 25% strip luminance variance
        def _strip_stats(y_start: int, y_end: int) -> tuple[float, float, float | None]:
            lums: list[float] = []
            h_cos = 0.0
            h_sin = 0.0
            h_w = 0.0
            for y in range(y_start, y_end):
                row_off = y * 64 * 4
                for x in range(64):
                    off = row_off + x * 4
                    r_b = raw[off]
                    g_b = raw[off + 1]
                    b_b = raw[off + 2]
                    lums.append(0.299 * r_b + 0.587 * g_b + 0.114 * b_b)
                    h, s, v = colorsys.rgb_to_hsv(r_b / 255.0, g_b / 255.0, b_b / 255.0)
                    if s >= 0.20 and 0.12 <= v <= 0.96:
                        angle = h * 2.0 * math.pi
                        h_cos += math.cos(angle) * s
                        h_sin += math.sin(angle) * s
                        h_w += s
            mean = sum(lums) / len(lums)
            var = sum((lv - mean) ** 2 for lv in lums) / len(lums)
            dom = (math.atan2(h_sin, h_cos) / (2.0 * math.pi)) % 1.0 if h_w > 1.0 else None
            return mean, var, dom

        top_mean, top_var, top_hue = _strip_stats(0, 16)
        bot_mean, bot_var, bot_hue = _strip_stats(48, 64)

        if top_var <= bot_var:
            primary_slot, secondary_slot = "top", "bottom"
            strip_mean, strip_hue = top_mean, top_hue
        else:
            primary_slot, secondary_slot = "bottom", "top"
            strip_mean, strip_hue = bot_mean, bot_hue

        for idx, sn in enumerate((primary_slot, secondary_slot)):
            slot_cfg = _copy_slot_preset("fullbleed", sn)
            slot_cfg["preferLines"] = [1] if idx == 0 else [2]
            detected_slots[sn] = slot_cfg

        default_slot = primary_slot
        if strip_mean < 110.0:
            bias = "dark"
        elif strip_mean > 170.0:
            bias = "bright"
        else:
            bias = "mid"
        fill_hex, outer_hex = _pick_vivid_color_from_hue(strip_hue, bias)

    if forced_color is not None:
        fill_hex, outer_hex = forced_color

    if forced_slots:
        final_slots: dict[str, dict] = {}
        for sn in forced_slots:
            if sn in detected_slots:
                final_slots[sn] = detected_slots[sn]
            else:
                final_slots[sn] = _copy_slot_preset(mode, sn)
        default_slot = forced_slots[0]
        _assign_default_prefer_lines(final_slots, default_slot)
    else:
        final_slots = detected_slots

    return {
        "canvasMode": mode,
        "defaultSlot": default_slot,
        "color": fill_hex,
        "outerStrokeColor": outer_hex,
        "slots": final_slots,
    }


@contextlib.contextmanager
def transaction(db: sqlite3.Connection):
    if db.in_transaction:
        yield db
        return
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
    else:
        if db.in_transaction:
            db.execute("COMMIT")


def _maybe_migrate_legacy(target_dir: Path) -> Path:
    target_db = target_dir / "collection.sqlite3"
    if (os.getenv("PLUGIN_DATA") or "").strip():
        return target_db
    if DATA != _INITIAL_DATA:
        return target_db
    home = Path.home()
    expected_target = (home / ".gemini" / "antigravity" / "plugin_data" / "agy-meme").resolve()
    try:
        resolved_target = target_dir.resolve()
    except OSError:
        return target_db
    if resolved_target != expected_target:
        return target_db
    if target_db.exists():
        return target_db
    legacy_db = (home / ".gemini" / "config" / "agy-meme-data" / "collection.sqlite3").resolve()
    if not legacy_db.is_file() or legacy_db == target_db.resolve():
        return target_db
    try:
        if legacy_db.stat().st_size <= 0:
            return target_db
    except OSError:
        return target_db

    tmp_path: Path | None = None
    src: sqlite3.Connection | None = None
    dst: sqlite3.Connection | None = None
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=target_dir, prefix=".migrate-", suffix=".sqlite3", delete=False
        ) as f:
            tmp_path = Path(f.name)
        src = sqlite3.connect(legacy_db.as_uri() + "?mode=ro", uri=True, timeout=15)
        dst = sqlite3.connect(tmp_path, timeout=15)
        src.backup(dst)
        dst.close()
        dst = None
        src.close()
        src = None
        try:
            if os.name == "nt":
                os.rename(tmp_path, target_db)
                tmp_path = None
            else:
                os.link(tmp_path, target_db)
                tmp_path.unlink(missing_ok=True)
                tmp_path = None
        except FileExistsError:
            pass
        return target_db
    except Exception as exc:
        print(
            f"agy-meme：旧版图库迁移失败（{exc}），将继续使用旧库 {legacy_db}",
            file=sys.stderr,
        )
        try:
            if target_db.is_file() and target_db.stat().st_size > 0:
                return target_db
        except OSError:
            pass
        return legacy_db
    finally:
        if dst is not None:
            try:
                dst.close()
            except Exception:
                pass
        if src is not None:
            try:
                src.close()
            except Exception:
                pass
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def connect() -> sqlite3.Connection:
    d = data_dir()
    db_path = _maybe_migrate_legacy(d)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path, timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout = 5000")
    existing_objs = {
        (row[0], row[1])
        for row in db.execute(
            "SELECT type, name FROM sqlite_master "
            "WHERE (type='table' AND name IN ('stickers', '_meta')) "
            "   OR (type='trigger' AND name IN ('stickers_rev_ins', 'stickers_rev_upd', 'stickers_rev_del'))"
        ).fetchall()
    }
    required_objs = {
        ("table", "stickers"),
        ("table", "_meta"),
        ("trigger", "stickers_rev_ins"),
        ("trigger", "stickers_rev_upd"),
        ("trigger", "stickers_rev_del"),
    }
    ver = db.execute("PRAGMA user_version").fetchone()[0]
    if ver < 2 or not required_objs.issubset(existing_objs):
        with transaction(db):
            db.execute(
                "CREATE TABLE IF NOT EXISTS stickers("
                "name TEXT PRIMARY KEY, category TEXT, keywords TEXT, "
                "ext TEXT, image BLOB, preview BLOB, layout_json TEXT, pack TEXT NOT NULL DEFAULT '')"
            )
            cols = {row[1] for row in db.execute("PRAGMA table_info(stickers)").fetchall()}
            if "layout_json" not in cols:
                db.execute("ALTER TABLE stickers ADD COLUMN layout_json TEXT")
            if "pack" not in cols:
                db.execute("ALTER TABLE stickers ADD COLUMN pack TEXT NOT NULL DEFAULT ''")
            db.execute(
                "CREATE TABLE IF NOT EXISTS _meta("
                "key TEXT PRIMARY KEY, value INTEGER NOT NULL)"
            )
            db.execute("INSERT OR IGNORE INTO _meta(key, value) VALUES('rev', 1)")
            db.execute(
                "CREATE TRIGGER IF NOT EXISTS stickers_rev_ins "
                "AFTER INSERT ON stickers BEGIN "
                "UPDATE _meta SET value = value + 1 WHERE key = 'rev'; "
                "END"
            )
            db.execute(
                "CREATE TRIGGER IF NOT EXISTS stickers_rev_upd "
                "AFTER UPDATE ON stickers BEGIN "
                "UPDATE _meta SET value = value + 1 WHERE key = 'rev'; "
                "END"
            )
            db.execute(
                "CREATE TRIGGER IF NOT EXISTS stickers_rev_del "
                "AFTER DELETE ON stickers BEGIN "
                "UPDATE _meta SET value = value + 1 WHERE key = 'rev'; "
                "END"
            )
            if ver < 2:
                db.execute("PRAGMA user_version = 2")
    return db


def image_type(b: bytes) -> str:
    if not 12 <= len(b) <= MAX_IMAGE:
        raise ValueError(f"图片大小需要在 {MAX_IMAGE // (1024 * 1024)} MiB 以内")
    if b.startswith(b"\x89PNG\r\n\x1a\n") and b[12:16] == b"IHDR":
        return "png"
    if b.startswith(b"\xff\xd8\xff") and b.endswith(b"\xff\xd9"):
        return "jpg"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    raise ValueError("请选择 PNG、JPEG、WebP 或 GIF 图片")


def read_limited(path, limit: int) -> bytes:
    p = Path(path).expanduser()
    if not p.is_absolute() or not p.is_file() or p.stat().st_size > limit:
        raise ValueError("请提供大小符合要求的本地文件绝对路径")
    with p.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError("文件过大")
    return data


def normalize_name(raw) -> str:
    name = (raw or "").strip()
    m = TOKEN_BRACKET_RE.match(name)
    if m:
        name = m.group(1).strip()
    elif len(name) >= 3 and name.startswith(":") and name.endswith(":"):
        name = name[1:-1].strip()
    return name


def validate_save_name(db, raw, check_conflict: bool = False) -> str:
    name = normalize_name(raw)
    if not NAME_RE.fullmatch(name):
        raise ValueError("名称需为 1–40 个字符，不能含空格、冒号或方括号")
    if name in BUILTIN:
        raise ValueError("与内置表情同名，请换个名字")
    if check_conflict and db is not None:
        if db.execute("SELECT 1 FROM stickers WHERE name=?", (name,)).fetchone():
            raise ValueError("已存在同名的其他图片，请换个名字")
    return name


def _generate_preview(image_bytes: bytes) -> bytes | None:
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(image_bytes)) as im:
            im = ImageOps.exif_transpose(im)
            rgba = im.convert("RGBA")

            thumb_96 = rgba.copy()
            thumb_96.thumbnail((96, 96), Image.Resampling.LANCZOS)
            for quality in (82, 68, 52, 36, 22):
                buf = io.BytesIO()
                try:
                    thumb_96.save(buf, format="WEBP", quality=quality, method=4)
                except Exception:
                    break
                data = buf.getvalue()
                if len(data) < MAX_PREVIEW_BYTES:
                    image_type(data)
                    return data

            thumb_64 = rgba.copy()
            thumb_64.thumbnail((64, 64), Image.Resampling.LANCZOS)
            for quality in (55, 30):
                buf = io.BytesIO()
                try:
                    thumb_64.save(buf, format="WEBP", quality=quality, method=4)
                except Exception:
                    break
                data = buf.getvalue()
                if len(data) < MAX_PREVIEW_BYTES:
                    image_type(data)
                    return data

            for candidate in (thumb_96, thumb_64):
                buf = io.BytesIO()
                candidate.save(buf, format="PNG", optimize=True)
                data = buf.getvalue()
                if len(data) < MAX_PREVIEW_BYTES:
                    image_type(data)
                    return data
                try:
                    quantized = candidate.quantize(
                        colors=64, method=Image.Quantize.FASTOCTREE
                    )
                    buf = io.BytesIO()
                    quantized.save(buf, format="PNG", optimize=True)
                    data = buf.getvalue()
                    if len(data) < MAX_PREVIEW_BYTES:
                        image_type(data)
                        return data
                except Exception:
                    continue
            return None
    except Exception:
        return None


def get_layout(db: sqlite3.Connection, name: str) -> dict | None:
    norm_name = normalize_name(name)
    row = db.execute(
        "SELECT layout_json FROM stickers WHERE name=?", (norm_name,)
    ).fetchone()
    if not row or not row["layout_json"]:
        return None
    return normalize_layout(row["layout_json"])


def update_layout(
    db: sqlite3.Connection,
    name: str,
    layout=None,
    slots=None,
    default_slot: str | None = None,
    color: str | None = None,
    canvas_mode: str | None = None,
) -> dict:
    norm_name = normalize_name(name)
    if norm_name in BUILTIN:
        raise ValueError("内置表情不支持修改排版")
    row = db.execute(
        "SELECT image, layout_json FROM stickers WHERE name=?", (norm_name,)
    ).fetchone()
    if not row:
        raise ValueError(f"未找到自定义表情：{norm_name}")

    if layout is not None:
        cur = normalize_layout(layout)
        if cur is None:
            raise ValueError("无效的排版配置 layout")
    else:
        existing = normalize_layout(row["layout_json"]) if row["layout_json"] else None
        cur = existing if existing is not None else detect_initial_layout(row["image"])

    mode_changed = False
    if canvas_mode is not None and str(canvas_mode).strip():
        new_mode = str(canvas_mode).strip().casefold()
        if new_mode not in VALID_CANVAS_MODES:
            raise ValueError(
                f"不支持的画布模式：{canvas_mode}，可选：{', '.join(VALID_CANVAS_MODES)}"
            )
        if new_mode != cur["canvasMode"]:
            cur["canvasMode"] = new_mode
            mode_changed = True

    cur_mode = cur["canvasMode"]
    slots_was_dict = isinstance(slots, dict)
    rebuilt_all_slots = mode_changed

    if slots is not None:
        if slots_was_dict:
            new_slots: dict[str, dict] = {}
            for k, v in slots.items():
                if not isinstance(k, str) or not isinstance(v, dict):
                    continue
                sn = k.strip().casefold()
                if sn not in VALID_SLOT_NAMES:
                    raise ValueError(
                        f"不支持的槽位名：{k}，可选：{', '.join(VALID_SLOT_NAMES)}"
                    )
                new_slots[sn] = _normalize_slot_entry(cur_mode, sn, v)
            if not new_slots:
                raise ValueError("至少需要一个有效槽位")
            cur["slots"] = new_slots
            rebuilt_all_slots = False
        else:
            slot_names = _parse_slot_names(slots)
            if not slot_names:
                raise ValueError("至少需要一个有效槽位")
            new_slots = {}
            any_preserved = False
            for sn in slot_names:
                if not mode_changed and sn in cur["slots"]:
                    new_slots[sn] = dict(cur["slots"][sn])
                    new_slots[sn]["preferLines"] = list(new_slots[sn]["preferLines"])
                    any_preserved = True
                else:
                    new_slots[sn] = _copy_slot_preset(cur_mode, sn)
            cur["slots"] = new_slots
            if cur["defaultSlot"] not in new_slots:
                cur["defaultSlot"] = slot_names[0]
            rebuilt_all_slots = mode_changed or not any_preserved
            if rebuilt_all_slots:
                _assign_default_prefer_lines(cur["slots"], cur["defaultSlot"])
    elif mode_changed:
        remapped = {sn: _copy_slot_preset(cur_mode, sn) for sn in cur["slots"]}
        cur["slots"] = remapped
        _assign_default_prefer_lines(cur["slots"], cur["defaultSlot"])

    if default_slot is not None and str(default_slot).strip():
        ds = str(default_slot).strip().casefold()
        if ds not in VALID_SLOT_NAMES:
            raise ValueError(
                f"不支持的槽位名：{default_slot}，可选：{', '.join(VALID_SLOT_NAMES)}"
            )
        if ds not in cur["slots"]:
            cur["slots"][ds] = _copy_slot_preset(cur_mode, ds)
        cur["defaultSlot"] = ds
        if not slots_was_dict and rebuilt_all_slots:
            _assign_default_prefer_lines(cur["slots"], ds)

    if cur["defaultSlot"] not in cur["slots"]:
        cur["defaultSlot"] = next(iter(cur["slots"]))

    if color is not None and str(color).strip():
        fill_hex, outer_hex = _resolve_color_pair(color)
        if fill_hex.casefold() != str(cur.get("color", "")).casefold():
            cur["color"] = fill_hex
            cur["outerStrokeColor"] = outer_hex

    final_layout = normalize_layout(cur)
    if final_layout is None:
        raise ValueError("排版配置校验失败")

    layout_str = json.dumps(final_layout, ensure_ascii=False, separators=(",", ":"))
    db.execute(
        "UPDATE stickers SET layout_json=? WHERE name=?", (layout_str, norm_name)
    )
    return final_layout


def normalize_pack_name(raw: str | None) -> str:
    if not isinstance(raw, str):
        return ""
    s = raw.strip()
    if not s or s == UNCLASSIFIED_PACK:
        return ""
    if s in (BUILTIN_PACK_HAKIMI, BUILTIN_PACK_CLAUDE):
        raise ValueError("不能使用内置图包名称")
    if len(s) > 60:
        s = s[:60].strip()
    return s


def display_pack_name(raw: str | None) -> str:
    s = (raw or "").strip() if isinstance(raw, str) else ""
    return s if s else UNCLASSIFIED_PACK


def save(
    db: sqlite3.Connection,
    name: str,
    category: str,
    keywords: str,
    image: bytes,
    preview: bytes | None = None,
    layout=None,
    slots: list[str] | None = None,
    color: str | None = None,
    canvas_mode: str | None = None,
    pack: str | None = None,
) -> bool:
    name = validate_save_name(db, name, check_conflict=False)
    ext = image_type(image)
    if preview is None or preview == b"":
        preview = _generate_preview(image)
    else:
        image_type(preview)
        if len(preview) >= MAX_PREVIEW_BYTES:
            compact = _generate_preview(preview) or _generate_preview(image)
            if compact is not None:
                preview = compact

    if preview is None and len(image) > MAX_IMAGE_NO_PREVIEW:
        raise ValueError(
            "当前环境无法自动生成缩略图（需安装 Pillow），为兼容桌面选择器，无缩略图时单张图片不能超过 8 MiB"
        )
    if preview is not None and len(preview) > MAX_IMAGE_NO_PREVIEW:
        raise ValueError("缩略图过大，不能超过 8 MiB（请安装 Pillow 自动压缩）")

    category = (category or "").strip() or "自定义"
    keywords = (keywords or "").strip()
    if len(category) > 60 or len(keywords) > 1000:
        raise ValueError("分类或描述过长")
    pack_val = normalize_pack_name(pack)

    current = db.execute("SELECT image FROM stickers WHERE name=?", (name,)).fetchone()
    if current:
        if current["image"] == image:
            return False
        raise ValueError("已存在同名的其他图片，请换个名字")

    if layout is not None:
        norm_layout = normalize_layout(layout)
        if norm_layout is None:
            raise ValueError("无效的排版配置 layout")
    else:
        norm_layout = detect_initial_layout(
            image,
            preferred_slots=slots,
            color=color,
            canvas_mode=canvas_mode,
        )

    layout_json = json.dumps(norm_layout, ensure_ascii=False, separators=(",", ":"))
    db.execute(
        "INSERT INTO stickers(name, category, keywords, ext, image, preview, layout_json, pack) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (name, category, keywords, ext, image, preview, layout_json, pack_val),
    )
    return True


def rows(
    db: sqlite3.Connection,
    include_layout: bool = False,
    include_disabled: bool = False,
) -> list[dict]:
    settings = get_settings()
    disabled = set(settings.get("disabled_packs") or [])
    enable_claude = bool(settings.get("enable_claude_pack"))

    out: list[dict] = []
    seen_names: set[str] = set()

    if include_disabled or BUILTIN_PACK_HAKIMI not in disabled:
        for s in BASE:
            seen_names.add(s["name"])
            out.append(
                dict(
                    name=s["name"],
                    category=s["category"],
                    keywords=s["keywords"],
                    pack=BUILTIN_PACK_HAKIMI,
                    custom=False,
                )
            )

    if CLAUDE_BASE and (include_disabled or (enable_claude and BUILTIN_PACK_CLAUDE not in disabled)):
        for s in CLAUDE_BASE:
            seen_names.add(s["name"])
            out.append(
                dict(
                    name=s["name"],
                    category=s["category"],
                    keywords=s["keywords"],
                    pack=BUILTIN_PACK_CLAUDE,
                    custom=False,
                )
            )

    cols = "name, category, keywords, pack, layout_json" if include_layout else "name, category, keywords, pack"
    custom_rows = db.execute(f"SELECT {cols} FROM stickers ORDER BY rowid").fetchall()
    for s in custom_rows:
        pname = display_pack_name(s["pack"])
        if not include_disabled and pname in disabled:
            continue
        if s["name"] in seen_names:
            continue
        item = dict(
            name=s["name"],
            category=s["category"],
            keywords=s["keywords"],
            pack=pname,
            custom=True,
        )
        if include_layout:
            parsed = normalize_layout(s["layout_json"]) if s["layout_json"] else None
            item["layout"] = parsed if parsed is not None else _default_fallback_layout()
        out.append(item)
    return out


def list_packs(db: sqlite3.Connection) -> list[dict]:
    settings = get_settings()
    disabled = set(settings.get("disabled_packs") or [])
    enable_claude = bool(settings.get("enable_claude_pack"))

    packs: list[dict] = [
        dict(
            name=BUILTIN_PACK_HAKIMI,
            builtin=True,
            optional=False,
            enabled=BUILTIN_PACK_HAKIMI not in disabled,
            count=len(BASE),
        )
    ]
    if CLAUDE_BASE:
        packs.append(
            dict(
                name=BUILTIN_PACK_CLAUDE,
                builtin=True,
                optional=True,
                enabled=enable_claude and (BUILTIN_PACK_CLAUDE not in disabled),
                count=len(CLAUDE_BASE),
            )
        )

    counts: dict[str, int] = {}
    for r in db.execute("SELECT pack, COUNT(*) AS cnt FROM stickers GROUP BY pack").fetchall():
        pname = display_pack_name(r["pack"])
        counts[pname] = counts.get(pname, 0) + int(r["cnt"])

    if UNCLASSIFIED_PACK in counts:
        packs.append(
            dict(
                name=UNCLASSIFIED_PACK,
                builtin=False,
                optional=False,
                enabled=UNCLASSIFIED_PACK not in disabled,
                count=counts.pop(UNCLASSIFIED_PACK),
            )
        )
    for pname in sorted(counts, key=lambda x: x.casefold()):
        packs.append(
            dict(
                name=pname,
                builtin=False,
                optional=False,
                enabled=pname not in disabled,
                count=counts[pname],
            )
        )
    return packs


def delete_pack(db: sqlite3.Connection, pack_name: str) -> dict:
    target = (pack_name or "").strip()
    if not target:
        raise ValueError("请指定要删除的图包名称")
    if target in (BUILTIN_PACK_HAKIMI, BUILTIN_PACK_CLAUDE):
        raise ValueError("内置图包不能删除，可在图库中切换隐藏")
    raw_val = "" if target == UNCLASSIFIED_PACK else target
    deleted = db.execute("DELETE FROM stickers WHERE pack=?", (raw_val,)).rowcount
    if not deleted:
        raise ValueError(f"未找到图包「{target}」或该图包为空")
    return dict(deleted=deleted, pack=target)


def db_version(db: sqlite3.Connection) -> str:
    sp = _settings_path()
    try:
        st = sp.stat()
        s_ver = f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        s_ver = "0"
    try:
        row = db.execute("SELECT value FROM _meta WHERE key='rev'").fetchone()
    except sqlite3.OperationalError:
        row = None
    if row is not None:
        return f"v2:{int(row[0])}:{s_ver}"
    cnt_row = db.execute(
        "SELECT COUNT(*), COALESCE(MAX(rowid), 0) FROM stickers"
    ).fetchone()
    return f"v2:fallback:{int(cnt_row[0])}:{int(cnt_row[1])}:{s_ver}"


def search_best(
    db: sqlite3.Connection, query: str, limit: int = 5
) -> tuple[dict | None, list[dict]]:
    limit = max(1, int(limit))
    all_rows = rows(db)
    raw_q = normalize_name(query).strip()
    q_cf = raw_q.casefold()
    if not q_cf:
        return None, all_rows[:limit]

    terms = [t for t in re.split(r"\s+", q_cf) if t]
    q_chars = {c for c in q_cf if c.isalnum()}

    scored: list[tuple[float, int, int, dict]] = []
    weak_overlap: list[tuple[int, int, int, dict]] = []

    for idx, s in enumerate(all_rows):
        name_cf = s["name"].casefold()
        cat_cf = (s.get("category") or "").casefold()
        kw_cf = (s.get("keywords") or "").casefold()
        kw_tokens = [tok for tok in _KW_SPLIT_RE.split(kw_cf) if tok]
        combined = f"{name_cf} {cat_cf} {kw_cf}"

        score = 0.0
        if name_cf == q_cf:
            score += 1000.0
        elif name_cf.startswith(q_cf):
            score += 500.0 - 0.5 * (len(name_cf) - len(q_cf))
        elif q_cf in name_cf:
            score += 320.0 - 0.5 * (len(name_cf) - len(q_cf))
        elif len(name_cf) >= 2 and name_cf in q_cf:
            score += 260.0

        builtin_meta = BUILTIN.get(s["name"])
        if builtin_meta and raw_q == builtin_meta.get("emoji"):
            score += 450.0

        if cat_cf == q_cf:
            score += 200.0
        elif q_cf in cat_cf:
            score += 120.0

        if q_cf in kw_tokens:
            score += 240.0
        elif q_cf in kw_cf:
            score += 140.0

        if len(terms) > 1:
            term_hits = 0
            for t in terms:
                hit = False
                if t in name_cf:
                    score += 90.0
                    hit = True
                if t in kw_cf:
                    score += 60.0
                    hit = True
                if t in cat_cf:
                    score += 45.0
                    hit = True
                if hit:
                    term_hits += 1
            if term_hits == len(terms):
                score += 120.0

        if score == 0.0 and len(q_chars) >= 2:
            name_chars = {c for c in name_cf if c.isalnum()}
            shared_name = len(q_chars & name_chars)
            denom = min(len(q_chars), len(name_chars)) if name_chars else 0
            if shared_name >= 2 and denom > 0 and (shared_name / denom) >= 0.5:
                score += 40.0 * (shared_name / denom) + shared_name * 5.0

        custom_rank = 1 if s.get("custom") else 0
        if score > 0.0:
            scored.append((-score, custom_rank, idx, s))
        elif q_chars:
            comb_chars = {c for c in combined if c.isalnum()}
            overlap = len(q_chars & comb_chars)
            if overlap > 0:
                weak_overlap.append((-overlap, custom_rank, idx, s))

    if scored:
        scored.sort(key=lambda item: (item[0], item[1], item[2]))
        candidates = [item[3] for item in scored[:limit]]
        return candidates[0], candidates

    # No direct match -> return up to `limit` helpful fallback candidates
    fallbacks: list[dict] = []
    seen_names: set[str] = set()
    if weak_overlap:
        weak_overlap.sort(key=lambda item: (item[0], item[1], item[2]))
        for item in weak_overlap:
            s = item[3]
            if s["name"] not in seen_names:
                seen_names.add(s["name"])
                fallbacks.append(s)
                if len(fallbacks) >= limit:
                    return None, fallbacks

    by_name = {s["name"]: s for s in all_rows}
    for popular in _POPULAR_FALLBACK_NAMES:
        if popular in by_name and popular not in seen_names:
            seen_names.add(popular)
            fallbacks.append(by_name[popular])
            if len(fallbacks) >= limit:
                return None, fallbacks

    for s in all_rows:
        if s["name"] not in seen_names:
            seen_names.add(s["name"])
            fallbacks.append(s)
            if len(fallbacks) >= limit:
                break

    return None, fallbacks


def resolve_builtin_asset(entry: dict) -> Path:
    filename = entry.get("filename") or ""
    if entry.get("pack") == BUILTIN_PACK_CLAUDE:
        return CLAUDE_ASSETS / filename
    direct = ASSETS / filename
    if filename and direct.is_file():
        return direct
    entry_id = entry.get("id")
    if entry_id:
        for cand in sorted(ASSETS.glob(f"{entry_id}_*.png")):
            if cand.is_file():
                return cand
    return direct


def atomic_write(path: Path, data: bytes, immutable: bool = False) -> Path:
    path = Path(path)
    if immutable and path.is_file():
        try:
            if path.stat().st_size > 0:
                return path
        except OSError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        try:
            os.replace(tmp, path)
        except PermissionError:
            if immutable and path.is_file():
                try:
                    if path.stat().st_size > 0:
                        return path
                except OSError:
                    pass
            raise
    finally:
        tmp.unlink(missing_ok=True)
    return path


def touch_cache_file(path: Path) -> None:
    try:
        os.utime(path, None)
    except OSError:
        pass


def prune_generated_cache(
    cache_dir: Path | None = None,
    max_files: int = GENERATED_MAX_FILES,
    max_bytes: int = GENERATED_MAX_BYTES,
) -> int:
    target_dir = Path(cache_dir) if cache_dir is not None else generated_dir()
    if not target_dir.is_dir():
        return 0

    entries: list[tuple[int, int, Path]] = []
    for p in target_dir.glob("*.png"):
        try:
            st = p.stat()
            if not p.is_file():
                continue
            entries.append((st.st_mtime_ns, st.st_size, p))
        except OSError:
            continue

    total_files = len(entries)
    total_bytes = sum(e[1] for e in entries)
    if total_files <= max_files and total_bytes <= max_bytes:
        return 0

    entries.sort(key=lambda e: (e[0], e[2].name))
    target_files = int(max_files * 0.8)
    target_bytes = int(max_bytes * 0.8)
    min_remove = max(1, math.ceil(total_files * 0.2))

    removed = 0
    remaining_files = total_files
    remaining_bytes = total_bytes

    for _mtime_ns, size, path in entries:
        if (
            removed >= min_remove
            and remaining_files <= target_files
            and remaining_bytes <= target_bytes
        ):
            break
        try:
            path.unlink()
            removed += 1
            remaining_files -= 1
            remaining_bytes -= size
        except OSError:
            continue

    return removed


def lookup(db: sqlite3.Connection, name: str) -> dict:
    name = normalize_name(name)
    if name in BUILTIN:
        s = BUILTIN[name]
        original = resolve_builtin_asset(s)
    elif name in CLAUDE_BUILTIN:
        s = CLAUDE_BUILTIN[name]
        original = resolve_builtin_asset(s)
    else:
        s = db.execute("SELECT * FROM stickers WHERE name=?", (name,)).fetchone()
        if not s:
            raise ValueError(f"未找到该表情：{name}")
        image = s["image"]
        original = data_dir() / "images" / (hashlib.sha256(image).hexdigest()[:12] + "." + s["ext"])
        atomic_write(original, image, immutable=True)
    return dict(
        name=name,
        category=s["category"],
        keywords=s["keywords"],
        token=":" + name + ":",
        original=original.as_uri(),
        reply="![agy-meme · 表情](" + original.as_uri() + ")",
    )


def lookup_many(db: sqlite3.Connection, names) -> dict:
    stickers = []
    missing = []
    seen = set()
    for raw in names:
        name = normalize_name(raw)
        if not name or name in seen:
            continue
        seen.add(name)
        try:
            stickers.append(lookup(db, name))
        except ValueError:
            missing.append(name)
    if not seen:
        raise ValueError("请提供至少一个有效的表情名")
    result: dict = {"stickers": stickers}
    if missing:
        result["missing"] = missing
    return result


def thumb(db: sqlite3.Connection, name: str) -> str:
    name = normalize_name(name)
    if name in BUILTIN:
        data = (ASSETS / "thumb" / (BUILTIN[name]["id"] + ".webp")).read_bytes()
    elif name in CLAUDE_BUILTIN:
        data = resolve_builtin_asset(CLAUDE_BUILTIN[name]).read_bytes()
    else:
        s = db.execute(
            "SELECT COALESCE(preview,image) FROM stickers WHERE name=?", (name,)
        ).fetchone()
        if not s:
            raise ValueError("未找到表情")
        data = s[0]
    ext = image_type(data)
    return (
        "data:image/"
        + ("jpeg" if ext == "jpg" else ext)
        + ";base64,"
        + base64.b64encode(data).decode()
    )


def export_pack(db: sqlite3.Connection, pack: str | None = None) -> dict:
    buf = io.BytesIO()
    manifest = []
    total_member_bytes = 0
    filter_pack = (pack or "").strip() if isinstance(pack, str) else ""
    if filter_pack in (BUILTIN_PACK_HAKIMI, BUILTIN_PACK_CLAUDE):
        raise ValueError("内置图包无需导出，其他用户安装插件即可直接使用")
    if filter_pack:
        raw_pack = "" if filter_pack == UNCLASSIFIED_PACK else filter_pack
        query_rows = db.execute("SELECT * FROM stickers WHERE pack=? ORDER BY name", (raw_pack,)).fetchall()
    else:
        query_rows = db.execute("SELECT * FROM stickers ORDER BY name").fetchall()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for s in query_rows:
            img = s["image"]
            idx = len(manifest)
            total_member_bytes += len(img)
            if idx >= MAX_PACK_STICKERS or total_member_bytes > MAX_PACK:
                raise ValueError(
                    f"单个图包限 {MAX_PACK_STICKERS} 张、{MAX_PACK // (1024 * 1024)} MiB"
                )
            filename = f'images/{idx}.{s["ext"]}'
            z.writestr(filename, img)
            item: dict = dict(
                name=s["name"],
                category=s["category"],
                keywords=s["keywords"],
                file=filename,
            )
            if s["pack"]:
                item["pack"] = s["pack"]
            if len(img) > MAX_IMAGE_NO_PREVIEW and s["preview"]:
                prev_bytes = bytes(s["preview"])
                if len(prev_bytes) <= MAX_PACK_PREVIEW:
                    try:
                        p_ext = image_type(prev_bytes)
                    except ValueError:
                        p_ext = None
                    if p_ext is not None:
                        total_member_bytes += len(prev_bytes)
                        if total_member_bytes > MAX_PACK:
                            raise ValueError(
                                f"单个图包限 {MAX_PACK_STICKERS} 张、{MAX_PACK // (1024 * 1024)} MiB"
                            )
                        preview_file = f"previews/{idx}.{p_ext}"
                        z.writestr(preview_file, prev_bytes)
                        item["preview"] = preview_file
            if s["layout_json"]:
                parsed_layout = normalize_layout(s["layout_json"])
                if parsed_layout is not None:
                    item["layout"] = parsed_layout
            manifest.append(item)
        if not manifest:
            raise ValueError(
                f"图包「{filter_pack}」中没有可导出的表情" if filter_pack else "请先收藏至少一张自定义表情"
            )
        pack_doc: dict = dict(format="agy-meme/1", stickers=manifest)
        if filter_pack:
            pack_doc["pack"] = filter_pack
        manifest_bytes = json.dumps(pack_doc, ensure_ascii=False).encode("utf-8")
        if len(manifest_bytes) > MAX_PACK_MANIFEST:
            raise ValueError(
                f"图包索引过大，上限为 {MAX_PACK_MANIFEST // (1024 * 1024)} MiB"
            )
        if total_member_bytes + len(manifest_bytes) > MAX_PACK:
            raise ValueError(
                f"图包内容总大小超出 {MAX_PACK // (1024 * 1024)} MiB 上限"
            )
        z.writestr("pack.json", manifest_bytes)
    data = buf.getvalue()
    if len(data) > MAX_PACK:
        raise ValueError(
            f"导出的图包压缩后超出 {MAX_PACK // (1024 * 1024)} MiB 上限"
        )
    slug = re.sub(r'[<>:"/\\|?*\x00-\x1f\s]+', "_", filter_pack).strip("_.")[:32] if filter_pack else ""
    prefix = f"agy-meme-{slug}-" if slug else "agy-meme-"
    path = (
        data_dir()
        / "exports"
        / (prefix + hashlib.sha256(data).hexdigest()[:12] + ".zip")
    )
    atomic_write(path, data)
    return dict(path=str(path), count=len(manifest), pack=filter_pack or "全部自定义图包")


def import_pack(db: sqlite3.Connection, data: bytes, pack_name: str | None = None) -> dict:
    if len(data) > MAX_PACK:
        raise ValueError("图包过大")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members = z.infolist()
        if (
            len(members) > MAX_PACK_STICKERS * 2 + 1
            or sum(i.file_size for i in members) > MAX_PACK
            or len(set(z.namelist())) != len(members)
        ):
            raise ValueError("图包目录无效或超出大小限制")
        if z.getinfo("pack.json").file_size > MAX_PACK_MANIFEST:
            raise ValueError("索引过大")
        doc = json.loads(z.read("pack.json"))
        if (
            doc.get("format") != "agy-meme/1"
            or not isinstance(doc.get("stickers"), list)
            or len(doc["stickers"]) > MAX_PACK_STICKERS
        ):
            raise ValueError("不支持的图包")
        default_pack_raw = doc.get("pack") if isinstance(doc.get("pack"), str) else pack_name
        try:
            default_pack = normalize_pack_name(default_pack_raw)
        except ValueError:
            default_pack = ""
        added = 0
        for s in doc["stickers"]:
            f = s.get("file")
            if not isinstance(f, str) or not re.fullmatch(
                r"images/[0-9]+\.(png|jpg|gif|webp)", f
            ):
                raise ValueError("无效图片条目")
            try:
                finfo = z.getinfo(f)
            except KeyError:
                raise ValueError("无效图片条目")
            if finfo.file_size > MAX_IMAGE:
                raise ValueError("无效图片条目")

            preview_bytes: bytes | None = None
            if "preview" in s and s["preview"] is not None:
                pf = s["preview"]
                if not isinstance(pf, str) or not re.fullmatch(
                    r"previews/[0-9]+\.(png|jpg|gif|webp)", pf
                ):
                    raise ValueError("无效缩略图条目")
                try:
                    pinfo = z.getinfo(pf)
                except KeyError:
                    raise ValueError("无效缩略图条目")
                if pinfo.file_size > MAX_PACK_PREVIEW:
                    raise ValueError("无效缩略图条目")
                preview_bytes = z.read(pf)

            norm_layout = None
            if "layout" in s and s["layout"] is not None:
                norm_layout = normalize_layout(s["layout"])
                if norm_layout is None:
                    raise ValueError("无效的排版配置 layout")

            item_pack_raw = s.get("pack") if isinstance(s.get("pack"), str) and s.get("pack").strip() else default_pack
            try:
                item_pack = normalize_pack_name(item_pack_raw)
            except ValueError:
                item_pack = default_pack

            added += int(
                save(
                    db,
                    s["name"],
                    s.get("category", "自定义"),
                    s.get("keywords", ""),
                    z.read(f),
                    preview=preview_bytes,
                    layout=norm_layout,
                    pack=item_pack,
                )
            )
        return dict(added=added, total=len(doc["stickers"]), pack=display_pack_name(default_pack))


CAPTION_MODES = ("off", "moderate", "always")
MAX_FONT = 32 * 1024 * 1024
VALID_FONT_EXTS = {".ttf", ".otf", ".ttc", ".otc"}
_FONT_MAGICS = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")


def user_fonts_dir() -> Path:
    d = data_dir() / "fonts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sanitize_font_filename(filename: str) -> str:
    base = Path(str(filename or "").replace("\\", "/")).name.strip()
    if not base or base in (".", ".."):
        raise ValueError("无效的字体文件名")
    ext = Path(base).suffix.lower()
    if ext not in VALID_FONT_EXTS:
        raise ValueError("仅支持 .ttf / .otf / .ttc / .otc 字体文件")
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", Path(base).stem).strip(" .")
    if not stem:
        stem = "custom-font"
    return stem[:80] + ext


def list_user_fonts() -> list[str]:
    d = data_dir() / "fonts"
    if not d.is_dir():
        return []
    out = []
    for p in d.iterdir():
        if p.is_file() and p.suffix.lower() in VALID_FONT_EXTS:
            out.append(p.name)
    out.sort(key=lambda s: s.casefold())
    return out


def resolve_user_font(filename: str | None) -> Path | None:
    if not isinstance(filename, str) or not filename.strip():
        return None
    name = filename.strip()
    if "/" in name or "\\" in name or name in (".", ".."):
        return None
    d = data_dir() / "fonts"
    if not d.is_dir():
        return None
    p = d / name
    try:
        resolved = p.resolve()
        if resolved.parent != d.resolve():
            return None
    except OSError:
        return None
    if not resolved.is_file() or resolved.suffix.lower() not in VALID_FONT_EXTS:
        return None
    return resolved


def save_user_font(filename: str, data: bytes) -> str:
    if not data or len(data) < 12:
        raise ValueError("字体文件为空或已损坏")
    if len(data) > MAX_FONT:
        raise ValueError("字体文件最大支持 32 MiB")
    if not any(data.startswith(m) for m in _FONT_MAGICS):
        raise ValueError("不支持的字体格式，请选择有效的 TTF/OTF/TTC 文件")
    safe_name = _sanitize_font_filename(filename)
    target = user_fonts_dir() / safe_name
    atomic_write(target, data)
    return safe_name


def _settings_path() -> Path:
    return data_dir() / "settings.json"


def get_settings() -> dict:
    mode = "moderate"
    custom_font = ""
    enable_claude_pack = False
    disabled_packs: list[str] = []
    path = _settings_path()
    if path.is_file():
        try:
            raw = json.loads(path.read_text("utf-8"))
            if isinstance(raw, dict):
                m = raw.get("caption_mode")
                if m in CAPTION_MODES:
                    mode = m
                cf = raw.get("custom_font")
                if isinstance(cf, str) and resolve_user_font(cf) is not None:
                    custom_font = cf.strip()
                if isinstance(raw.get("enable_claude_pack"), bool):
                    enable_claude_pack = raw["enable_claude_pack"]
                dp = raw.get("disabled_packs")
                if isinstance(dp, list):
                    disabled_packs = [str(x).strip() for x in dp if isinstance(x, str) and x.strip()]
        except Exception:
            pass
    return {
        "caption_mode": mode,
        "custom_font": custom_font,
        "enable_claude_pack": enable_claude_pack,
        "disabled_packs": disabled_packs,
    }


def save_settings(
    caption_mode: str | None = None,
    custom_font: str | None = None,
    enable_claude_pack: bool | None = None,
    disabled_packs: list[str] | None = None,
) -> dict:
    cur = get_settings()
    if caption_mode is not None:
        m = str(caption_mode).strip().lower()
        if m not in CAPTION_MODES:
            raise ValueError("caption_mode 仅支持 off / moderate / always")
        cur["caption_mode"] = m
    if custom_font is not None:
        cf = str(custom_font).strip()
        if not cf:
            cur["custom_font"] = ""
        else:
            if resolve_user_font(cf) is None:
                raise ValueError(f"未找到已导入的字体：{cf}")
            cur["custom_font"] = cf
    if enable_claude_pack is not None:
        cur["enable_claude_pack"] = bool(enable_claude_pack)
    if disabled_packs is not None:
        cur["disabled_packs"] = sorted({str(x).strip() for x in disabled_packs if isinstance(x, str) and x.strip()})
    atomic_write(_settings_path(), json.dumps(cur, ensure_ascii=False, indent=2).encode("utf-8"))
    return cur


def current_version() -> str:
    try:
        doc = json.loads((ROOT / "plugin.json").read_text("utf-8"))
        v = str(doc.get("version") or "0.0.0").strip()
        return v.lstrip("vV") or "0.0.0"
    except Exception:
        return "0.0.0"


def _parse_semver(v: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))[:4]]
    return tuple(nums) if nums else (0,)


def check_update(force: bool = False) -> dict:
    cur = current_version()
    cache_path = data_dir() / "update_check.json"
    now = int(time.time())
    if not force and cache_path.is_file():
        try:
            cached = json.loads(cache_path.read_text("utf-8"))
            if isinstance(cached, dict) and now - int(cached.get("ts", 0)) < UPDATE_CHECK_TTL_SEC:
                latest = str(cached.get("latest") or cur).lstrip("vV")
                return {
                    "checked": True,
                    "current": cur,
                    "latest": latest,
                    "has_update": _parse_semver(latest) > _parse_semver(cur),
                    "url": str(cached.get("url") or "https://github.com/Aster-Sirius-gemigemi/agy-meme/releases/latest"),
                    "notes": str(cached.get("notes") or ""),
                }
        except Exception:
            pass

    req = urllib.request.Request(
        GITHUB_LATEST_RELEASE_URL,
        headers={"User-Agent": f"agy-meme/{cur}", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            doc = json.loads(resp.read(65536).decode("utf-8", errors="replace"))
        tag = str(doc.get("tag_name") or "").strip().lstrip("vV")
        url = str(doc.get("html_url") or "https://github.com/Aster-Sirius-gemigemi/agy-meme/releases/latest")
        notes = str(doc.get("name") or "").strip()
        if tag:
            payload = {"ts": now, "latest": tag, "url": url, "notes": notes}
            try:
                atomic_write(cache_path, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
            except Exception:
                pass
            return {
                "checked": True,
                "current": cur,
                "latest": tag,
                "has_update": _parse_semver(tag) > _parse_semver(cur),
                "url": url,
                "notes": notes,
            }
    except Exception:
        pass
    return {
        "checked": False,
        "current": cur,
        "latest": cur,
        "has_update": False,
        "url": "https://github.com/Aster-Sirius-gemigemi/agy-meme/releases/latest",
        "notes": "",
    }


def _strip_edge_solid_bg(rgba_img, tolerance: int = 34):
    """Remove solid background connected to the outer border without harming inner highlights."""
    from collections import deque

    w, h = rgba_img.size
    if w < 4 or h < 4:
        return rgba_img
    px = rgba_img.load()
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    if any(c[3] < 200 for c in corners):
        return rgba_img

    bg_r = sum(c[0] for c in corners) // 4
    bg_g = sum(c[1] for c in corners) // 4
    bg_b = sum(c[2] for c in corners) // 4
    if any(max(abs(c[0] - bg_r), abs(c[1] - bg_g), abs(c[2] - bg_b)) > tolerance for c in corners):
        return rgba_img

    out = rgba_img.copy()
    opx = out.load()
    visited = bytearray(w * h)
    q = deque()

    def _dist(rgb) -> int:
        return max(abs(rgb[0] - bg_r), abs(rgb[1] - bg_g), abs(rgb[2] - bg_b))

    def _try_push(x: int, y: int):
        idx = y * w + x
        if visited[idx]:
            return
        r, g, b, a = opx[x, y]
        if a == 0 or _dist((r, g, b)) <= tolerance:
            visited[idx] = 1
            q.append((x, y))

    for x in range(w):
        _try_push(x, 0)
        _try_push(x, h - 1)
    for y in range(h):
        _try_push(0, y)
        _try_push(w - 1, y)

    soft_tol = tolerance + 18
    while q:
        x, y = q.popleft()
        opx[x, y] = (0, 0, 0, 0)
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                idx = ny * w + nx
                if visited[idx]:
                    continue
                r, g, b, a = opx[nx, ny]
                if a == 0:
                    visited[idx] = 1
                    q.append((nx, ny))
                else:
                    d = _dist((r, g, b))
                    if d <= tolerance:
                        visited[idx] = 1
                        q.append((nx, ny))
                    elif d <= soft_tol:
                        visited[idx] = 1
                        ratio = (d - tolerance) / max(1, soft_tol - tolerance)
                        opx[nx, ny] = (r, g, b, int(a * ratio))
    return out


def _find_valley_cuts(density: list[int], count: int) -> list[int]:
    """Find `count + 1` cut coordinates along a 1D pixel-density profile by snapping to empty valleys."""
    n = len(density)
    if count <= 1 or n <= count:
        return [0, n]
    cuts = [0]
    for i in range(1, count):
        ideal = int(round(i * n / count))
        radius = max(2, int(round((n / count) * 0.38)))
        lo = max(cuts[-1] + 2, ideal - radius)
        hi = min(n - 2, ideal + radius)
        if lo >= hi:
            cuts.append(ideal)
            continue
        # Score each candidate by local 3-px density average + tiny tie-breaker towards ideal center
        best_pos = ideal
        best_score = float("inf")
        for x in range(lo, hi + 1):
            local = density[x]
            if x > 0:
                local += density[x - 1]
            if x + 1 < n:
                local += density[x + 1]
            score = local * 1000.0 + abs(x - ideal) * 0.1
            if score < best_score:
                best_score = score
                best_pos = x
        cuts.append(best_pos)
    cuts.append(n)
    return cuts


def slice_sticker_sheet(
    db: sqlite3.Connection,
    image_bytes: bytes,
    rows_count: int,
    cols_count: int,
    pack_name: str,
    items: list[dict] | None = None,
    remove_bg: bool = True,
    target_size: int = 256,
) -> dict:
    try:
        from PIL import Image, ImageOps
    except ImportError as err:
        raise RuntimeError("整板切图需要安装 Pillow（请先运行安装脚本或手动安装 pillow）") from err

    r_cnt = int(rows_count)
    c_cnt = int(cols_count)
    if not (1 <= r_cnt <= 8 and 1 <= c_cnt <= 8):
        raise ValueError("网格行数与列数需在 1 到 8 之间")
    clean_pack = normalize_pack_name(pack_name)
    if not clean_pack:
        raise ValueError("请为新切出的图包填写一个名称")

    image_type(image_bytes)
    with Image.open(io.BytesIO(image_bytes)) as src:
        sheet = ImageOps.exif_transpose(src).convert("RGBA")

    sw, sh = sheet.size
    if sw < c_cnt * 32 or sh < r_cnt * 32:
        raise ValueError("整板图片分辨率过低，无法清晰切分")

    # 1. Strip outer solid background on the full sheet first, then trim outer margin
    if remove_bg:
        sheet = _strip_edge_solid_bg(sheet)
    outer_box = sheet.getbbox()
    if not outer_box:
        raise ValueError("整板图片为空白，无法切分")
    sheet = sheet.crop(outer_box)
    sw, sh = sheet.size

    # 2. Compute horizontal projection (row density) to snap row cuts to real blank valleys
    alpha = sheet.getchannel("A")
    alpha_bytes = alpha.tobytes()
    row_density = [
        sum(1 for b in alpha_bytes[y * sw : (y + 1) * sw] if b > 24)
        for y in range(sh)
    ]
    row_cuts = _find_valley_cuts(row_density, r_cnt)

    meta_list = items if isinstance(items, list) else []
    added = 0
    saved_names: list[str] = []
    idx = 0
    prefix = re.sub(r"[:\[\]\s\x00-\x1f]+", "_", clean_pack).strip("_")[:14]

    for ry in range(r_cnt):
        y0, y1 = row_cuts[ry], row_cuts[ry + 1]
        if y1 - y0 < 8:
            idx += c_cnt
            continue
        row_strip = sheet.crop((0, y0, sw, y1))
        # Trim left/right blank margins per row so misaligned rows still split cleanly
        rb = row_strip.getbbox()
        if not rb:
            idx += c_cnt
            continue
        row_strip = row_strip.crop((rb[0], 0, rb[2], row_strip.height))
        rw, rh = row_strip.size
        r_alpha = row_strip.getchannel("A").tobytes()
        col_density = [
            sum(1 for y in range(rh) if r_alpha[y * rw + x] > 24)
            for x in range(rw)
        ]
        col_cuts = _find_valley_cuts(col_density, c_cnt)

        for cx in range(c_cnt):
            x0, x1 = col_cuts[cx], col_cuts[cx + 1]
            if x1 - x0 < 8:
                idx += 1
                continue
            cell = row_strip.crop((x0, 0, x1, rh))
            if remove_bg:
                cell = _strip_edge_solid_bg(cell)
            bbox = cell.getbbox()
            if not bbox:
                idx += 1
                continue
            cropped = cell.crop(bbox)
            cw, ch = cropped.size
            if cw < 8 or ch < 8:
                idx += 1
                continue

            pad = max(8, int(round(target_size * 0.06)))
            inner = max(16, target_size - 2 * pad)
            scale = min(inner / cw, inner / ch)
            nw = max(1, int(round(cw * scale)))
            nh = max(1, int(round(ch * scale)))
            resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
            canvas.paste(resized, ((target_size - nw) // 2, (target_size - nh) // 2), resized)

            out_buf = io.BytesIO()
            canvas.save(out_buf, format="PNG", optimize=True)
            cell_bytes = out_buf.getvalue()

            meta = meta_list[idx] if idx < len(meta_list) and isinstance(meta_list[idx], dict) else {}
            raw_name = str(meta.get("name") or f"表情{idx + 1:02d}").strip()
            raw_name = re.sub(r"[:\[\]\s\x00-\x1f]+", "_", raw_name).strip("_") or f"表情{idx + 1:02d}"
            if prefix and not raw_name.startswith(prefix + "_"):
                cand_name = f"{prefix}_{raw_name}"[:40]
            else:
                cand_name = raw_name[:40]
            base_cand = cand_name
            suffix_n = 2
            while cand_name in BUILTIN or cand_name in CLAUDE_BUILTIN or db.execute("SELECT 1 FROM stickers WHERE name=?", (cand_name,)).fetchone():
                cand_name = f"{base_cand[:36]}_{suffix_n}"
                suffix_n += 1

            cat = str(meta.get("category") or "自定义").strip() or "自定义"
            kw = str(meta.get("keywords") or raw_name).strip()
            if clean_pack and clean_pack not in kw:
                kw = f"[{clean_pack}] {kw}"
            if save(db, cand_name, cat, kw, cell_bytes, pack=clean_pack):
                added += 1
                saved_names.append(cand_name)
            idx += 1

    if added == 0:
        raise ValueError("未能从整板图片中切出有效表情，请检查行列数或图片内容")
    return dict(added=added, total=r_cnt * c_cnt, pack=display_pack_name(clean_pack), names=saved_names)
