"""Local JSON interface for source workers and the instrument controller."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

from .console import dispatch, initialize, operations
from .storage import database, InvalidOperation


def handler_for(path):
    names = operations()

    class Handler(BaseHTTPRequestHandler):
        def output(self, status, value):
            body = json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *_args):
            pass

        def do_GET(self):
            if self.path == '/healthz':
                self.output(200, {'ready': True})
            elif self.path == '/routes':
                self.output(200, {'post': [f'/v1/{name}' for name in names]})
            else:
                self.output(404, {'error': 'unknown route'})

        def do_POST(self):
            command = self.path.removeprefix('/v1/')
            if not self.path.startswith('/v1/') or command not in names:
                self.output(404, {'error': 'unknown route'})
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if size < 1 or size > 4_000_000:
                    raise InvalidOperation('request body is missing or too large', 413)
                spec = json.loads(self.rfile.read(size))
                with database(path) as connection:
                    value = dispatch(connection, command, spec)
            except InvalidOperation as failure:
                self.output(failure.status, {'error': str(failure)})
            except (ValueError, UnicodeError):
                self.output(400, {'error': 'invalid JSON body'})
            else:
                self.output(200, value)

    return Handler


def server(path, host, port):
    with database(path) as connection:
        initialize(connection)
    return ThreadingHTTPServer((host, port), handler_for(path))
