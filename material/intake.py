from dataclasses import dataclass

from material.catalog import MaterialRecord, find_material
from material.freeze import is_batch_frozen
from material.steps import normalize_steps
from studio_db import RuleError, channel, json_text, text


@dataclass(frozen=True)
class MaterialSubmission:
    asset: str
    batch: str
    channel: str
    name: str
    steps: object

    @classmethod
    def from_payload(cls, payload):
        return cls(*(payload.get(field) for field in ('asset', 'batch', 'channel', 'name', 'steps')))

    def record(self):
        return MaterialRecord(text(self.asset), text(self.batch), channel(self.channel),
                              text(self.name), normalize_steps(self.steps))


def submit_material(connection, submission):
    record = submission.record()
    existing = find_material(connection, record.asset)
    if existing is not None:
        if existing != record:
            raise RuleError('material_conflict', 409)
        return existing
    if is_batch_frozen(connection, record.batch):
        raise RuleError('batch_frozen', 409)
    connection.execute('INSERT INTO materials VALUES (?, ?, ?, ?, ?)',
                       (record.asset, record.batch, record.channel, record.name, json_text(record.steps)))
    return record
