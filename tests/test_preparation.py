from tests import ClassroomTest, marks, scenario


class PreparationTests(ClassroomTest):
    def test_layer_order_and_claim(self):
        work = self.open_course('guide')
        initial = self.view(work)
        self.paint(work, 'high', [[1, 0], [2, 0]], 5)
        self.paint(work, 'low', [[1, 0], [2, 0]], -1)
        newest = self.paint(work, 'equal', [[1, 0]], 5)
        claimed = self.claim(work)
        expected = [(0, 0, 'guide-line', 0), (1, 0, 'equal', 5), (2, 0, 'high', 5)]
        self.assertEqual(marks(claimed), expected)
        self.assertEqual(claimed['frame_id'], newest['frame_id'])
        cached = self.local('view', {'frame_id': claimed['frame_id']})
        self.assertEqual(cached, claimed)
        historical = self.send('view', {'frame_id': initial['frame_id']})
        self.assertEqual(marks(historical), [(0, 0, 'guide-line', 0), (1, 0, 'guide-line', 0)])
        scenario('v1.layer_order', {
            'base': [[0, 0], [1, 0]],
            'paints_in_order': [['high', 5, [[1, 0], [2, 0]]], ['low', -1, [[1, 0], [2, 0]]],
                                ['equal', 5, [[1, 0]]]],
        }, expected, marks(claimed), expected, marks(cached),
            ['canvas/strokes.py', 'projection/layers.py', 'projection/render.py', 'terminal/views.py'],
            'At x=0 only the guide is present; x=1 ties at layer 5 and equal was painted last; x=2 has high above low.')

    def test_reopen_existing_preserves_work_and_status(self):
        work = self.open_course()
        self.paint(work, 'user', [[0, 0], [3, 0]])
        original = self.view(work)
        self.arrange(work)
        self.send('copy', {'frame_id': original['frame_id'], 'demo_id': 'demo'})
        before = self.view(work)
        before_demo = self.view('demo')
        closed = self.send('close', {'course_id': 'class1'})
        self.reopen()
        self.assertEqual(self.send('open', {'course_id': 'class1', 'template_id': 'blank'}), {
            'course_id': 'class1', 'template_id': 'blank', 'work_id': work, 'status': 'closed',
        })
        self.assertEqual(marks(self.view(work)), [(0, 0, 'user', 1), (7, 0, 'user', 1)])
        self.assertEqual(self.view(work), before)
        self.assertEqual(self.view('demo'), before_demo)
        self.assertEqual(self.send('close', {'course_id': 'class1'}), closed)
        self.rejected(404, 'open', {'course_id': 'class1', 'template_id': 'unknown'})
        self.assertEqual(self.view(work), before)

    def test_invalid_stroke_leaves_current_and_fixed_frame_unchanged(self):
        work = self.open_course()
        self.paint(work, 'base', [[9, 0]])
        before = self.view(work)
        invalid_cells = ([[0, 0], [10, 0]], [], [[0, False]], [[0, 2]])
        for cells in invalid_cells:
            with self.subTest(cells=cells):
                self.rejected(400, 'paint', {
                    'work_id': work, 'stroke_id': 'invalid', 'layer': 2, 'cells': cells,
                })
                self.assertEqual(self.view(work), before)
        self.assertEqual(self.send('view', {'frame_id': before['frame_id']}), before)
        self.assertEqual(marks(before), [(9, 0, 'base', 1)])
        self.paint(work, 'invalid', [[0, 0], [0, 0]], 2)
        self.assertEqual(marks(self.view(work)), [(0, 0, 'invalid', 2), (9, 0, 'base', 1)])
