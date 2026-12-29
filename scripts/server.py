import base64
import json
import sys
from pathlib import Path
from compose import compose_sticker
from library import (
    BUILTIN,
    BUILTIN_PACK_CLAUDE,
    CAPTION_MODES,
    CLAUDE_BUILTIN,
    MAX_FONT,
    MAX_IMAGE,
    MAX_PACK,
    ROOT,
    VALID_CANVAS_MODES,
    VALID_SLOT_NAMES,
    check_update,
    connect,
    current_version,
    db_version,
    delete_pack,
    export_pack,
    get_settings,
    import_pack,
    list_packs,
    list_user_fonts,
    lookup,
    normalize_name,
    read_limited,
    rows,
    save,
    save_settings,
    save_user_font,
    search_best,
    slice_sticker_sheet,
    thumb,
    transaction,
    update_layout,
)

URI = "ui://agy-meme/library.html"
MIME = "text/html;profile=mcp-app"


def tool(name, description, fields=(), required=(), meta=None, properties=None):
    props = properties if properties is not None else {s: {"type": "string"} for s in fields}
    schema = dict(type="object", properties=props, required=list(required), additionalProperties=False)
    return dict(name=name, description=description, inputSchema=schema, **({"_meta": meta} if meta else {}))


ui_only = {"ui": {"visibility": ["app"]}}
TOOLS = [
    tool(
        "sticker",
        "发送表情原图或动态贴纸嵌字：text 留空发无字原图，非空则动态嵌字并返回可直接回复的 Markdown。",
        required=["tag"],
        properties={
            "tag": {
                "type": "string",
                "description": "表情名、:暗号:、[表情: 名] 或情绪关键词；未精确命中时自动匹配最相近表情",
            },
            "text": {
                "type": "string",
                "description": "默认留空发无字原图；仅在用户要求配字/斗图、或已开启每张都嵌字模式时传入纯文字短句（2–8 字最佳，上限 20 字，严禁加任何 Emoji，最多 1 处 \\n）",
            },
            "slot": {
                "type": "string",
                "description": "可选文字位置槽位名（如 top/bottom/top-left/top-right），留空自动选槽",
            },
        },
    ),
    tool(
        "library",
        "打开 🐱 表情图库。",
        meta={
            "ui": {"resourceUri": URI},
            "com.google.antigravity/ui": {"entrypoints": [{"type": "aux_pane", "title": "🐱 表情图库"}]},
        },
    ),
    tool("search", "按名称、分类或描述搜索，返回暗号和含义。", ["query"]),
    tool("get_sticker", "取得一张已知表情的含义、原图地址和可直接用于回复的 Markdown。", ["name"], ["name"]),
    tool(
        "collect",
        "应用户明确要求收藏指定本地图片。path 为该附件已确认的绝对路径。",
        required=["name", "path"],
        properties={
            "name": {"type": "string", "description": "自定义表情名称"},
            "path": {"type": "string", "description": "本地图片绝对路径"},
            "category": {"type": "string", "description": "分类名称"},
            "keywords": {"type": "string", "description": "含义或情绪关键词"},
            "slots": {
                "type": "array",
                "items": {"type": "string", "enum": list(VALID_SLOT_NAMES)},
                "description": "可选文字位置槽位名列表（如 top/bottom/top-left/top-right），留空自动分析",
            },
            "color": {"type": "string", "description": "可选主文字色（#RRGGBB 或预设名）"},
            "canvas_mode": {
                "type": "string",
                "enum": list(VALID_CANVAS_MODES),
                "description": "可选画布模式（cutout 透明抠图 / fullbleed 满幅画面）",
            },
            "pack": {"type": "string", "description": "可选所属图包名，留空归入未分类图包"},
        },
    ),
    tool("delete_sticker", "按用户明确指定的完整名称删除一张个人收藏。内置表情受保护。", ["name"], ["name"]),
    tool(
        "update_layout",
        "更新自定义表情的文字位置槽位、默认槽位、主色或画布模式。",
        required=["name"],
        properties={
            "name": {"type": "string", "description": "自定义表情名称"},
            "slots": {
                "type": "array",
                "items": {"type": "string", "enum": list(VALID_SLOT_NAMES)},
                "description": "启用的文字位置槽位名列表",
            },
            "default_slot": {
                "type": "string",
                "enum": list(VALID_SLOT_NAMES),
                "description": "默认文字槽位名",
            },
            "color": {"type": "string", "description": "主文字色（#RRGGBB 或预设名）"},
            "canvas_mode": {
                "type": "string",
                "enum": list(VALID_CANVAS_MODES),
                "description": "画布模式（cutout 透明抠图 / fullbleed 满幅画面）",
            },
        },
    ),
    tool(
        "export_pack",
        "把个人图库或指定图包导出为可分享的 ZIP，返回本机路径。",
        properties={"pack": {"type": "string", "description": "可选图包名，留空导出全部自定义表情"}},
    ),
    tool(
        "import_pack",
        "从用户指定的本机 ZIP 导入 agy-meme 图包。",
        required=["path"],
        properties={
            "path": {"type": "string"},
            "pack": {"type": "string", "description": "可选覆盖导入图包名"},
        },
    ),
    tool(
        "slice_sheet",
        "将本地整板网格表情大图（如 4x4/3x3）自动切图、智能去纯色底并批量导入为独立自定义图包。",
        required=["path", "pack"],
        properties={
            "path": {"type": "string", "description": "本地整板图片绝对路径"},
            "pack": {"type": "string", "description": "新图包名称"},
            "rows": {"type": "integer", "description": "网格行数（1-8，默认 4）"},
            "cols": {"type": "integer", "description": "网格列数（1-8，默认 4）"},
            "remove_bg": {"type": "boolean", "description": "是否自动去除外围纯色背景（默认 true，真透明图自动保留）"},
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "category": {"type": "string"},
                        "keywords": {"type": "string"},
                    },
                },
                "description": "可选按从左到右、从上到下顺序对应的表情名称/分类/关键词列表",
            },
        },
    ),
    tool("list_ui", "选择器列表", ["query", "version"], meta=ui_only),
    tool("thumbnail", "获取指定表情的预览", ["name"], ["name"], meta=ui_only),
    tool(
        "collect_upload",
        "收藏文件选择器选定的图片",
        required=["name", "image"],
        properties={
            "name": {"type": "string"},
            "image": {"type": "string"},
            "preview": {"type": "string"},
            "category": {"type": "string"},
            "keywords": {"type": "string"},
            "pack": {"type": "string"},
            "slots": {
                "type": "array",
                "items": {"type": "string", "enum": list(VALID_SLOT_NAMES)},
            },
            "color": {"type": "string"},
            "canvas_mode": {"type": "string", "enum": list(VALID_CANVAS_MODES)},
        },
        meta=ui_only,
    ),
    tool(
        "import_upload",
        "导入文件选择器选定的图包",
        required=["zip"],
        properties={"zip": {"type": "string"}, "filename": {"type": "string"}, "pack": {"type": "string"}},
        meta=ui_only,
    ),
    tool("delete_pack", "删除指定自定义图包内的全部表情", ["pack"], ["pack"], meta=ui_only),
    tool(
        "check_update",
        "检查 GitHub 是否有新版本 Release",
        properties={"force": {"type": "boolean"}},
        meta=ui_only,
    ),
    tool("get_settings", "读取嵌字档位与自定义字体设置", meta=ui_only),
    tool(
        "update_settings",
        "更新嵌字档位、当前字体或图包开关",
        properties={
            "caption_mode": {"type": "string", "enum": list(CAPTION_MODES)},
            "custom_font": {"type": "string"},
            "enable_claude_pack": {"type": "boolean"},
            "disabled_packs": {"type": "array", "items": {"type": "string"}},
        },
        meta=ui_only,
    ),
    tool(
        "upload_font",
        "导入本地字体文件并设为当前嵌字字体",
        required=["filename", "font"],
        properties={
            "filename": {"type": "string"},
            "font": {"type": "string"},
        },
        meta=ui_only,
    ),
    tool(
        "slice_sheet_upload",
        "上传整板网格表情大图并切图入库为独立图包",
        required=["image", "pack"],
        properties={
            "image": {"type": "string"},
            "pack": {"type": "string"},
            "rows": {"type": "integer"},
            "cols": {"type": "integer"},
            "remove_bg": {"type": "boolean"},
            "items": {"type": "array", "items": {"type": "object"}},
        },
        meta=ui_only,
    ),
]


def decode(s, limit):
    if not isinstance(s, str):
        raise ValueError("无效的 Base64 文件内容")
    if len(s) > 4 * ((limit + 2) // 3):
        raise ValueError("文件过大")
    return base64.b64decode(s, validate=True)


def _parse_slots(raw):
    if raw is None:
        return None
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.replace("、", ",").split(",") if p.strip()]
        return parts or None
    if isinstance(raw, list):
        parts = []
        for item in raw:
            if not isinstance(item, str):
                raise ValueError("slots 必须是槽位名字符串列表")
            val = item.strip()
            if val:
                parts.append(val)
        return parts or None
    raise ValueError("slots 必须是槽位名数组或逗号分隔字符串")


def _filter_rows(all_rows, query):
    q = normalize_name(query).casefold()
    if not q:
        return all_rows
    matches = [s for s in all_rows if q in (s["name"] + s["category"] + s["keywords"]).casefold()]
    if not matches and any(ch.isspace() for ch in q):
        terms = [t for t in q.split() if t]
        matches = [s for s in all_rows if all(t in (s["name"] + s["category"] + s["keywords"]).casefold() for t in terms)]
        if not matches:
            matches = [s for s in all_rows if any(t in (s["name"] + s["category"] + s["keywords"]).casefold() for t in terms)]
    return matches


def _handle_sticker(db, a):
    raw_tag = a.get("tag")
    if not isinstance(raw_tag, str) or not raw_tag.strip():
        raise ValueError("请提供表情名称、暗号或情绪关键词")

    stripped_tag = raw_tag.strip()
    is_token = (
        (len(stripped_tag) >= 3 and stripped_tag.startswith(":") and stripped_tag.endswith(":"))
        or stripped_tag.startswith("[表情")
    )
    norm = normalize_name(raw_tag)

    if norm in BUILTIN:
        matched = norm
        is_custom = False
    elif norm in CLAUDE_BUILTIN and get_settings().get("enable_claude_pack"):
        matched = norm
        is_custom = False
    elif norm and db.execute("SELECT 1 FROM stickers WHERE name=?", (norm,)).fetchone():
        matched = norm
        is_custom = True
    else:
        best, candidates = search_best(db, raw_tag, limit=5)
        if best is not None:
            matched = best["name"]
            is_custom = bool(best.get("custom"))
        else:
            label = norm or stripped_tag
            hint = "、".join(c["name"] for c in candidates[:5])
            if hint:
                raise ValueError(f"未找到匹配「{label}」的表情，试试：{hint}")
            raise ValueError(f"未找到匹配「{label}」的表情")

    caption_text = a.get("text")
    if caption_text is None:
        caption_text = ""
    elif not isinstance(caption_text, str):
        raise ValueError("text 必须是字符串")

    slot = a.get("slot")
    if slot is None:
        slot = None
    elif isinstance(slot, str):
        slot = slot.strip() or None
    else:
        raise ValueError("slot 必须是字符串")

    settings = get_settings()
    caption_mode = settings["caption_mode"]
    if caption_mode == "off":
        caption_text = ""

    if caption_text.strip():
        res = compose_sticker(db, matched, caption_text, slot=slot)
        return {"reply": res["reply"]}

    info = lookup(db, matched)
    out = {"reply": info["reply"]}
    if is_token or is_custom:
        meaning = (info.get("keywords") or "").strip()
        if meaning:
            out["meaning"] = meaning
        else:
            out["original"] = info["original"]
    if caption_mode == "always" and not is_token:
        out["caption_hint"] = "用户已在图库开启「每张都嵌字」模式，下次调用 sticker 时可传入 2-8 字纯文字 text。"
    return out


def invoke(name, a):
    db = connect()
    try:
        if name == "sticker":
            return _handle_sticker(db, a)
        if name == "library":
            return {"message": "已打开 🐱 表情图库。"}
        if name == "search":
            q = (a.get("query") or "").strip()
            return {"stickers": _filter_rows(rows(db), q)}
        if name == "list_ui":
            q = (a.get("query") or "").strip()
            cur_ver = db_version(db)
            req_ver = a.get("version")
            if not q and isinstance(req_ver, str) and req_ver == cur_ver:
                return {"version": cur_ver, "unchanged": True}
            all_rows = rows(db, include_layout=True, include_disabled=True)
            if q:
                all_rows = _filter_rows(all_rows, q)
            return {"version": cur_ver, "unchanged": False, "stickers": all_rows, "packs": list_packs(db)}
        if name == "get_sticker":
            return lookup(db, a["name"])
        if name == "thumbnail":
            return {"url": thumb(db, a["name"])}
        if name == "delete_sticker":
            sticker = normalize_name(a.get("name", ""))
            if sticker in BUILTIN or (sticker in CLAUDE_BUILTIN and not db.execute("SELECT 1 FROM stickers WHERE name=?", (sticker,)).fetchone()):
                raise ValueError("这张是内置表情，不能删除")
            if not sticker:
                raise ValueError("请指定要删除的自定义表情全名")
            with transaction(db):
                deleted = db.execute("DELETE FROM stickers WHERE name=?", (sticker,)).rowcount
            if not deleted:
                raise ValueError("个人图库中没有这张表情")
            return {"deleted": True, "name": sticker}
        if name in ("collect", "collect_upload"):
            data = read_limited(a["path"], MAX_IMAGE) if name == "collect" else decode(a["image"], MAX_IMAGE)
            preview = decode(a["preview"], 256 * 1024) if a.get("preview") else None
            slots = _parse_slots(a.get("slots"))
            color = (a.get("color") or "").strip() or None
            canvas_mode = (a.get("canvas_mode") or "").strip() or None
            pack_name = (a.get("pack") or "").strip() or None
            with transaction(db):
                added = save(
                    db,
                    a["name"],
                    a.get("category", "自定义"),
                    a.get("keywords", ""),
                    data,
                    preview,
                    slots=slots,
                    color=color,
                    canvas_mode=canvas_mode,
                    pack=pack_name,
                )
            return {"added": added, "name": normalize_name(a["name"])}
        if name == "update_layout":
            sticker = normalize_name(a.get("name", ""))
            if not sticker:
                raise ValueError("请指定要更新排版的自定义表情名称")
            slots = _parse_slots(a.get("slots"))
            default_slot = (a.get("default_slot") or "").strip() or None
            color = (a.get("color") or "").strip() or None
            canvas_mode = (a.get("canvas_mode") or "").strip() or None
            with transaction(db):
                return update_layout(
                    db,
                    sticker,
                    slots=slots,
                    default_slot=default_slot,
                    color=color,
                    canvas_mode=canvas_mode,
                )
        if name == "export_pack":
            return export_pack(db, pack=(a.get("pack") or "").strip() or None)
        if name in ("import_pack", "import_upload"):
            if name == "import_pack":
                data = read_limited(a["path"], MAX_PACK)
                fallback_pack = (a.get("pack") or "").strip() or Path(a["path"]).stem
            else:
                data = decode(a["zip"], MAX_PACK)
                raw_fn = (a.get("filename") or "").strip()
                fallback_pack = (a.get("pack") or "").strip() or (Path(raw_fn).stem if raw_fn else "")
            with transaction(db):
                return import_pack(db, data, pack_name=fallback_pack or None)
        if name == "delete_pack":
            with transaction(db):
                return delete_pack(db, a.get("pack", ""))
        if name == "check_update":
            return check_update(force=bool(a.get("force")))
        if name == "get_settings":
            return {**get_settings(), "fonts": list_user_fonts(), "version": current_version()}
        if name == "update_settings":
            updated = save_settings(
                caption_mode=a.get("caption_mode"),
                custom_font=a.get("custom_font"),
                enable_claude_pack=a.get("enable_claude_pack"),
                disabled_packs=a.get("disabled_packs"),
            )
            return {**updated, "fonts": list_user_fonts(), "version": current_version()}
        if name == "upload_font":
            raw = decode(a["font"], MAX_FONT)
            saved_font = save_user_font(a["filename"], raw)
            updated = save_settings(custom_font=saved_font)
            return {**updated, "fonts": list_user_fonts()}
        if name in ("slice_sheet", "slice_sheet_upload"):
            raw = read_limited(a["path"], MAX_IMAGE) if name == "slice_sheet" else decode(a["image"], MAX_IMAGE)
            with transaction(db):
                return slice_sticker_sheet(
                    db,
                    raw,
                    rows_count=int(a.get("rows") or 4),
                    cols_count=int(a.get("cols") or 4),
                    pack_name=a.get("pack", ""),
                    items=a.get("items"),
                    remove_bg=True if a.get("remove_bg") is None else bool(a.get("remove_bg")),
                )
        raise ValueError("未知工具")
    finally:
        db.close()


def dispatch(req):
    method = req["method"]
    p = req.get("params")
    if p is None:
        p = {}
    elif not isinstance(p, dict):
        raise ValueError("params 必须是对象")

    if method == "initialize":
        versions = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
        v = p.get("protocolVersion")
        return dict(
            protocolVersion=v if v in versions else versions[0],
            capabilities={"tools": {}, "resources": {}},
            serverInfo={"name": "agy-meme", "version": current_version()},
        )
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "resources/list":
        return {"resources": [{"uri": URI, "name": "🐱 表情图库", "mimeType": MIME}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read" and p.get("uri") == URI:
        return {"contents": [{"uri": URI, "mimeType": MIME, "text": (ROOT / "scripts/panel.html").read_text("utf8")}]}
    if method == "tools/call":
        try:
            args = p.get("arguments")
            if args is None:
                args = {}
            elif not isinstance(args, dict):
                raise ValueError("arguments 必须是对象")
            data = invoke(p["name"], args)
            summary = data.get("message") or ("已加载预览" if "url" in data else json.dumps(data, ensure_ascii=False))
            return {"content": [{"type": "text", "text": summary}], "structuredContent": data}
        except Exception as e:
            return {"isError": True, "content": [{"type": "text", "text": str(e)}]}
    raise KeyError(method)


def check_desktop_status():
    try:
        from desktop import auto_repatch
        auto_repatch()
    except Exception as error:
        print("agy-meme：桌面状态检查失败：" + str(error), file=sys.stderr)


if __name__ == "__main__":
    from threading import Thread
    Thread(target=check_desktop_status, daemon=True).start()
    for line in sys.stdin:
        req = {}
        try:
            req = json.loads(line)
            if "id" not in req:
                continue
            reply = {"result": dispatch(req)}
        except KeyError as e:
            reply = {"error": {"code": -32601, "message": str(e)}}
        except Exception as e:
            reply = {"error": {"code": -32603, "message": str(e)}}
        print(json.dumps({"jsonrpc": "2.0", "id": req.get("id"), **reply}, ensure_ascii=False), flush=True)
