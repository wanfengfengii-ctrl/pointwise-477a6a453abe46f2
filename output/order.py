def allocate_display_position(connection, lesson):
    # The caller holds the output write transaction until the event has been inserted.
    row = connection.execute('SELECT COALESCE(MAX(position), 0) + 1 AS next_position '
                             'FROM display_events WHERE lesson = ?', (lesson,)).fetchone()
    return row['next_position']
