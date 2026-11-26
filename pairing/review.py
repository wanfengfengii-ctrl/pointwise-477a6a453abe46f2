from dataclasses import dataclass

from material.freeze import load_frozen_batch
from pairing.candidates import find_candidate
from studio_db import RuleError, text


@dataclass(frozen=True)
class PairDecision:
    batch: str
    overhead: str
    side: str
    approved: bool


def record_decision(connection, decision):
    batch = load_frozen_batch(connection, text(decision.batch))
    overhead, side = text(decision.overhead), text(decision.side)
    if type(decision.approved) is not bool:
        raise RuleError('invalid_decision')
    if find_candidate(batch, overhead, side) is None:
        raise RuleError('invalid_pair', 409)
    connection.execute('''
        INSERT INTO pair_decisions VALUES (?, ?, ?, ?)
        ON CONFLICT(batch, overhead, side) DO UPDATE SET approved = excluded.approved
    ''', (batch.batch, overhead, side, decision.approved))
    return decision


def list_approved_pairs(connection, batch):
    rows = connection.execute('''
        SELECT overhead, side FROM pair_decisions
        WHERE batch = ? AND approved = 1 ORDER BY overhead, side
    ''', (batch,))
    return tuple((row['overhead'], row['side']) for row in rows)
