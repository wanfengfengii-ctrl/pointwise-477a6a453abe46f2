import json
from dataclasses import dataclass

from material.catalog import MaterialRecord
from pairing.lookup import find_released_pair
from pairing.releases import load_release
from studio_db import CHANNELS, OPENING, RuleError, database, json_text
from studio_http import Unavailable


@dataclass(frozen=True)
class ClassSession:
    lesson: str
    release_id: int
    overhead: str
    side: str
    phase: str
    opening: dict | None

    def initial_asset(self, channel):
        return self.overhead if channel == 'overhead' else self.side

    def opening_result(self):
        if self.opening is None:
            return {'status': 'pending', 'lesson': self.lesson}
        return {'status': 'opened', 'lesson': self.lesson, 'release': self.release_id,
                'opening': self.opening}


def get_session(connection, lesson):
    row = connection.execute('SELECT * FROM class_sessions WHERE lesson = ?', (lesson,)).fetchone()
    if row is None:
        raise RuleError('lesson_not_found', 404)
    opening = json.loads(row['opening']) if row['opening'] is not None else None
    return ClassSession(lesson, row['release_id'], row['overhead'], row['side'], row['phase'], opening)


def _prepare(path, lesson, release_id, overhead, side):
    with database(path, write=True) as connection:
        existing = connection.execute('SELECT 1 FROM class_sessions WHERE lesson = ?', (lesson,)).fetchone()
        if existing:
            session = get_session(connection, lesson)
            if (session.release_id, session.overhead, session.side) != (release_id, overhead, side):
                raise RuleError('opening_conflict', 409)
            if session.opening is not None:
                return session, None
        pair = find_released_pair(load_release(connection, release_id), overhead, side)
        if pair is None:
            raise RuleError('opening_incompatible', 409)
        if not existing:
            connection.execute('INSERT INTO class_sessions VALUES (?, ?, ?, ?, ?, NULL)',
                               (lesson, release_id, overhead, side, 'opening'))
        return get_session(connection, lesson), pair


def _open_channel(send, session, source):
    channel = source.channel
    message = {'lesson': session.lesson, 'release': session.release_id, 'source': source.payload()}
    loaded = send(channel, '/load', body=message)
    if loaded.get('status') != 'loaded':
        raise Unavailable('/load')
    event = send(channel, '/opening', body={'lesson': session.lesson})
    position = event.get('position')
    if (event.get('lesson'), event.get('channel'), event.get('request')) != (session.lesson, channel, OPENING):
        raise Unavailable('/opening')
    if type(position) is not int or position <= 0:
        raise Unavailable('/opening')
    try:
        actual = MaterialRecord.from_payload(event['source'])
    except (KeyError, AttributeError, RuleError) as error:
        raise Unavailable('/opening') from error
    if actual != source:
        raise Unavailable('/opening')
    return event


def start(path, send, lesson, release_id, overhead, side):
    session, pair = _prepare(path, lesson, release_id, overhead, side)
    if pair is None:
        return session.opening_result()
    sources = (pair.overhead, pair.side)
    try:
        opening = {channel: _open_channel(send, session, source)
                   for channel, source in zip(CHANNELS, sources, strict=True)}
        if {event['position'] for event in opening.values()} != {1, 2}:
            raise Unavailable('/opening')
    except Unavailable:
        with database(path) as connection:
            return get_session(connection, lesson).opening_result()

    with database(path, write=True) as connection:
        connection.execute("UPDATE class_sessions SET phase = 'open', opening = ? "
                           "WHERE lesson = ? AND phase = 'opening'", (json_text(opening), lesson))
        return get_session(connection, lesson).opening_result()
