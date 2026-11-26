import unittest

from tests.scenario import Studio, segment_pairs


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.studio = self.enterContext(Studio())
        self.release = self.studio.seed()['release']
        self.assertEqual(self.studio.start(self.release)[1]['status'], 'opened')

    def change(self, request, channel, asset, lesson='lesson'):
        code, receipt = self.studio.change(request, channel, asset, lesson)
        self.assertEqual((code, receipt['status']), (200, 'applied'))
        return receipt

    def test_v6_three_segments_and_reopen(self):
        self.change('lift', 'overhead', 'A1')
        self.change('wide', 'side', 'B2')
        self.assertEqual(self.studio.close(), {'status': 'closed', 'cut': {'lesson': 'lesson', 'overhead': 3, 'side': 4}})
        first = self.studio.review()
        self.assertEqual(first['status'], 'ready')
        self.assertEqual(segment_pairs(first), [['A0', 'B0'], ['A1', 'B0'], ['A1', 'B2']])
        self.assertEqual([(segment['start'], segment['through']) for segment in first['segments']], [(2, 2), (3, 3), (4, 4)])
        self.studio.restart()
        self.assertEqual(self.studio.review(), first)

    def test_v6_interleaved_and_provenance(self):
        self.change('lift', 'overhead', 'A1')
        self.change('wide', 'side', 'B2')
        self.change('center', 'overhead', 'A0')
        self.change('stay-center', 'overhead', 'A0')
        overhead = self.studio.history('overhead')
        side = self.studio.history('side')
        self.assertEqual([event['position'] for event in overhead], [1, 3, 5, 6])
        self.assertEqual([event['position'] for event in side], [2, 4])
        self.studio.close()
        review = self.studio.review()
        self.assertEqual(segment_pairs(review), [['A0', 'B0'], ['A1', 'B0'], ['A1', 'B2'], ['A0', 'B2']])
        self.assertEqual([(segment['start'], segment['through']) for segment in review['segments']],
                         [(2, 2), (3, 3), (4, 4), (5, 6)])
        self.assertEqual(review['segments'][0]['overhead']['source']['name'], review['segments'][1]['overhead']['source']['name'])
        code, lifted = self.studio.admin('/review/sources', lesson='lesson', step='提壁')
        self.assertEqual(code, 200)
        self.assertEqual(lifted['review'], review['review'])
        self.assertEqual([(item['segment_start'], item['asset'], item['positions']) for item in lifted['sources']],
                         [(2, 'B0', [1, 3]), (3, 'A1', [1]), (3, 'B0', [1, 3]),
                          (4, 'A1', [1]), (4, 'B2', [2]), (5, 'B2', [2])])
        centered = self.studio.admin('/review/sources', lesson='lesson', step='扶正')[1]
        self.assertEqual([(item['asset'], item['positions']) for item in centered['sources'] if item['segment_start'] == 2],
                         [('A0', [1, 2]), ('B0', [2])])
        self.studio.restart()
        self.assertEqual(self.studio.review(), review)

    def test_v9_close_waits_for_resolution_and_keeps_cuts(self):
        self.studio.gates['overhead'].arm('/take', 'after', 'lift')
        self.assertEqual(self.studio.change('lift', 'overhead', 'A1')[1]['status'], 'pending')
        self.assertEqual(self.studio.pictures(), ['A1', 'B0'])
        first_close = self.studio.close()
        self.assertEqual(first_close, {'status': 'pending', 'lesson': 'lesson', 'requests': ['lift']})
        self.assertEqual(self.studio.review(), {'status': 'not_ready', 'lesson': 'lesson'})
        self.assertEqual(self.studio.status('lift')[1]['status'], 'applied')
        closed = self.studio.close()
        self.assertEqual(closed, {'status': 'closed', 'cut': {'lesson': 'lesson', 'overhead': 3, 'side': 2}})
        first = self.studio.review()
        self.assertEqual(segment_pairs(first), [['A0', 'B0'], ['A1', 'B0']])
        self.assertEqual(self.studio.change('after', 'side', 'B2'), (409, {'status': 'lesson_closed'}))
        self.assertEqual(self.studio.change('lift', 'overhead', 'A1')[1]['position'], 3)
        self.assertEqual(self.studio.start(self.release, lesson='another')[1]['status'], 'opened')
        self.change('lift', 'side', 'B1', 'another')
        self.assertEqual(self.studio.close('another')['cut'], {'lesson': 'another', 'overhead': 1, 'side': 3})
        self.assertEqual(segment_pairs(self.studio.review('another')), [['A0', 'B0'], ['A0', 'B1']])
        self.studio.restart()
        self.assertEqual(self.studio.close(), closed)
        self.assertEqual(self.studio.review(), first)
        self.assertEqual(self.studio.pictures(), ['A1', 'B0'])
