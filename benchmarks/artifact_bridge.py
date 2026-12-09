"""Tiny artifact bridge: serves QNX binaries (GET) and stores benchmark JSON posted from the QNX guest (POST)."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path("/mnt/c/Users/leyen/projects/prize-hunter/surggate-rt")
BIN = ROOT / "qnx" / "build" / "qnx_x86_64"
OUT = ROOT / "benchmarks" / "results"
OUT.mkdir(parents=True, exist_ok=True)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        return

    def do_GET(self):
        data = (BIN / self.path.lstrip("/")).read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        name = Path(self.path.lstrip("/")).name
        dest_dir = (ROOT / "evidence") if name.endswith((".kev", ".txt")) else OUT
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / name).write_bytes(self.rfile.read(n))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")


HTTPServer(("0.0.0.0", 19100), H).serve_forever()
