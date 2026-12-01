from contextlib import closing
from http.client import HTTPConnection
import json

from tests import ClassroomTest, marks, scenario


class SettlementTests(ClassroomTest):
    def test_old_selection_withdraws_in_both_pieces_and_keeps_copy(self):
        work = self.open_course()
        original_marks = [(0, 0, 'line', 1), (1, 0, 'line', 1), (2, 0, 'line', 1), (3, 0, 'line', 1)]
        self.paint(work, 'line', [[0, 0], [1, 0], [2, 0], [3, 0]])
        original = self.claim(work)
        order = self.save_order(original, [1, 0, 3, 1])
        self.arrange(work)
        self.send('copy', {'frame_id': original['frame_id'], 'demo_id': 'demo'})
        self.paint(work, 'later', [[2, 0]], 2)
        before = self.view(work)
        self.assertEqual([(cell['piece_id'], cell['x']) for cell in before['cells']], [
            ('left', 0), ('left', 1), ('new', 2), ('right', 6), ('right', 7),
        ])
        receipt = self.deliver(order)
        current = self.view(work)
        expected_marks = [(0, 0, 'line', 1), (2, 0, 'later', 2), (7, 0, 'line', 1)]
        expected_counts = [{'piece_id': 'left', 'cells': 1}, {'piece_id': 'right', 'cells': 1}]
        self.assertEqual(marks(current), expected_marks)
        self.assertEqual(receipt, {
            'course_id': 'class1', 'selection_id': 'S', 'original_frame_id': original['frame_id'],
            'result_frame_id': current['frame_id'], 'total': 2, 'items': expected_counts,
        })
        self.assertNotEqual(before['frame_id'], current['frame_id'])
        self.reopen()
        closure = self.send('close', {'course_id': 'class1'})
        stored = self.send('receipt', {'course_id': 'class1', 'selection_id': 'S'})
        fixed = self.send('view', {'frame_id': original['frame_id']})
        copy = self.view('demo')
        self.assertEqual(closure['completed'], [{
            'frame_id': original['frame_id'], 'selection_id': 'S', 'receipt': receipt,
        }])
        self.assertEqual(closure['pending'], [])
        self.assertEqual(stored['receipt'], receipt)
        self.assertEqual(self.deliver(order), receipt)
        self.assertEqual(fixed, original)
        self.assertEqual(marks(fixed), original_marks)
        self.assertEqual(marks(copy), original_marks)
        self.assertEqual(self.view(work), current)
        scenario('v7', {'line_x': [0, 1, 2, 3], 'rect': order['rect'], 'cut_x': 2, 'dx': 4, 'later_x': 2},
                 {'current': expected_marks, 'counts': expected_counts},
                 {'current': marks(current), 'counts': receipt['items']},
                 {'old': original_marks, 'demo': original_marks, 'closed_counts': expected_counts},
                 {'old': marks(fixed), 'demo': marks(copy), 'closed_counts': closure['completed'][0]['receipt']['items']},
                 ['terminal/delivery.py', 'canvas/cutting.py', 'canvas/placement.py', 'canvas/erasure.py',
                  'projection/publication.py', 'receipts/issuance.py', 'lesson/closure.py'],
                 'Circle x=1 and x=2 on the original row. The right target moves from x=2 to x=6. The new stroke and copy are distinct.')

    def test_piece_counts_use_each_removed_cell(self):
        work = self.open_course()
        self.paint(work, 'line', [[0, 0], [1, 0], [2, 0], [3, 0]])
        order = self.save_order(self.claim(work), [0, 0, 3, 1])
        self.arrange(work)
        receipt = self.deliver(order)
        self.assertEqual(marks(self.view(work)), [(7, 0, 'line', 1)])
        self.assertEqual(receipt['total'], 3)
        self.assertEqual(receipt['items'], [{'piece_id': 'left', 'cells': 2}, {'piece_id': 'right', 'cells': 1}])
        closed = self.send('close', {'course_id': 'class1'})
        self.assertEqual(closed['completed'][0]['receipt'], receipt)

    def test_original_empty_and_pending_orders_are_distinct_at_closure(self):
        work = self.open_course()
        original = self.claim(work)
        empty = self.save_order(original, [2, 0, 3, 1], 'empty')
        pending = self.save_order(original, [3, 0, 4, 1], 'pending')
        self.paint(work, 'later', [[2, 0]])
        before = self.view(work)
        receipt = self.deliver(empty)
        self.assertEqual(receipt['total'], 0)
        self.assertEqual(receipt['items'], [])
        self.assertEqual(receipt['result_frame_id'], before['frame_id'])
        self.assertEqual(marks(self.view(work)), [(2, 0, 'later', 1)])
        self.reopen()
        self.assertEqual(self.deliver(empty), receipt)
        self.rejected(409, 'deliver', {**empty, 'rect': [1, 0, 3, 1]}, 'assistant')
        self.assertEqual(self.view(work), before)
        status = self.send('receipt', {'course_id': 'class1', 'selection_id': pending['selection_id']})
        self.assertEqual(status, {
            'course_id': 'class1', 'selection_id': 'pending', 'status': 'pending',
            'frame_id': original['frame_id'],
        })
        closure = self.send('close', {'course_id': 'class1'})
        self.assertEqual(closure['completed'], [{
            'selection_id': 'empty', 'frame_id': original['frame_id'], 'receipt': receipt,
        }])
        self.assertEqual(closure['pending'], [{'selection_id': 'pending', 'frame_id': original['frame_id']}])
        self.assertEqual(self.send('receipt', {'course_id': 'class1', 'selection_id': 'pending'}), status)
        self.reopen()
        self.assertEqual(self.send('close', {'course_id': 'class1'}), closure)

    def test_commit_survives_discarded_reply_and_reopen(self):
        work = self.open_course()
        self.paint(work, 'line', [[1, 0], [2, 0]])
        order = self.save_order(self.claim(work), [1, 0, 2, 1])
        headers = {'Content-Type': 'application/json', 'X-Terminal-Id': 'assistant'}
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)) as conn:
            conn.request('POST', '/deliver', json.dumps(order), headers)
            # The client learns that headers arrived and discards the unread receipt body.
            # Headers are sent after dispatch commits the transaction.
            with conn.getresponse() as response:
                self.assertEqual(response.status, 200)
        self.reopen()
        looked_up = self.send('receipt', {'course_id': 'class1', 'selection_id': 'S'})
        self.assertEqual(looked_up['status'], 'completed')
        receipt = looked_up['receipt']
        self.assertEqual(receipt['items'], [{'piece_id': 'sheet', 'cells': 1}])
        self.assertEqual(receipt['original_frame_id'], order['frame_id'])
        self.assertEqual(marks(self.view(work)), [(2, 0, 'line', 1)])
        self.assertEqual(self.deliver(order), receipt)
        self.assertEqual(self.view(work)['frame_id'], receipt['result_frame_id'])

    def test_retry_checks_parameters_before_returning_first_receipt(self):
        work = self.open_course()
        self.paint(work, 'line', [[1, 0], [2, 0]])
        order = self.save_order(self.claim(work), [1, 0, 2, 1])
        receipt = self.deliver(order)
        after = self.claim(work)
        self.assertEqual(self.deliver(order), receipt)
        self.rejected(409, 'deliver', {**order, 'rect': [2, 0, 3, 1]}, 'assistant')
        self.rejected(409, 'deliver', {**order, 'frame_id': after['frame_id']}, 'assistant')
        self.assertEqual(self.view(work), after)
        self.assertEqual(marks(after), [(2, 0, 'line', 1)])
        self.assertEqual(self.send('receipt', {'course_id': 'class1', 'selection_id': 'S'})['receipt'], receipt)
