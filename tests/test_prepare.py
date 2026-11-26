import unittest

from tests.scenario import Studio, report


def pairs(release):
    return {(pair['overhead']['asset'], pair['side']['asset']) for pair in release['pairs']}


class PrepareTests(unittest.TestCase):
    def setUp(self):
        self.studio = self.enterContext(Studio())

    def test_v1_identity_and_positions(self):
        release = self.studio.seed()
        code, candidates = self.studio.admin('/candidates', batch='cup-basics')
        self.assertEqual(code, 200)
        by_pair = {(pair['overhead']['asset'], pair['side']['asset']): pair for pair in candidates['candidates']}
        a0 = by_pair['A0', 'B0']
        a1 = by_pair['A1', 'B0']
        self.assertEqual(a0['overhead']['name'], a1['overhead']['name'])
        self.assertEqual(a0['shared_steps'], [{'step': '扶正', 'overhead_positions': [1, 2], 'side_positions': [2]}])
        self.assertEqual(a1['shared_steps'], [{'step': '提壁', 'overhead_positions': [1], 'side_positions': [1, 3]}])
        self.assertIn(('A0', 'B3'), by_pair)
        self.assertNotIn(('A0', 'B3'), pairs(release))
        self.assertNotIn(('A0', 'B4'), by_pair)
        self.assertEqual(self.studio.admin('/materials', asset='A1')[1]['steps'], ['提壁'])
        chosen = ('A1', 'B0')
        published = next(pair for pair in release['pairs'] if (pair['overhead']['asset'], pair['side']['asset']) == chosen)
        expected = {'step': '提壁', 'overhead_positions': [1], 'side_positions': [1, 3]}
        self.assertEqual(published['shared_steps'], [expected])
        report('v1', {'overhead': ['提壁'], 'side': ['提壁', '扶正', '提壁']}, [expected], a1['shared_steps'],
               ['A1', 'B0'], [published['overhead']['asset'], published['side']['asset']],
               ['material/freeze.py', 'pairing/evidence.py', 'pairing/candidates.py', 'pairing/releases.py'],
               '逐项计数，两路共有提壁，俯拍占第 1 项，侧拍占第 1 和 3 项。')

    def test_v1_seed_repeat(self):
        first = self.studio.seed()
        user = {'asset': 'mine', 'batch': 'new-cup', 'channel': 'overhead', 'name': '我的校样', 'steps': []}
        self.assertEqual(self.studio.admin('/materials', user), (200, user))
        self.assertEqual(self.studio.admin('/materials', user), (200, user))
        newer = self.studio.admin('/releases', {'batch': 'cup-basics', 'pairs': [['A0', 'B0']]})[1]
        self.assertGreater(newer['release'], first['release'])
        self.studio.restart()
        self.assertEqual(self.studio.seed(), first)
        self.assertEqual(self.studio.admin('/materials', asset='mine'), (200, user))
        self.assertEqual(self.studio.admin('/releases', release=newer['release']), (200, newer))

    def test_v1_seed_collision(self):
        user = {'asset': 'A1', 'batch': 'other', 'channel': 'overhead', 'name': '保留此条', 'steps': ['修足']}
        self.assertEqual(self.studio.admin('/materials', user), (200, user))
        self.assertEqual(self.studio.admin('/sample', {}), (409, {'status': 'material_conflict'}))
        self.assertEqual(self.studio.admin('/materials', asset='A1'), (200, user))
        self.assertEqual(self.studio.admin('/materials', asset='A0')[0], 404)
        self.assertEqual(self.studio.admin('/candidates', batch='cup-basics')[0], 404)
        self.assertEqual(self.studio.admin('/releases', release=1)[0], 404)
        self.studio.restart()
        self.assertEqual(self.studio.admin('/sample', {}), (409, {'status': 'material_conflict'}))

    def test_v1_release_snapshot(self):
        original = self.studio.seed()
        self.assertEqual(self.studio.start(original['release'])[1]['status'], 'opened')
        draft = {'batch': 'cup-basics', 'overhead': 'A0', 'side': 'B3', 'approved': True}
        self.assertEqual(self.studio.admin('/decisions', draft), (200, draft))
        replacement = self.studio.admin('/releases', {'batch': 'cup-basics'})[1]
        self.assertEqual(pairs(replacement), pairs(original) | {('A0', 'B3')})
        self.assertEqual(self.studio.admin('/releases', release=original['release']), (200, original))
        self.assertEqual(self.studio.change('old-table', 'side', 'B3')[1]['status'], 'incompatible')
        self.assertEqual(self.studio.start(replacement['release'], lesson='next', side='B3')[1]['status'], 'opened')
        self.assertEqual(self.studio.pictures('next'), ['A0', 'B3'])
        frozen = self.studio.admin('/freeze', {'batch': 'cup-basics'})[1]
        self.assertEqual(self.studio.admin('/freeze', {'batch': 'cup-basics'}), (200, frozen))
        late = {'asset': 'new', 'batch': 'cup-basics', 'channel': 'side', 'name': '新片', 'steps': ['扶正']}
        self.assertEqual(self.studio.admin('/materials', late), (409, {'status': 'batch_frozen'}))
        self.assertEqual(self.studio.admin('/freeze', {'batch': 'cup-basics'}), (200, frozen))

    def test_v2_no_shared_steps(self):
        original = self.studio.seed()
        choice = {'batch': 'cup-basics', 'overhead': 'A0', 'side': 'B4', 'approved': True}
        self.assertEqual(self.studio.admin('/decisions', choice), (409, {'status': 'invalid_pair'}))
        rejected = {'batch': 'cup-basics', 'pairs': [['A0', 'B0'], ['A0', 'B4']]}
        self.assertEqual(self.studio.admin('/releases', rejected), (409, {'status': 'invalid_pair'}))
        self.assertEqual(self.studio.admin('/releases', release=original['release']), (200, original))
        self.assertEqual(self.studio.admin('/releases', release=original['release'] + 1)[0], 404)

    def test_v2_invalid_inputs(self):
        original = self.studio.seed()
        material = {'asset': 'other-B', 'batch': 'other', 'channel': 'side', 'name': '另批', 'steps': ['扶正']}
        self.assertEqual(self.studio.admin('/materials', {**material, 'channel': 'front'})[1]['status'], 'invalid_channel')
        self.assertEqual(self.studio.admin('/materials', {**material, 'steps': [' ' ]})[1]['status'], 'invalid_steps')
        self.assertEqual(self.studio.admin('/materials', material), (200, material))
        self.assertEqual(self.studio.admin('/freeze', {'batch': 'other'})[0], 200)
        for selected, status in [([['B0', 'A0']], 'invalid_pair'), ([['A0', 'other-B']], 'invalid_pair'),
                                 ([], 'empty_approval'), ([['A0', 'B3']], 'unapproved_pair')]:
            with self.subTest(selected=selected):
                body = {'batch': 'cup-basics', 'pairs': selected}
                self.assertEqual(self.studio.admin('/releases', body), (409, {'status': status}))
                self.assertEqual(self.studio.admin('/releases', release=original['release']), (200, original))
                self.assertEqual(self.studio.admin('/releases', release=original['release'] + 1)[0], 404)
        self.assertEqual(self.studio.admin('/releases', {'batch': 'other'}), (409, {'status': 'empty_approval'}))
