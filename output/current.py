from output.history import find_first_display, read_last_display
from studio_db import CHANNELS, OPENING


def watch(connection, lesson, channel):
    if any(find_first_display(connection, lesson, end, OPENING) is None for end in CHANNELS):
        return {'status': 'not_visible', 'lesson': lesson, 'channel': channel}
    event = read_last_display(connection, lesson, channel)
    return {'status': 'visible', **event.payload()}
