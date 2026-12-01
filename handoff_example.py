import argparse
from contextlib import closing
from http.client import HTTPConnection
import json
import unittest

from tests import ClassroomTest, marks


def classroom_case(test):
    work = test.open_course()
    test.paint(work, "note", [[0, 0]])
    test.paint(work, "base", [[3, 0]], layer=0)
    test.paint(work, "A", [[1, 0], [3, 0]])
    claimed = test.claim(work)
    order = test.save_order(claimed, [1, 0, 4, 1])
    left = test.save_order(claimed, [0, 0, 1, 1], "L")
    arranged = test.arrange(work, cut=2, dx=1)
    return work, claimed, order, left, arranged


class BaselineCase(ClassroomTest):
    def test_copy_and_original_order(self):
        work, claimed, order, _, arranged = classroom_case(self)
        self.send("copy", {"frame_id": arranged["frame_id"], "demo_id": "copy"})
        receipt = self.deliver(order)
        original = marks(self.view(work))
        copy = marks(self.view("copy"))
        self.assertEqual(original, [(0, 0, "note", 1), (4, 0, "base", 0)])
        self.assertEqual(copy, [(0, 0, "note", 1), (1, 0, "A", 1), (4, 0, "A", 1)])
        self.assertEqual(receipt["items"], [{"piece_id": "left", "cells": 1}, {"piece_id": "right", "cells": 1}])
        self.reopen()
        self.assertEqual(self.deliver(order), receipt)
        self.assertEqual(self.send("view", {"frame_id": claimed["frame_id"]}), claimed)
        print(json.dumps({"original": original, "copy": copy, "receipt": receipt}, ensure_ascii=False))


class FeatureCases(ClassroomTest):
    def handoff(self, operation, handoff_id="H", **fields):
        return self.send("handoffs", {"operation": operation, "handoff_id": handoff_id, **fields})

    def prepare(self, work, frame_id, handoff_id="H"):
        return self.handoff("prepare", handoff_id, work_id=work, frame_id=frame_id, demo_id="demo")

    def deliver_pending(self, order):
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)) as conn:
            conn.request("POST", "/deliver", json.dumps(order), {
                "Content-Type": "application/json", "X-Terminal-Id": "assistant",
            })
            with conn.getresponse() as response:
                self.assertEqual(response.status, 202)
                self.assertEqual(json.load(response), {"status": "pending", "handoff_id": "H"})

    def test_transfer_and_late_delivery(self):
        work, claimed, order, _, arranged = classroom_case(self)
        self.send("copy", {"frame_id": arranged["frame_id"], "demo_id": "copy"})
        copied = self.view("copy")
        prepared = self.prepare(work, arranged["frame_id"])
        self.assertEqual(prepared["status"], "prepared")
        self.rejected(404, "view", {"work_id": "demo"})
        confirmed = self.handoff("confirm")
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(confirmed["result_frames"], {
            work: self.view(work)["frame_id"], "demo": self.view("demo")["frame_id"],
        })
        self.assertEqual(marks(self.view(work)), [(0, 0, "note", 1), (1, 0, "A", 1)])
        self.assertEqual(marks(self.view("demo")), [(4, 0, "A", 1)])
        late = self.save_order(claimed, [3, 0, 4, 1], "late")
        self.assertEqual(self.deliver(late)["total"], 0)
        self.paint("demo", "later", [[4, 0]], layer=2)
        receipt = self.deliver(order)
        self.assertEqual(receipt["total"], 2)
        self.assertCountEqual(receipt["items"], [
            {"work_id": work, "piece_id": "left", "cells": 1},
            {"work_id": "demo", "piece_id": "right", "cells": 1},
        ])
        self.assertEqual(receipt["result_frames"], {
            work: self.view(work)["frame_id"], "demo": self.view("demo")["frame_id"],
        })
        self.assertEqual(marks(self.view(work)), [(0, 0, "note", 1)])
        self.assertEqual(marks(self.view("demo")), [(4, 0, "later", 2)])
        self.assertEqual(self.view("copy"), copied)
        top = self.save_order(self.claim("demo"), [4, 0, 5, 1], "top")
        self.deliver(top)
        self.assertEqual(marks(self.view("demo")), [(4, 0, "base", 0)])
        self.reopen()
        self.assertEqual(self.handoff("confirm"), confirmed)
        self.assertEqual(self.deliver(order), receipt)
        lookup = self.send("receipt", {"course_id": "class1", "selection_id": "S"})
        self.assertEqual(lookup["receipt"], receipt)
        self.assertEqual(self.send("view", {"frame_id": claimed["frame_id"]}), claimed)
        self.rejected(409, "deliver", {**order, "rect": [1, 0, 2, 1]}, "assistant")

    def test_prepared_piece_and_withdrawal(self):
        work, _, order, left, arranged = classroom_case(self)
        prepared = self.prepare(work, arranged["frame_id"])
        self.reopen()
        self.assertEqual(self.handoff("status")["policy"], prepared["policy"])
        self.assertEqual(self.deliver(left)["total"], 1)
        after_left = self.view(work)
        self.assertNotEqual(after_left["frame_id"], arranged["frame_id"])
        self.assertEqual(self.handoff("status")["status"], "prepared")
        if prepared["policy"] == "protect":
            self.deliver_pending(order)
            self.assertEqual(self.view(work), after_left)
            pending = self.send("receipt", {"course_id": "class1", "selection_id": "S"})
            self.assertEqual(pending["status"], "pending")
            self.handoff("confirm")
            self.assertEqual(self.deliver(order)["total"], 2)
        else:
            self.assertEqual(prepared["policy"], "verify")
            self.assertEqual(self.deliver(order)["total"], 2)
            self.assertEqual(self.handoff("status")["status"], "stale")
            self.rejected(409, "handoffs", {"operation": "confirm", "handoff_id": "H"})
            self.rejected(404, "view", {"work_id": "demo"})
            self.prepare(work, self.view(work)["frame_id"], "H2")
            self.handoff("confirm", "H2")
        self.assertEqual(marks(self.view(work)), [])
        self.assertEqual(marks(self.view("demo")), [(4, 0, "base", 0)])

    def test_cancel_and_reprepare(self):
        work, _, _, left, arranged = classroom_case(self)
        frame_id = arranged["frame_id"]
        self.prepare(work, frame_id)
        cancelled = self.handoff("cancel")
        self.assertEqual(cancelled["status"], "cancelled")
        self.reopen()
        self.assertEqual(self.handoff("cancel"), cancelled)
        self.rejected(409, "handoffs", {"operation": "confirm", "handoff_id": "H"})
        self.assertEqual(self.view(work)["frame_id"], frame_id)
        self.prepare(work, frame_id, "H2")
        self.assertEqual(self.deliver(left)["total"], 1)
        self.handoff("confirm", "H2")


def main():
    parser = argparse.ArgumentParser(description="Classroom handoff request examples")
    parser.add_argument("mode", choices=("baseline", "feature"))
    cases = BaselineCase if parser.parse_args().mode == "baseline" else FeatureCases
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(cases)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
