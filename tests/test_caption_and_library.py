import base64
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - stdlib-only environment fallback
    Image = ImageDraw = None

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

MINIMAL_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=="
)


def _reply_path(reply: str) -> Path:
    assert reply.startswith("![agy-meme · 表情](") and reply.endswith(")")
    parsed = urllib.parse.urlparse(reply[len("![agy-meme · 表情](") : -1])
    assert parsed.scheme == "file"
    return Path(urllib.request.url2pathname(parsed.path))


def _sample_images() -> tuple[bytes, bytes]:
    if Image is None:
        return MINIMAL_PNG, MINIMAL_PNG
    cut = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    ImageDraw.Draw(cut).ellipse((20, 120, 130, 240), fill=(225, 70, 95, 255))
    b1 = io.BytesIO()
    cut.save(b1, format="PNG")

    full = Image.new("RGB", (320, 240), (25, 38, 82))
    draw = ImageDraw.Draw(full)
    for y in range(90, 240, 8):
        draw.rectangle((0, y, 320, y + 4), fill=(235, 235, 235))
    b2 = io.BytesIO()
    full.save(b2, format="JPEG", quality=88)
    return b1.getvalue(), b2.getvalue()


class CaptionAndLibraryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root_tmp = Path(self._tmp.name)
        self.data_dir = self.root_tmp / "plugin_data"
        self.fake_home = self.root_tmp / "home"
        self.fake_home.mkdir(parents=True, exist_ok=True)
        env_patch = mock.patch.dict(os.environ, {"PLUGIN_DATA": str(self.data_dir)})
        env_patch.start()
        self.addCleanup(env_patch.stop)
        home_patch = mock.patch.object(Path, "home", return_value=self.fake_home)
        home_patch.start()
        self.addCleanup(home_patch.stop)

    def test_schema_migration_and_desktop_readonly_compat(self):
        import library

        db_file = self.data_dir / "collection.sqlite3"
        db_file.parent.mkdir(parents=True, exist_ok=True)
        cut_png, _ = _sample_images()
        con = sqlite3.connect(db_file)
        con.execute("CREATE TABLE stickers(name TEXT PRIMARY KEY, category TEXT, keywords TEXT, ext TEXT, image BLOB, preview BLOB)")
        con.execute("INSERT INTO stickers VALUES(?,?,?,?,?,?)", ("旧图", "自定义", "老描述", "png", cut_png, None))
        con.commit()
        con.close()

        db = library.connect()
        try:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
            cols = [r["name"] for r in db.execute("PRAGMA table_info(stickers)").fetchall()]
            self.assertIn("layout_json", cols)
            self.assertIn("pack", cols)
            with library.transaction(db):
                with library.transaction(db):
                    self.assertTrue(library.save(db, "新图", "开心", "迁移新增", cut_png))
        finally:
            db.close()

        self.assertFalse((self.data_dir / "collection.sqlite3-wal").exists())
        node_bin = shutil.which("node")
        if node_bin:
            script = (
                "const {DatabaseSync}=require('node:sqlite');"
                "const db=new DatabaseSync(process.argv[1],{readOnly:true});"
                "const rows=db.prepare('SELECT name,category,keywords FROM stickers ORDER BY rowid').all();"
                "const p=db.prepare('SELECT coalesce(preview,image) AS b FROM stickers WHERE name=?').get('新图');"
                "db.close();"
                "console.log(JSON.stringify({names:rows.map(r=>r.name),len:Buffer.from(p.b).length}));"
            )
            res = subprocess.run([node_bin, "-e", script, str(db_file)], capture_output=True, text=True, encoding="utf-8", check=True)
            out = json.loads(res.stdout)
            self.assertEqual(out["names"], ["旧图", "新图"])
            self.assertLess(out["len"], 15 * 1024)

    def test_sticker_protocol_versioning_and_layout_update(self):
        import server

        cfg = json.loads((ROOT / "mcp_config.json").read_text("utf-8"))
        eager = [k for k, v in cfg["mcpServers"]["stickers"].get("tools", {}).items() if v.get("eager")]
        self.assertEqual(eager, ["sticker"])

        r_builtin = server.invoke("sticker", {"tag": "元气招手"})
        self.assertEqual(set(r_builtin.keys()), {"reply"})
        self.assertTrue(_reply_path(r_builtin["reply"]).is_file())

        r_token = server.invoke("sticker", {"tag": ":元气招手:"})
        self.assertIn("meaning", r_token)
        self.assertNotIn("original", r_token)

        r_fuzzy = server.invoke("sticker", {"tag": "招手打招呼"})
        self.assertIn("reply", r_fuzzy)
        with self.assertRaisesRegex(ValueError, "试试："):
            server.invoke("sticker", {"tag": "完全不存在的词xyz987"})

        v0 = server.invoke("list_ui", {})["version"]
        self.assertTrue(server.invoke("list_ui", {"version": v0})["unchanged"])

        cut_png, _ = _sample_images()
        b64 = base64.b64encode(cut_png).decode()
        server.invoke("collect_upload", {"name": "盲盒图", "image": b64, "category": "测试", "keywords": ""})
        r_blind = server.invoke("sticker", {"tag": "盲盒图"})
        self.assertIn("original", r_blind)
        self.assertEqual(len(_reply_path(r_blind["reply"]).stem), 12)

        v1 = server.invoke("list_ui", {"version": v0})
        self.assertFalse(v1["unchanged"])
        server.invoke("update_layout", {"name": "盲盒图", "slots": ["top", "bottom"], "default_slot": "bottom", "color": "#ff5500"})
        self.assertFalse(server.invoke("list_ui", {"version": v1["version"]})["unchanged"])

    @unittest.skipIf(Image is None, "Pillow required for dynamic caption rendering")
    def test_dynamic_caption_multislot_cache_and_guardrails(self):
        import compose
        import library
        import server

        cut_png, full_jpg = _sample_images()
        db = library.connect()
        try:
            with library.transaction(db):
                library.save(db, "抠图测", "测试", "透明", cut_png)
                library.save(db, "满幅测", "测试", "不透明", full_jpg)
            cut_layout = library.get_layout(db, "抠图测")
            full_layout = library.get_layout(db, "满幅测")
            self.assertEqual(cut_layout["canvasMode"], "cutout")
            self.assertEqual(full_layout["canvasMode"], "fullbleed")
            self.assertGreaterEqual(len(cut_layout["slots"]), 2)
        finally:
            db.close()

        r1 = server.invoke("sticker", {"tag": "元气招手", "text": "验收通过🎉"})
        out_path = _reply_path(r1["reply"])
        with Image.open(out_path) as im:
            self.assertEqual(im.size, (320, 320))

        old_t = time.time() - 600
        os.utime(out_path, (old_t, old_t))
        db = library.connect()
        try:
            res2 = compose.compose_sticker(db, "元气招手", "验收通过")
            self.assertTrue(res2["cached"])
            res_full = compose.compose_sticker(db, "满幅测", "第一行\n第二行")
            self.assertTrue(_reply_path(res_full["reply"]).is_file())
        finally:
            db.close()
        self.assertGreater(out_path.stat().st_mtime, old_t + 100)

        with self.assertRaises(ValueError):
            server.invoke("sticker", {"tag": "元气招手", "text": "🎉🔥✨"})
        with self.assertRaises(ValueError):
            server.invoke("sticker", {"tag": "元气招手", "text": "这是一段超过二十个视觉字符限制的超长测试文案内容"})

    def test_no_pillow_graceful_degradation(self):
        snippet = (
            "import builtins, json, sys;"
            "real_imp = builtins.__import__;"
            "builtins.__import__ = lambda n, *a, **k: (_ for _ in ()).throw(ImportError('no PIL')) if n=='PIL' or n.startswith('PIL.') else real_imp(n, *a, **k);"
            "sys.path.insert(0, sys.argv[1]);"
            "import server;"
            "orig = server.dispatch({'method':'tools/call','params':{'name':'sticker','arguments':{'tag':'元气招手'}}});"
            "cap = server.dispatch({'method':'tools/call','params':{'name':'sticker','arguments':{'tag':'元气招手','text':'测试'}}});"
            "print(json.dumps({'orig': orig, 'cap': cap}))"
        )
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-c", snippet, str(SCRIPTS)],
            capture_output=True, text=True, env={**os.environ, "PLUGIN_DATA": str(self.root_tmp / "nopil")}, check=True,
        )
        out = json.loads(proc.stdout)
        self.assertFalse(out["orig"].get("isError"))
        self.assertTrue(out["cap"].get("isError"))
        self.assertIn("Pillow", out["cap"]["content"][0]["text"])

    def test_pack_layout_bidirectional_compat(self):
        import library

        cut_png, full_jpg = _sample_images()
        layout = {
            "canvasMode": "fullbleed",
            "defaultSlot": "bottom",
            "color": "#11AA55",
            "slots": {"top": library.SLOT_PRESETS["fullbleed"]["top"], "bottom": library.SLOT_PRESETS["fullbleed"]["bottom"]},
        }
        db = library.connect()
        try:
            with library.transaction(db):
                library.save(db, "带排版图", "分享", "测试", full_jpg, layout=layout)
            zip_bytes = Path(library.export_pack(db)["path"]).read_bytes()
        finally:
            db.close()

        legacy_buf = io.BytesIO()
        with zipfile.ZipFile(legacy_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("images/0.png", cut_png)
            zf.writestr("pack.json", json.dumps({"format": "agy-meme/1", "stickers": [{"name": "旧包图", "category": "旧", "keywords": "旧", "file": "images/0.png"}]}))

        with mock.patch.dict(os.environ, {"PLUGIN_DATA": str(self.root_tmp / "reimport")}):
            db2 = library.connect()
            try:
                with library.transaction(db2):
                    self.assertEqual(library.import_pack(db2, zip_bytes)["added"], 1)
                    self.assertEqual(library.import_pack(db2, legacy_buf.getvalue())["added"], 1)
                self.assertEqual(library.get_layout(db2, "带排版图")["defaultSlot"], "bottom")
                self.assertIn("slots", library.get_layout(db2, "旧包图"))
            finally:
                db2.close()

    def test_setup_install_and_font_license_compliance(self):
        import setup

        font_file = ROOT / "assets/fonts/ResourceHanRoundedCN-Heavy.ttf"
        license_file = ROOT / "assets/fonts/OFL-License.txt"
        self.assertTrue(font_file.is_file())
        self.assertEqual(hashlib.sha256(font_file.read_bytes()).hexdigest(), "dfc757d9c5ae597cac15b12a51a1cee07af500cc8cf7439b243e1bb94b2b1f83")
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", license_file.read_text("utf-8"))

        plugins_dir = self.root_tmp / "plugins"
        with mock.patch.object(setup, "setup_venv") as mock_venv, mock.patch.object(sys, "stdout", io.StringIO()):
            setup.main("install", plugins_dir=plugins_dir)
            target = plugins_dir / "agy-meme"
            mock_venv.assert_called_once_with(target)
            self.assertTrue((target / "assets/fonts/OFL-License.txt").is_file())
            self.assertFalse((target / ".git").exists())
            self.assertFalse((target / ".venv").exists())
            setup.main("uninstall", plugins_dir=plugins_dir)
            self.assertFalse(target.exists())

    def test_caption_mode_and_custom_font_settings(self):
        import server

        s0 = server.invoke("get_settings", {})
        self.assertEqual(s0["caption_mode"], "moderate")
        self.assertEqual(s0["custom_font"], "")
        self.assertEqual(s0["fonts"], [])

        s_off = server.invoke("update_settings", {"caption_mode": "off"})
        self.assertEqual(s_off["caption_mode"], "off")
        r_off = server.invoke("sticker", {"tag": "元气招手", "text": "不应嵌字"})
        self.assertNotIn("generated", r_off["reply"])

        s_all = server.invoke("update_settings", {"caption_mode": "always"})
        self.assertEqual(s_all["caption_mode"], "always")
        r_hint = server.invoke("sticker", {"tag": "元气招手"})
        self.assertIn("caption_hint", r_hint)

        font_bytes = (ROOT / "assets/fonts/ResourceHanRoundedCN-Heavy.ttf").read_bytes()
        s_font = server.invoke(
            "upload_font",
            {"filename": "测试可爱体.ttf", "font": base64.b64encode(font_bytes).decode()},
        )
        self.assertEqual(s_font["custom_font"], "测试可爱体.ttf")
        self.assertIn("测试可爱体.ttf", s_font["fonts"])

        if Image is not None:
            server.invoke("update_settings", {"caption_mode": "moderate"})
            r_cap = server.invoke("sticker", {"tag": "元气招手", "text": "换字体啦"})
            self.assertTrue(_reply_path(r_cap["reply"]).is_file())

    def test_multipack_builtin_claude_and_update_check(self):
        import library
        import server

        self.assertEqual(len(library.CLAUDE_BUILTIN), 64)
        ui0 = server.invoke("list_ui", {})
        pack_names = [p["name"] for p in ui0["packs"]]
        self.assertIn(library.BUILTIN_PACK_HAKIMI, pack_names)
        self.assertIn(library.BUILTIN_PACK_CLAUDE, pack_names)
        claude_meta = next(p for p in ui0["packs"] if p["name"] == library.BUILTIN_PACK_CLAUDE)
        self.assertFalse(claude_meta["enabled"])

        server.invoke("update_settings", {"enable_claude_pack": True})
        r_cl = server.invoke("sticker", {"tag": "claude_元气招手"})
        self.assertTrue(_reply_path(r_cl["reply"]).is_file())

        cut_png, full_jpg = _sample_images()
        b64_a = base64.b64encode(cut_png).decode()
        b64_b = base64.b64encode(full_jpg).decode()
        server.invoke("collect_upload", {"name": "散图1", "image": b64_a, "category": "测试", "keywords": "a"})
        server.invoke("collect_upload", {"name": "包图1", "image": b64_b, "category": "测试", "keywords": "b", "pack": "测试专辑"})

        ui1 = server.invoke("list_ui", {})
        p_map = {p["name"]: p["count"] for p in ui1["packs"]}
        self.assertEqual(p_map[library.UNCLASSIFIED_PACK], 1)
        self.assertEqual(p_map["测试专辑"], 1)

        exp = server.invoke("export_pack", {"pack": "测试专辑"})
        self.assertEqual(exp["count"], 1)
        self.assertEqual(exp["pack"], "测试专辑")

        del_res = server.invoke("delete_pack", {"pack": "测试专辑"})
        self.assertEqual(del_res["deleted"], 1)

        with mock.patch.object(library.urllib.request, "urlopen", side_effect=OSError("offline")):
            u = server.invoke("check_update", {"force": True})
            self.assertFalse(u["checked"])
            self.assertEqual(u["current"], library.current_version())

    @unittest.skipIf(Image is None, "Pillow required for sheet slicing")
    def test_workshop_slice_sheet_and_edge_bg_removal(self):
        import server
        from PIL import ImageDraw

        # Build an OFF-CENTER 2x2 white-background sheet with huge asymmetric margin & uneven row spacing
        sheet = Image.new("RGB", (500, 500), (255, 255, 255))
        draw = ImageDraw.Draw(sheet)
        colors = [(220, 60, 120), (60, 140, 220), (80, 190, 90), (230, 150, 40)]
        for idx, (cx, cy) in enumerate([(140, 110), (310, 110), (190, 350), (380, 350)]):
            draw.ellipse((cx - 55, cy - 55, cx + 55, cy + 55), fill=colors[idx])
            draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=(255, 255, 255))
        buf = io.BytesIO()
        sheet.save(buf, format="PNG")

        items = [
            {"name": "元气招手", "category": "测试", "keywords": "招手"},
            {"name": "工坊二号", "category": "测试", "keywords": "开心"},
            {"name": "工坊三号", "category": "测试", "keywords": "贴贴"},
            {"name": "工坊四号", "category": "测试", "keywords": "比心"},
        ]
        res = server.invoke(
            "slice_sheet_upload",
            {
                "image": base64.b64encode(buf.getvalue()).decode(),
                "pack": "我的测试包",
                "rows": 2,
                "cols": 2,
                "remove_bg": True,
                "items": items,
            },
        )
        self.assertEqual(res["added"], 4)
        self.assertEqual(res["pack"], "我的测试包")
        # Every sliced sticker should consistently carry the pack prefix
        for n in res["names"]:
            self.assertTrue(n.startswith("我的测试包_"), f"Missing pack prefix: {n}")

        # Verify output is 256x256 RGBA, outer corner is transparent, inner highlight stays opaque
        info = server.invoke("get_sticker", {"name": res["names"][1]})
        out_path = _reply_path(info["reply"])
        with Image.open(out_path) as cell_im:
            self.assertEqual(cell_im.size, (256, 256))
            self.assertEqual(cell_im.mode, "RGBA")
            self.assertEqual(cell_im.getpixel((0, 0))[3], 0)
            self.assertEqual(cell_im.getpixel((128, 128))[3], 255)


if __name__ == "__main__":
    unittest.main()
