"""Conservative authorization and re-judgement of pending switch requests.

A switch may only be displayed when its combination is inside the fixed
release table for *every* picture the other channel could currently be
showing. While the other channel's outcome is unknown, its confirmed asset
plus every pending target are all possible pictures, so a request waits
unless it is compatible with all of them. Once outcomes settle, the pending
requests are re-judged by their original request ids and deliveries cascade
in display order.
"""
from desk.journal import find_request, list_pending_requests, mark_incompatible, record_result
from desk.sessions import get_session
from pairing.lookup import find_released_pair
from pairing.releases import load_release
from studio_db import database
from studio_http import Unavailable

OPPOSITE = {'overhead': 'side', 'side': 'overhead'}


def _pair_key(channel, target, other_asset):
    return (target, other_asset) if channel == 'overhead' else (other_asset, target)


def _possible_assets(connection, lesson, channel, session):
    assets = [session.initial_asset(channel)]
    row = connection.execute(
        "SELECT target FROM switch_requests WHERE lesson = ? AND channel = ? AND phase = 'applied' "
        'ORDER BY position DESC LIMIT 1', (lesson, channel)).fetchone()
    if row is not None:
        assets[0] = row['target']
    for pending in connection.execute(
            "SELECT target FROM switch_requests WHERE lesson = ? AND channel = ? AND phase = 'pending' "
            'ORDER BY request', (lesson, channel)):
        if pending['target'] not in assets:
            assets.append(pending['target'])
    return assets


def _candidate_source(release, channel, target, other_asset):
    pair = find_released_pair(release, *_pair_key(channel, target, other_asset))
    if pair is None:
        return None
    return pair.overhead if channel == 'overhead' else pair.side


def judge_request(connection, release, session, request):
    """Return ('deliver', source), ('wait', None) or ('incompatible', None)."""
    opposite = OPPOSITE[request.channel]
    matches = [_candidate_source(release, request.channel, request.target, asset)
               for asset in _possible_assets(connection, request.lesson, opposite, session)]
    if all(source is None for source in matches):
        return 'incompatible', None
    if any(source is None for source in matches):
        return 'wait', None
    return 'deliver', matches[0]


def _deliver(path, send, request, source):
    try:
        evidence = send(request.channel, '/take', body={**request.identity(), 'source': source.payload()})
    except Unavailable:
        return
    with database(path, write=True) as connection:
        record_result(connection, request, evidence)


def resolve_pending(path, send, lesson, *, skip=None):
    """Re-judge every pending request until no further verdict changes.

    ``skip`` lists request ids whose own /take was just attempted by the
    caller; they must not be retried within this call even when the endpoint
    answer was lost, otherwise a single-shot network failure would be retried
    out of band and the caller's lost-reply semantics would break.
    """
    skipped = set(skip or ())
    while True:
        with database(path, write=True) as connection:
            session = get_session(connection, lesson)
            if session.phase != 'open':
                return
            release = load_release(connection, session.release_id)
            plan = []
            changed = False
            for request in list_pending_requests(connection, lesson):
                if request.request in skipped:
                    continue
                verdict, source = judge_request(connection, release, session, request)
                if verdict == 'incompatible':
                    mark_incompatible(connection, request)
                    changed = True
                elif verdict == 'deliver':
                    plan.append((request, source))
            if not plan:
                return
            ids = [request.request for request, _ in plan]
        for request, source in plan:
            _deliver(path, send, request, source)
        with database(path) as connection:
            still_pending = [find_request(connection, lesson, request_id).phase == 'pending'
                             for request_id in ids]
        if not changed and all(still_pending):
            # Nothing moved: the endpoint was unavailable; a later status call
            # or retry will run the re-judgement again.
            return
