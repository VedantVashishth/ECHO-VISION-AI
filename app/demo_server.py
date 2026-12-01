"""Serve the EchoVision browser studio locally or inside the training notebook."""
import argparse
import json
import logging
import re
import shutil
import sys
import tempfile
import threading
import uuid
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ASSETS = Path(__file__).resolve().parent / "studio"
MAX_UPLOAD = 50 * 1024 * 1024
VIDEO_TYPES = {".avi", ".mp4", ".mov", ".mkv", ".webm"}


def start_studio(infer=None, host="127.0.0.1", port=8765, model_source="notebook"):
    """Start a studio. The optional callable accepts a video and output directory."""
    runs = tempfile.TemporaryDirectory(prefix="echovision-")
    root = Path(runs.name)
    model_lock = threading.Lock()
    jobs = {}

    def process(job, upload):
        folder = root / job
        try:
            result = infer(upload, folder)
            payload = {key: result[key] for key in (
                "predicted_ef", "fps", "area_pixels", "volume_pixels", "beats", "ef_interval"
            ) if key in result}
            payload["videos"] = {
                kind: f"media/{job}/{kind}.mp4"
                for kind in ("original", "segmented", "comparison")
            }
            json.dumps(payload, allow_nan=False)
            jobs[job] = (200, payload)
        except Exception:
            logging.exception("EchoVision inference failed")
            shutil.rmtree(folder, ignore_errors=True)
            jobs[job] = (422, {"error": "Could not process this video. Try another clip or check the runtime logs."})
        finally:
            upload.unlink(missing_ok=True)
            model_lock.release()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def json_response(self, status, payload):
            body = json.dumps(payload, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/api/status":
                return self.json_response(200, {"connected": infer is not None, "model_source": model_source if infer else None})
            match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})", path)
            if match and match[1] in jobs:
                return self.json_response(*jobs[match[1]])
            assets = {
                "/": ("index.html", "text/html; charset=utf-8"),
                "/styles.css": ("styles.css", "text/css"),
                "/app.js": ("app.js", "text/javascript"),
            }
            if path in assets:
                filename, content_type = assets[path]
                return self.send_file(ASSETS / filename, content_type)
            match = re.fullmatch(r"/media/([a-f0-9]{32})/(original|segmented|comparison)\.mp4", path)
            if match:
                job, view = match.groups()
                return self.send_file(root / job / f"{view}.mp4", "video/mp4")
            self.send_error(404)

        def send_file(self, file, content_type):
            if not file.is_file():
                return self.send_error(404)
            size = file.stat().st_size
            start, end = 0, size - 1
            requested = self.headers.get("Range")
            if requested:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested)
                if match and match[1]:
                    start = int(match[1])
                    end = min(end, int(match[2])) if match[2] else end
                elif match and match[2]:
                    start = max(0, size - int(match[2]))
                else:
                    start = size
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
            self.send_response(206 if requested else 200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            if requested:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with file.open("rb") as stream, suppress(BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

        def do_POST(self):
            if urlsplit(self.path).path != "/api/infer":
                return self.json_response(404, {"error": "Unknown endpoint."})
            if infer is None:
                return self.json_response(503, {"error": "Start the studio with weights to enable inference."})
            suffix = Path(self.headers.get("X-Video-Name", "")).suffix.lower()
            if suffix not in VIDEO_TYPES:
                return self.json_response(400, {"error": "Choose an AVI, MP4, MOV, MKV, or WebM video."})
            try:
                remaining = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                remaining = 0
            if remaining <= 0 or remaining > MAX_UPLOAD:
                return self.json_response(413, {"error": "Choose a nonempty video up to 50 MB."})
            if not model_lock.acquire(blocking=False):
                return self.json_response(409, {"error": "The models are processing another video. Try again shortly."})

            job = uuid.uuid4().hex
            upload = root / (job + suffix)
            try:
                self.connection.settimeout(60)
                with upload.open("wb") as stream:
                    while remaining:
                        chunk = self.rfile.read(min(65536, remaining))
                        if not chunk:
                            raise ValueError("Incomplete upload")
                        stream.write(chunk)
                        remaining -= len(chunk)
                jobs[job] = (202, {"status": "processing"})
                threading.Thread(target=process, args=(job, upload), daemon=True).start()
            except (OSError, ValueError, RuntimeError):
                upload.unlink(missing_ok=True)
                jobs.pop(job, None)
                model_lock.release()
                return self.json_response(400, {"error": "The video upload did not finish. Try again."})
            self.json_response(202, {"job": f"api/jobs/{job}"})

    server = ThreadingHTTPServer((host, port), Handler)
    server.run_storage = runs
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def model_runner(source, segmentation, ef):
    source = Path(source).resolve()
    segmentation = Path(segmentation).resolve()
    ef = Path(ef).resolve()
    for file in (source / "echo_workflow.py", segmentation, ef):
        if not file.is_file():
            raise FileNotFoundError(file)
    sys.path.insert(0, str(source))
    from echo_workflow import infer

    def run(video, destination):
        return infer(video, segmentation, ef, destination)

    return run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Launch EchoVision Studio.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--source", help="Notebook-generated source folder")
    parser.add_argument("--seg", help="Exported segmentation checkpoint")
    parser.add_argument("--ef", help="Exported EF checkpoint")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--preview", action="store_true", help="Open the interface without loading models")
    modes.add_argument("--simpson-source", metavar="DIRECTORY", help="Path to the pinned SimpsonEF checkout")
    args = parser.parse_args()
    model_paths = (args.source, args.seg, args.ef)
    if any(model_paths) and not all(model_paths):
        parser.error("--source, --seg, and --ef are required together")
    if (args.preview or args.simpson_source) and any(model_paths):
        parser.error("Choose either notebook model exports or one of the other studio modes")
    if args.preview:
        infer, model_source = None, None
    elif all(model_paths):
        infer, model_source = model_runner(*model_paths), "notebook"
    else:
        local_dependencies = Path(__file__).resolve().parents[1] / ".runtime" / "cpu"
        if local_dependencies.is_dir():
            sys.path.insert(1, str(local_dependencies))
        try:
            from simpson_studio import DEFAULT_SOURCE, load_runner

            infer = load_runner(args.simpson_source or DEFAULT_SOURCE)
        except (ImportError, FileNotFoundError) as error:
            parser.exit(1, f"Unable to start SimpsonEF: {error}\nPython: {sys.executable}\n"
                           "Use the Python installation with CPU PyTorch, or follow the setup in README.md.\n")
        model_source = "simpson"
    server = start_studio(infer, port=args.port, model_source=model_source)
    print(f"EchoVision Studio is open at http://127.0.0.1:{server.server_port}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()
        server.server_close()
