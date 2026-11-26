import json
from dataclasses import asdict, dataclass

from material.steps import normalize_steps
from studio_db import channel, text


@dataclass(frozen=True)
class MaterialRecord:
    asset: str
    batch: str
    channel: str
    name: str
    steps: tuple[str, ...]

    @classmethod
    def from_payload(cls, payload):
        return cls(text(payload.get('asset')), text(payload.get('batch')),
                   channel(payload.get('channel')), text(payload.get('name')),
                   normalize_steps(payload.get('steps')))

    def payload(self):
        return asdict(self)


def _read_record(row):
    return MaterialRecord(row['asset'], row['batch'], row['channel'], row['name'],
                          normalize_steps(json.loads(row['steps'])))


def find_material(connection, asset):
    row = connection.execute('SELECT * FROM materials WHERE asset = ?', (asset,)).fetchone()
    return _read_record(row) if row else None


def list_batch_materials(connection, batch):
    rows = connection.execute('SELECT * FROM materials WHERE batch = ? ORDER BY asset', (batch,))
    return tuple(_read_record(row) for row in rows)
