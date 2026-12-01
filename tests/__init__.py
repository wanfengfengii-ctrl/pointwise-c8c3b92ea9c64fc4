from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from urllib.error import HTTPError

from lesson.http import http_call, local_call, running_classroom, server_address
from lesson.templates import load_classroom_data


class ClassroomTest(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory(prefix='classroom-test-'))
        self.db = Path(folder) / 'classroom.sqlite3'
        self.data = load_classroom_data()
        self.service = ExitStack()
        self.addCleanup(self.service.close)
        self.reopen()

    def reopen(self):
        self.service.close()
        self.server = self.service.enter_context(running_classroom(self.db, self.data))
        self.base = server_address(self.server)

    def send(self, action, payload, terminal=None):
        return http_call(self.base, action, payload, terminal)

    def local(self, action, payload, terminal='assistant'):
        return local_call(self.db, self.data, action, payload, terminal)

    def rejected(self, status, action, payload, terminal=None):
        with self.assertRaises(HTTPError) as caught:
            self.send(action, payload, terminal)
        with caught.exception as response:
            self.assertEqual(response.code, status)
            self.assertTrue(json.load(response)['error'])

    def open_course(self, template='blank', course='class1'):
        return self.send('open', {'course_id': course, 'template_id': template})['work_id']

    def paint(self, work, stroke, cells, layer=1):
        return self.send('paint', {'work_id': work, 'stroke_id': stroke, 'cells': cells, 'layer': layer})

    def view(self, work):
        return self.send('view', {'work_id': work})

    def claim(self, work, terminal='assistant'):
        return self.send('view', {'work_id': work, 'claim': True}, terminal)

    def arrange(self, work, cut=2, dx=4, dy=0):
        return self.send('arrange', {'work_id': work, 'cut_x': cut, 'dx': dx, 'dy': dy})

    def save_order(self, frame, rect, selection='S', terminal='assistant'):
        order = {'frame_id': frame['frame_id'], 'rect': rect, 'selection_id': selection}
        saved = self.local('select', order, terminal)
        self.assertEqual(saved, {**order, 'status': 'pending', 'course_id': frame['course_id']})
        return order

    def deliver(self, order, terminal='assistant'):
        return self.send('deliver', order, terminal)


def marks(frame):
    return [(cell['x'], cell['y'], cell['stroke_id'], cell['layer']) for cell in frame['cells']]


def scenario(case_id, inputs, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': code_paths, 'oracle': oracle,
    }, ensure_ascii=False, sort_keys=True))
