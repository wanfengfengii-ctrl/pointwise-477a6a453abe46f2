from desk.journal import SwitchRequest, find_request, mark_incompatible, record_request, record_result
from desk.resolution import judge_request, resolve_pending
from desk.sessions import get_session
from pairing.releases import load_release
from studio_db import RuleError, database
from studio_http import Unavailable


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
                return existing, None, False
        if session.phase != 'open':
            raise RuleError('lesson_closed' if session.phase == 'closed' else 'lesson_not_open', 409)
        release = load_release(connection, session.release_id)
        if existing is not None:
            request = existing
        else:
            request = record_request(
                connection, SwitchRequest(lesson, request_id, channel, target, 'pending'))
        verdict, source = judge_request(connection, release, session, request)
        if verdict == 'incompatible':
            return mark_incompatible(connection, request), None, False
        if verdict == 'wait':
            return request, None, False
        return request, source, True


def switch(path, send, lesson, request_id, channel, target):
    request, source, should_deliver = _prepare(path, lesson, request_id, channel, target)
    if should_deliver:
        _deliver(path, send, request, source)
    # A new outcome can unblock or invalidate other pending requests. Re-judge
    # them by their original ids; the just-authorized request is already final
    # (or its reply was lost and must wait for an explicit status retry).
    resolve_pending(path, send, lesson, skip=(request_id,))
    with database(path) as connection:
        return find_request(connection, lesson, request_id).result()
