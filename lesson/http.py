import argparse
from contextlib import closing, contextmanager
from dataclasses import asdict
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import ProxyHandler, Request, build_opener

from canvas.cutting import arrange_work
from canvas.grid import require_integer
from canvas.strokes import record_stroke
from handoffs.errors import PendingHandoff
from handoffs.service import (
    cancel_handoff, confirm_handoff, prepare_handoff, status_handoff,
)
from lesson.closure import close_lesson
from lesson.examples import run_classroom_day
from lesson.session import create_demo, find_work_course, open_lesson
from lesson.storage import ConflictError, initialize_store, open_store, read_transaction, write_transaction
from lesson.templates import load_classroom_data, require_identifier
from projection.publication import publish_current_frame, read_view
from receipts.lookup import lookup_receipt
from terminal.delivery import deliver_selection
from terminal.selections import read_selection, save_offline_selection
from terminal.views import claim_view, read_claimed_view


def _fields(payload, required, optional=()):
    missing = set(required) - payload.keys()
    extra = payload.keys() - set(required) - set(optional)
    if missing:
        raise ValueError(f'missing fields: {", ".join(sorted(missing))}')
    if extra:
        raise ValueError(f'unknown fields: {", ".join(sorted(extra))}')


def _frame_id(value):
    if require_integer(value, 'frame_id') <= 0:
        raise ValueError('frame_id must be positive')
    return value


def _flag(payload, name):
    value = payload.get(name, False)
    if type(value) is not bool:
        raise ValueError(f'{name} must be a boolean')
    return value


def _view(db, payload, terminal_id):
    _fields(payload, (), ('work_id', 'frame_id', 'claim', 'cached'))
    work_id = require_identifier(payload['work_id'], 'work_id') if 'work_id' in payload else None
    frame_id = _frame_id(payload['frame_id']) if 'frame_id' in payload else None
    if (work_id is None) == (frame_id is None):
        raise ValueError('provide one of work_id and frame_id')
    claim = _flag(payload, 'claim')
    if _flag(payload, 'cached'):
        if claim or frame_id is None:
            raise ValueError('cached view requires a fixed frame_id without a new claim')
        terminal = require_identifier(terminal_id, 'terminal_id')
        return read_claimed_view(db, terminal, frame_id).picture
    if claim:
        terminal = require_identifier(terminal_id, 'terminal_id')
        return claim_view(db, terminal, work_id=work_id, frame_id=frame_id).picture
    return read_view(db, work_id=work_id, frame_id=frame_id).payload()


def _select(db, payload, terminal_id):
    terminal = require_identifier(terminal_id, 'terminal_id')
    if set(payload) == {'selection_id'}:
        selection_id = require_identifier(payload['selection_id'], 'selection_id')
        return read_selection(db, selection_id, terminal_id=terminal).payload()
    _fields(payload, ('selection_id', 'frame_id', 'rect'))
    selection_id = require_identifier(payload['selection_id'], 'selection_id')
    return save_offline_selection(
        db, terminal, selection_id, _frame_id(payload['frame_id']), payload['rect'],
    ).payload()


def _paint(db, payload):
    _fields(payload, ('work_id', 'stroke_id', 'cells', 'layer'))
    work_id = require_identifier(payload['work_id'], 'work_id')
    stroke_id = require_identifier(payload['stroke_id'], 'stroke_id')
    course_id = find_work_course(db, work_id)
    painted = record_stroke(db, work_id, stroke_id, payload['cells'], payload['layer'])
    frame = publish_current_frame(db, course_id, work_id)
    return {**asdict(painted), 'frame_id': frame.frame_id}


def _arrange(db, payload):
    _fields(payload, ('work_id', 'cut_x', 'dx', 'dy'))
    work_id = require_identifier(payload['work_id'], 'work_id')
    course_id = find_work_course(db, work_id, original_only=True)
    arrangement = arrange_work(db, work_id, payload['cut_x'], payload['dx'], payload['dy'])
    frame = publish_current_frame(db, course_id, work_id)
    return {
        'work_id': work_id, 'cut_x': arrangement.cut_x, 'frame_id': frame.frame_id,
        'pieces': [asdict(piece) for piece in arrangement.pieces],
    }


def _handoffs(db, payload):
    _fields(payload, ('operation', 'handoff_id'), ('work_id', 'frame_id', 'demo_id'))
    operation = payload['operation']
    handoff_id = require_identifier(payload['handoff_id'], 'handoff_id')
    if operation == 'prepare':
        _fields(payload, ('operation', 'handoff_id', 'work_id', 'frame_id', 'demo_id'))
        work_id = require_identifier(payload['work_id'], 'work_id')
        demo_id = require_identifier(payload['demo_id'], 'demo_id')
        return prepare_handoff(db, handoff_id, work_id, _frame_id(payload['frame_id']), demo_id)
    if operation == 'confirm':
        _fields(payload, ('operation', 'handoff_id'))
        return confirm_handoff(db, handoff_id)
    if operation == 'cancel':
        _fields(payload, ('operation', 'handoff_id'))
        return cancel_handoff(db, handoff_id)
    if operation == 'status':
        _fields(payload, ('operation', 'handoff_id'))
        return status_handoff(db, handoff_id)
    raise ValueError('unknown handoff operation')


def _execute(db, data, action, payload, terminal_id):
    if action == 'open':
        _fields(payload, ('course_id', 'template_id'))
        course_id = require_identifier(payload['course_id'], 'course_id')
        template_id = require_identifier(payload['template_id'], 'template_id')
        return open_lesson(db, data, course_id, template_id)
    if action == 'paint':
        return _paint(db, payload)
    if action == 'view':
        return _view(db, payload, terminal_id)
    if action == 'select':
        return _select(db, payload, terminal_id)
    if action == 'arrange':
        return _arrange(db, payload)
    if action == 'copy':
        _fields(payload, ('frame_id', 'demo_id'))
        demo_id = require_identifier(payload['demo_id'], 'demo_id')
        frame = create_demo(db, _frame_id(payload['frame_id']), demo_id)
        return {'course_id': frame.course_id, 'work_id': frame.work_id, 'frame_id': frame.frame_id}
    if action == 'deliver':
        _fields(payload, ('selection_id', 'frame_id', 'rect'))
        terminal = require_identifier(terminal_id, 'terminal_id')
        selection_id = require_identifier(payload['selection_id'], 'selection_id')
        return deliver_selection(
            db, terminal, selection_id, _frame_id(payload['frame_id']), payload['rect'],
        ).payload()
    if action == 'receipt':
        _fields(payload, ('course_id', 'selection_id'))
        course_id = require_identifier(payload['course_id'], 'course_id')
        selection_id = require_identifier(payload['selection_id'], 'selection_id')
        return lookup_receipt(db, course_id, selection_id).payload()
    if action == 'close':
        _fields(payload, ('course_id',))
        return close_lesson(db, require_identifier(payload['course_id'], 'course_id')).payload()
    if action == 'handoffs':
        return _handoffs(db, payload)
    raise LookupError('unknown operation')


def dispatch_request(db, data, action, payload, terminal_id=None):
    if not isinstance(payload, dict):
        raise ValueError('request body must be a JSON object')
    write = (
        action in {'open', 'paint', 'arrange', 'copy', 'deliver', 'close', 'handoffs'}
        or (action == 'select' and set(payload) != {'selection_id'})
        or (action == 'view' and payload.get('claim') is True)
    )
    transaction = write_transaction if write else read_transaction
    with transaction(db):
        return _execute(db, data, action, payload, terminal_id)


class ClassroomRequestHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, db_path, data, **kwargs):
        self.db_path = db_path
        self.data = data
        super().__init__(*args, **kwargs)

    def log_message(self, format, *args):
        # Normal calls are returned as JSON to the requesting terminal.
        pass

    def _send(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            self.close_connection = True

    def do_POST(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 1024 * 1024:
                raise ValueError('request body must contain between 1 and 1048576 bytes')
            self.connection.settimeout(5)
            payload = json.loads(self.rfile.read(size))
            terminal_id = self.headers.get('X-Terminal-Id')
            with closing(open_store(self.db_path)) as db:
                result = dispatch_request(db, self.data, self.path.removeprefix('/'), payload, terminal_id)
        except ConflictError as error:
            self._send(409, {'error': str(error)})
        except PermissionError as error:
            self._send(403, {'error': str(error)})
        except PendingHandoff as error:
            self._send(202, error.payload())
        except LookupError as error:
            self._send(404, {'error': str(error)})
        except (ValueError, TimeoutError) as error:
            self._send(400, {'error': str(error)})
        else:
            self._send(200, result)


def _make_server(db_path, port, data):
    with closing(open_store(db_path)) as db:
        initialize_store(db)
    handler = partial(ClassroomRequestHandler, db_path=db_path, data=data)
    return ThreadingHTTPServer(('127.0.0.1', port), handler)


def serve_classroom(db_path, port=8765):
    with _make_server(db_path, port, load_classroom_data()) as server:
        print(f'Classroom listening on {server_address(server)}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


def server_address(server):
    return f'http://127.0.0.1:{server.server_port}'


@contextmanager
def running_classroom(db_path, data=None):
    if data is None:
        data = load_classroom_data()
    with _make_server(db_path, 0, data) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def http_call(base, action, payload, terminal_id=None):
    headers = {'Content-Type': 'application/json'}
    if terminal_id is not None:
        headers['X-Terminal-Id'] = terminal_id
    request = Request(f'{base}/{action}', json.dumps(payload).encode('utf-8'), headers, method='POST')
    with build_opener(ProxyHandler({})).open(request, timeout=10) as response:
        return json.load(response)


def local_call(db_path, data, action, payload, terminal_id):
    if not isinstance(payload, dict):
        raise ValueError('request body must be a JSON object')
    if action == 'view':
        _fields(payload, ('frame_id',))
        payload = {**payload, 'cached': True}
    elif action != 'select':
        raise ValueError('local action must be view or select')
    with closing(open_store(db_path)) as db:
        return dispatch_request(db, data, action, payload, terminal_id)


def _demo():
    data = load_classroom_data()
    with TemporaryDirectory(prefix='classroom-demo-') as directory:
        db_path = Path(directory) / 'demo.sqlite3'
        with running_classroom(db_path, data) as server:
            result = run_classroom_day(
                data, partial(http_call, server_address(server)), partial(local_call, db_path, data),
            )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Community drawing classroom')
    modes = parser.add_subparsers(dest='mode', required=True)
    serve = modes.add_parser('serve')
    serve.add_argument('--db', type=Path, required=True)
    serve.add_argument('--port', type=int, default=8765)
    modes.add_parser('demo')
    local = modes.add_parser('local')
    local.add_argument('--db', type=Path, required=True)
    local.add_argument('--terminal', required=True)
    local.add_argument('action', choices=('view', 'select'))
    local.add_argument('body')
    args = parser.parse_args(argv)
    if args.mode == 'serve':
        serve_classroom(args.db, args.port)
    elif args.mode == 'demo':
        _demo()
    else:
        try:
            data = load_classroom_data()
            result = local_call(args.db, data, args.action, json.loads(args.body), args.terminal)
        except (ValueError, LookupError, ConflictError, PermissionError) as error:
            parser.error(str(error))
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
