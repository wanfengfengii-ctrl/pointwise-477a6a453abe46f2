from studio_db import RuleError


def find_settlement(connection, lesson, channel, request):
    row = connection.execute(
        'SELECT target FROM settled_takes WHERE lesson = ? AND channel = ? AND request = ?',
        (lesson, channel, request)).fetchone()
    return row['target'] if row is not None else None


def record_settlement(connection, lesson, channel, request, target):
    # The caller holds the output write transaction.
    connection.execute('INSERT OR IGNORE INTO settled_takes VALUES (?, ?, ?, ?)',
                       (lesson, channel, request, target))
