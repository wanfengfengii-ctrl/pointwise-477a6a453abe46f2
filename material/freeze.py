import json
from dataclasses import dataclass

from material.catalog import MaterialRecord, list_batch_materials
from studio_db import RuleError, json_text, text


@dataclass(frozen=True)
class FrozenBatch:
    batch: str
    materials: tuple[MaterialRecord, ...]

    def payload(self):
        return {'batch': self.batch, 'materials': [item.payload() for item in self.materials]}


def load_frozen_batch(connection, batch):
    row = connection.execute('SELECT materials FROM frozen_batches WHERE batch = ?', (batch,)).fetchone()
    if row is None:
        raise RuleError('frozen_batch_not_found', 404)
    materials = tuple(MaterialRecord.from_payload(item) for item in json.loads(row['materials']))
    return FrozenBatch(batch, materials)


def is_batch_frozen(connection, batch):
    return connection.execute('SELECT 1 FROM frozen_batches WHERE batch = ?', (batch,)).fetchone() is not None


def freeze_batch(connection, batch):
    batch = text(batch)
    if is_batch_frozen(connection, batch):
        return load_frozen_batch(connection, batch)
    materials = list_batch_materials(connection, batch)
    if not materials:
        raise RuleError('batch_not_found', 404)
    snapshot = FrozenBatch(batch, materials)
    connection.execute('INSERT INTO frozen_batches VALUES (?, ?)',
                       (batch, json_text(snapshot.payload()['materials'])))
    return snapshot
