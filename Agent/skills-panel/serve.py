"""Serve the bundled skills panel and a read-only local registration snapshot."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import runpy
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
HOST = "127.0.0.1"
# Keep the standalone registrar usable with python -I, including outside config.
registrar = SimpleNamespace(**runpy.run_path(str(
    HERE.parent / "skills/skill-link-install/scripts/register-link.py")))


def snapshot():
    try:
        path = registrar.profile_path()
        raw = registrar.read_profile(path, writable=False)
        if raw is None:
            return 404, "未找到本机登记文件，请核对路径或手动导入。"
        data = registrar.parse_profile(raw, registrar.current_device())
        registrar.encode_profile(data)  # Enforce the panel’s expanded size limit.
        return 200, data
    except registrar.DeviceMismatch:
        return 409, "设备别名不符，请核实 SKILLS_PANEL_DEVICE 和文件归属。"
    except PermissionError:
        return 403, "没有权限读取登记文件，请检查文件及目录权限。"
    except (ValueError, RuntimeError, KeyError, RecursionError):
        return 422, "请检查登记路径、设备别名和 v1/v2 JSON 格式（最大 1 MiB，不能是软链接）。"
    except OSError:
        return 500, "无法读取本机登记，请检查文件路径和系统权限。"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Do not log request targets.

    def respond(self, status, body, mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        host = HOST if self.server.server_port == 80 else f"{HOST}:{self.server.server_port}"
        if self.headers.get_all("Host") != [host]:
            return self.respond(403, b"Invalid host")
        if self.path in ("/", "/index.html"):
            return self.respond(200, self.server.page, "text/html")
        if self.path != "/api/profile":
            return self.respond(404, b"Not found")
        # Require a custom header (cross-origin scripts would need a preflight).
        if (self.headers.get("X-Skills-Panel") != "1"
                or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
                or self.headers.get_all("Origin", ["http://" + host]) != ["http://" + host]):
            return self.respond(403, b"Same-origin panel only")
        status, payload = snapshot()
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        self.respond(status, body, "application/json")


def server(port):
    index = HERE / "index.html"
    if index.is_symlink():
        raise ValueError("index.html 不能是软链接")
    page = index.read_bytes().replace(b"default-src 'none';", b"default-src 'none'; connect-src 'self';", 1)
    page = page.replace(b"<body>", b"<body data-registration>", 1)
    httpd = ThreadingHTTPServer((HOST, port), Handler)
    httpd.page = page
    return httpd


def main():
    parser = argparse.ArgumentParser(description="启动只读技能面板")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("端口范围为 1–65535")
    try:
        with server(args.port) as httpd:
            print(f"打开 http://{HOST}:{args.port}/ （Ctrl+C 停止）\n"
                  f"远程 Linux 请在本地运行 ssh -N -L {HOST}:{args.port}:{HOST}:{args.port} user@server"
                  "，替换用户名和主机后访问上面的网址。", flush=True)
            httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as error:
        parser.error(f"启动失败，请检查 index.html 和端口（可用 --port 更换）：{error}")


if __name__ == "__main__":
    main()
