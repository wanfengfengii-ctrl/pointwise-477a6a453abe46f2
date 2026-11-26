import json
from dataclasses import asdict, dataclass

from material.catalog import MaterialRecord
from output.order import allocate_display_position
from studio_db import json_text


@dataclass(frozen=True)
class DisplayEvent:
    lesson: str
    channel: str
    position: int
    request: str
    source: MaterialRecord

    def payload(self):
        return asdict(self)

    @classmethod
    def from_payload(cls, payload):
        return cls(payload['lesson'], payload['channel'], payload['position'], payload['request'],
                   MaterialRecord.from_payload(payload['source']))


def _event(row):
    if row is None:
        return None
    return DisplayEvent(row['lesson'], row['channel'], row['position'], row['request'],
                        MaterialRecord.from_payload(json.loads(row['source'])))


def append_display_event(connection, lesson, channel, request, source):
    position = allocate_display_position(connection, lesson)
    connection.execute('INSERT INTO display_events VALUES (?, ?, ?, ?, ?)',
                       (lesson, channel, position, request, json_text(source.payload())))
    return DisplayEvent(lesson, channel, position, request, source)


def find_first_display(connection, lesson, channel, request):
    return _event(connection.execute('SELECT * FROM display_events WHERE lesson = ? AND channel = ? AND request = ?',
                                     (lesson, channel, request)).fetchone())


def read_last_display(connection, lesson, channel):
    return _event(connection.execute('SELECT * FROM display_events WHERE lesson = ? AND channel = ? '
                                     'ORDER BY position DESC LIMIT 1', (lesson, channel)).fetchone())


def read_end_boundary(connection, lesson, channel):
    row = connection.execute('SELECT MAX(position) AS last FROM display_events WHERE lesson = ? AND channel = ?',
                             (lesson, channel)).fetchone()
    return row['last']


def read_history_through(connection, lesson, channel, through):
    rows = connection.execute('SELECT * FROM display_events WHERE lesson = ? AND channel = ? AND position <= ? '
                              'ORDER BY position', (lesson, channel, through))
    return tuple(_event(row) for row in rows)
