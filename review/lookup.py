from review.collect import ReviewInputMissing, collect_bounded_history, find_review_cut
from review.finalize import finalize_review, load_fixed_review
from studio_db import database
from studio_http import Unavailable


def read_review(path, send, lesson):
    with database(path) as connection:
        fixed = load_fixed_review(connection, lesson)
        if fixed is not None:
            return fixed
        cut = find_review_cut(connection, lesson)
    if cut is None:
        return None
    try:
        events = collect_bounded_history(send, cut)
        with database(path, write=True) as connection:
            return finalize_review(connection, cut, events)
    except (ReviewInputMissing, Unavailable):
        return None
