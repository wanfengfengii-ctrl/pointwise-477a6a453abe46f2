from dataclasses import dataclass

from material.steps import step_positions


@dataclass(frozen=True)
class ReviewSource:
    segment_start: int
    channel: str
    asset: str
    step: str
    positions: tuple[int, ...]

    @classmethod
    def from_payload(cls, payload):
        return cls(payload['segment_start'], payload['channel'], payload['asset'], payload['step'],
                   tuple(payload['positions']))


def index_segment_sources(segments):
    sources = []
    for segment in segments:
        for display in (segment.overhead, segment.side):
            for step, positions in step_positions(display.source.steps).items():
                sources.append(ReviewSource(segment.start, display.channel, display.source.asset, step, positions))
    return tuple(sources)


def find_step_sources(sources, step):
    return tuple(source for source in sources if source.step == step)
