const { app, BrowserWindow, session, shell, desktopCapturer, ipcMain } = require('electron');
const path = require('path');

const isDev = !app.isPackaged;

function createWindow () {
  const win = new BrowserWindow({
    width: 1360,
    height: 860,
    minWidth: 960,
    minHeight: 600,
    title: `桌面二维码实时识别器 v${app.getVersion()}`,
    backgroundColor: '#0b1220',
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      autoplayPolicy: 'no-user-gesture-required',
      preload: path.join(__dirname, 'preload.js')
    }
  });

  win.loadFile('index.html');

  // 外链在系统浏览器中打开，不在应用内新开窗口
  win.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });

  if (isDev) win.webContents.openDevTools({ mode: 'detach' });
}

app.whenReady().then(() => {
  // 授予屏幕采集 / 媒体 / 剪贴板读取权限，避免采集弹窗被拦截
  session.defaultSession.setPermissionRequestHandler((_wc, permission, cb) => {
    cb(['media', 'display-capture', 'clipboard-read'].includes(permission));
  });

  // Electron 不会自带浏览器那样的采集来源选择器：把 getDisplayMedia() 请求
  // 接到 desktopCapturer，自动选取主屏（仅屏幕，不含窗口）
  session.defaultSession.setDisplayMediaRequestHandler(async (_request, callback) => {
    try {
      const sources = await desktopCapturer.getSources({ types: ['screen'] });
      const source = sources.find(s => /^screen|:screen/i.test(s.id)) || sources[0];
      if (source) {
        callback({ video: source, audio: false });
      } else {
        callback({});
      }
    } catch (err) {
      console.error('display media request failed:', err);
      callback({});
    }
  });

  // 向页面提供当前应用版本号
  ipcMain.handle('app-version', () => app.getVersion());

  // 向页面提供可采集的来源列表：整个屏幕 + 已打开的桌面窗口（作为选择弹窗数据源）
  ipcMain.handle('desktop-sources', async () => {
    const delay = (ms) => new Promise(r => setTimeout(r, ms));
    const collect = () => desktopCapturer.getSources({
      types: ['screen', 'window'],
      thumbnailSize: { width: 320, height: 200 }
    });

    // 首次调用时缩略图 / 名称可能尚未就绪：最多重试 3 次，拿到名称齐全的来源集后再返回
    let sources = [];
    for (let i = 0; i < 3; i++) {
      sources = await collect();
      const named = sources.filter(s => s.name && s.name.trim() !== '');
      if (named.length > 0) break;
      if (i < 2) await delay(300);
    }

    return sources
      .filter(s => s.name && s.name.trim() !== '')
      .map(s => {
        const kind = /^screen:/i.test(s.id) ? 'screen' : 'window';
        return {
          id: s.id,
          name: s.name,
          type: kind,
          thumbnail: s.thumbnail ? s.thumbnail.toDataURL() : ''
        };
      });
  });

  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
