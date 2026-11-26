import unittest

from tests.scenario import Studio


class PresentTests(unittest.TestCase):
    def setUp(self):
        self.studio = self.enterContext(Studio())
        self.release = self.studio.seed()['release']

    def test_v3_open_and_watch(self):
        self.assertEqual(self.studio.current('overhead')['status'], 'not_visible')
        code, opening = self.studio.start(self.release)
        self.assertEqual(code, 200)
        self.assertEqual(opening['status'], 'opened')
        self.assertEqual(self.studio.pictures(), ['A0', 'B0'])
        for channel, asset, position in [('overhead', 'A0', 1), ('side', 'B0', 2)]:
            event = opening['opening'][channel]
            self.assertEqual(event['source']['asset'], asset)
            self.assertEqual(event['source']['batch'], 'cup-basics')
            self.assertEqual(event['position'], position)
            self.assertEqual(self.studio.current(channel), {'status': 'visible', **event})
            self.assertEqual(self.studio.history(channel), [event])
        self.assertEqual(self.studio.current('side', 'unknown')['status'], 'not_visible')
        self.assertEqual(self.studio.start(self.release), (200, opening))

    def test_v3_staged_open(self):
        self.studio.gates['side'].arm('/opening', 'before')
        self.assertEqual(self.studio.start(self.release)[1]['status'], 'pending')
        self.assertEqual([event['request'] for event in self.studio.history('overhead')], ['@opening'])
        self.assertEqual(self.studio.history('side'), [])
        self.assertEqual(self.studio.pictures(), [None, None])
        self.assertEqual(self.studio.current('overhead')['status'], 'not_visible')
        self.assertEqual(self.studio.current('side')['status'], 'not_visible')
        self.assertEqual(self.studio.change('too-early', 'overhead', 'A1')[1]['status'], 'lesson_not_open')
        self.studio.restart()
        opening = self.studio.start(self.release)[1]
        self.assertEqual(opening['status'], 'opened')
        self.assertEqual(self.studio.pictures(), ['A0', 'B0'])
        late_code, late = self.studio.gates['side'].deliver(self.studio.outputs['side'])
        self.assertEqual((late_code, late), (200, opening['opening']['side']))
        self.assertEqual(len(self.studio.history('overhead')), 1)
        self.assertEqual(len(self.studio.history('side')), 1)

    def test_v4_unapproved_open_has_no_display(self):
        code, result = self.studio.start(self.release, side='B3')
        self.assertEqual((code, result), (409, {'status': 'opening_incompatible'}))
        self.assertEqual(self.studio.pictures(), [None, None])
        self.assertEqual(self.studio.history('overhead'), [])
        self.assertEqual(self.studio.history('side'), [])
        self.assertEqual(self.studio.start(self.release)[1]['status'], 'opened')

    def test_v5_original_receipt(self):
        self.assertEqual(self.studio.start(self.release)[1]['status'], 'opened')
        code, first = self.studio.change('q1', 'overhead', 'A1')
        self.assertEqual(code, 200)
        self.assertEqual((first['status'], first['target'], first['position']), ('applied', 'A1', 3))
        self.assertEqual(self.studio.change('q1', 'overhead', 'A1'), (200, first))
        self.assertEqual(self.studio.change('q2', 'overhead', 'A0')[1]['position'], 4)
        self.studio.restart()
        self.assertEqual(self.studio.change('q1', 'overhead', 'A1'), (200, first))
        self.assertEqual(self.studio.status('q1'), (200, first))
        self.assertEqual(self.studio.change('q1', 'overhead', 'A0'), (409, {'status': 'request_conflict'}))
        self.assertEqual(self.studio.change('q1', 'side', 'B2'), (409, {'status': 'request_conflict'}))
        self.assertEqual(self.studio.status('missing'), (404, {'status': 'request_not_found'}))
        self.assertEqual(self.studio.pictures(), ['A0', 'B0'])
        self.assertEqual([(event['request'], event['position']) for event in self.studio.history('overhead')],
                         [('@opening', 1), ('q1', 3), ('q2', 4)])
