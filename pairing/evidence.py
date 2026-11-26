from dataclasses import dataclass

from material.steps import step_positions


@dataclass(frozen=True)
class SharedStep:
    step: str
    overhead_positions: tuple[int, ...]
    side_positions: tuple[int, ...]

    @classmethod
    def from_payload(cls, payload):
        return cls(payload['step'], tuple(payload['overhead_positions']), tuple(payload['side_positions']))


def compare_step_coverage(overhead_steps, side_steps):
    overhead = step_positions(overhead_steps)
    side = step_positions(side_steps)
    return tuple(SharedStep(step, positions, side[step])
                 for step, positions in overhead.items() if step in side)
