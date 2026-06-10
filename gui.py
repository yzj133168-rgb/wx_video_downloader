"""
微信视频号下载器 - 主入口 (GUI + MITM代理二合一)
"""
import os, re, sys, json, queue, socket, asyncio, threading, subprocess
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
from pathlib import Path
from datetime import datetime
from utils import get_download_dir, generate_filename
from downloader import download_video, DownloadProgress

APP_TITLE = "微信视频号下载器 v1.0"
APP_WIDTH, APP_HEIGHT = 880, 640
DEFAULT_PROXY_PORT = 8080
DEFAULT_DOWNLOAD_DIR = get_download_dir()

VIDEO_URL_PATTERNS = [
    r"finder.*\.video\.qq\.com", r"mpvideo\.qpic\.cn",
    r"snsvideo\.qpic\.cn", r"snsfront\.video\.qq\.com",
    r"snsfinder\.video\.qq\.com", r"vod\S+\.video\.qq\.com",
]
VIDEO_CONTENT_TYPES = {
    "video/mp4", "video/webm", "video/ogg", "video/quicktime",
    "application/vnd.apple.mpegurl", "application/x-mpegurl",
    "audio/mpegurl", "audio/x-mpegurl",
}
QUALITY_MAP = {
    "20302": "720P", "20304": "1080P", "20256": "480P",
    "20257": "480P", "20258": "360P", "20260": "480P",
    "20262": "720P", "20264": "1080P", "20266": "2K", "20268": "4K",
}

def _frozen():
    return getattr(sys, "frozen", False)


class ProxyRunner:
    def __init__(self, port, result_queue):
        self.port = port
        self.queue = result_queue
        self.running = False
        self._thread = None
        self._loop = None
        self._known = set()
        self._lock = threading.Lock()

    @staticmethod
    def _is_video_url(url):
        for pat in VIDEO_URL_PATTERNS:
            if re.search(pat, url, re.IGNORECASE):
                return True
        return False

    @staticmethod
    def _is_video_ct(ct):
        if not ct:
            return False
        return ct.lower().split(";")[0].strip() in VIDEO_CONTENT_TYPES

    @staticmethod
    def _quality(url):
        for k, v in sorted(QUALITY_MAP.items(), key=lambda x: -len(x[0])):
            if k in url:
                return v
        return "未知"

    @staticmethod
    def _vtype(url, ct):
        if "m3u8" in url.lower():
            return "m3u8"
        cl = ct.lower().split(";")[0].strip() if ct else ""
        if cl in {"application/vnd.apple.mpegurl", "application/x-mpegurl",
                   "audio/mpegurl", "audio/x-mpegurl"}:
            return "m3u8"
        return "mp4"

    def start(self):
        if self.running:
            return True
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self.running = False
        if self._loop:
            try:
                self._loop.call_soon_threadsafe(self._loop.stop)
            except Exception:
                pass

    def _run(self):
        try:
            from mitmproxy.options import Options
            from mitmproxy.master import Master
            from mitmproxy.addons import default_addons, proxyserver
            opts = Options()
            opts.update(listen_host="127.0.0.1", listen_port=self.port,
                        ssl_insecure=True, mode=["regular"])
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            m = Master(opts, event_loop=self._loop)
            m.addons.add(*default_addons())
            m.addons.add(SnifferAddon(self))
            self._loop.run_until_complete(m.run())
        except Exception as e:
            print(f"[proxy] error: {e}")
            self.running = False


class SnifferAddon:
    def __init__(self, runner):
        self.runner = runner

    def response(self, flow):
        r = self.runner
        url = flow.request.pretty_url.strip()
        ct = flow.response.headers.get("Content-Type", "")
        if r._is_video_url(url) or r._is_video_ct(ct) or "m3u8" in url.lower():
            norm = url.split("?")[0]
            with r._lock:
                if norm in r._known:
                    return
                r._known.add(norm)
            info = {"url": url, "type": r._vtype(url, ct),
                    "quality": r._quality(url),
                    "timestamp": datetime.now().strftime("%H:%M:%S")}
            try:
                r.queue.put(("new_video", info))
            except Exception:
                pass

    def responseheaders(self, flow):
        r = self.runner
        url = flow.request.pretty_url.strip()
        ct = flow.response.headers.get("Content-Type", "")
        if "m3u8" in url.lower() and r._is_video_ct(ct):
            norm = url.split("?")[0]
            with r._lock:
                if norm in r._known:
                    return
                r._known.add(norm)
            info = {"url": url, "type": "m3u8", "quality": r._quality(url),
                    "timestamp": datetime.now().strftime("%H:%M:%S")}
            try:
                r.queue.put(("new_video", info))
            except Exception:
                pass

    def done(self):
        pass


class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry(f"{APP_WIDTH}x{APP_HEIGHT}")
        root.minsize(750, 520)
        self.proxy = None
        self.video_list = []
        self.downloading = {}
        self.output_dir = DEFAULT_DOWNLOAD_DIR
        self.port = DEFAULT_PROXY_PORT
        self.queue = queue.Queue()
        self._build_ui()
        self._poller()
        try:
            ico = Path(__file__).parent / "app_icon.ico"
            if _frozen():
                ico = Path(sys._MEIPASS) / "app_icon.ico"
            if ico.exists():
                root.iconbitmap(str(ico))
        except Exception:
            pass
        self._log("微信视频号下载器 v1.0 已启动")
        self._log("提示: 点击「启动代理」后，在微信中播放视频号即可捕获")

    def _build_ui(self):
        self._toolbar()
        self._main_area()
        self._statusbar()

    def _toolbar(self):
        bar = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        bar.pack(fill=tk.X)
        self.btn_proxy = ttk.Button(bar, text="启动代理", width=10, command=self._toggle_proxy)
        self.btn_proxy.pack(side=tk.LEFT, padx=(0, 6))
        self.lbl_dot = ttk.Label(bar, text="● 未启动", foreground="gray")
        self.lbl_dot.pack(side=tk.LEFT, padx=(0, 4))
        ttk.Label(bar, text="端口:").pack(side=tk.LEFT)
        self.ent_port = ttk.Entry(bar, width=6)
        self.ent_port.insert(0, str(self.port))
        self.ent_port.pack(side=tk.LEFT, padx=(4, 14))
        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=4)
        ttk.Button(bar, text="保存目录", width=8, command=self._pick_dir).pack(side=tk.LEFT, padx=(8, 2))
        self.lbl_dir = ttk.Label(bar, text=self._short(self.output_dir, 28), foreground="gray")
        self.lbl_dir.pack(side=tk.LEFT)
        ttk.Button(bar, text="全部下载", width=10, command=self._download_all).pack(side=tk.RIGHT, padx=4)
        ttk.Button(bar, text="下载选中", width=10, command=self._download_sel).pack(side=tk.RIGHT, padx=4)
        ttk.Button(bar, text="清空", width=6, command=self._clear).pack(side=tk.RIGHT, padx=4)

    def _main_area(self):
        paned = ttk.PanedWindow(self.root, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 4))
        up = ttk.Frame(paned)
        paned.add(up, weight=3)
        cols = ("#", "quality", "type", "url", "time", "status")
        self.tree = ttk.Treeview(up, columns=cols, show="headings", selectmode="extended")
        for c, w in zip(cols, [30, 50, 50, 460, 80, 80]):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w, anchor=tk.CENTER if c != "url" else tk.W)
        sb = ttk.Scrollbar(up, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        menu = tk.Menu(self.tree, tearoff=0)
        menu.add_command(label="下载", command=self._download_sel)
        menu.add_command(label="复制地址", command=self._copy_url)
        menu.add_separator()
        menu.add_command(label="移除", command=self._remove_sel)
        self.tree.bind("<Button-3>", lambda e: self._rclick(e, menu))
        self.tree.bind("<Double-Button-1>", lambda e: self._download_sel())
        lo = ttk.Frame(paned)
        paned.add(lo, weight=1)
        ttk.Label(lo, text="运行日志:").pack(anchor=tk.W, padx=(2, 0))
        self.log_area = scrolledtext.ScrolledText(lo, height=5, state=tk.DISABLED, wrap=tk.WORD)
        self.log_area.pack(fill=tk.BOTH, expand=True)

    def _statusbar(self):
        bar = ttk.Frame(self.root, padding=(10, 0, 10, 6))
        bar.pack(fill=tk.X)
        self.lbl_status = ttk.Label(bar, text="就绪", foreground="gray")
        self.lbl_status.pack(side=tk.LEFT)
        self.lbl_count = ttk.Label(bar, text="捕获: 0", foreground="gray")
        self.lbl_count.pack(side=tk.RIGHT)

    def _log(self, msg):
        t = datetime.now().strftime("%H:%M:%S")
        self.log_area.configure(state=tk.NORMAL)
        self.log_area.insert(tk.END, f"[{t}] {msg}\n")
        self.log_area.see(tk.END)
        self.log_area.configure(state=tk.DISABLED)

    def _toggle_proxy(self):
        if self.proxy and self.proxy.running:
            self._stop_proxy()
        else:
            self._start_proxy()

    def _start_proxy(self):
        try:
            p = int(self.ent_port.get())
            if p < 1024 or p > 65535:
                raise ValueError
            self.port = p
        except ValueError:
            messagebox.showerror("错误", "端口范围: 1024-65535")
            return
        self.btn_proxy.configure(state=tk.DISABLED, text="启动中...")
        self.lbl_dot.configure(text="● 启动中...", foreground="orange")
        self.lbl_status.configure(text="正在启动代理...", foreground="orange")
        self._log(f"正在启动代理 127.0.0.1:{self.port}...")
        self.root.update()
        self.proxy = ProxyRunner(self.port, self.queue)
        self.proxy.start()
        def check():
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(1.5)
            ok = s.connect_ex(("127.0.0.1", self.port)) == 0
            s.close()
            if ok:
                self._set_sys_proxy(True)
                self.btn_proxy.configure(state=tk.NORMAL, text="停止代理")
                self.lbl_dot.configure(text="● 运行中", foreground="green")
                self.lbl_status.configure(
                    text=f"代理运行在 127.0.0.1:{self.port}",
                    foreground="green")
                self._log(f"代理启动成功！端口 {self.port}")
            else:
                self.btn_proxy.configure(state=tk.NORMAL, text="启动代理")
                self.lbl_dot.configure(text="● 启动失败", foreground="red")
                self.lbl_status.configure(text="启动失败", foreground="red")
                self._log("代理启动失败")
                self.proxy.running = False
        self.root.after(2500, check)

    def _stop_proxy(self):
        self._set_sys_proxy(False)
        if self.proxy:
            self.proxy.stop()
            self.proxy = None
        self.btn_proxy.configure(text="启动代理")
        self.lbl_dot.configure(text="● 未启动", foreground="gray")
        self.lbl_status.configure(text="代理已停止", foreground="gray")
        self._log("代理已停止")

    def _set_sys_proxy(self, enable):
        if os.name != "nt":
            return
        if enable:
            cmd = (
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings" '
                '/v ProxyEnable /t REG_DWORD /d 1 /f && '
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings" '
                f'/v ProxyServer /t REG_SZ /d "127.0.0.1:{self.port}" /f'
            )
        else:
            cmd = (
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings" '
                '/v ProxyEnable /t REG_DWORD /d 0 /f'
            )
        subprocess.run(cmd, shell=True, capture_output=True)

    def _add_video(self, info):
        self.video_list.append(info)
        i = len(self.video_list)
        self.tree.insert("", tk.END, iid=str(i), values=(
            i, info.get("quality", "?"), info.get("type", "?").upper(),
            info["url"][:120], info.get("timestamp", ""), "待下载"))
        self.tree.see(str(i))
        self.lbl_count.configure(text=f"捕获: {len(self.video_list)}")
        self._log(f"[捕获] {info.get('quality','?')} {info.get('type','?').upper()}")

    def _clear(self):
        if not self.video_list:
            return
        if messagebox.askyesno("确认", "清空所有视频？"):
            self.video_list.clear()
            for i in self.tree.get_children():
                self.tree.delete(i)
            self.lbl_count.configure(text="捕获: 0")
            self._log("已清空列表")

    def _remove_sel(self):
        for iid in reversed(self.tree.selection()):
            idx = int(iid) - 1
            if 0 <= idx < len(self.video_list):
                del self.video_list[idx]
            self.tree.delete(iid)
        self._rebuild()

    def _rebuild(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for j, info in enumerate(self.video_list, 1):
            st = "下载中" if info["url"] in self.downloading else "待下载"
            self.tree.insert("", tk.END, iid=str(j), values=(
                j, info.get("quality", "?"), info.get("type", "?").upper(),
                info["url"][:120], info.get("timestamp", ""), st))
        self.lbl_count.configure(text=f"捕获: {len(self.video_list)}")

    def _rclick(self, ev, menu):
        iid = self.tree.identify_row(ev.y)
        if iid:
            self.tree.selection_set(iid)
            menu.post(ev.x_root, ev.y_root)

    def _copy_url(self):
        sel = self.tree.selection()
        if sel:
            idx = int(sel[0]) - 1
            self.root.clipboard_clear()
            self.root.clipboard_append(self.video_list[idx]["url"])
            self.lbl_status.configure(text="已复制到剪贴板", foreground="blue")

    def _download_sel(self):
        for iid in self.tree.selection():
            idx = int(iid) - 1
            if 0 <= idx < len(self.video_list):
                self._do_dl(self.video_list[idx], iid)

    def _download_all(self):
        if not self.video_list:
            messagebox.showinfo("提示", "没有可下载的视频")
            return
        todo = [(info, str(i + 1)) for i, info in enumerate(self.video_list)
                if info["url"] not in self.downloading]
        if not todo:
            return
        if messagebox.askyesno("确认", f"下载全部 {len(todo)} 个视频？"):
            for info, iid in todo:
                self._do_dl(info, iid)

    def _do_dl(self, info, iid):
        url = info["url"]
        if url in self.downloading:
            return
        self.downloading[url] = DownloadProgress()
        vals = list(self.tree.item(iid)["values"])
        vals[5] = "下载中"
        self.tree.item(iid, values=vals)
        self._log(f"[下载] 开始: {info.get('quality','')} {info.get('type','')}")
        t = threading.Thread(target=self._dl_thread, args=(info, iid), daemon=True)
        t.start()

    def _dl_thread(self, info, iid):
        url, quality = info["url"], info.get("quality", "")
        fname = generate_filename(url, quality)
        path = os.path.join(self.output_dir, fname)
        if os.path.exists(path):
            b, e = os.path.splitext(path)
            c = 1
            while os.path.exists(f"{b}_{c}{e}"):
                c += 1
            path = f"{b}_{c}{e}"
        def cb(p):
            self.queue.put(("progress", iid, url, p))
        try:
            result = download_video(url, output_path=path, on_progress=cb, overwrite=False)
            self.queue.put(("done", iid, url, result))
        except Exception as ex:
            self.queue.put(("error", iid, url, str(ex)))

    def _poller(self):
        try:
            while True:
                msg = self.queue.get_nowait()
                typ = msg[0]
                if typ == "new_video":
                    self._add_video(msg[1])
                elif typ == "progress":
                    _, iid, url, prog = msg
                    try:
                        vals = list(self.tree.item(iid)["values"])
                        vals[5] = f"{prog.percent:.0f}%"
                        self.tree.item(iid, values=vals)
                    except Exception:
                        pass
                elif typ == "done":
                    _, iid, url, path = msg
                    try:
                        vals = list(self.tree.item(iid)["values"])
                        vals[5] = "OK"
                        self.tree.item(iid, values=vals)
                    except Exception:
                        pass
                    self.downloading.pop(url, None)
                    self.lbl_status.configure(text=f"完成: {os.path.basename(path)}", foreground="green")
                    self._log(f"[完成] {os.path.basename(path)}")
                elif typ == "error":
                    _, iid, url, err = msg
                    try:
                        vals = list(self.tree.item(iid)["values"])
                        vals[5] = "FAIL"
                        self.tree.item(iid, values=vals)
                    except Exception:
                        pass
                    self.downloading.pop(url, None)
                    self.lbl_status.configure(text=f"失败: {err}", foreground="red")
                    self._log(f"[失败] {err}")
        except queue.Empty:
            pass
        self.root.after(200, self._poller)

    def _pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.output_dir, title="选择保存目录")
        if d:
            self.output_dir = d
            self.lbl_dir.configure(text=self._short(d, 28))

    @staticmethod
    def _short(s, n):
        return s if len(s) <= n else "..." + s[-(n - 3):]


def main():
    root = tk.Tk()
    try:
        ttk.Style().theme_use("vista")
    except Exception:
        pass
    app = App(root)
    def on_close():
        if app.proxy and app.proxy.running:
            app._stop_proxy()
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
