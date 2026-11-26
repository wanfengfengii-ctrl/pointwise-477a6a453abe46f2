import argparse
import json

from tests.scenario import Studio, segment_pairs


def receipt(reply, *statuses):
    code, payload = reply
    if code != 200 or payload.get('status') not in statuses:
        raise AssertionError((statuses, reply))
    return payload


def launch(studio):
    receipt(studio.start(studio.seed()['release']), 'opened')
    if studio.pictures() != ['A0', 'B0']:
        raise AssertionError('expected A0/B0 at opening')
    return studio.gates['overhead']


def finish(studio):
    if studio.close()['status'] != 'closed':
        raise AssertionError('lesson could not close')
    review = studio.review()
    if review['status'] != 'ready':
        raise AssertionError(review)
    studio.restart()
    if studio.review() != review:
        raise AssertionError('reopened review differs')
    return segment_pairs(review)


def lost_reply():
    with Studio() as studio:
        gate = launch(studio)
        gate.arm('/take', 'after', 'a', hide_outcome=True)
        receipt(studio.change('a', 'overhead', 'A1'), 'pending')
        applied = receipt(gate.committed_reply, 'applied')
        receipt(studio.status('a'), 'pending')
        narrow = receipt(studio.change('b1', 'side', 'B1'), 'applied', 'pending')
        visible = studio.pictures()
        wide = receipt(studio.change('b2', 'side', 'B2'), 'applied')
        after_wide = studio.pictures()
        gate.reveal_outcome()
        if receipt(studio.status('a'), 'applied') != applied:
            raise AssertionError('wrong receipt for the first A1 display')
        verdict = receipt(studio.status('b1'), 'applied', 'incompatible')
        if receipt(studio.status('b2'), 'applied') != wide:
            raise AssertionError('wrong receipt for B2')
        return {'b1': narrow['status'], 'visible': visible, 'after_b2': after_wide,
                'b1_final': verdict['status'], 'review': finish(studio)}


def late_command():
    with Studio() as studio:
        gate = launch(studio)
        gate.arm('/take', 'before', 'a')
        receipt(studio.change('a', 'overhead', 'A1'), 'pending')
        if gate.held is None or studio.pictures() != ['A0', 'B0']:
            raise AssertionError('A1 was not held before display')
        narrow = receipt(studio.change('b1', 'side', 'B1'), 'applied', 'pending')
        studio.restart()
        receipt(studio.status('a'), 'pending')
        settled = receipt(studio.status('a', settle=True), 'not_applied')
        receipt(studio.status('b1'), 'applied')
        before = studio.pictures()
        studio.restart()
        delivered = receipt(gate.deliver(studio.outputs['overhead']), 'applied', 'not_applied')
        visible = studio.pictures()
        if receipt(studio.status('a'), 'not_applied') != settled:
            raise AssertionError('reopened settlement differs')
        if delivered['status'] == 'not_applied' and delivered != settled:
            raise AssertionError('late delivery returned a different settlement')
        events = [event['request'] for event in studio.history('overhead')]
        return {'b1_before_settle': narrow['status'], 'before_delivery': before,
                'delivery': delivered['status'], 'visible': visible,
                'overhead_requests': events, 'review': finish(studio)}


def main():
    parser = argparse.ArgumentParser(description='Replay the two classroom switch incidents')
    parser.add_argument('--window', choices=('reply', 'late', 'all'), default='all')
    window = parser.parse_args().window
    cases = {
        'reply': (lost_reply, {'b1': 'pending', 'visible': ['A1', 'B0'], 'after_b2': ['A1', 'B2'],
                               'b1_final': 'incompatible', 'review': [['A0', 'B0'], ['A1', 'B0'], ['A1', 'B2']]}),
        'late': (late_command, {'b1_before_settle': 'pending', 'before_delivery': ['A0', 'B1'],
                                'delivery': 'not_applied', 'visible': ['A0', 'B1'],
                                'overhead_requests': ['@opening'], 'review': [['A0', 'B0'], ['A0', 'B1']]}),
    }
    mismatch = False
    errors = []
    for name, (scenario, expected) in cases.items():
        if window not in ('all', name):
            continue
        actual = scenario()
        print(json.dumps({'window': name, 'actual': actual, 'expected': expected}, ensure_ascii=False), flush=True)
        if actual['visible'] == ['A1', 'B1'] and ['A1', 'B1'] in actual['review']:
            mismatch = True
        if actual != expected:
            errors.append(name)
    if mismatch:
        print('POTTERY_PAIRING_MISMATCH', flush=True)
        return 1
    if errors:
        raise AssertionError(f'unexpected incident results: {errors}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
