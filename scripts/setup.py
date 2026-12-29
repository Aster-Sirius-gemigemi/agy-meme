import errno
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COPY_IGNORES = (
    ".git",
    ".gitignore",
    ".gitattributes",
    "__pycache__",
    "*.pyc",
    "*.pyo",
    ".venv",
    ".pytest_cache",
    ".DS_Store",
    "Thumbs.db",
)
LOCK_MESSAGE = (
    "Failed to update or remove agy-meme because files in the plugin directory are currently locked. "
    "Please completely close Antigravity (and any running MCP Python process), then re-run install/uninstall.\n"
    "无法更新或卸载 agy-meme：插件目录正被进程占用。请先完全关闭 Antigravity（以及仍在运行的 MCP Python 进程），然后重新执行安装或卸载。"
)


def _is_file_lock_error(err: OSError) -> bool:
    if isinstance(err, PermissionError):
        return True
    if getattr(err, "winerror", None) in (5, 32, 33):
        return True
    return getattr(err, "errno", None) in (errno.EACCES, errno.EPERM, errno.EBUSY)


def _venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    py3 = venv_dir / "bin" / "python3"
    return py3 if py3.exists() or not (venv_dir / "bin" / "python").exists() else (venv_dir / "bin" / "python")


def setup_venv(target: Path) -> bool:
    venv_dir = target / ".venv"
    venv_py = _venv_python(venv_dir)
    uv = shutil.which("uv")
    if uv:
        try:
            subprocess.run([uv, "venv", str(venv_dir)], check=True)
            venv_py = _venv_python(venv_dir)
            subprocess.run(
                [uv, "pip", "install", "--python", str(venv_py), "pillow", "fonttools"],
                check=True,
            )
            print(f"Created .venv with pillow & fonttools via uv at {venv_dir}")
            return True
        except (OSError, subprocess.SubprocessError) as err:
            print(f"Warning: uv venv setup failed ({err}); falling back to python -m venv.", file=sys.stderr)
            shutil.rmtree(venv_dir, ignore_errors=True)

    try:
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
        venv_py = _venv_python(venv_dir)
        subprocess.run(
            [str(venv_py), "-m", "pip", "install", "--only-binary=:all:", "pillow", "fonttools"],
            check=True,
        )
        print(f"Created .venv with pillow & fonttools via pip at {venv_dir}")
        return True
    except (OSError, subprocess.SubprocessError) as err:
        shutil.rmtree(venv_dir, ignore_errors=True)
        print(
            f"Warning: failed to set up .venv with Pillow/fonttools ({err}).\n"
            "The original sticker library still works normally; dynamic sticker captioning requires Pillow.\n"
            "警告：未能自动创建内置 .venv 依赖环境。原图表情库仍可正常使用；如需动态贴纸嵌字功能，请联网后手动安装 Pillow：\n"
            f'  "{sys.executable}" -m venv "{venv_dir}" && "{venv_py}" -m pip install --only-binary=:all: pillow fonttools',
            file=sys.stderr,
        )
        return False


def _is_managed_install(target: Path) -> bool:
    marker = target / ".agy-meme-install"
    manifest = target / "plugin.json"
    if not marker.is_file() or not manifest.is_file():
        return False
    try:
        return json.loads(manifest.read_text("utf8")).get("name") == "agy-meme"
    except (OSError, ValueError):
        return False


def main(action: str, plugins_dir=None):
    plugins = Path(plugins_dir) if plugins_dir is not None else (Path.home() / ".gemini/config/plugins")
    plugins.mkdir(parents=True, exist_ok=True)
    target = plugins / "agy-meme"
    if target.is_symlink() or target.resolve().parent != plugins.resolve():
        raise ValueError("Unexpected plugin target.")
    if target.exists() and not _is_managed_install(target):
        raise ValueError("An unmanaged agy-meme folder already exists.")

    if action == "uninstall":
        if target.exists():
            try:
                shutil.rmtree(target)
            except OSError as err:
                if _is_file_lock_error(err):
                    print(LOCK_MESSAGE, file=sys.stderr)
                    raise PermissionError(LOCK_MESSAGE) from err
                raise
        print("agy-meme removed. Personal stickers retained.")
        return

    if action != "install":
        raise ValueError("Expected install or uninstall.")
    if ROOT.resolve() == target.resolve():
        print("Already installed.")
        return

    tmp_path = Path(tempfile.mkdtemp(dir=plugins, prefix=".agy-meme-stage-"))
    stage = tmp_path / "new"
    previous = tmp_path / "previous"
    swapped = False
    try:
        shutil.copytree(ROOT, stage, ignore=shutil.ignore_patterns(*COPY_IGNORES))
        (stage / ".agy-meme-install").write_text("agy-meme\n", "ascii")
        if target.exists():
            try:
                target.rename(previous)
            except OSError as err:
                if _is_file_lock_error(err):
                    print(LOCK_MESSAGE, file=sys.stderr)
                    raise PermissionError(LOCK_MESSAGE) from err
                raise
        try:
            stage.rename(target)
            swapped = True
        except OSError as err:
            if previous.exists() and not target.exists():
                try:
                    previous.rename(target)
                except OSError:
                    pass
            if _is_file_lock_error(err):
                print(LOCK_MESSAGE, file=sys.stderr)
                raise PermissionError(LOCK_MESSAGE) from err
            raise
    finally:
        if swapped or not previous.exists() or target.exists():
            shutil.rmtree(tmp_path, ignore_errors=True)

    setup_venv(target)
    print("agy-meme installed. Open Customizations > Installed, or restart Antigravity.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: setup.py <install|uninstall>", file=sys.stderr)
        sys.exit(2)
    try:
        main(sys.argv[1])
    except PermissionError:
        sys.exit(1)
