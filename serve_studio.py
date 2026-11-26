"""Start the desk and both picture endpoints for an interactive session.

The API runtime manifest has version 1 and an empty setup list. Its start
command supplies the loopback host and desk port. GET /health lists both
picture endpoints for the /watch calls documented in README.md. The verify
and demo commands run the complete regression and the ordinary lesson.
"""

import argparse
from contextlib import ExitStack, contextmanager
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from desk.service import dispatch_desk_request
from output.service import dispatch_output_request
from studio_db import CHANNELS, DESK_SCHEMA, OUTPUT_SCHEMA, initialize_database
from studio_http import create_server, loopback, output_client, serve


@contextmanager
def run_output(db, channel):
    with create_server(0, partial(dispatch_output_request, db, channel)) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        thread.start()
        try:
            yield loopback(server.server_port)
        finally:
            server.shutdown()
            thread.join()


def main():
    parser = argparse.ArgumentParser(description='Run a local pottery classroom')
    parser.add_argument('--host', required=True, choices=('127.0.0.1',))
    parser.add_argument('--port', required=True, type=int)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='pottery-api-') as directory, ExitStack() as outputs:
        desk_db = Path(directory) / 'desk.sqlite'
        output_db = Path(directory) / 'outputs.sqlite'
        initialize_database(desk_db, DESK_SCHEMA)
        initialize_database(output_db, OUTPUT_SCHEMA)
        addresses = {channel: outputs.enter_context(run_output(output_db, channel)) for channel in CHANNELS}
        send = output_client(addresses)

        def dispatch(method, route, query, body):
            if (method, route) == ('GET', '/health'):
                return 200, {'status': 'ready', 'outputs': addresses}
            return dispatch_desk_request(desk_db, send, method, route, query, body)

        serve(args.port, dispatch)


if __name__ == '__main__':
    main()
