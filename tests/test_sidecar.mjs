import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';

import {
  buildRendererScript,
  defaultPortFile,
  filterChatPages,
  startCollectionServer,
  syncOnce,
} from '../sidecars/agy_meme/server.mjs';

test('defaultPortFile resolves Windows, macOS, Linux, and env override', () => {
  assert.match(defaultPortFile('win32', { APPDATA: 'C:\\Users\\a\\AppData\\Roaming' }, 'C:\\Users\\a'), /Antigravity[\\/]DevToolsActivePort$/);
  assert.match(defaultPortFile('darwin', {}, '/Users/a'), /Library[\\/]Application Support[\\/]Antigravity[\\/]DevToolsActivePort$/);
  assert.match(defaultPortFile('linux', { XDG_CONFIG_HOME: '/home/a/.cfg' }, '/home/a'), /\.cfg[\\/]Antigravity[\\/]DevToolsActivePort$/);
  assert.equal(defaultPortFile('linux', { AGY_DEVTOOLS_PORT_FILE: '/tmp/custom-port' }, '/home/a'), '/tmp/custom-port');
});

test('filterChatPages allows only local Antigravity pages with clean loopback ws URLs', () => {
  const targets = [
    { id: 'ok1', type: 'page', url: 'http://127.0.0.1:42000/chat', webSocketDebuggerUrl: 'ws://127.0.0.1:9222/devtools/page/ok1' },
    { id: 'bad-origin', type: 'page', url: 'https://evil.example/chat', webSocketDebuggerUrl: 'ws://127.0.0.1:9222/devtools/page/bad-origin' },
    { id: 'bad-type', type: 'service_worker', url: 'http://127.0.0.1:42000/sw.js', webSocketDebuggerUrl: 'ws://127.0.0.1:9222/devtools/page/bad-type' },
    { id: 'bad-ws', type: 'page', url: 'http://127.0.0.1:42000/chat', webSocketDebuggerUrl: 'ws://127.0.0.1:9999/devtools/page/bad-ws' },
    { id: 'bad-query', type: 'page', url: 'http://127.0.0.1:42000/chat', webSocketDebuggerUrl: 'ws://127.0.0.1:9222/devtools/page/bad-query?x=1' },
  ];
  const filtered = filterChatPages(targets, 9222);
  assert.deepEqual(filtered.map(t => t.id), ['ok1']);
});

test('buildRendererScript adapts sync bridge without electron ipcRenderer dependency', () => {
  const script = buildRendererScript({ apiOrigin: 'http://127.0.0.1:54321', token: 'secret-token' });
  assert.ok(script.includes('http://127.0.0.1:54321'));
  assert.ok(script.includes('X-Agy-Meme-Token'));
  assert.ok(script.includes('window.__AGY_MEME_MOUNTED__'));
  assert.ok(!script.includes("require('electron')"));
});

test('collection HTTP server enforces token and loopback origin and serves SQLite previews', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'agy-meme-sidecar-'));
  try {
    const dbPath = join(dir, 'collection.sqlite3');
    const db = new DatabaseSync(dbPath);
    db.exec('CREATE TABLE stickers (name TEXT PRIMARY KEY, category TEXT, keywords TEXT, image BLOB, preview BLOB)');
    const fakePng = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00, 0x00, 0x00, 0x0d]);
    db.prepare('INSERT INTO stickers (name, category, keywords, image, preview) VALUES (?, ?, ?, ?, ?)').run(
      '测试猫', '自定义', '可爱', fakePng, fakePng,
    );
    db.close();

    const api = await startCollectionServer({ dbPaths: [dbPath], token: 'tok123' });
    try {
      const noToken = await fetch(`${api.origin}/collection`);
      assert.equal(noToken.status, 401);

      const badOrigin = await fetch(`${api.origin}/collection`, {
        headers: { Origin: 'https://evil.example', 'X-Agy-Meme-Token': 'tok123' },
      });
      assert.equal(badOrigin.status, 403);

      const okList = await fetch(`${api.origin}/collection`, {
        headers: { Origin: 'http://127.0.0.1:3000', 'X-Agy-Meme-Token': 'tok123' },
      });
      assert.equal(okList.status, 200);
      assert.equal(okList.headers.get('access-control-allow-origin'), 'http://127.0.0.1:3000');
      const listJson = await okList.json();
      assert.deepEqual(listJson.rows, [{ name: '测试猫', category: '自定义', keywords: '可爱' }]);

      const okPrev = await fetch(`${api.origin}/preview?name=${encodeURIComponent('测试猫')}`, {
        headers: { 'X-Agy-Meme-Token': 'tok123' },
      });
      assert.equal(okPrev.status, 200);
      const prevJson = await okPrev.json();
      assert.ok(prevJson.dataUri.startsWith('data:image/png;base64,'));
    } finally {
      await api.close();
    }
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('syncOnce mounts ready pages once and skips already-mounted pages', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'agy-meme-cdp-'));
  let cdpPort = 0;
  const mockCdpHttp = createServer((req, res) => {
    if (req.url === '/json/list') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify([
        { id: 'p1', type: 'page', url: 'http://127.0.0.1:40000/', webSocketDebuggerUrl: `ws://127.0.0.1:${cdpPort}/devtools/page/p1` },
        { id: 'p2', type: 'page', url: 'http://127.0.0.1:40000/', webSocketDebuggerUrl: `ws://127.0.0.1:${cdpPort}/devtools/page/p2` },
      ]));
      return;
    }
    res.writeHead(404);
    res.end();
  });

  await new Promise(done => mockCdpHttp.listen(0, '127.0.0.1', done));
  cdpPort = mockCdpHttp.address().port;
  const portFile = join(dir, 'DevToolsActivePort');
  writeFileSync(portFile, `${cdpPort}\n/devtools/browser/test\n`, 'utf8');

  const mountedSet = new Set(['p2']); // p2 simulates an existing app.asar patch
  let injectCalls = 0;
  const fakeEvaluate = async (wsUrl, expr) => {
    const id = wsUrl.split('/').pop();
    if (expr.includes('__AGY_MEME_MOUNTED__') && expr.includes('"ready"')) {
      return mountedSet.has(id) ? 'mounted' : 'ready';
    }
    injectCalls++;
    mountedSet.add(id);
    return 'mounted';
  };

  try {
    const first = await syncOnce({ portFile, script: '/*inject*/', evaluate: fakeEvaluate });
    assert.deepEqual(first, { status: 'ok', mounted: 1, skipped: 1, pages: 2 });
    assert.equal(injectCalls, 1);

    const second = await syncOnce({ portFile, script: '/*inject*/', evaluate: fakeEvaluate });
    assert.deepEqual(second, { status: 'ok', mounted: 0, skipped: 2, pages: 2 });
    assert.equal(injectCalls, 1);
  } finally {
    await new Promise(done => mockCdpHttp.close(done));
    rmSync(dir, { recursive: true, force: true });
  }
});
