"""
가짜 ntfy 알림 서버 (시험용) — 인터넷 없이 PC ↔ 휴대폰 실시간 연동을 시험할 때 쓴다.

    python tools/fake_ntfy.py 8790
    PC   : set DIEUDIEU_NTFY=http://<이 PC 의 IP>:8790  후 실행.bat
    휴대폰: http://…/mobile/?ntfy=http://<이 PC 의 IP>:8790

진짜 ntfy(https://ntfy.sh)에서 이 프로그램이 쓰는 부분만 흉내 낸다.
  POST /<채널>                 글 보내기 → {"id", "time", "event":"message", "topic", "message"}
  GET  /<채널>/json?since=…    한 줄에 JSON 하나씩 (지난 글 + 새 글을 계속)
  GET  /<채널>/sse?since=…     같은 것을 EventSource(SSE) 형식으로
  since: 30m·6h 같은 기간, 메시지 id(그 다음부터), all
자동 테스트(tools/run_tests.py)도 이 서버를 띄워 PC 쪽 보내기·받기를 시험한다.
"""

from __future__ import annotations

import json
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

KEEPALIVE_SEC = 20


class Store:
    def __init__(self):
        self.messages: list[dict] = []
        self.changed = threading.Condition()

    def add(self, topic: str, text: str) -> dict:
        message = {"id": secrets.token_hex(6), "time": int(time.time()), "event": "message", "topic": topic, "message": text}
        with self.changed:
            self.messages.append(message)
            self.changed.notify_all()
        return message

    def after(self, topic: str, since: str, start_index: int | None = None) -> tuple[list[dict], int]:
        """since 조건에 맞는 글 (처음 부를 때) 또는 start_index 다음 글. (글 목록, 다음 위치)"""
        with self.changed:
            items = self.messages
            if start_index is None:
                start_index = 0
                ids = [m["id"] for m in items]
                if since in ids:
                    start_index = ids.index(since) + 1
                else:
                    match = re.fullmatch(r"(\d+)([smh])", since or "")
                    if match:
                        cutoff = time.time() - int(match.group(1)) * {"s": 1, "m": 60, "h": 3600}[match.group(2)]
                        start_index = next((i for i, m in enumerate(items) if m["time"] >= cutoff), len(items))
                    elif since != "all":
                        start_index = len(items)
            found = [m for m in items[start_index:] if m["topic"] == topic]
            return found, len(items)


STORE = Store()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):        # 조용히
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        topic = urlparse(self.path).path.strip("/")
        length = int(self.headers.get("Content-Length", 0))
        text = self.rfile.read(length).decode("utf-8", errors="replace")
        if not re.fullmatch(r"[\w-]{1,64}", topic):
            self.send_error(400)
            return
        body = json.dumps(STORE.add(topic, text)).encode("utf-8")
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        match = re.fullmatch(r"/([\w-]{1,64})/(json|sse)", url.path)
        if not match:
            self.send_error(404)
            return
        topic, kind = match.groups()
        since = parse_qs(url.query).get("since", [""])[0]
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "text/event-stream" if kind == "sse" else "application/x-ndjson")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def send(message: dict) -> None:
            line = json.dumps(message, ensure_ascii=False)
            data = f"id: {message['id']}\nevent: message\ndata: {line}\n\n" if kind == "sse" else line + "\n"
            self.wfile.write(data.encode("utf-8"))
            self.wfile.flush()

        try:
            send({"id": "open", "time": int(time.time()), "event": "open", "topic": topic})
            found, index = STORE.after(topic, since)
            for message in found:
                send(message)
            while True:
                with STORE.changed:
                    STORE.changed.wait(KEEPALIVE_SEC)
                found, index = STORE.after(topic, since, index)
                for message in found:
                    send(message)
                if not found:
                    send({"id": "ka", "time": int(time.time()), "event": "keepalive", "topic": topic})
        except (BrokenPipeError, ConnectionResetError, OSError):
            return


def serve(port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
    serve(port)
    print(f"가짜 ntfy 서버: http://localhost:{port}  (끝내려면 Ctrl+C)")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
