from studio_db import RuleError


def normalize_steps(steps):
    if not isinstance(steps, (list, tuple)):
        raise RuleError('invalid_steps')
    if any(not isinstance(step, str) or not step.strip() for step in steps):
        raise RuleError('invalid_steps')
    return tuple(steps)


def step_positions(steps):
    positions = {}
    for index, step in enumerate(steps, 1):
        positions.setdefault(step, []).append(index)
    return {step: tuple(indices) for step, indices in positions.items()}
