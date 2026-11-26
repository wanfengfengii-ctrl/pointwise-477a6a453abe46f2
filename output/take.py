from output.history import append_display_event, find_first_display
from output.load import read_opening_load
from output.settlement import find_settlement, record_settlement
from studio_db import CHANNELS, OPENING, RuleError


def take_opening(connection, lesson, channel):
    load = read_opening_load(connection, lesson, channel)
    if load is None:
        raise RuleError('opening_not_loaded', 409)
    event = find_first_display(connection, lesson, channel, OPENING)
    return event if event is not None else append_display_event(connection, lesson, channel, OPENING, load.source)


def _receipt(lesson, channel, request, target, status):
    return {'lesson': lesson, 'channel': channel, 'request': request, 'target': target, 'status': status}


def lookup_take_outcome(connection, lesson, channel, request, target):
    fenced = find_settlement(connection, lesson, channel, request)
    if fenced is not None:
        if fenced != target:
            raise RuleError('request_conflict', 409)
        return _receipt(lesson, channel, request, target, 'not_applied')
    event = find_first_display(connection, lesson, channel, request)
    if event is not None:
        if event.source.asset != target:
            raise RuleError('request_conflict', 409)
        return {**_receipt(lesson, channel, request, target, 'applied'), 'position': event.position}
    return _receipt(lesson, channel, request, target, 'pending')


def _ready(connection, lesson, channel):
    load = read_opening_load(connection, lesson, channel)
    if load is None or any(find_first_display(connection, lesson, end, OPENING) is None for end in CHANNELS):
        raise RuleError('lesson_not_open', 409)
    return load


def take_switch(connection, lesson, channel, request, target, source):
    load = _ready(connection, lesson, channel)
    if (source.asset, source.channel, source.batch) != (target, channel, load.source.batch):
        raise RuleError('source_conflict', 409)
    prior = lookup_take_outcome(connection, lesson, channel, request, target)
    if prior['status'] != 'pending':
        return prior
    event = append_display_event(connection, lesson, channel, request, source)
    return {**_receipt(lesson, channel, request, target, 'applied'), 'position': event.position}


def settle_take(connection, lesson, channel, request, target):
    _ready(connection, lesson, channel)
    prior = lookup_take_outcome(connection, lesson, channel, request, target)
    if prior['status'] != 'pending':
        return prior
    record_settlement(connection, lesson, channel, request, target)
    return _receipt(lesson, channel, request, target, 'not_applied')
