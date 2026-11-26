import json
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from studio_db import RuleError, json_text

MAX_BODY = 1024 * 1024


class Unavailable(Exception):
    pass


def loopback(port):
    return f'http://127.0.0.1:{port}'


def request_json(base, path, body=None, query=None):
    url = base + path
    if query:
        url += '?' + urlencode(query)
    data = None if body is None else json_text(body).encode('utf-8')
    request = Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        try:
            reply = build_opener(ProxyHandler({})).open(request, timeout=5)
        except HTTPError as error:
            reply = error
        with reply:
            payload = json.loads(reply.read())
            if not isinstance(payload, dict):
                raise ValueError('expected a JSON object')
            return reply.code, payload
    except (OSError, HTTPException, ValueError) as error:
        raise Unavailable(path) from error


def output_client(addresses):
    def call(channel, path, *, body=None, query=None):
        code, payload = request_json(addresses[channel], path, body, query)
        if code != 200:
            raise Unavailable(f'{channel} {path}: HTTP {code}')
        return payload

    return call


def _query(raw):
    params = parse_qs(raw, keep_blank_values=True, max_num_fields=32)
    if any(len(values) != 1 for values in params.values()):
        raise RuleError('repeated_query_key')
    return {key: values[0] for key, values in params.items()}


def create_server(port, dispatch):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            self.handle_json('GET')

        def do_POST(self):
            self.handle_json('POST')

        def handle_json(self, method):
            try:
                url = urlsplit(self.path)
                query = _query(url.query)
                body = {}
                if method == 'POST':
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 < length <= MAX_BODY:
                        raise RuleError('invalid_body_length')
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict):
                        raise RuleError('invalid_json_object')
                result = dispatch(method, url.path, query, body)
            except RuleError as error:
                result = error.http_status, {'status': error.code}
            except (ValueError, RecursionError):
                result = 400, {'status': 'invalid_input'}
            except Unavailable:
                result = 503, {'status': 'unavailable'}

            if result is None:
                self.close_connection = True
                return
            code, payload = result
            encoded = json_text(payload).encode('utf-8')
            try:
                self.send_response(code)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def serve(port, dispatch):
    with create_server(port, dispatch) as server:
        print(loopback(server.server_port), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return
