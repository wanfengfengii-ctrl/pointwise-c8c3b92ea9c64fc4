from tests import ClassroomTest, marks


class HandoffTests(ClassroomTest):
    def handoff(self, operation, handoff_id="H", **fields):
        return self.send(
            "handoffs", {"operation": operation, "handoff_id": handoff_id, **fields}
        )

    def prepare(self, work, frame_id, handoff_id="H", demo_id="demo"):
        return self.handoff(
            "prepare", handoff_id, work_id=work, frame_id=frame_id, demo_id=demo_id
        )

    def pending_deliver(self, order):
        import json
        from contextlib import closing
        from http.client import HTTPConnection
        with closing(HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)) as conn:
            conn.request("POST", "/deliver", json.dumps(order), {
                "Content-Type": "application/json", "X-Terminal-Id": "assistant",
            })
            with conn.getresponse() as response:
                self.assertEqual(response.status, 202)
                self.assertEqual(json.load(response), {"status": "pending", "handoff_id": "H"})

    def transfer_case(self, cut=2, dx=1):
        work = self.open_course()
        self.paint(work, "base", [[3, 0]], layer=0)
        self.paint(work, "A", [[1, 0], [3, 0]])
        claimed = self.claim(work)
        order = self.save_order(claimed, [1, 0, 4, 1])
        arranged = self.arrange(work, cut=cut, dx=dx)
        return work, claimed, order, arranged

    def test_prepare_confirm_transfers_right_piece_and_both_frames_apply(self):
        work, claimed, order, arranged = self.transfer_case()
        prepared = self.prepare(work, arranged["frame_id"])
        self.assertEqual(prepared["status"], "prepared")
        self.assertIn(prepared["policy"], ("protect", "verify"))
        self.assertEqual(self.handoff("status"), prepared)
        confirmed = self.handoff("confirm")
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(confirmed["result_frames"], {
            work: self.view(work)["frame_id"], "demo": self.view("demo")["frame_id"],
        })
        self.assertEqual(marks(self.view(work)), [(1, 0, "A", 1)])
        self.assertEqual(marks(self.view("demo")), [(4, 0, "A", 1)])
        old_view = self.send("view", {"frame_id": claimed["frame_id"]})
        self.assertEqual(marks(old_view), [(1, 0, "A", 1), (3, 0, "A", 1)])
        self.reopen()
        self.assertEqual(self.handoff("confirm"), confirmed)
        receipt = self.deliver(order)
        self.assertEqual(receipt["total"], 2)
        self.assertCountEqual(receipt["items"], [
            {"work_id": work, "piece_id": "left", "cells": 1},
            {"work_id": "demo", "piece_id": "right", "cells": 1},
        ])
        self.assertEqual(marks(self.view(work)), [])
        self.assertEqual(marks(self.view("demo")), [(4, 0, "base", 0)])
        self.reopen()
        self.assertEqual(self.deliver(order), receipt)

    def test_cancel_requires_reprepare_and_unknown_numbers_are_missing(self):
        work, _, _, arranged = self.transfer_case()
        self.prepare(work, arranged["frame_id"])
        cancelled = self.handoff("cancel")
        self.assertEqual(cancelled["status"], "cancelled")
        self.reopen()
        self.assertEqual(self.handoff("cancel"), cancelled)
        self.assertEqual(self.handoff("status"), cancelled)
        self.rejected(409, "handoffs", {"operation": "confirm", "handoff_id": "H"})
        self.assertEqual(self.view(work)["frame_id"], arranged["frame_id"])
        self.prepare(work, arranged["frame_id"], "H2")
        self.assertEqual(self.handoff("confirm", "H2")["status"], "confirmed")
        self.rejected(404, "handoffs", {"operation": "status", "handoff_id": "missing"})
        self.rejected(409, "handoffs", {
            "operation": "prepare", "handoff_id": "H", "work_id": work,
            "frame_id": arranged["frame_id"], "demo_id": "other",
        })
        self.rejected(404, "handoffs", {
            "operation": "prepare", "handoff_id": "H3", "work_id": "unknown",
            "frame_id": arranged["frame_id"], "demo_id": "third",
        })

    def test_right_piece_order_waits_or_settles_by_policy(self):
        work, claimed, order, arranged = self.transfer_case()
        prepared = self.prepare(work, arranged["frame_id"])
        if prepared["policy"] == "protect":
            self.pending_deliver(order)
            self.assertEqual(self.handoff("status"), prepared)
            self.assertEqual(
                self.send("receipt", {"course_id": "class1", "selection_id": "S"})["status"],
                "pending",
            )
            self.assertEqual(marks(self.view(work)), [(1, 0, "A", 1), (4, 0, "A", 1)])
            self.handoff("confirm")
            self.assertEqual(self.deliver(order)["total"], 2)
        else:
            receipt = self.deliver(order)
            self.assertEqual(receipt["total"], 2)
            self.assertEqual(self.handoff("status")["status"], "stale")
            self.rejected(409, "handoffs", {"operation": "confirm", "handoff_id": "H"})
            self.rejected(404, "view", {"work_id": "demo"})
            self.prepare(work, self.view(work)["frame_id"], "H2")
            self.assertEqual(self.handoff("confirm", "H2")["status"], "confirmed")
        self.assertEqual(marks(self.view(work)), [])
        self.assertEqual(marks(self.view("demo")), [(4, 0, "base", 0)])

    def test_left_only_order_does_not_wait_for_prepare(self):
        work, claimed, _, arranged = self.transfer_case()
        self.prepare(work, arranged["frame_id"])
        left = self.save_order(claimed, [0, 0, 1, 1], "L")
        receipt = self.deliver(left)
        self.assertEqual(receipt["total"], 0)
        self.assertEqual(self.handoff("status")["status"], "prepared")

    def test_empty_right_piece_is_still_handed_over(self):
        work = self.open_course()
        self.paint(work, "line", [[1, 0]])
        arranged = self.arrange(work, cut=2, dx=0)
        self.prepare(work, arranged["frame_id"], demo_id="empty")
        confirmed = self.handoff("confirm")
        self.assertEqual(marks(self.view(work)), [(1, 0, "line", 1)])
        self.assertEqual(marks(self.view("empty")), [])
        self.assertEqual(confirmed["result_frames"], {
            work: self.view(work)["frame_id"], "empty": self.view("empty")["frame_id"],
        })

    def test_selection_registered_after_confirm_only_withdraws_claimed_work(self):
        work, claimed, _, arranged = self.transfer_case(cut=2, dx=1)
        self.prepare(work, arranged["frame_id"])
        self.handoff("confirm")
        later = self.save_order(claimed, [3, 0, 4, 1], "late")
        receipt = self.deliver(later)
        self.assertEqual(receipt["total"], 0)
        self.assertEqual(receipt["items"], [])
        before_demo = self.view("demo")
        self.assertCountEqual(
            [(cell["x"], cell["stroke_id"]) for cell in before_demo["cells"]],
            [(4, "A")],
        )
