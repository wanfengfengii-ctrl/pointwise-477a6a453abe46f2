from desk.journal import find_request, record_result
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
        return record_result(connection, request, outcome).result()


def switch_status(path, send, lesson, request_id, *, settle=False):
    with database(path) as connection:
        request = find_request(connection, lesson, request_id)
    if request is None:
        raise RuleError('request_not_found', 404)
    if request.phase == 'pending':
        return reconcile_pending_request(path, send, request, settle=settle)
    return request.result()
