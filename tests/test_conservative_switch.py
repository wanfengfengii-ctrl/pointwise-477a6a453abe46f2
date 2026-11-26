import unittest

from tests.scenario import Studio, segment_pairs


class ConservativeSwitchTests(unittest.TestCase):
    """每一次实显后的组合都必须落在本课固定配对表内；待查单按原号重判。"""

    def setUp(self):
        self.studio = self.enterContext(Studio())
        self.release = self.studio.seed()['release']
        self.assertEqual(self.studio.start(self.release)[1]['status'], 'opened')

    def test_v10_waiting_request_never_shows_offtable_pair(self):
        # 俯拍 A1 已实显但回包丢失：场控仍把 qa 记为待查。
        gate = self.studio.gates['overhead']
        gate.arm('/take', 'after', 'qa', hide_outcome=True)
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1')[1]['status'], 'pending')

        # B1 只与 A0 相容，与对端任一可能画面（A1）不相容时必须等待，不实显。
        b1 = self.studio.change('qb1', 'side', 'B1')[1]
        self.assertEqual(b1['status'], 'pending')
        self.assertNotIn('position', b1)
        self.assertEqual(self.studio.pictures(), ['A1', 'B0'])
        # 待查单复领同一待查结局。
        self.assertEqual(self.studio.status('qb1')[1], b1)

        # B2 与 A0、A1 都相容，照常实显，组合仍是表内 A1/B2。
        b2 = self.studio.change('qb2', 'side', 'B2')[1]
        self.assertEqual(b2['status'], 'applied')
        self.assertEqual(self.studio.pictures(), ['A1', 'B2'])

        # 查实 A1 已切：A1 按原号领回实际画面与实显号，B1 重判为不相容。
        gate.reveal_outcome()
        applied = self.studio.status('qa')
        self.assertEqual(applied[1]['status'], 'applied')
        self.assertEqual(applied[1]['position'], 3)
        verdict = self.studio.status('qb1')[1]
        self.assertEqual(verdict['status'], 'incompatible')
        self.assertNotIn('position', verdict)
        self.assertEqual(self.studio.status('qb2'), (200, b2))
        # 侧拍历史里没有 B1 的实显事件。
        self.assertEqual([event['request'] for event in self.studio.history('side')], ['@opening', 'qb2'])
        self.assertEqual(self.studio.close()['status'], 'closed')
        self.assertEqual(segment_pairs(self.studio.review()),
                         [['A0', 'B0'], ['A1', 'B0'], ['A1', 'B2']])

    def test_v11_unblocked_pending_request_applies_on_outcome(self):
        # 两路同时待查，且彼此的目标在 A1/B2 这一表内组合上相容。
        self.studio.gates['overhead'].arm('/take', 'after', 'qa', hide_outcome=True)
        self.studio.gates['side'].arm('/take', 'after', 'qb', hide_outcome=True)
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1')[1]['status'], 'pending')
        # B2 与对端可能画面 A0、A1 都相容，可以直接实显（此处回包被扣留）。
        self.assertEqual(self.studio.change('qb', 'side', 'B2')[1]['status'], 'pending')
        self.assertEqual(self.studio.pictures(), ['A1', 'B2'])

        self.studio.gates['overhead'].reveal_outcome()
        qa = self.studio.status('qa')[1]
        self.assertEqual(qa['status'], 'applied')
        self.studio.gates['side'].reveal_outcome()
        qb = self.studio.status('qb')[1]
        self.assertEqual(qb['status'], 'applied')
        self.assertEqual((qa['position'], qb['position']), (3, 4))
        self.assertEqual([event['request'] for event in self.studio.history('overhead')], ['@opening', 'qa'])
        self.assertEqual([event['request'] for event in self.studio.history('side')], ['@opening', 'qb'])

    def test_v12_not_applied_narrows_possibilities_and_unblocks(self):
        # 俯拍 A1 指令在端侧扣留，场控与端侧都还没有实显。
        gate = self.studio.gates['overhead']
        gate.arm('/take', 'before', 'qa')
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1')[1]['status'], 'pending')
        # B1 与对端可能画面 A1 不相容，因此同样等待。
        self.assertEqual(self.studio.change('qb1', 'side', 'B1')[1]['status'], 'pending')

        # 查实俯拍确定未切：待查的 B1 按原号重判为可实显。
        settled = self.studio.status('qa', settle=True)[1]
        self.assertEqual(settled['status'], 'not_applied')
        b1 = self.studio.status('qb1')[1]
        self.assertEqual(b1['status'], 'applied')
        self.assertEqual(self.studio.pictures(), ['A0', 'B1'])

        # 重开后端侧围栏仍在：迟到的原指令复领 not_applied，永不实显。
        self.studio.restart()
        self.assertEqual(gate.deliver(self.studio.outputs['overhead']), (200, settled))
        self.assertEqual(self.studio.status('qa'), (200, settled))
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1'), (200, settled))
        # 同号异参拒绝。
        self.assertEqual(self.studio.change('qa', 'overhead', 'A0'),
                         (409, {'status': 'request_conflict'}))
        self.assertEqual(self.studio.pictures(), ['A0', 'B1'])
        self.assertEqual([event['request'] for event in self.studio.history('overhead')], ['@opening'])

    def test_v13_reopened_pending_sheet_rejudged_by_original_id(self):
        gate = self.studio.gates['overhead']
        gate.arm('/take', 'after', 'qa', hide_outcome=True)
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1')[1]['status'], 'pending')
        self.assertEqual(self.studio.change('qb1', 'side', 'B1')[1]['status'], 'pending')
        self.assertEqual(self.studio.change('qb2', 'side', 'B2')[1]['status'], 'applied')

        # 重开不改变待查身份，B1 仍等待、B2 的已实显结局复领。
        self.studio.restart()
        self.assertEqual(self.studio.status('qb1')[1]['status'], 'pending')
        self.assertEqual(self.studio.status('qb2')[1]['status'], 'applied')
        self.assertEqual(self.studio.pictures(), ['A1', 'B2'])

        # 同号同参续办 A1 查结，B1 随后被判不相容；全程无表外实显。
        gate.reveal_outcome()
        self.assertEqual(self.studio.status('qa')[1]['status'], 'applied')
        self.assertEqual(self.studio.status('qb1')[1]['status'], 'incompatible')
        self.assertEqual(self.studio.close()['status'], 'closed')
        self.assertEqual(segment_pairs(self.studio.review()),
                         [['A0', 'B0'], ['A1', 'B0'], ['A1', 'B2']])

    def test_v14_settled_same_target_retry_keeps_fence(self):
        # 直接在端侧确认未切（无扣留指令），围栏持久化后任何同单 /take 都被挡住。
        from studio_http import request_json

        gate = self.studio.gates['overhead']
        gate.arm('/take', 'before', 'qa')
        self.assertEqual(self.studio.change('qa', 'overhead', 'A1')[1]['status'], 'pending')
        held_path, held_body, held_query = gate.held
        settled = self.studio.status('qa', settle=True)[1]
        self.assertEqual(settled['status'], 'not_applied')

        self.studio.restart()
        delivered = gate.deliver(self.studio.outputs['overhead'])
        self.assertEqual(delivered, (200, settled))
        # 再次以原号原参直接向端侧送达迟到指令，仍复领同一 not_applied 结局，
        # 不会产生第二个实显。
        replay = request_json(self.studio.outputs['overhead'], held_path, held_body, held_query)
        self.assertEqual(replay, (200, settled))
        self.assertEqual([event['request'] for event in self.studio.history('overhead')], ['@opening'])
        # 同号异参在端侧也被 409 挡住（场控入口对此直接判 request_conflict）。
        conflict = dict(held_body)
        conflict['target'] = 'A0'
        self.assertEqual(request_json(self.studio.outputs['overhead'], held_path, conflict, held_query)[0], 409)
        self.assertEqual(self.studio.close()['status'], 'closed')
        self.assertEqual(segment_pairs(self.studio.review()), [['A0', 'B0']])


if __name__ == '__main__':
    unittest.main()
