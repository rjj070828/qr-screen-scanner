const { app, BrowserWindow, session, shell, desktopCapturer, ipcMain } = require('electron');
const path = require('path');

const isDev = !app.isPackaged;

function createWindow () {
  const win = new BrowserWindow({
    width: 1360,
    height: 860,
    minWidth: 960,
    minHeight: 600,
    title: '桌面二维码实时识别器',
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

  // 回退：把 getDisplayMedia() 请求接到 desktopCapturer，自动选取主屏
  session.defaultSession.setDisplayMediaRequestHandler(async (_request, callback) => {
    try {
      const sources = await desktopCapturer.getSources({ types: ['screen', 'window'] });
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

  // 向页面提供可采集的屏幕 / 窗口列表（含缩略图），由页面弹窗让用户选择
  ipcMain.handle('desktop-sources', async () => {
    const sources = await desktopCapturer.getSources({
      types: ['screen', 'window'],
      thumbnailSize: { width: 320, height: 200 }
    });
    return sources
      .filter(s => s.name && s.name.trim() !== '')
      .map(s => ({
        id: s.id,
        name: s.name,
        type: /^screen|:screen/i.test(s.id) ? 'screen' : 'window',
        thumbnail: s.thumbnail ? s.thumbnail.toDataURL() : ''
      }));
  });

  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
