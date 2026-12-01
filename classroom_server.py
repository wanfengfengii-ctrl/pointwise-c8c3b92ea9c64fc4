import argparse
from contextlib import closing
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from lesson.http import ClassroomRequestHandler, server_address
from lesson.storage import initialize_store, open_store
from lesson.templates import load_classroom_data


class ApiHandler(ClassroomRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            self._send(200, {"status": "ready"})
        else:
            self._send(404, {"error": "unknown operation"})


def main():
    parser = argparse.ArgumentParser(description="Run the classroom HTTP API")
    parser.add_argument("--host", choices=("127.0.0.1",), default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--db", type=Path, default=Path("classroom.sqlite3"))
    args = parser.parse_args()
    data = load_classroom_data()
    with closing(open_store(args.db)) as db:
        initialize_store(db)
    handler = partial(ApiHandler, db_path=args.db, data=data)
    with ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(f"Classroom listening on {server_address(server)}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
