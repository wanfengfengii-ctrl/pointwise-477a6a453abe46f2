import unittest

from tests.scenario import Studio, report, segment_pairs


class SwitchHandoffTests(unittest.TestCase):
    def setUp(self):
        self.studio = self.enterContext(Studio())
        self.release = self.studio.seed()['release']
        self.assertEqual(self.studio.start(self.release)[1]['status'], 'opened')
        self.gate = self.studio.gates['overhead']

    def test_v7_reply_lost_after_display(self):
        self.gate.arm('/take', 'after', 'qa', hide_outcome=True)
        qa = self.studio.change('qa', 'overhead', 'A1')[1]
        self.assertEqual(qa['status'], 'pending')
        self.assertNotIn('position', qa)
        endpoint_code, endpoint_receipt = self.gate.committed_reply
        self.assertEqual(endpoint_code, 200)
        self.assertEqual((endpoint_receipt['status'], endpoint_receipt['target']), ('applied', 'A1'))
        self.assertEqual(self.studio.status('qa')[1]['status'], 'pending')

        blocked = self.studio.change('qb1', 'side', 'B1')[1]
        while_waiting = self.studio.pictures()
        self.assertEqual((blocked['status'], while_waiting), ('pending', ['A1', 'B0']))
        self.assertNotIn('position', blocked)
        self.assertEqual(self.studio.status('qb1')[1], blocked)
        allowed = self.studio.change('qb2', 'side', 'B2')[1]
        self.assertEqual((allowed['status'], self.studio.pictures()), ('applied', ['A1', 'B2']))

        self.gate.reveal_outcome()
        self.assertEqual(self.studio.status('qa'), (200, endpoint_receipt))
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1'), (200, endpoint_receipt))
        verdict = self.studio.status('qb1')[1]
        self.assertEqual(verdict['status'], 'incompatible')
        self.assertNotIn('position', verdict)
        self.assertEqual(self.studio.status('qb2'), (200, allowed))
        self.assertEqual([event['request'] for event in self.studio.history('side')], ['@opening', 'qb2'])
        self.assertEqual(self.studio.close()['status'], 'closed')
        expected_segments = [['A0', 'B0'], ['A1', 'B0'], ['A1', 'B2']]
        actual_segments = segment_pairs(self.studio.review())
        self.assertEqual(actual_segments, expected_segments)
        report('v7', ['A1 已切且失答', '请求 B1', '请求 B2', '恢复查结'],
               ['pending', 'applied', 'incompatible'], [blocked['status'], allowed['status'], verdict['status']],
               expected_segments, actual_segments,
               ['desk/switches.py', 'desk/status.py', 'output/take.py', 'output/current.py', 'review/segments.py'],
               'B1 只与 A0 相容，B2 与 A0、A1 均相容。按实显次序应经过 A1/B0 后到达 A1/B2。')

    def test_v8_not_applied_fences_delayed_command(self):
        self.gate.arm('/take', 'before', 'qa')
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1')[1]['status'], 'pending')
        self.assertIsNotNone(self.gate.held)
        self.assertEqual(self.studio.pictures(), ['A0', 'B0'])
        self.assertEqual(self.studio.change('qb1', 'side', 'B1')[1]['status'], 'pending')
        self.studio.restart()
        self.assertEqual(self.studio.status('qa')[1]['status'], 'pending')
        self.assertEqual(self.studio.status('qb1')[1]['status'], 'pending')
        settled = self.studio.status('qa', settle=True)[1]
        self.assertEqual(settled['status'], 'not_applied')
        self.assertNotIn('position', settled)
        self.assertEqual(self.studio.status('qb1')[1]['status'], 'applied')
        self.assertEqual(self.studio.pictures(), ['A0', 'B1'])
        self.studio.restart()
        self.assertEqual(self.gate.deliver(self.studio.outputs['overhead']), (200, settled))
        self.assertEqual(self.studio.status('qa'), (200, settled))
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1'), (200, settled))
        self.assertEqual(self.studio.change('qa', 'overhead', 'A0'), (409, {'status': 'request_conflict'}))
        self.assertEqual(self.studio.pictures(), ['A0', 'B1'])
        self.assertEqual([event['request'] for event in self.studio.history('overhead')], ['@opening'])
        self.assertEqual(self.studio.close()['status'], 'closed')
        expected = [['A0', 'B0'], ['A0', 'B1']]
        actual = segment_pairs(self.studio.review())
        self.assertEqual(actual, expected)
        report('v8', ['扣留 A1 指令', '确认未切', '实显 B1', '重开并送达 A1'],
               ['not_applied', ['A0', 'B1']], [settled['status'], self.studio.pictures()], expected, actual,
               ['desk/status.py', 'desk/switches.py', 'output/take.py', 'output/history.py', 'review/collect.py'],
               '俯拍只有开场实显。侧拍从 B0 切到 B1，因此全课只有 A0/B0 和 A0/B1 两段。')
