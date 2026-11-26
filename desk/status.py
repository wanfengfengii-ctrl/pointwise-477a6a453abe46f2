from desk.journal import find_request, record_result
from desk.resolution import resolve_pending
from studio_db import RuleError, database
from studio_http import Unavailable


def reconcile_pending_request(path, send, request, *, settle=False):
    try:
        if settle:
            outcome = send(request.channel, '/settle', body=request.identity())
        else:
            outcome = send(request.channel, '/outcome', query=request.identity())
    except Unavailable:
        outcome = None
    with database(path, write=True) as connection:
        updated = record_result(connection, request, outcome)
    # The newly learned outcome narrows the other channel's possible pictures;
    # pending requests are re-judged by their original ids and may now apply or
    # prove incompatible. The reconciled request itself was just attempted.
    resolve_pending(path, send, updated.lesson, skip=(updated.request,))
    with database(path) as connection:
        return find_request(connection, updated.lesson, updated.request).result()


def switch_status(path, send, lesson, request_id, *, settle=False):
    with database(path) as connection:
        request = find_request(connection, lesson, request_id)
    if request is None:
        raise RuleError('request_not_found', 404)
    if request.phase == 'pending':
        return reconcile_pending_request(path, send, request, settle=settle)
    return request.result()
