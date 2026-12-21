const { contextBridge, ipcRenderer } = require('electron');

// 向页面暴露受控的最小接口：仅查询可采集的屏幕来源（兜底用）
contextBridge.exposeInMainWorld('electronAPI', {
  isElectron: true,
  getSources: () => ipcRenderer.invoke('desktop-sources')
});
