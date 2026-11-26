import json
from dataclasses import asdict, dataclass

from review.collect import ReviewCut
from review.segments import ReviewSegment, build_segments
from review.sources import ReviewSource, index_segment_sources
from studio_db import json_text


@dataclass(frozen=True)
class LessonReview:
    review_id: str
    cut: ReviewCut
    segments: tuple[ReviewSegment, ...]
    sources: tuple[ReviewSource, ...]

    def payload(self):
        return {'review': self.review_id, 'cut': self.cut.payload(),
                'segments': [segment.payload() for segment in self.segments],
                'sources': [asdict(source) for source in self.sources]}


def load_fixed_review(connection, lesson):
    row = connection.execute('SELECT payload FROM fixed_reviews WHERE lesson = ?', (lesson,)).fetchone()
    if row is None:
        return None
    item = json.loads(row['payload'])
    return LessonReview(item['review'], ReviewCut(**item['cut']),
                        tuple(ReviewSegment.from_payload(segment) for segment in item['segments']),
                        tuple(ReviewSource.from_payload(source) for source in item['sources']))


def finalize_review(connection, cut, events):
    fixed = load_fixed_review(connection, cut.lesson)
    if fixed is not None:
        return fixed
    segments = build_segments(events)
    review = LessonReview(f'review:{cut.lesson}', cut, segments, index_segment_sources(segments))
    connection.execute('INSERT INTO fixed_reviews VALUES (?, ?)', (cut.lesson, json_text(review.payload())))
    return review
