# -*- coding: utf-8 -*-
"""桌面二维码实时识别器 · PC 版

自动抓取桌面画面 → 后台解码 → 左侧 3/4 实时画面 + 右侧 1/4 解析内容。
依赖：pip install mss pillow opencv-python pyzbar
"""
import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from urllib.parse import urlparse

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageTk

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

try:
    from pyzbar.pyzbar import decode as zbar_decode
    HAS_ZBAR = True
except ImportError:
    HAS_ZBAR = False


# ---------------------------------------------------------------- 解码
def decode_qr(img):
    """返回去重后的二维码文本列表"""
    rgb = img.convert("RGB")
    texts = []

    if HAS_ZBAR:
        try:
            for r in zbar_decode(rgb):
                if r.type in ("QRCODE", "QR_CODE"):
                    texts.append(r.data.decode("utf-8", "replace"))
        except Exception:
            pass

    if not texts and HAS_CV2:
        gray = cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2GRAY)
        dets = [cv2.QRCodeDetector()]
        if hasattr(cv2, "QRCodeDetectorAruco"):
            dets.append(cv2.QRCodeDetectorAruco())
        for det in dets:
            try:
                ok, codes, _, _ = det.detectAndDecodeMulti(gray)
                if ok and any(codes):
                    texts = [c for c in codes if c]
                    break
                txt, _, _ = det.detectAndDecode(gray)
                if txt:
                    texts = [txt]
                    break
            except Exception:
                continue

    out, seen = [], set()
    for t in texts:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


# ---------------------------------------------------------------- 抓屏
class Grabber:
    def __init__(self):
        self.mode = None
        try:
            import mss
            self.sct = mss.mss()
            self.mode = "mss"
        except Exception:
            try:
                from PIL import ImageGrab  # noqa: F401
                self.mode = "grab"
            except ImportError:
                self.mode = None

    def grab(self, all_screens=False):
        if self.mode == "mss":
            idx = 0 if all_screens and len(self.sct.monitors) > 1 else min(1, len(self.sct.monitors) - 1)
            shot = self.sct.grab(self.sct.monitors[idx])
            return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        if self.mode == "grab":
            from PIL import ImageGrab
            try:
                return ImageGrab.grab(all_screens=all_screens)
            except TypeError:
                return ImageGrab.grab()
        raise RuntimeError("没有可用的屏幕抓取后端")


# ---------------------------------------------------------------- 解析
def parse_content(raw):
    t = (raw or "").strip()
    low = t.lower()
    fields, typ = [], "文本"

    def put(k, v):
        if v is not None and str(v) != "":
            fields.append([k, str(v)])

    if low.startswith("wifi:"):
        typ = "Wi-Fi 配网"
        names = {"S": "网络名称 SSID", "P": "密码", "T": "加密方式", "H": "是否隐藏"}
        for seg in t[5:].split(";"):
            if ":" not in seg:
                continue
            k, v = seg.split(":", 1)
            k = k.strip().upper()
            if k == "T":
                v = v or "nopass"
            put(names.get(k, k), v)
        put("原始内容", t)

    elif low.startswith("begin:vcard"):
        typ = "名片 vCard"
        names = {"FN": "姓名", "TEL": "电话", "EMAIL": "邮箱", "ORG": "单位",
                 "TITLE": "职务", "URL": "网址"}
        for line in t.splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            key = key.split(";")[0].upper()
            val = val.replace("\\,", ",")
            if key in names:
                put(names[key], val)
            elif key == "ADR":
                put("地址", " ".join(val.split(";")).strip())
        put("原始内容", t)

    elif low.startswith(("http://", "https://")):
        typ = "网页链接"
        put("网址", t)
        host = urlparse(t).netloc
        if host:
            put("域名", host)

    elif low.startswith("mailto:"):
        typ = "邮件"
        put("邮箱", t[7:].split("?")[0])
        put("原始内容", t)

    elif low.startswith("tel:"):
        typ = "电话号码"
        put("号码", t[4:])

    elif low.startswith("smsto:"):
        typ = "短信"
        parts = (t[6:].split(":", 1) + [""])[:2]
        put("号码", parts[0])
        if parts[1]:
            put("内容", parts[1])

    elif low.startswith("begin:vevent"):
        typ = "日程事件"
        names = {"SUMMARY": "标题", "DTSTART": "开始", "DTEND": "结束", "LOCATION": "地点"}
        for line in t.splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            key = key.split(";")[0].upper()
            if key in names:
                put(names[key], val)
        put("原始内容", t)

    else:
        typ = "长文本" if len(t) > 60 else "文本"
        put("内容", t)
        put("字符数", len(t))

    return {"type": typ, "fields": fields, "raw": t}


# ---------------------------------------------------------------- 界面
BG, BG2, LINE, TXT, DIM = "#0b1220", "#0f1a2d", "#22314a", "#e7eefb", "#8ea3c2"
ACCENT, OK = "#3ea6ff", "#2fd18b"


class App:
    def __init__(self, root):
        self.root = root
        root.title("桌面二维码实时识别器")
        root.geometry("1280x760")
        root.minsize(960, 600)
        root.configure(bg=BG)

        self.grabber = Grabber()
        self.frames = queue.Queue(2)
        self.results = queue.Queue()
        self.running = False
        self.interval = 250
        self.region = 1.0
        self.sharpen = False
        self.all_screens = False
        self.hits = 0
        self.history = []
        self.seen = {}
        self.fps = 0
        self._fc = 0
        self._t0 = time.time()
        self._img = None
        self._tk = None

        self._ui()
        self._pump()

        if self.grabber.mode is None:
            messagebox.showerror("缺少依赖", "请先安装：pip install mss pillow opencv-python pyzbar")

    # ------------------------------------------------------------ 布局
    def _ui(self):
        top = tk.Frame(self.root, bg="#0d1626", height=48)
        top.pack(fill="x")
        top.pack_propagate(False)

        tk.Label(top, text="▣ 桌面二维码实时识别器", bg="#0d1626", fg=TXT,
                 font=("Microsoft YaHei", 12, "bold")).pack(side="left", padx=14)
        tk.Label(top, text="桌面自动抓取 · 实时解码", bg="#0d1626", fg=DIM,
                 font=("Microsoft YaHei", 9)).pack(side="left")

        self.lbl_state = tk.Label(top, text="状态 待启动", bg="#0d1626", fg=DIM, font=("Microsoft YaHei", 9))
        self.lbl_state.pack(side="right", padx=10)
        self.lbl_hits = tk.Label(top, text="识别 0", bg="#0d1626", fg=DIM, font=("Microsoft YaHei", 9))
        self.lbl_hits.pack(side="right", padx=10)
        self.lbl_fps = tk.Label(top, text="帧率 0 fps", bg="#0d1626", fg=DIM, font=("Microsoft YaHei", 9))
        self.lbl_fps.pack(side="right", padx=10)

        self.btn_stop = self._btn(top, "■ 停止", self.stop, fg="#ff8a8a", state="disabled")
        self.btn_stop.pack(side="right", padx=4, pady=8)
        self.btn_start = self._btn(top, "▶ 开始采集", self.start, primary=True)
        self.btn_start.pack(side="right", padx=4, pady=8)

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=3, uniform="c")
        body.grid_columnconfigure(1, weight=1, uniform="c")
        body.grid_rowconfigure(0, weight=1)

        left = tk.Frame(body, bg="#05080f")
        left.grid(row=0, column=0, sticky="nsew")
        self.canvas = tk.Canvas(left, bg="#05080f", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(20, 20, anchor="nw", fill=DIM, font=("Microsoft YaHei", 11),
                                text="点「开始采集」后此处显示桌面实时画面", tags="hint")

        bar = tk.Frame(left, bg="#0a1322", height=38)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="间隔", bg="#0a1322", fg=DIM, font=("Microsoft YaHei", 9)).pack(side="left", padx=(10, 3))
        self.cb_gap = ttk.Combobox(bar, values=["0.1 秒", "0.25 秒", "0.5 秒", "1 秒"], width=7, state="readonly")
        self.cb_gap.current(1)
        self.cb_gap.pack(side="left", pady=7)
        self.cb_gap.bind("<<ComboboxSelected>>", lambda e: self._set_gap())

        tk.Label(bar, text="区域", bg="#0a1322", fg=DIM, font=("Microsoft YaHei", 9)).pack(side="left", padx=(12, 3))
        self.cb_reg = ttk.Combobox(bar, values=["整屏", "中央 70%", "中央 50%", "中央 35%"], width=9, state="readonly")
        self.cb_reg.current(0)
        self.cb_reg.pack(side="left", pady=7)
        self.cb_reg.bind("<<ComboboxSelected>>", lambda e: self._set_reg())

        self.v_sharp = tk.BooleanVar()
        tk.Checkbutton(bar, text="锐化", variable=self.v_sharp,
                       command=lambda: setattr(self, "sharpen", self.v_sharp.get()),
                       bg="#0a1322", fg=DIM, selectcolor="#16233a", activebackground="#0a1322",
                       activeforeground=TXT, font=("Microsoft YaHei", 9)).pack(side="left", padx=8)
        self.v_all = tk.BooleanVar()
        tk.Checkbutton(bar, text="全部屏幕", variable=self.v_all,
                       command=lambda: setattr(self, "all_screens", self.v_all.get()),
                       bg="#0a1322", fg=DIM, selectcolor="#16233a", activebackground="#0a1322",
                       activeforeground=TXT, font=("Microsoft YaHei", 9)).pack(side="left")

        engine = "pyzbar + OpenCV" if HAS_ZBAR else ("OpenCV" if HAS_CV2 else "未安装解码库")
        tk.Label(bar, text="引擎：" + engine, bg="#0a1322", fg=DIM,
                 font=("Microsoft YaHei", 9)).pack(side="right", padx=10)

        right = tk.Frame(body, bg=BG2)
        right.grid(row=0, column=1, sticky="nsew")

        head = tk.Frame(right, bg=BG2)
        head.pack(fill="x")
        tk.Label(head, text="识别解析内容", bg=BG2, fg=DIM,
                 font=("Microsoft YaHei", 10, "bold")).pack(side="left", padx=12, pady=9)
        self.lbl_cnt = tk.Label(head, text="0 条", bg=BG2, fg=ACCENT, font=("Microsoft YaHei", 9))
        self.lbl_cnt.pack(side="right", padx=12)
        tk.Frame(right, bg=LINE, height=1).pack(fill="x")

        self.txt = tk.Text(right, height=12, bg="#0d1729", fg=TXT, bd=0, relief="flat",
                           font=("Microsoft YaHei", 10), wrap="char", padx=10, pady=8,
                           highlightthickness=1, highlightbackground=LINE)
        self.txt.pack(fill="x", padx=10, pady=9)
        self._set_detail(None)

        row = tk.Frame(right, bg=BG2)
        row.pack(fill="x", padx=10)
        self._btn(row, "复制内容", self.copy).pack(side="left", expand=True, fill="x", padx=2)
        self._btn(row, "打开链接", self.open_link).pack(side="left", expand=True, fill="x", padx=2)

        tk.Label(right, text="历史记录", bg=BG2, fg="#6f83a3",
                 font=("Microsoft YaHei", 9, "bold")).pack(anchor="w", padx=14, pady=(10, 2))

        self.listbox = tk.Listbox(right, bg="#101b2e", fg="#cddcf3", bd=0, highlightthickness=0,
                                  selectbackground="#1d2f4d", selectforeground=TXT,
                                  activestyle="none", font=("Microsoft YaHei", 9))
        self.listbox.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.listbox.bind("<<ListboxSelect>>", self._on_pick)

        foot = tk.Frame(right, bg=BG2)
        foot.pack(fill="x", padx=10, pady=(0, 10))
        self._btn(foot, "清空", self.clear).pack(side="left", expand=True, fill="x", padx=2)
        self._btn(foot, "导出记录", self.export).pack(side="left", expand=True, fill="x", padx=2)

    def _btn(self, parent, text, cmd, primary=False, state="normal", fg=None):
        return tk.Button(parent, text=text, command=cmd, state=state,
                         bg="#2f6fe0" if primary else "#16233a", fg=fg or TXT,
                         activebackground="#1b2c48", activeforeground=TXT, bd=0,
                         padx=14, pady=6, relief="flat", cursor="hand2",
                         font=("Microsoft YaHei", 9, "bold" if primary else "normal"))

    # ------------------------------------------------------------ 参数
    def _set_gap(self):
        self.interval = int(float(self.cb_gap.get().split()[0]) * 1000)

    def _set_reg(self):
        self.region = {"整屏": 1.0, "中央 70%": 0.7, "中央 50%": 0.5, "中央 35%": 0.35}[self.cb_reg.get()]

    # ------------------------------------------------------------ 采集
    def start(self):
        if self.grabber.mode is None:
            messagebox.showerror("缺少依赖", "请先安装：pip install mss pillow opencv-python")
            return
        if self.running:
            return
        self.running = True
        self.hits = 0
        self.seen.clear()
        self.lbl_hits.configure(text="识别 0")
        self.lbl_state.configure(text="状态 实时同步中", fg=OK)
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self.running = False
        self.lbl_state.configure(text="状态 已停止", fg=DIM)
        self.lbl_fps.configure(text="帧率 0 fps")
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self.canvas.delete("all")
        self.canvas.create_text(20, 20, anchor="nw", fill=DIM, font=("Microsoft YaHei", 11),
                                text="已停止，点「开始采集」继续", tags="hint")

    def _loop(self):
        last = 0
        while self.running:
            t0 = time.time()
            try:
                shot = self.grabber.grab(self.all_screens)
            except Exception:
                time.sleep(0.3)
                continue

            if self.frames.full():
                try:
                    self.frames.get_nowait()
                except queue.Empty:
                    pass
            try:
                self.frames.put_nowait(shot)
            except queue.Full:
                pass

            self._fc += 1
            now = time.time()
            if now - self._t0 >= 1:
                self.fps, self._fc, self._t0 = self._fc, 0, now

            if (now - last) * 1000 >= self.interval:
                last = now
                try:
                    for text in decode_qr(self._crop(shot)):
                        self.results.put(text)
                except Exception:
                    pass

            time.sleep(max(0.01, 0.05 - (time.time() - t0)))

    def _crop(self, img):
        if self.region >= 0.999:
            return img
        w, h = img.size
        cw, ch = int(w * self.region), int(h * self.region)
        box = ((w - cw) // 2, (h - ch) // 2, (w + cw) // 2, (h + ch) // 2)
        out = img.crop(box)
        if self.sharpen:
            out = out.convert("L").filter(ImageFilter.UnsharpMask(2, 180, 2))
            out = ImageEnhance.Contrast(out).enhance(1.6)
        return out

    # ------------------------------------------------------------ 刷新
    def _pump(self):
        try:
            self._draw(self.frames.get_nowait())
        except queue.Empty:
            pass

        while True:
            try:
                self._hit(self.results.get_nowait())
            except queue.Empty:
                break

        self.lbl_fps.configure(text="帧率 %d fps" % self.fps)
        self.root.after(45, self._pump)

    def _draw(self, img):
        self._img = img
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        iw, ih = img.size
        k = min(cw / iw, ch / ih)
        thumb = img.resize((max(1, int(iw * k)), max(1, int(ih * k))), Image.BILINEAR)
        self._tk = ImageTk.PhotoImage(thumb)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2, image=self._tk)

    # ------------------------------------------------------------ 结果
    def _hit(self, raw):
        now = time.time()
        if now - self.seen.get(raw, 0) < 2.5:
            return
        self.seen[raw] = now

        self.hits += 1
        self.lbl_hits.configure(text="识别 %d" % self.hits)

        info = parse_content(raw)
        self.history.insert(0, {"time": time.strftime("%H:%M:%S"), "type": info["type"], "text": raw})
        del self.history[200:]

        self._set_detail(info)
        self._refresh()
        self.root.bell()

    def _set_detail(self, info):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        if info is None:
            self.txt.insert("1.0", "暂无识别结果\n识别成功后此处显示二维码内容与解析字段")
        else:
            self.txt.insert("end", "✓ 已识别 · %s\n\n" % info["type"])
            for k, v in info["fields"]:
                self.txt.insert("end", "%s\n%s\n\n" % (k, v))
        self.txt.configure(state="disabled")

    def _refresh(self):
        self.listbox.delete(0, "end")
        for it in self.history:
            self.listbox.insert("end", "%s  [%s]  %s" % (it["time"], it["type"], it["text"].replace("\n", " ")[:46]))
        self.lbl_cnt.configure(text="%d 条" % len(self.history))

    def _current(self):
        if not self.history:
            return ""
        sel = self.listbox.curselection()
        return self.history[sel[0] if sel else 0]["text"]

    def _on_pick(self, _=None):
        sel = self.listbox.curselection()
        if sel:
            self._set_detail(parse_content(self.history[sel[0]]["text"]))

    def copy(self):
        text = self._current()
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.lbl_state.configure(text="状态 已复制", fg=ACCENT)
            self.root.after(1500, lambda: self.lbl_state.configure(
                text="状态 实时同步中" if self.running else "状态 待启动",
                fg=OK if self.running else DIM))

    def open_link(self):
        text = self._current()
        if text.lower().startswith(("http://", "https://")):
            import webbrowser
            webbrowser.open(text)

    def clear(self):
        self.history.clear()
        self.seen.clear()
        self.listbox.delete(0, "end")
        self.lbl_cnt.configure(text="0 条")
        self._set_detail(None)

    def export(self):
        if not self.history:
            messagebox.showinfo("提示", "还没有记录可导出")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON 文件", "*.json"), ("CSV 文件", "*.csv")],
            initialfile="二维码识别记录_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
        if not path:
            return
        try:
            if path.lower().endswith(".csv"):
                import csv
                with open(path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f)
                    w.writerow(["时间", "类型", "内容", "解析"])
                    for it in self.history:
                        w.writerow([it["time"], it["type"], it["text"],
                                    json.dumps(parse_content(it["text"])["fields"], ensure_ascii=False)])
            else:
                data = [{"时间": it["time"], "类型": it["type"], "内容": it["text"],
                         "解析": parse_content(it["text"])["fields"]} for it in self.history]
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("完成", "已导出 %d 条记录" % len(self.history))
        except Exception as e:
            messagebox.showerror("导出失败", str(e))


def main():
    root = tk.Tk()
    try:
        root.call("tk", "scaling", 1.2)
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
