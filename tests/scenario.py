import json
from contextlib import ExitStack, contextmanager
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread

from desk.service import dispatch_desk_request
from output.service import dispatch_output_request
from studio_db import CHANNELS, DESK_SCHEMA, OUTPUT_SCHEMA, initialize_database
from studio_http import create_server, loopback, output_client, request_json


@contextmanager
def running_http(dispatch):
    with create_server(0, dispatch) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        thread.start()
        try:
            yield loopback(server.server_port)
        finally:
            server.shutdown()
            thread.join()


class DeliveryGate:
    def __init__(self):
        self.lock = Lock()
        self.path = None
        self.mode = None
        self.request_id = None
        self.hide_outcome = False
        self.held = None
        self.committed_reply = None

    def arm(self, path, mode, request_id=None, *, hide_outcome=False):
        with self.lock:
            self.path, self.mode, self.request_id = path, mode, request_id
            self.hide_outcome = hide_outcome
            self.held = self.committed_reply = None

    def reveal_outcome(self):
        with self.lock:
            self.hide_outcome = False

    def dispatch(self, upstream, method, path, query, body):
        with self.lock:
            if path == '/outcome' and self.hide_outcome and query.get('request') == self.request_id:
                return None
            selected = (method == 'POST' and path == self.path
                        and (self.request_id is None or body.get('request') == self.request_id))
            mode = self.mode if selected else None
            if selected:
                self.mode = None
            if mode == 'before':
                self.held = (path, body, query)
                return None
        result = request_json(upstream, path, body if method == 'POST' else None, query)
        if mode == 'after':
            with self.lock:
                self.committed_reply = result
            return None
        return result

    def deliver(self, upstream):
        with self.lock:
            if self.held is None:
                raise AssertionError('no delayed command')
            path, body, query = self.held
        result = request_json(upstream, path, body, query)
        with self.lock:
            self.held = None
        return result


class Studio:
    def __init__(self):
        self.resources = ExitStack()
        self.servers = ExitStack()
        self.gates = {channel: DeliveryGate() for channel in CHANNELS}

    def __enter__(self):
        try:
            directory = Path(self.resources.enter_context(TemporaryDirectory(prefix='pottery-')))
            self.desk_db = directory / 'desk.sqlite'
            self.output_db = directory / 'outputs.sqlite'
            self.resources.callback(self.servers.close)
            self.restart()
            return self
        except BaseException:
            self.resources.close()
            raise

    def __exit__(self, *exc):
        return self.resources.__exit__(*exc)

    def restart(self):
        self.servers.close()
        initialize_database(self.desk_db, DESK_SCHEMA)
        initialize_database(self.output_db, OUTPUT_SCHEMA)
        self.outputs = {}
        relays = {}
        for channel in CHANNELS:
            dispatch = partial(dispatch_output_request, self.output_db, channel)
            self.outputs[channel] = self.servers.enter_context(running_http(dispatch))
            relay = partial(self.gates[channel].dispatch, self.outputs[channel])
            relays[channel] = self.servers.enter_context(running_http(relay))
        dispatch = partial(dispatch_desk_request, self.desk_db, output_client(relays))
        self.desk = self.servers.enter_context(running_http(dispatch))

    def admin(self, path, body=None, **query):
        return request_json(self.desk, path, body, query)

    def output(self, channel, path, body=None, **query):
        return request_json(self.outputs[channel], path, body, query)

    def seed(self):
        return self.admin('/sample', {})[1]

    def start(self, release, lesson='lesson', overhead='A0', side='B0'):
        return self.admin('/start', {'lesson': lesson, 'release': release, 'overhead': overhead, 'side': side})

    def change(self, request, channel, target, lesson='lesson'):
        return self.admin('/switch', {'lesson': lesson, 'request': request, 'channel': channel, 'target': target})

    def status(self, request, lesson='lesson', *, settle=False):
        return self.admin('/status', {'lesson': lesson, 'request': request, 'settle': settle})

    def current(self, channel, lesson='lesson'):
        return self.output(channel, '/watch', lesson=lesson)[1]

    def pictures(self, lesson='lesson'):
        return [self.current(channel, lesson).get('source', {}).get('asset') for channel in CHANNELS]

    def close(self, lesson='lesson'):
        return self.admin('/close', {'lesson': lesson})[1]

    def review(self, lesson='lesson'):
        return self.admin('/review', lesson=lesson)[1]

    def history(self, channel, lesson='lesson'):
        code, boundary = self.output(channel, '/boundary', lesson=lesson)
        if code != 200:
            raise AssertionError(boundary)
        if boundary['through'] is None:
            return []
        code, payload = self.output(channel, '/history', lesson=lesson, through=boundary['through'])
        if code != 200:
            raise AssertionError(payload)
        return payload['events']


def segment_pairs(review):
    return [[segment[channel]['source']['asset'] for channel in CHANNELS] for segment in review['segments']]


def report(case_id, given, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    fields = {'case_id': case_id, 'input': given, 'expected': expected, 'actual': actual,
              'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
              'code_paths': code_paths, 'oracle': oracle}
    print('POINTWISE_SCENARIO ' + json.dumps(fields, ensure_ascii=False, separators=(',', ':')), flush=True)


def demo():
    with Studio() as studio:
        release = studio.seed()['release']
        opening = studio.start(release)[1]
        if opening['status'] != 'opened' or studio.pictures() != ['A0', 'B0']:
            raise AssertionError(opening)
        commands = [('lift', 'overhead', 'A1'), ('wide', 'side', 'B2'), ('center', 'overhead', 'A0')]
        receipts = [studio.change(*command)[1] for command in commands]
        positions = [item['position'] for item in receipts if item['status'] == 'applied']
        if studio.close()['status'] != 'closed':
            raise AssertionError('lesson did not close')
        review = studio.review()
        actual = segment_pairs(review)
        expected = [['A0', 'B0'], ['A1', 'B0'], ['A1', 'B2'], ['A0', 'B2']]
        studio.restart()
        renewed = studio.review()
        if positions != [3, 4, 5] or actual != expected or renewed != review:
            raise AssertionError((positions, actual, renewed))
        report('v6.interleaved', commands, [3, 4, 5], positions, expected, segment_pairs(renewed),
               ['output/order.py', 'output/history.py', 'review/collect.py', 'review/segments.py', 'review/finalize.py'],
               '两路首显占第 1、2 号，随后逐次替换 A、B、A 端的画面。')


if __name__ == '__main__':
    demo()
