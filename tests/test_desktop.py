import contextlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import desktop


def sample_asar():
    payload = bytearray()
    def entry(data):
        start = len(payload)
        payload.extend(data)
        return {"offset": str(start), "size": len(data)}
    tree = {"files": {"package.json": entry(b'{"name":"antigravity","main":"dist/main.js"}'),
                      "dist": {"files": {"preload.js": entry(b'const ipcRenderer = true;'),
                                         "main.js": entry(b'require("electron");')}}}}
    header = json.dumps(tree, separators=(",", ":")).encode()
    padded = (len(header) + 3) & ~3
    return struct.pack("<4I", 4, padded+8, padded+4, len(header)) + header + bytes(padded-len(header)) + payload


class DesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.res = self.home / "App/resources"
        self.bin = self.res / "bin"
        self.bin.mkdir(parents=True)
        self.target = self.res / "app.asar"
        self.original = sample_asar()
        self.target.write_bytes(self.original)
        self.binary = self.bin / "language_server"
        with zipfile.ZipFile(self.binary, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("bundle/main.js", b" ".join(t for tags in desktop.FEATURES.values() for t in tags))
        env = mock.patch.dict(os.environ, {"PLUGIN_DATA": str(self.home/"data"), "AGY_APP_ASAR":str(self.target)})
        env.start()
        self.addCleanup(env.stop)
        fake_home = mock.patch.object(desktop,"user_home",return_value=self.home)
        self.home_patch=fake_home
        fake_home.start()
        self.addCleanup(fake_home.stop)

    def run_action(self, action):
        with contextlib.redirect_stdout(io.StringIO()):
            desktop.run(action)

    def test_install_uninstall(self):
        self.run_action("install")
        patched = self.target.read_bytes()
        state = desktop.state_path()
        self.assertEqual(json.loads(state.read_text("utf8")), {"enabled":True,"target":str(self.target.resolve())})
        times = [f.stat().st_mtime_ns for f in (state,self.target)]
        self.run_action("install")
        self.assertEqual(times,[f.stat().st_mtime_ns for f in (state,self.target)])
        self.assertEqual(self.target.read_bytes(),patched)
        self.run_action("uninstall")
        self.run_action("uninstall")
        self.assertEqual(self.target.read_bytes(), self.original)
        self.assertFalse(state.exists())
        desktop.check_status()
        self.assertEqual(self.target.read_bytes(), self.original)

    def test_upgrade_from_v1_reader_patch(self):
        v1_block = b"\n// AGY_MEME_COLLECTION_READER_V1\n;(() => {\n  const x = 1;\n})();\n"
        base_main = b'require("electron");'
        patched_v1 = base_main + v1_block
        upgraded = desktop.managed_main(patched_v1, installing=True)
        self.assertNotIn(b"// AGY_MEME_COLLECTION_READER_V1", upgraded)
        self.assertIn(desktop.READER_V2_BEGIN, upgraded)
        self.assertIn(desktop.READER_V2_END, upgraded)
        self.assertEqual(desktop.managed_main(upgraded, installing=True), upgraded)
        self.assertEqual(desktop.managed_main(upgraded, installing=False), base_main)
        self.assertEqual(desktop.managed_main(patched_v1, installing=False), base_main)

    def test_update_detection_and_manual_repair(self):
        self.run_action("install")
        with mock.patch.object(desktop,"verify_ui",side_effect=AssertionError): desktop.check_status()
        self.target.write_bytes(self.original)
        with contextlib.redirect_stderr(io.StringIO()) as err: desktop.check_status()
        self.assertIn("补丁缺失",err.getvalue())
        self.assertEqual(self.target.read_bytes(), self.original)
        self.run_action("install")
        self.assertIn(desktop.base.begin,self.target.read_bytes())

    def test_needs_sudo(self):
        self.run_action("install")
        self.target.write_bytes(self.original)
        with mock.patch.object(sys,"platform","linux"), mock.patch("os.access",return_value=False), contextlib.redirect_stderr(io.StringIO()):
            desktop.check_status()
        self.assertTrue(json.loads(desktop.state_path().read_text("utf8"))["needs_sudo"])
        self.assertEqual(self.target.read_bytes(),self.original)
        self.run_action("uninstall")
        self.assertFalse(desktop.state_path().exists())

    def test_verify_candidates(self):
        (self.bin/"language_server.exe").write_bytes(b"bad candidate")
        self.binary.rename(self.bin/"language_server_linux_arm64")
        desktop.verify_ui(self.res)
        (self.bin/"language_server_linux_arm64").unlink()
        with self.assertRaises(ValueError): self.run_action("install")
        self.assertFalse(desktop.state_path().exists())
        self.assertEqual(self.target.read_bytes(),self.original)

    def test_paths(self):
        with mock.patch.dict(os.environ, {"AGY_APP_ASAR":"missing"}):
            self.assertEqual(desktop.find_target(self.res.parent),self.target.resolve())
        with mock.patch.dict(os.environ, {"AGY_APP_ASAR":"","LOCALAPPDATA":str(self.home)}):
            with mock.patch.object(sys,"platform","win32"):
                target=self.home/"Programs/antigravity/resources/app.asar"
                target.parent.mkdir(parents=True);target.touch()
                self.assertEqual(desktop.find_target(),target.resolve())
            with mock.patch.object(sys,"platform","linux"), mock.patch("shutil.which",return_value=str(self.res.parent/"bin/antigravity")):
                self.assertEqual(desktop.find_target(), self.target.resolve())

    def test_sudo_state_location(self):
        account=SimpleNamespace(pw_dir=str(self.home/"original"))
        self.home_patch.stop()
        with mock.patch.object(desktop,"sudo_account",return_value=account), mock.patch.dict(os.environ,{"PLUGIN_DATA":""}):
            self.assertEqual(desktop.state_path(),Path(account.pw_dir)/".gemini/config/agy-meme-data/desktop-state.json")

    def test_auto_repatch_and_uninstall_no_revive(self):
        self.run_action("install")
        self.target.write_bytes(self.original)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = desktop.auto_repatch(spawn_watcher=False)
        self.assertEqual(result, "repatched")
        self.assertEqual(out.getvalue(), "")
        self.assertIn("自动回补", err.getvalue())
        self.assertIn(desktop.base.begin, self.target.read_bytes())
        self.run_action("uninstall")
        self.assertEqual(desktop.auto_repatch(spawn_watcher=False), "disabled")
        self.assertEqual(self.target.read_bytes(), self.original)

    def test_auto_repatch_windows_locked_spawns_watcher(self):
        self.run_action("install")
        self.target.write_bytes(self.original)
        with mock.patch.object(sys, "platform", "win32"), \
             mock.patch.object(desktop, "run", side_effect=PermissionError("locked")), \
             mock.patch.object(desktop, "spawn_watch_repatch") as spawner, \
             contextlib.redirect_stderr(io.StringIO()) as err:
            result = desktop.auto_repatch(spawn_watcher=True)
        self.assertEqual(result, "watching")
        spawner.assert_called_once_with(self.target.resolve())
        self.assertIn("退出客户端后自动回补", err.getvalue())

    def test_watch_repatch_recovers_after_unlock(self):
        self.run_action("install")
        self.target.write_bytes(self.original)
        real_run = desktop.run
        calls = {"n": 0}
        def flaky_run(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise PermissionError("busy")
            return real_run(*args, **kwargs)
        with mock.patch.object(desktop, "run", side_effect=flaky_run):
            result = desktop.watch_repatch(str(self.target), interval=0.01, timeout=2.0)
        self.assertEqual(result, "repatched")
        self.assertEqual(calls["n"], 2)
        self.assertIn(desktop.base.begin, self.target.read_bytes())

    def test_mcp_protocol(self):
        self.run_action("install")
        self.target.write_bytes(self.original)
        proc=subprocess.Popen([sys.executable,"-B","-X","utf8",str(SCRIPTS/"server.py")],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            proc.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
            proc.stdin.flush()
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                try:
                    self.assertIn("自动回补",pool.submit(proc.stderr.readline).result(timeout=8).decode("utf8"))
                finally:
                    proc.stdin.close()
            self.assertEqual(proc.wait(8),0)
            self.assertEqual([json.loads(x) for x in proc.stdout.readlines()],[{"jsonrpc":"2.0","id":1,"result":{}}])
            self.assertIn(desktop.base.begin, self.target.read_bytes())
        finally:
            proc.kill();proc.wait()
            proc.stdout.close();proc.stderr.close()

if __name__ == "__main__":
    unittest.main()
