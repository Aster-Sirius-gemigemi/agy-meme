// agy-meme runtime sidecar: discovers Antigravity's local DevToolsActivePort
// and mounts the sticker picker + 136px AI sticker CSS without modifying app.asar.
import { randomBytes } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const PLUGIN_ROOT = resolve(HERE, '..', '..');
const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '[::1]']);

export function defaultPortFile(platform = process.platform, env = process.env, home = homedir()) {
  if (env.AGY_DEVTOOLS_PORT_FILE) return env.AGY_DEVTOOLS_PORT_FILE;
  if (platform === 'darwin') {
    return join(home, 'Library', 'Application Support', 'Antigravity', 'DevToolsActivePort');
  }
  if (platform === 'win32') {
    return join(env.APPDATA || join(home, 'AppData', 'Roaming'), 'Antigravity', 'DevToolsActivePort');
  }
  return join(env.XDG_CONFIG_HOME || join(home, '.config'), 'Antigravity', 'DevToolsActivePort');
}

export function defaultDatabasePaths(env = process.env, home = homedir()) {
  const list = [];
  if (env.PLUGIN_DATA) list.push(join(env.PLUGIN_DATA, 'collection.sqlite3'));
  list.push(
    join(home, '.gemini', 'antigravity', 'plugin_data', 'agy-meme', 'collection.sqlite3'),
    join(home, '.gemini', 'config', 'agy-meme-data', 'collection.sqlite3'),
  );
  return [...new Set(list)];
}

export function detectMime(bytes) {
  if (!bytes || bytes.length < 12) return null;
  if (bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) return 'image/png';
  if (bytes[0] === 0xff && bytes[1] === 0xd8) return 'image/jpeg';
  if (bytes.subarray(0, 3).toString('ascii') === 'GIF') return 'image/gif';
  if (bytes.subarray(0, 4).toString('ascii') === 'RIFF' && bytes.subarray(8, 12).toString('ascii') === 'WEBP') return 'image/webp';
  return null;
}

export function readCollection(name, dbPaths = defaultDatabasePaths()) {
  const file = dbPaths.find(p => existsSync(p));
  if (!file) return name == null ? [] : null;
  const db = new DatabaseSync(file, { readOnly: true });
  try {
    if (name == null) {
      return db.prepare('SELECT name, category, keywords FROM stickers ORDER BY rowid').all();
    }
    if (typeof name !== 'string' || !name || name.length > 80) return null;
    const row = db.prepare('SELECT coalesce(preview, image) AS bytes FROM stickers WHERE name = ?').get(name);
    if (!row || !row.bytes) return null;
    const bytes = Buffer.from(row.bytes);
    if (bytes.length > MAX_IMAGE_BYTES) return null;
    const mime = detectMime(bytes);
    if (!mime) return null;
    return `data:${mime};base64,${bytes.toString('base64')}`;
  } finally {
    db.close();
  }
}

export function buildRendererScript({ apiOrigin, token, pluginRoot = PLUGIN_ROOT }) {
  const baseSource = readFileSync(join(pluginRoot, 'scripts', 'desktop-base', 'stickers.js'), 'utf8');
  const syncSource = readFileSync(join(pluginRoot, 'scripts', 'desktop-picker-sync', 'sync.js'), 'utf8');
  const ipcLine = "const collection = name => require('electron').ipcRenderer.invoke('agy-meme:collection-v1',name);";
  if (!syncSource.includes(ipcLine)) {
    throw new Error('Unrecognized sync.js collection bridge');
  }
  const bridge = [
    `const collection = name => {`,
    `  const url = ${JSON.stringify(apiOrigin)} + (name == null ? '/collection' : '/preview?name=' + encodeURIComponent(name));`,
    `  return fetch(url, { headers: { 'X-Agy-Meme-Token': ${JSON.stringify(token)} } })`,
    `    .then(r => (r.ok ? r.json() : null))`,
    `    .then(data => (name == null ? (Array.isArray(data?.rows) ? data.rows : []) : (data?.dataUri ?? null)))`,
    `    .catch(() => (name == null ? [] : null));`,
    `};`,
  ].join('\n  ');
  const adaptedSync = syncSource.replace(ipcLine, bridge);

  let source = baseSource;
  const replaceOnce = (oldStr, newStr) => {
    const parts = source.split(oldStr);
    if (parts.length !== 2) throw new Error('Unrecognized stickers.js anchor: ' + oldStr.slice(0, 60));
    source = parts[0] + newStr + parts[1];
  };
  replaceOnce('  function make(tag, text)', adaptedSync + '\n  function make(tag, text)');
  replaceOnce('    img.src = s.dataUri;', '    loadPreview(img,s);');
  replaceOnce(
    "    for (const name of ['全部',",
    "    function categories() {\n      nav.replaceChildren();\n      for (const name of ['全部',",
  );
  replaceOnce(
    '    search.oninput = filter;',
    [
      '    }',
      '    categories();',
      '    refreshOpenPicker=()=>{categories();filter();};',
      '    syncCatalog();',
      '    const timer=setInterval(syncCatalog,1200);',
      '    search.oninput = filter;',
    ].join('\n'),
  );
  replaceOnce(
    '      resize.disconnect();',
    '      clearInterval(timer); refreshOpenPicker=null;\n      resize.disconnect();',
  );
  replaceOnce(
    '    scan(document.body);',
    '    scan(document.body);\n    syncCatalog();\n    window.addEventListener("focus",syncCatalog);',
  );

  return [
    ';(() => {',
    '  if (window !== window.top || !["localhost","127.0.0.1","[::1]"].includes(location.hostname)) return "skip-origin";',
    '  if (window.__AGY_MEME_MOUNTED__ || document.getElementById("agy-meme-ai-images") || document.querySelector("[data-hakimi-picker]")) return "already-mounted";',
    '  window.__AGY_MEME_MOUNTED__ = "sidecar";',
    source,
    '  return "mounted";',
    '})();',
  ].join('\n');
}

export function isLoopbackOrigin(origin) {
  if (!origin) return false;
  try {
    const url = new URL(origin);
    return (url.protocol === 'http:' || url.protocol === 'https:') && LOOPBACK_HOSTS.has(url.hostname);
  } catch {
    return false;
  }
}

export function startCollectionServer({ dbPaths = defaultDatabasePaths(), token = randomBytes(24).toString('hex') } = {}) {
  const server = createServer((req, res) => {
    const origin = req.headers.origin;
    if (origin) {
      if (!isLoopbackOrigin(origin)) {
        res.writeHead(403, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: 'forbidden origin' }));
        return;
      }
      res.setHeader('Access-Control-Allow-Origin', origin);
      res.setHeader('Vary', 'Origin');
      res.setHeader('Access-Control-Allow-Headers', 'X-Agy-Meme-Token');
      res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
    }
    if (req.method === 'OPTIONS') {
      res.writeHead(204);
      res.end();
      return;
    }
    if (req.headers['x-agy-meme-token'] !== token) {
      res.writeHead(401, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'unauthorized' }));
      return;
    }
    try {
      const url = new URL(req.url || '/', 'http://127.0.0.1');
      if (req.method === 'GET' && url.pathname === '/collection') {
        const rows = readCollection(null, dbPaths);
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ rows }));
        return;
      }
      if (req.method === 'GET' && url.pathname === '/preview') {
        const name = url.searchParams.get('name') || '';
        const dataUri = readCollection(name, dbPaths);
        res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ dataUri }));
        return;
      }
      res.writeHead(404, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'not found' }));
    } catch (err) {
      res.writeHead(500, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: String(err?.message || err) }));
    }
  });

  return new Promise((resolvePromise, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolvePromise({
        server,
        token,
        port: addr.port,
        origin: `http://127.0.0.1:${addr.port}`,
        close: () => new Promise(done => server.close(() => done())),
      });
    });
  });
}

export function readDevToolsPort(portFile = defaultPortFile()) {
  if (!existsSync(portFile)) return null;
  const firstLine = readFileSync(portFile, 'utf8').split(/\r?\n/)[0]?.trim();
  const port = Number(firstLine);
  return Number.isInteger(port) && port > 0 && port <= 65535 ? port : null;
}

export function filterChatPages(targets, port) {
  const expectedWsOrigin = `ws://127.0.0.1:${port}`;
  return targets.filter(t => {
    if (!t || t.type !== 'page' || typeof t.id !== 'string' || !t.id) return false;
    try {
      const pageUrl = new URL(t.url);
      if ((pageUrl.protocol !== 'http:' && pageUrl.protocol !== 'https:') || !LOOPBACK_HOSTS.has(pageUrl.hostname)) {
        return false;
      }
      const wsUrl = new URL(t.webSocketDebuggerUrl);
      if (wsUrl.origin !== expectedWsOrigin || !wsUrl.pathname.startsWith('/devtools/page/')) {
        return false;
      }
      return !wsUrl.username && !wsUrl.password && !wsUrl.search && !wsUrl.hash;
    } catch {
      return false;
    }
  });
}

export function evaluateOverCdp(wsUrl, expression, timeoutMs = 4000) {
  return new Promise((resolvePromise, reject) => {
    const ws = new WebSocket(wsUrl);
    let settled = false;
    const finish = (err, val) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      try { ws.close(); } catch {}
      if (err) reject(err);
      else resolvePromise(val);
    };
    const timer = setTimeout(() => finish(new Error('CDP evaluate timeout')), timeoutMs);
    ws.addEventListener('open', () => {
      ws.send(JSON.stringify({
        id: 1,
        method: 'Runtime.evaluate',
        params: { expression, returnByValue: true, awaitPromise: false },
      }));
    });
    ws.addEventListener('message', event => {
      try {
        const msg = JSON.parse(String(event.data));
        if (msg.id !== 1) return;
        if (msg.error) finish(new Error(msg.error.message || 'CDP error'));
        else if (msg.result?.exceptionDetails) finish(new Error(msg.result.exceptionDetails.text || 'Runtime exception'));
        else finish(null, msg.result?.result?.value);
      } catch (err) {
        finish(err);
      }
    });
    ws.addEventListener('error', () => finish(new Error('CDP WebSocket error')));
    ws.addEventListener('close', () => finish(new Error('CDP WebSocket closed before response')));
  });
}

const PROBE_EXPRESSION = `(() => {
  if (window !== window.top) return "frame";
  if (window.__AGY_MEME_MOUNTED__ || document.getElementById("agy-meme-ai-images") || document.querySelector("[data-hakimi-picker]")) return "mounted";
  if (document.querySelector(".agy-composer-footer") || document.querySelector("[data-testid='agent-input-box']")) return "ready";
  return "waiting";
})()`;

export async function syncOnce({ portFile = defaultPortFile(), script, evaluate = evaluateOverCdp, fetchImpl = fetch } = {}) {
  const port = readDevToolsPort(portFile);
  if (!port) return { status: 'no-port', mounted: 0, skipped: 0 };
  let targets;
  try {
    const resp = await fetchImpl(`http://127.0.0.1:${port}/json/list`, { signal: AbortSignal.timeout(2000) });
    if (!resp.ok) return { status: 'http-error', mounted: 0, skipped: 0 };
    targets = await resp.json();
  } catch {
    return { status: 'unreachable', mounted: 0, skipped: 0 };
  }
  const pages = filterChatPages(Array.isArray(targets) ? targets : [], port);
  let mounted = 0;
  let skipped = 0;
  for (const page of pages) {
    try {
      const state = await evaluate(page.webSocketDebuggerUrl, PROBE_EXPRESSION);
      if (state === 'ready') {
        const res = await evaluate(page.webSocketDebuggerUrl, script);
        if (res === 'mounted') mounted++;
        else skipped++;
      } else {
        skipped++;
      }
    } catch {
      skipped++;
    }
  }
  return { status: 'ok', mounted, skipped, pages: pages.length };
}

export async function startSidecar({ portFile = defaultPortFile(), dbPaths = defaultDatabasePaths(), pluginRoot = PLUGIN_ROOT, intervalMs = 1500 } = {}) {
  const api = await startCollectionServer({ dbPaths });
  const script = buildRendererScript({ apiOrigin: api.origin, token: api.token, pluginRoot });
  let stopped = false;
  let running = false;

  const tick = async () => {
    if (stopped || running) return;
    running = true;
    try {
      await syncOnce({ portFile, script });
    } catch {
      // Quietly retry on next interval when DevTools is temporarily unavailable.
    } finally {
      running = false;
    }
  };

  await tick();
  const timer = setInterval(tick, intervalMs);
  timer.unref?.();

  return {
    api,
    script,
    stop: async () => {
      stopped = true;
      clearInterval(timer);
      await api.close();
    },
  };
}

const isMain = process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  startSidecar().then(sidecar => {
    const shutdown = () => { sidecar.stop().finally(() => process.exit(0)); };
    process.once('SIGINT', shutdown);
    process.once('SIGTERM', shutdown);
  }).catch(err => {
    console.error('[agy-meme sidecar]', err?.message || err);
    process.exit(1);
  });
}
