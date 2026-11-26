import json
import sqlite3
from contextlib import contextmanager

CHANNELS = ('overhead', 'side')
OPENING = '@opening'


class RuleError(ValueError):
    def __init__(self, code, http_status=400):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise RuleError('invalid_text')
    return value


def channel(value):
    if value not in CHANNELS:
        raise RuleError('invalid_channel')
    return value


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


DESK_SCHEMA = '''
CREATE TABLE IF NOT EXISTS materials (
    asset TEXT PRIMARY KEY, batch TEXT NOT NULL, channel TEXT NOT NULL,
    name TEXT NOT NULL, steps TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS materials_batch ON materials(batch, asset);
CREATE TABLE IF NOT EXISTS frozen_batches (
    batch TEXT PRIMARY KEY, materials TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pair_decisions (
    batch TEXT NOT NULL REFERENCES frozen_batches(batch),
    overhead TEXT NOT NULL, side TEXT NOT NULL, approved INTEGER NOT NULL,
    PRIMARY KEY (batch, overhead, side)
);
CREATE TABLE IF NOT EXISTS pair_releases (
    release_id INTEGER PRIMARY KEY, batch TEXT NOT NULL REFERENCES frozen_batches(batch),
    pairs TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS initialized_samples (
    sample TEXT PRIMARY KEY, release_id INTEGER NOT NULL REFERENCES pair_releases(release_id)
);
CREATE TABLE IF NOT EXISTS class_sessions (
    lesson TEXT PRIMARY KEY, release_id INTEGER NOT NULL REFERENCES pair_releases(release_id),
    overhead TEXT NOT NULL, side TEXT NOT NULL,
    phase TEXT NOT NULL CHECK (phase IN ('opening','open','closed')),
    opening TEXT
);
CREATE TABLE IF NOT EXISTS switch_requests (
    lesson TEXT NOT NULL REFERENCES class_sessions(lesson), request TEXT NOT NULL,
    channel TEXT NOT NULL, target TEXT NOT NULL,
    phase TEXT NOT NULL CHECK (phase IN ('pending','applied','not_applied','incompatible')),
    position INTEGER,
    CHECK ((phase = 'applied' AND position IS NOT NULL AND position > 0)
           OR (phase != 'applied' AND position IS NULL)),
    PRIMARY KEY (lesson, request)
);
CREATE INDEX IF NOT EXISTS switch_requests_phase
ON switch_requests(lesson, phase, channel, position);
CREATE TABLE IF NOT EXISTS review_cuts (
    lesson TEXT PRIMARY KEY REFERENCES class_sessions(lesson),
    overhead INTEGER NOT NULL CHECK (overhead > 0),
    side INTEGER NOT NULL CHECK (side > 0), CHECK (overhead != side)
);
CREATE TABLE IF NOT EXISTS fixed_reviews (
    lesson TEXT PRIMARY KEY REFERENCES review_cuts(lesson), payload TEXT NOT NULL
);
'''

OUTPUT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS opening_loads (
    lesson TEXT NOT NULL, channel TEXT NOT NULL, release_id INTEGER NOT NULL,
    source TEXT NOT NULL, PRIMARY KEY (lesson, channel)
);
CREATE TABLE IF NOT EXISTS display_events (
    lesson TEXT NOT NULL, channel TEXT NOT NULL, position INTEGER NOT NULL,
    request TEXT NOT NULL, source TEXT NOT NULL,
    PRIMARY KEY (lesson, position), UNIQUE (lesson, channel, request),
    FOREIGN KEY (lesson, channel) REFERENCES opening_loads(lesson, channel)
);
CREATE INDEX IF NOT EXISTS display_events_channel
ON display_events(lesson, channel, position);
CREATE TABLE IF NOT EXISTS settled_takes (
    lesson TEXT NOT NULL, channel TEXT NOT NULL, request TEXT NOT NULL,
    target TEXT NOT NULL, PRIMARY KEY (lesson, channel, request),
    FOREIGN KEY (lesson, channel) REFERENCES opening_loads(lesson, channel)
);
'''


@contextmanager
def database(path, *, write=False):
    connection = sqlite3.connect(path, timeout=5, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute('PRAGMA foreign_keys = ON')
        connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(path, schema):
    connection = sqlite3.connect(path, timeout=5, isolation_level=None)
    try:
        connection.executescript('BEGIN IMMEDIATE;\n' + schema + '\nCOMMIT;')
    finally:
        connection.close()
