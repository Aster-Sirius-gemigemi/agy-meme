// AGY_MEME_COLLECTION_READER_V2
;(() => {
  const {ipcMain, BrowserWindow, nativeImage} = require('electron');
  const {DatabaseSync} = require('node:sqlite');
  const fs = require('node:fs');
  const path = require('node:path');
  const home = require('node:os').homedir();
  const pluginDataRoot = path.join(home,'.gemini','antigravity','plugin_data');
  const pluginsRoot = path.join(home,'.gemini','config','plugins');
  let claudeCache = {dir:null, mtime:0, list:[]};
  function candidateDirs() {
    const dirs = [path.join(pluginDataRoot,'agy-meme')];
    try {
      const namespaced = fs.readdirSync(pluginDataRoot,{withFileTypes:true})
        .filter(d=>d.isDirectory()&&d.name.endsWith('--agy-meme'))
        .map(d=>path.join(pluginDataRoot,d.name))
        .sort((a,b)=>{
          const ma = fs.existsSync(path.join(a,'collection.sqlite3')) ? fs.statSync(path.join(a,'collection.sqlite3')).mtimeMs : 0;
          const mb = fs.existsSync(path.join(b,'collection.sqlite3')) ? fs.statSync(path.join(b,'collection.sqlite3')).mtimeMs : 0;
          return mb - ma;
        });
      dirs.push(...namespaced);
    } catch {}
    dirs.push(path.join(home,'.gemini','config','agy-meme-data'));
    return dirs;
  }
  function findClaudeDir() {
    const dirs = [path.join(pluginsRoot,'agy-meme','assets','claude')];
    try {
      const namespaced = fs.readdirSync(pluginsRoot,{withFileTypes:true})
        .filter(d=>d.isDirectory()&&d.name.endsWith('--agy-meme'))
        .map(d=>path.join(pluginsRoot,d.name,'assets','claude'));
      dirs.push(...namespaced);
    } catch {}
    return dirs.find(d=>fs.existsSync(path.join(d,'manifest.json'))) || null;
  }
  function loadClaudeManifest() {
    const dir = findClaudeDir();
    if (!dir) return {dir:null, list:[]};
    const manifestPath = path.join(dir,'manifest.json');
    try {
      const mtime = fs.statSync(manifestPath).mtimeMs;
      if (claudeCache.dir === dir && claudeCache.mtime === mtime) return claudeCache;
      const raw = JSON.parse(fs.readFileSync(manifestPath,'utf8'));
      const list = Array.isArray(raw) ? raw.filter(x=>x&&typeof x.name==='string'&&typeof x.file==='string') : [];
      claudeCache = {dir, mtime, list};
      return claudeCache;
    } catch { return {dir:null, list:[]}; }
  }
  function findDataFiles() {
    const dirs = candidateDirs();
    const dbFile = dirs.map(d=>path.join(d,'collection.sqlite3')).find(p=>fs.existsSync(p)) || null;
    const settingsDir = dbFile ? path.dirname(dbFile) : dirs.find(d=>fs.existsSync(path.join(d,'settings.json')));
    const settingsFile = settingsDir ? path.join(settingsDir,'settings.json') : null;
    return {dbFile, settingsFile};
  }
  function readSettings(settingsFile) {
    if (!settingsFile || !fs.existsSync(settingsFile)) return {disabledPacks:[], enableClaude:false};
    try {
      const parsed = JSON.parse(fs.readFileSync(settingsFile,'utf8'));
      const arr = Array.isArray(parsed?.disabled_packs) ? parsed.disabled_packs : [];
      const disabledPacks = arr.filter(x=>typeof x==='string'&&x.trim()).map(x=>x.trim());
      return {disabledPacks, enableClaude: Boolean(parsed?.enable_claude_pack)};
    } catch { return {disabledPacks:[], enableClaude:false}; }
  }
  function toPreviewDataUri(bytes, resizeOriginal) {
    if (bytes.length>8388608) return null;
    if (resizeOriginal) {
      const img=nativeImage.createFromBuffer(bytes);
      if (!img.isEmpty()) {
        const {width,height}=img.getSize();
        if (Math.max(width,height)>96) return img.resize(width>=height?{width:96}:{height:96}).toDataURL();
      }
    }
    let mime;
    if(bytes[0]===137) mime='png';
    else if(bytes[0]===255) mime='jpeg';
    else if(bytes.toString('ascii',0,3)==='GIF') mime='gif';
    else if(bytes.toString('ascii',8,12)==='WEBP') mime='webp';
    else return null;
    return 'data:image/'+mime+';base64,'+bytes.toString('base64');
  }
  ipcMain.handle('agy-meme:collection-v1',(event,name) => {
    const frame = event.senderFrame;
    if (!frame || frame !== event.sender.mainFrame || (!BrowserWindow.fromWebContents(event.sender) && !["browserView","window"].includes(event.sender.getType())) ||
        !/^https?:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?\//.test(frame.url)) return null;
    const {dbFile, settingsFile} = findDataFiles();
    if (name == null) {
      const {disabledPacks, enableClaude} = readSettings(settingsFile);
      const effectiveDisabled = enableClaude ? disabledPacks.slice() : Array.from(new Set([...disabledPacks, '内置 · Claude']));
      let rows = [];
      if (dbFile) {
        const db = new DatabaseSync(dbFile,{readOnly:true});
        try {
          try {
            rows = db.prepare('SELECT name,category,keywords,pack FROM stickers ORDER BY rowid').all();
          } catch {
            rows = db.prepare("SELECT name,category,keywords,'' AS pack FROM stickers ORDER BY rowid").all();
          }
        } finally { db.close(); }
      }
      const {list: claudeList} = loadClaudeManifest();
      if (claudeList.length) {
        const seen = new Set(rows.map(r=>r.name));
        for (const item of claudeList) {
          if (seen.has(item.name)) continue;
          rows.push({name:item.name, category:item.category||'日常', keywords:item.keywords||'', pack:'内置 · Claude'});
        }
      }
      return {rows, disabledPacks: effectiveDisabled};
    }
    if (typeof name !== 'string' || name.length>80) return null;
    if (dbFile) {
      const db = new DatabaseSync(dbFile,{readOnly:true});
      try {
        const row=db.prepare('SELECT coalesce(preview,image) AS bytes, preview IS NULL AS original FROM stickers WHERE name=?').get(name);
        if (row) return toPreviewDataUri(Buffer.from(row.bytes), Boolean(row.original));
      } finally { db.close(); }
    }
    const {dir: claudeDir, list: claudeList} = loadClaudeManifest();
    if (claudeDir) {
      const item = claudeList.find(x=>x.name===name);
      if (item) {
        const imgPath = path.join(claudeDir, path.basename(item.file));
        if (fs.existsSync(imgPath)) return toPreviewDataUri(fs.readFileSync(imgPath), true);
      }
    }
    return null;
  });
})();
// END_AGY_MEME_COLLECTION_READER
