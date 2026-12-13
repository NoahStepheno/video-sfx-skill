"""Local-only studio, opened in the user's browser. No third-party resources."""

import base64
import csv
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

import bank
from media import BUNDLE, HIDE, atomic, digest
from project import SCORE, STATE, Project, asset, create
from story import STYLES, moment, read_text

EXT = {
    "actions": "csv",
    "movie": "mp4",
    "subs": "srt",
    "board": "md",
    "score": "md",
    "folder": "",
    "library": "",
}


def pick(kind):
    ext = EXT[kind]
    if sys.platform == "darwin":
        script = (
            'POSIX path of (choose file of type {"' + ext + '"})'
            if ext
            else "POSIX path of (choose folder)"
        )
        cmd = ["/usr/bin/osascript", "-e", script]
    elif os.name == "nt":
        dialog = (
            (f"$f=New-Object System.Windows.Forms.OpenFileDialog\n$f.Filter='*.{ext}|*.{ext}'\n")
            if ext
            else "$f=New-Object System.Windows.Forms.FolderBrowserDialog\n"
        )
        code = (
            "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)\n"
            "Add-Type -AssemblyName System.Windows.Forms\n"
            + dialog
            + "if ($f.ShowDialog() -eq 'OK') { $f."
            + ("FileName" if ext else "SelectedPath")
            + " }"
        )
        cmd = [
            str(Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"),
            "-NoProfile",
            "-STA",
            "-EncodedCommand",
            base64.b64encode(code.encode("utf-16le")).decode(),
        ]
    else:
        raise ValueError("请粘贴本机绝对路径。")
    p = subprocess.run(cmd, capture_output=True, creationflags=HIDE, check=False)
    if p.returncode and b"-128" not in p.stderr:
        raise ValueError("系统选择器未能启动，请粘贴完整路径。")
    return p.stdout.decode("utf-8-sig").strip()


class Studio:
    def __init__(self):
        self.root = None
        self.files = {}
        self.stop = False
        self.lock = threading.Lock()
        self.touched = time.monotonic()
        from sfx import doctor

        try:
            self.status = doctor().splitlines()[-1]
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            RuntimeError,
            csv.Error,
            StopIteration,
        ) as exc:
            self.status = "请修复安装包后重试。" + str(exc)

    def expose(self, p):
        token = secrets.token_hex(12)
        self.files[token] = p
        return "media/" + token

    def dispatch(self, data):
        op = data["op"]
        if op == "exit":
            self.stop = True
            return {"status": "制作台已退出，可以关闭页面。"}
        if op == "status":
            return {"status": self.status, "library": str(bank.library_path() or "")}
        if op == "pick":
            return {"path": pick(data["kind"])}
        if op == "plan":
            p = create(
                data["movie"],
                data["subs"],
                data.get("folder") or None,
                data.get("board"),
                int(data.get("offset") or 0),
                data.get("library"),
                data.get("style") or None,
                data.get("actions") or None,
            )
            self.root = p.root
        elif op == "open":
            p = Project(data["folder"])
            self.root = p.root
        else:
            if not self.root or str(self.root) != data.get("project"):
                raise ValueError("请重新打开当前项目。")
            p = Project(self.root)

        def current():
            return digest(p.root / SCORE)

        if op not in ("plan", "open", "show") and current() != data.get("base"):
            raise ValueError("分镜已在其他窗口改动。请先复制当前编辑内容，再重新打开项目。")
        result = {}
        if op == "listen":
            return {"sound": self.expose(p.listen(data["sound"]))}
        if op == "show":
            if os.name == "nt":
                os.startfile(str(p.root))
            else:
                subprocess.Popen(["/usr/bin/open", str(p.root)])
            return {}
        if op == "import":
            p.verify()
            p.save(read_text(asset(data["score"], ".md")).replace("\r\n", "\n"))
        if op == "restore":
            p.restore(data["version"])
        if op in ("save", "sample", "full"):
            p.save(data["body"], "制作台保存分镜")
            if op != "save":
                start = moment(data["start"]) if op == "sample" and data["start"] else None
                video, wav = p.render(op == "full", start, float(data.get("seconds") or 25))
                result.update(
                    video=self.expose(video),
                    audio=self.expose(wav),
                    output=str(video.parent),
                    report=read_text(video.parent / "复核.md").splitlines()[2],
                )
        if op == "library":
            path = Path(data["library"]).expanduser().resolve()
            if not data["library"] or not path.is_dir():
                raise ValueError("请先选择个人素材目录")
            result["message"] = p.refresh(path)
            bank.CONFIG.parent.mkdir(parents=True, exist_ok=True)
            atomic(bank.CONFIG, str(path))
        result.update(
            body=p.body,
            base=current(),
            project=str(p.root),
            version=p.version,
            records=read_text(p.root / STATE),
            timing=read_text(p.root / "核对/校时.md"),
            versions=sorted(
                [d.name for d in p.versions.glob("v*") if (d / SCORE).is_file()], reverse=True
            ),
            sounds=[[s.id, s.title, s.category, s.mark] for s in p.catalog.values()],
            title=p.movie.name,
            style=STYLES[p.style],
            duration=p.duration,
        )
        return result


def serve(no_browser=False):
    app = Studio()
    token = secrets.token_urlsafe(26)
    prefix = "/" + token + "/"
    page = Path(__file__).parent / "studio.html"
    if not page.exists():
        page = BUNDLE / "studio.html"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def valid(self):
            return self.headers.get("Host") == host and self.path.startswith(prefix)

        def headers_for(self, kind, size, code=200):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            )

        def do_GET(self):
            if not self.valid():
                return self.send_error(404)
            if self.path == prefix:
                body = page.read_bytes()
                self.headers_for("text/html; charset=utf-8", len(body))
                self.end_headers()
                self.wfile.write(body)
                return
            key = self.path[len(prefix + "media/") :]
            path = app.files.get(key)
            if not self.path.startswith(prefix + "media/") or not path or not path.is_file():
                return self.send_error(404)
            size = path.stat().st_size
            match = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            a, b = (
                (int(match[1]), min(size - 1, int(match[2] or size - 1)))
                if match
                else (0, size - 1)
            )
            if not 0 <= a <= b < size:
                return self.send_error(416)
            self.headers_for(
                "video/mp4" if path.suffix == ".mp4" else "audio/wav",
                b - a + 1,
                206 if match else 200,
            )
            self.send_header("Accept-Ranges", "bytes")
            if match:
                self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            self.end_headers()
            try:
                with path.open("rb") as file:
                    file.seek(a)
                    remaining = b - a + 1
                    while remaining > 0:
                        chunk = file.read(min(remaining, 256 * 1024))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (ConnectionError, OSError):
                pass

        def do_POST(self):
            if not (
                self.valid()
                and self.path == prefix + "run"
                and self.headers.get("Origin") == "http://" + host
                and self.headers.get("Content-Type") == "application/json"
            ):
                return self.send_error(403)
            try:
                n = int(self.headers["Content-Length"])
                if not 0 < n <= 8388608:
                    raise ValueError("请求过大")
                data = json.loads(self.rfile.read(n))
                with app.lock:
                    response = app.dispatch(data)
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                RuntimeError,
                csv.Error,
                StopIteration,
            ) as exc:
                response = {"error": str(exc) or "无法读取项目记录，请检查文件完整性。"}
            app.touched = time.monotonic()
            body = json.dumps(response, ensure_ascii=False).encode()
            self.headers_for("application/json", len(body))
            self.end_headers()
            self.wfile.write(body)

    class LocalServer(ThreadingHTTPServer):
        def server_bind(self):
            # The local endpoint already has a known name. Avoid reverse DNS at launch.
            TCPServer.server_bind(self)
            self.server_name, self.server_port = self.server_address

    with LocalServer(("127.0.0.1", 0), Handler) as server:
        server.daemon_threads = False
        server.timeout = 0.5
        host = "127.0.0.1:" + str(server.server_port)
        url = "http://" + host + prefix
        if sys.stdout:
            print(url, flush=True)
        if not no_browser:
            if sys.platform == "darwin":
                subprocess.Popen(["/usr/bin/open", url])
            else:
                webbrowser.open(url)
        while not app.stop and (app.lock.locked() or time.monotonic() - app.touched < 3600):
            server.handle_request()
