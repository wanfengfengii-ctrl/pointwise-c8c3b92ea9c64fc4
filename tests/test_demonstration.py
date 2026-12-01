from tests import ClassroomTest, marks


class DemonstrationTests(ClassroomTest):
    def test_offline_order_survives_arrange_and_cut_line_moves_right(self):
        work = self.open_course()
        self.paint(work, 'line', [[0, 0], [1, 0], [2, 0], [3, 0]])
        before = self.claim(work)
        order = self.save_order(before, [1, 0, 3, 1])
        arrangement = self.arrange(work)
        self.assertEqual(arrangement['pieces'], [
            {'piece_id': 'left', 'dx': 0, 'dy': 0}, {'piece_id': 'right', 'dx': 4, 'dy': 0},
        ])
        after = self.view(work)
        self.assertEqual(after['frame_id'], arrangement['frame_id'])
        self.assertEqual([(cell['x'], cell['piece_id']) for cell in after['cells']], [
            (0, 'left'), (1, 'left'), (6, 'right'), (7, 'right'),
        ])
        self.assertEqual(self.local('select', {'selection_id': 'S'}), {
            **order, 'course_id': 'class1', 'status': 'pending',
        })
        self.assertEqual(self.local('view', {'frame_id': before['frame_id']}), before)
        self.assertEqual(self.send('view', {'frame_id': before['frame_id']}), before)

    def test_unclaimed_fixed_frame_cannot_create_selection(self):
        work = self.open_course()
        frame = self.claim(work, 'other')
        self.assertEqual(self.send('view', {'frame_id': frame['frame_id']}), frame)
        order = {'selection_id': 'S', 'frame_id': frame['frame_id'], 'rect': [0, 0, 1, 1]}
        self.rejected(403, 'select', order, 'assistant')
        with self.assertRaises(PermissionError):
            self.local('select', order)
        self.rejected(404, 'receipt', {'course_id': 'class1', 'selection_id': 'S'})
        with self.assertRaises(LookupError):
            self.local('select', {'selection_id': 'S'})
        self.rejected(404, 'view', {'frame_id': 9999})
        self.rejected(400, 'select', {**order, 'rect': [0, 0, 0, 1]}, 'other')

    def test_copy_keeps_snapshot_layers_and_independent_edits(self):
        work = self.open_course('guide')
        self.paint(work, 'cover', [[1, 0]], 7)
        original = self.view(work)
        self.paint(work, 'original-edit', [[5, 0]], 2)
        copy = self.send('copy', {'frame_id': original['frame_id'], 'demo_id': 'demo'})
        self.assertEqual(copy['frame_id'], self.view('demo')['frame_id'])
        self.assertEqual(marks(self.view('demo')), [(0, 0, 'guide-line', 0), (1, 0, 'cover', 7)])
        self.paint('demo', 'demo-edit', [[7, 0]], 3)
        order = self.save_order(self.claim('demo'), [1, 0, 2, 1])
        receipt = self.deliver(order)
        self.assertEqual(receipt['items'], [{'piece_id': 'sheet', 'cells': 1}])
        self.assertEqual(marks(self.view('demo')), [
            (0, 0, 'guide-line', 0), (1, 0, 'guide-line', 0), (7, 0, 'demo-edit', 3),
        ])
        self.assertEqual(marks(self.view(work)), [
            (0, 0, 'guide-line', 0), (1, 0, 'cover', 7), (5, 0, 'original-edit', 2),
        ])
        before = self.view('demo')
        self.rejected(409, 'copy', {'frame_id': original['frame_id'], 'demo_id': 'demo'})
        self.rejected(404, 'copy', {'frame_id': 9999, 'demo_id': 'unknown-source'})
        self.assertEqual(self.view('demo'), before)

    def test_invalid_cut_or_move_rolls_back_complete_arrangement(self):
        work = self.open_course()
        self.paint(work, 'line', [[1, 0], [2, 0], [3, 0]])
        before = self.view(work)
        for cut, dx, dy in ((0, 4, 0), (10, 0, 0), (2, 7, 0), (2, 0, -1)):
            with self.subTest(cut=cut, dx=dx, dy=dy):
                self.rejected(400, 'arrange', {'work_id': work, 'cut_x': cut, 'dx': dx, 'dy': dy})
                self.assertEqual(self.view(work), before)
                self.assertEqual(self.send('view', {'frame_id': before['frame_id']}), before)
        self.arrange(work)
        self.assertEqual(marks(self.view(work)), [(1, 0, 'line', 1), (6, 0, 'line', 1), (7, 0, 'line', 1)])
