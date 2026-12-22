const { contextBridge, ipcRenderer } = require('electron');

// 向页面暴露受控的最小接口：查询可采集的屏幕来源、读取应用版本号
contextBridge.exposeInMainWorld('electronAPI', {
  isElectron: true,
  appVersion: () => ipcRenderer.invoke('app-version'),
  getSources: () => ipcRenderer.invoke('desktop-sources')
});
