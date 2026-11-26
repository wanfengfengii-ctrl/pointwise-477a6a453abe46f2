import json
from dataclasses import dataclass

from material.catalog import MaterialRecord
from studio_db import RuleError, json_text


@dataclass(frozen=True)
class OpeningLoad:
    lesson: str
    channel: str
    release_id: int
    source: MaterialRecord


def read_opening_load(connection, lesson, channel):
    row = connection.execute('SELECT * FROM opening_loads WHERE lesson = ? AND channel = ?',
                             (lesson, channel)).fetchone()
    if row is None:
        return None
    return OpeningLoad(lesson, channel, row['release_id'], MaterialRecord.from_payload(json.loads(row['source'])))


def load_opening(connection, item):
    if item.source.channel != item.channel:
        raise RuleError('wrong_output', 409)
    existing = read_opening_load(connection, item.lesson, item.channel)
    if existing is not None:
        if existing != item:
            raise RuleError('opening_conflict', 409)
        return existing
    connection.execute('INSERT INTO opening_loads VALUES (?, ?, ?, ?)',
                       (item.lesson, item.channel, item.release_id, json_text(item.source.payload())))
    return item
