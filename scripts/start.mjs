import {existsSync} from 'node:fs';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';

const isWin = process.platform === 'win32';
const script = fileURLToPath(new URL('./server.py', import.meta.url));
const venvPythonw = isWin
  ? fileURLToPath(new URL('../.venv/Scripts/pythonw.exe', import.meta.url))
  : null;
const venvPython = fileURLToPath(
  new URL(isWin ? '../.venv/Scripts/python.exe' : '../.venv/bin/python3', import.meta.url),
);
const fallbacks = isWin
  ? [['py', '-3'], ['python']]
  : [['python3'], ['/opt/homebrew/bin/python3'], ['/usr/local/bin/python3']];
const venvRuntimes = [];
if (venvPythonw && existsSync(venvPythonw)) venvRuntimes.push([venvPythonw]);
if (existsSync(venvPython)) venvRuntimes.push([venvPython]);
const runtimes = [...venvRuntimes, ...fallbacks];

let currentChild = null;
let terminating = false;

function forwardSignal(signal) {
  terminating = true;
  if (currentChild && !currentChild.killed) {
    try {
      currentChild.kill(signal);
    } catch {
      // Child process may have already exited.
    }
  }
}

process.once('SIGTERM', () => forwardSignal('SIGTERM'));
process.once('SIGINT', () => forwardSignal('SIGINT'));

function launch(index) {
  const [command, ...flags] = runtimes[index];
  const child = spawn(command, [...flags, '-B', '-X', 'utf8', script], {
    stdio: 'inherit',
    windowsHide: true,
  });
  currentChild = child;
  let fellThrough = false;

  const tryFallback = () => {
    if (fellThrough || terminating || index + 1 >= runtimes.length) return false;
    fellThrough = true;
    launch(index + 1);
    return true;
  };

  child.once('error', error => {
    if (error.code === 'ENOENT' && tryFallback()) return;
    console.error(error.message);
    process.exitCode = 1;
  });

  child.once('exit', (code, signal) => {
    if (fellThrough) return;
    if (isWin && code === 9009 && tryFallback()) return;
    process.exitCode = signal ? 1 : (code ?? 1);
  });
}

launch(0);
