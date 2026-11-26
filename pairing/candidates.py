from dataclasses import asdict, dataclass

from material.catalog import MaterialRecord
from material.freeze import FrozenBatch
from pairing.evidence import SharedStep, compare_step_coverage


@dataclass(frozen=True)
class PairCandidate:
    overhead: MaterialRecord
    side: MaterialRecord
    shared_steps: tuple[SharedStep, ...]

    @property
    def key(self):
        return self.overhead.asset, self.side.asset

    def payload(self):
        return asdict(self)

    @classmethod
    def from_payload(cls, payload):
        return cls(MaterialRecord.from_payload(payload['overhead']),
                   MaterialRecord.from_payload(payload['side']),
                   tuple(SharedStep.from_payload(step) for step in payload['shared_steps']))


def _candidate(overhead, side):
    shared = compare_step_coverage(overhead.steps, side.steps)
    return PairCandidate(overhead, side, shared) if shared else None


def generate_candidates(batch: FrozenBatch):
    overhead = [item for item in batch.materials if item.channel == 'overhead']
    side = [item for item in batch.materials if item.channel == 'side']
    candidates = []
    for first in overhead:
        for second in side:
            candidate = _candidate(first, second)
            if candidate is not None:
                candidates.append(candidate)
    return tuple(candidates)


def find_candidate(batch: FrozenBatch, overhead, side):
    materials = {item.asset: item for item in batch.materials}
    first, second = materials.get(overhead), materials.get(side)
    if first is None or second is None:
        return None
    if first.channel != 'overhead' or second.channel != 'side':
        return None
    return _candidate(first, second)
