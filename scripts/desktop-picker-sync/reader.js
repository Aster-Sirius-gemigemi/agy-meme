// AGY_MEME_COLLECTION_READER_V2
;(() => {
  const {ipcMain, BrowserWindow, nativeImage} = require('electron');
  const {DatabaseSync} = require('node:sqlite');
  const fs = require('node:fs');
  const path = require('node:path');
  const home = require('node:os').homedir();
  const pluginDataRoot = path.join(home,'.gemini','antigravity','plugin_data');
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
  function findDataFiles() {
    const dirs = candidateDirs();
    const dbFile = dirs.map(d=>path.join(d,'collection.sqlite3')).find(p=>fs.existsSync(p)) || null;
    const settingsDir = dbFile ? path.dirname(dbFile) : dirs.find(d=>fs.existsSync(path.join(d,'settings.json')));
    const settingsFile = settingsDir ? path.join(settingsDir,'settings.json') : null;
    return {dbFile, settingsFile};
  }
  function readDisabledPacks(settingsFile) {
    if (!settingsFile || !fs.existsSync(settingsFile)) return [];
    try {
      const parsed = JSON.parse(fs.readFileSync(settingsFile,'utf8'));
      const arr = Array.isArray(parsed?.disabled_packs) ? parsed.disabled_packs : [];
      return arr.filter(x=>typeof x==='string'&&x.trim()).map(x=>x.trim());
    } catch { return []; }
  }
  ipcMain.handle('agy-meme:collection-v1',(event,name) => {
    const frame = event.senderFrame;
    if (!frame || frame !== event.sender.mainFrame || (!BrowserWindow.fromWebContents(event.sender) && !["browserView","window"].includes(event.sender.getType())) ||
        !/^https?:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?\//.test(frame.url)) return null;
    const {dbFile, settingsFile} = findDataFiles();
    if (name == null) {
      const disabledPacks = readDisabledPacks(settingsFile);
      if (!dbFile) return {rows:[], disabledPacks};
      const db = new DatabaseSync(dbFile,{readOnly:true});
      try {
        let rows;
        try {
          rows = db.prepare('SELECT name,category,keywords,pack FROM stickers ORDER BY rowid').all();
        } catch {
          rows = db.prepare("SELECT name,category,keywords,'' AS pack FROM stickers ORDER BY rowid").all();
        }
        return {rows, disabledPacks};
      } finally { db.close(); }
    }
    if (!dbFile || typeof name !== 'string' || name.length>80) return null;
    const db = new DatabaseSync(dbFile,{readOnly:true});
    try {
      const row=db.prepare('SELECT coalesce(preview,image) AS bytes, preview IS NULL AS original FROM stickers WHERE name=?').get(name);
      if (!row) return null;
      const bytes=Buffer.from(row.bytes);
      if (bytes.length>8388608) return null;
      if (row.original) {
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
    } finally { db.close(); }
  });
})();
// END_AGY_MEME_COLLECTION_READER
