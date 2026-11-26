from dataclasses import dataclass, replace


@dataclass(frozen=True)
class SwitchRequest:
    lesson: str
    request: str
    channel: str
    target: str
    phase: str
    position: int | None = None

    def identity(self):
        return {'lesson': self.lesson, 'request': self.request, 'channel': self.channel, 'target': self.target}

    def result(self):
        payload = {'status': self.phase, **self.identity()}
        if self.phase == 'applied':
            payload['position'] = self.position
        return payload


def find_request(connection, lesson, request):
    row = connection.execute('SELECT * FROM switch_requests WHERE lesson = ? AND request = ?',
                             (lesson, request)).fetchone()
    return SwitchRequest(**dict(row)) if row else None


def record_request(connection, request):
    connection.execute('INSERT INTO switch_requests VALUES (?, ?, ?, ?, ?, ?)',
                       (request.lesson, request.request, request.channel, request.target,
                        request.phase, request.position))
    return request


def list_pending_requests(connection, lesson):
    rows = connection.execute("SELECT * FROM switch_requests WHERE lesson = ? AND phase = 'pending' "
                              'ORDER BY request', (lesson,))
    return tuple(SwitchRequest(**dict(row)) for row in rows)


def latest_confirmed_target(connection, lesson, channel):
    row = connection.execute("SELECT target FROM switch_requests WHERE lesson = ? AND channel = ? "
                             "AND phase = 'applied' ORDER BY position DESC LIMIT 1",
                             (lesson, channel)).fetchone()
    return row['target'] if row else None


def mark_incompatible(connection, request):
    current = find_request(connection, request.lesson, request.request)
    if current is None or current.phase != 'pending':
        return current
    connection.execute("UPDATE switch_requests SET phase = 'incompatible', position = NULL "
                       'WHERE lesson = ? AND request = ?', (current.lesson, current.request))
    return replace(current, phase='incompatible', position=None)


def record_result(connection, submitted, evidence):
    current = find_request(connection, submitted.lesson, submitted.request)
    if current.phase != 'pending' or evidence is None:
        return current
    if any(evidence.get(key) != value for key, value in current.identity().items()):
        return current
    status, position = evidence.get('status'), evidence.get('position')
    if status == 'applied':
        if type(position) is not int or position <= 2:
            return current
    elif status != 'not_applied' or 'position' in evidence:
        return current
    connection.execute('UPDATE switch_requests SET phase = ?, position = ? WHERE lesson = ? AND request = ?',
                       (status, position, current.lesson, current.request))
    return replace(current, phase=status, position=position)
