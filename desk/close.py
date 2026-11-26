from desk.journal import list_pending_requests
from desk.sessions import get_session
from review.collect import ReviewCut, find_review_cut, record_review_cut
from studio_db import CHANNELS, RuleError, database
from studio_http import Unavailable


def read_close_result(connection, lesson):
    cut = find_review_cut(connection, lesson)
    return {'status': 'closed', 'cut': cut.payload()} if cut else None


def _end_position(send, lesson, channel):
    boundary = send(channel, '/boundary', query={'lesson': lesson})
    position = boundary.get('through')
    if (boundary.get('lesson'), boundary.get('channel')) != (lesson, channel):
        raise Unavailable('/boundary')
    if type(position) is not int or position <= 0:
        raise Unavailable('/boundary')
    return position


def close(path, send, lesson):
    with database(path, write=True) as connection:
        session = get_session(connection, lesson)
        if session.phase == 'closed':
            return read_close_result(connection, lesson)
        if session.phase != 'open':
            raise RuleError('lesson_not_open', 409)
        pending = list_pending_requests(connection, lesson)
        if pending:
            return {'status': 'pending', 'lesson': lesson, 'requests': [item.request for item in pending]}

        # The desk write transaction excludes new authorizations during both boundary reads.
        try:
            overhead, side = (_end_position(send, lesson, channel) for channel in CHANNELS)
            if overhead == side:
                raise Unavailable('/boundary')
        except Unavailable:
            return {'status': 'pending', 'lesson': lesson, 'requests': []}
        record_review_cut(connection, ReviewCut(lesson, overhead, side))
        connection.execute("UPDATE class_sessions SET phase = 'closed' WHERE lesson = ?", (lesson,))
        return read_close_result(connection, lesson)
