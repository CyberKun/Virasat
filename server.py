"""Loopback development server. No static access to repository files."""
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from urllib.parse import urlsplit
import core
from agents.draft import NoDirections

slot = BoundedSemaphore(1)

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, payload):
        data = json.dumps(payload, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route == "/api/demo":
            return self.reply(200, core.fixture("demo"))
        if route == "/api/health":
            return self.reply(200, {"status":"ok"})
        if route.startswith("/api/demo/"):
            result = core.fixture("checks").get(route.split("/")[-1])
            if result:
                return self.reply(200, result)
        self.reply(404, {"error":"Unknown route"})

    def do_POST(self):
        if self.headers.get("X-Virasat") != "1":
            return self.reply(403, {"error":"Missing local client header"})
        if self.path not in ("/api/analyze", "/api/check"):
            return self.reply(404, {"error":"Unknown route"})
        video = self.path == "/api/analyze"
        allowed = ("video/mp4","video/webm","video/quicktime") if video else ("application/json",)
        if self.headers.get_content_type() not in allowed:
            return self.reply(415, {"error":"Unsupported media type"})
        size = self.headers.get("Content-Length","")
        if not size.isdecimal() or len(size)>10 or not 0<int(size)<=(200 if video else 8)*1024**2:
            return self.reply(413, {"error":"Invalid upload size"})
        if not slot.acquire(False):
            return self.reply(409, {"error":"One recording is already processing"})
        try:
            self.connection.settimeout(60)
            with TemporaryDirectory() as folder:
                root = Path(folder)
                if video:
                    path = root / "input.video"
                    left = int(size)
                    with path.open("wb") as out:
                        while left:
                            chunk = self.rfile.read(min(left, 1024**2))
                            core.require(chunk)
                            out.write(chunk)
                            left -= len(chunk)
                    mode = self.headers.get("X-Virasat-Mode", "quick")
                    core.require(mode in core.ANALYSIS_MODES)
                    language = self.headers.get("X-Virasat-Language", "auto")
                    core.require(language in ("auto", "hi"))
                    result = core.analyze(path, root, mode=mode, hindi=language == "hi")
                else:
                    import base64
                    body = json.loads(self.rfile.read(int(size)))
                    image = base64.b64decode(body["jpeg"], validate=True)
                    core.require(image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9"))
                    core.require(core.words(body["step"]["cue"]))
                    result = core.check(body["step"], image)
            self.reply(200, result)
        except NoDirections:
            self.reply(422, {"error":"No clear spoken cooking directions found. Try a narrated clip."})
        except (ImportError, RuntimeError):
            self.reply(503, {"error":"Processing unavailable. Check the local server and installed models, then try again."})
        except (KeyError, TypeError, ValueError, OverflowError):
            self.reply(422, {"error":"Unable to verify the input or result. Try another clip or image."})
        except Exception as exc:
            logging.error("Processing error: %s", type(exc).__name__)
            self.reply(500, {"error":"Processing failed"})
        finally:
            slot.release()

if __name__ == "__main__":
    print("Virasat API at http://127.0.0.1:8765/api/demo", flush=True)
    ThreadingHTTPServer(("127.0.0.1",8765), Handler).serve_forever()
