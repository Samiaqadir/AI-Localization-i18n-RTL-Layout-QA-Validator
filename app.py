"""Browser-based interactive dashboard server for the i18n & RTL Layout QA Validator."""

from __future__ import annotations

import argparse
import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from main import run_validation
from src.web_ui import DASHBOARD_HTML


class ValidatorAppConfig:
    """Shared runtime paths for the HTTP handler."""

    def __init__(self, project_root: Path, fixtures_dir: Path, output_path: Path) -> None:
        self.project_root = project_root.resolve()
        self.fixtures_dir = fixtures_dir.resolve()
        self.locales_dir = (self.fixtures_dir / "locales").resolve()
        self.templates_dir = (self.fixtures_dir / "templates").resolve()
        self.output_path = output_path.resolve()


def _json_response(status: int, payload: Any) -> tuple[int, str, bytes]:
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    return status, "application/json; charset=utf-8", raw


def dispatch_request(
    config: ValidatorAppConfig,
    method: str,
    raw_path: str,
    body: bytes = b"",
) -> tuple[int, str, bytes]:
    """Route an HTTP request to the dashboard UI, report reader, or live validator."""
    parsed = urlparse(raw_path)

    if method == "GET":
        if parsed.path == "/":
            return HTTPStatus.OK, "text/html; charset=utf-8", DASHBOARD_HTML.encode("utf-8")

        if parsed.path == "/api/report":
            if not config.output_path.is_file():
                report = run_validation(
                    project_root=config.project_root,
                    locales_dir=config.locales_dir,
                    templates_dir=config.templates_dir,
                    output_path=config.output_path,
                )
                return (
                    HTTPStatus.OK,
                    "application/json; charset=utf-8",
                    report.model_dump_json(indent=2).encode("utf-8"),
                )
            return HTTPStatus.OK, "application/json; charset=utf-8", config.output_path.read_bytes()

        if parsed.path == "/api/template":
            qs = parse_qs(parsed.query)
            name = (qs.get("name") or [""])[0]
            if not name or Path(name).name != name:
                return _json_response(HTTPStatus.BAD_REQUEST, {"error": "Invalid template name"})
            target = (config.templates_dir / name).resolve()
            if not target.is_relative_to(config.templates_dir) or not target.is_file():
                return _json_response(HTTPStatus.NOT_FOUND, {"error": "Template not found"})
            return HTTPStatus.OK, "text/html; charset=utf-8", target.read_bytes()

        return _json_response(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    if method == "POST":
        if parsed.path != "/api/run":
            return _json_response(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        payload_bytes = body if body else b"{}"
        try:
            params = json.loads(payload_bytes.decode("utf-8"))
        except json.JSONDecodeError:
            return _json_response(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})

        threshold = float(params.get("expansion_threshold", 0.40))
        if threshold <= 0.0 or threshold > 5.0:
            return _json_response(HTTPStatus.BAD_REQUEST, {"error": "expansion_threshold out of bounds"})

        ai_mode = str(params.get("ai_mode", "auto"))
        if ai_mode not in {"auto", "gemini", "openai", "fallback", "off"}:
            return _json_response(HTTPStatus.BAD_REQUEST, {"error": "Invalid ai_mode"})

        report = run_validation(
            project_root=config.project_root,
            locales_dir=config.locales_dir,
            templates_dir=config.templates_dir,
            output_path=config.output_path,
            expansion_threshold=threshold,
            ai_mode=ai_mode,
        )
        return (
            HTTPStatus.OK,
            "application/json; charset=utf-8",
            report.model_dump_json(indent=2).encode("utf-8"),
        )

    return _json_response(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "Method not allowed"})


def make_handler(config: ValidatorAppConfig) -> type[BaseHTTPRequestHandler]:
    """Create a request handler bound to the given ValidatorAppConfig."""

    class ValidatorRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            sys.stderr.write(f"[web] {self.address_string()} - {format % args}\n")

        def _send(self, status: int, content_type: str, payload: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:
            status, content_type, payload = dispatch_request(config, "GET", self.path)
            self._send(status, content_type, payload)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(length) if length > 0 else b""
            status, content_type, payload = dispatch_request(config, "POST", self.path, body)
            self._send(status, content_type, payload)

    return ValidatorRequestHandler


def create_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
    project_root: Optional[Path] = None,
    fixtures_dir: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> ThreadingHTTPServer:
    """Create and return a configured ThreadingHTTPServer instance."""
    root = (project_root or Path(__file__).resolve().parent).resolve()
    fixtures = (fixtures_dir or (root / "fixtures")).resolve()
    output = (output_path or (root / "reports" / "parity_report.json")).resolve()
    cfg = ValidatorAppConfig(project_root=root, fixtures_dir=fixtures, output_path=output)
    return ThreadingHTTPServer((host, port), make_handler(cfg))


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Start the i18n & RTL QA Validator web UI.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8080, help="Bind port (default: 8080).")
    args = parser.parse_args(argv)

    server = create_server(host=args.host, port=args.port)
    actual_host, actual_port = server.server_address
    print(f"i18n & RTL QA Validator Web UI running at http://{actual_host}:{actual_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down web server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
