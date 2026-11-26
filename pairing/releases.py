import json
from dataclasses import dataclass

from material.freeze import load_frozen_batch
from pairing.candidates import PairCandidate, find_candidate
from pairing.review import list_approved_pairs
from studio_db import RuleError, json_text, text


@dataclass(frozen=True)
class PairRelease:
    release_id: int
    batch: str
    pairs: tuple[PairCandidate, ...]

    def payload(self):
        return {'release': self.release_id, 'batch': self.batch,
                'pairs': [pair.payload() for pair in self.pairs]}


def _selection(pairs):
    if not isinstance(pairs, (list, tuple)):
        raise RuleError('invalid_pair_selection')
    result = set()
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise RuleError('invalid_pair_selection')
        result.add((text(pair[0]), text(pair[1])))
    return tuple(sorted(result))


def publish_pairs(connection, batch, pairs=None):
    snapshot = load_frozen_batch(connection, text(batch))
    approved = list_approved_pairs(connection, batch)
    selected = approved if pairs is None else _selection(pairs)
    if not selected:
        raise RuleError('empty_approval', 409)
    candidates = []
    for overhead, side in selected:
        candidate = find_candidate(snapshot, overhead, side)
        if candidate is None:
            raise RuleError('invalid_pair', 409)
        if (overhead, side) not in approved:
            raise RuleError('unapproved_pair', 409)
        candidates.append(candidate)
    row = connection.execute('INSERT INTO pair_releases(batch, pairs) VALUES (?, ?)',
                             (batch, json_text([candidate.payload() for candidate in candidates])))
    return PairRelease(row.lastrowid, batch, tuple(candidates))


def load_release(connection, release_id):
    row = connection.execute('SELECT * FROM pair_releases WHERE release_id = ?', (release_id,)).fetchone()
    if row is None:
        raise RuleError('release_not_found', 404)
    pairs = tuple(PairCandidate.from_payload(item) for item in json.loads(row['pairs']))
    return PairRelease(row['release_id'], row['batch'], pairs)
