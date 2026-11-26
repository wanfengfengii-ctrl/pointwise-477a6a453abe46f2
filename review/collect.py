from dataclasses import asdict, dataclass

from output.history import DisplayEvent
from studio_db import OPENING


class ReviewInputMissing(ValueError):
    pass


@dataclass(frozen=True)
class ReviewCut:
    lesson: str
    overhead: int
    side: int

    def payload(self):
        return asdict(self)


def record_review_cut(connection, cut):
    connection.execute('INSERT INTO review_cuts VALUES (?, ?, ?)', (cut.lesson, cut.overhead, cut.side))
    return cut


def find_review_cut(connection, lesson):
    row = connection.execute('SELECT * FROM review_cuts WHERE lesson = ?', (lesson,)).fetchone()
    return ReviewCut(**dict(row)) if row else None


def _read_channel(send, lesson, channel, through):
    payload = send(channel, '/history', query={'lesson': lesson, 'through': through})
    if (payload.get('lesson'), payload.get('channel'), payload.get('through')) != (lesson, channel, through):
        raise ReviewInputMissing('history boundary mismatch')
    try:
        events = tuple(DisplayEvent.from_payload(event) for event in payload['events'])
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise ReviewInputMissing('invalid display history') from error
    if not events:
        raise ReviewInputMissing('history is empty')
    for event in events:
        if (event.lesson, event.channel, event.source.channel) != (lesson, channel, channel):
            raise ReviewInputMissing('history identity mismatch')
        if type(event.position) is not int or not 0 < event.position <= through:
            raise ReviewInputMissing('invalid display position')
    first = min(events, key=lambda event: event.position)
    if (first.request != OPENING or sum(event.request == OPENING for event in events) != 1
            or max(event.position for event in events) != through):
        raise ReviewInputMissing('incomplete bounded history')
    return events


def collect_bounded_history(send, cut):
    side = _read_channel(send, cut.lesson, 'side', cut.side)
    overhead = _read_channel(send, cut.lesson, 'overhead', cut.overhead)
    events = side + overhead
    positions = {event.position for event in events}
    if len(positions) != len(events) or max(positions) != len(events):
        raise ReviewInputMissing('display sequence is incomplete')
    first_two = {event.channel for event in events if event.position <= 2 and event.request == OPENING}
    if first_two != {'overhead', 'side'}:
        raise ReviewInputMissing('opening displays are incomplete')
    return events
