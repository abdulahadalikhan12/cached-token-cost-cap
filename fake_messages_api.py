"""A local stand-in for POST /v1/messages that reports usage the way Anthropic documents it.

One agent run with prompt caching on: a 20,000-token prefix (system prompt and tools), then
1,500 new tokens per call. Everything seen before is a cache read, new tokens are a cache write,
and only the few tokens after the last breakpoint are counted in `input_tokens`.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PREFIX, GROWTH, TAIL, OUTPUT = 20_000, 1_500, 8, 400


def usage_for(call: int) -> dict:
    """Usage block for the call-th request of the run, counted from 1."""
    cached = 0 if call == 1 else PREFIX + (call - 1) * GROWTH
    return {
        "input_tokens": TAIL,
        "cache_read_input_tokens": cached,
        "cache_creation_input_tokens": PREFIX + call * GROWTH - cached,
        "output_tokens": OUTPUT,
    }


def start(usage=usage_for):
    """Serve on a free port. Returns (base_url, list of usage blocks served)."""
    served = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["content-length"])))
            served.append(usage(len(served) + 1))
            body = json.dumps(
                {
                    "id": f"msg_{len(served)}",
                    "type": "message",
                    "role": "assistant",
                    "model": request["model"],
                    "content": [{"type": "text", "text": "next step"}],
                    "stop_reason": "end_turn",
                    "stop_sequence": None,
                    "usage": served[-1],
                }
            ).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}", served
