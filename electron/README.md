# 二维码实时识别器 · Electron 桌面版

把网页版 `index.html` 用 Electron 包成 Windows 桌面程序，屏幕实时采集、多码识别、手动框选、扫描次数统计等功能与网页版一致。

## 目录说明

| 文件 | 作用 |
| --- | --- |
| `main.js` | Electron 主进程：创建窗口、授予屏幕采集权限、处理外链 |
| `index.html` | 界面与识别逻辑（网页版，单文件） |
| `package.json` | 依赖、启动脚本与 electron-builder 打包配置 |

## 本地运行

前置：已安装 Node.js 18+。

```bash
cd electron
npm install
npm start
```

窗口打开后点「开始采集」，在弹出的共享选择里选「整个屏幕」或指定窗口即可。

## 打包成 Windows 程序

```bash
cd electron
npm install
npm run build
```

产物在 `dist/` 目录：

- `nsis`：安装包，可选择安装目录，生成开始菜单快捷方式；
- `portable`：绿色单文件 exe，双击即用，无需安装。

只想出绿色单文件：

```bash
npm run build:portable
```

## 说明

- 解码库 jsQR 当前通过 jsDelivr CDN 加载，首次运行需联网；如需完全离线打包，可把 `jsQR.js` 下载到 `electron/vendor/` 目录，把 `index.html` 顶部的 `<script src="https://fastly.jsdelivr.net/...">` 改成本地路径 `vendor/jsQR.js`，并在 `package.json` 的 `build.files` 里加上 `vendor/**`。
- 屏幕采集权限已在 `main.js` 中默认授予；如系统弹窗询问，请允许。
- 本目录只负责桌面外壳，识别/解析逻辑全部在 `index.html` 内。
