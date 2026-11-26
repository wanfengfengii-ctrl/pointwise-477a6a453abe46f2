from dataclasses import dataclass

from output.history import DisplayEvent
from review.collect import ReviewInputMissing


@dataclass(frozen=True)
class ReviewSegment:
    start: int
    through: int
    overhead: DisplayEvent
    side: DisplayEvent

    def payload(self):
        return {'start': self.start, 'through': self.through,
                'overhead': self.overhead.payload(), 'side': self.side.payload()}

    @classmethod
    def from_payload(cls, item):
        return cls(item['start'], item['through'], DisplayEvent.from_payload(item['overhead']),
                   DisplayEvent.from_payload(item['side']))


def build_segments(events):
    ordered = sorted(events, key=lambda event: event.position)
    if len(ordered) < 2 or {event.channel for event in ordered[:2]} != {'overhead', 'side'}:
        raise ReviewInputMissing('both initial displays are required')
    current = {event.channel: event for event in ordered[:2]}
    start = ordered[1].position
    segment_overhead, segment_side = current['overhead'], current['side']
    segments = []
    for event in ordered[2:]:
        prior = current[event.channel]
        current[event.channel] = event
        if event.source.asset == prior.source.asset:
            continue
        segments.append(ReviewSegment(start, event.position - 1, segment_overhead, segment_side))
        start = event.position
        segment_overhead, segment_side = current['overhead'], current['side']
    segments.append(ReviewSegment(start, ordered[-1].position, segment_overhead, segment_side))
    return tuple(segments)
