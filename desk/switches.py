from desk.journal import SwitchRequest, find_request, latest_confirmed_target, record_request, record_result
from desk.sessions import get_session
from pairing.lookup import find_released_pair, list_released_pairs
from pairing.releases import load_release
from studio_db import RuleError, database
from studio_http import Unavailable


def _opposite(channel):
    return 'side' if channel == 'overhead' else 'overhead'


def _pair_key(request, other_target):
    if request.channel == 'overhead':
        return request.target, other_target
    return other_target, request.target


def _source_for_retry(release, request):
    for pair in list_released_pairs(release):
        source = pair.overhead if request.channel == 'overhead' else pair.side
        if source.asset == request.target:
            return source
    raise ValueError('pending target missing from fixed release')


def _deliver(path, send, request, source):
    if source is None:
        return request.result()
    try:
        evidence = send(request.channel, '/take', body={**request.identity(), 'source': source.payload()})
    except Unavailable:
        evidence = None
    with database(path, write=True) as connection:
        return record_result(connection, request, evidence).result()


def _prepare(path, lesson, request_id, channel, target):
    with database(path, write=True) as connection:
        session = get_session(connection, lesson)
        existing = find_request(connection, lesson, request_id)
        if existing is not None:
            if (existing.channel, existing.target) != (channel, target):
                raise RuleError('request_conflict', 409)
            if existing.phase != 'pending':
                return existing, None
        if session.phase != 'open':
            raise RuleError('lesson_closed' if session.phase == 'closed' else 'lesson_not_open', 409)
        release = load_release(connection, session.release_id)
        if existing is not None:
            return existing, _source_for_retry(release, existing)
        request = SwitchRequest(lesson, request_id, channel, target, 'pending')
        opposite = _opposite(channel)
        target_on_other_end = latest_confirmed_target(connection, lesson, opposite) or session.initial_asset(opposite)
        pair = find_released_pair(release, *_pair_key(request, target_on_other_end))
        if pair is None:
            request = SwitchRequest(lesson, request_id, channel, target, 'incompatible')
            return record_request(connection, request), None
        source = pair.overhead if channel == 'overhead' else pair.side
        return record_request(connection, request), source


def switch(path, send, lesson, request_id, channel, target):
    request, source = _prepare(path, lesson, request_id, channel, target)
    return _deliver(path, send, request, source)
