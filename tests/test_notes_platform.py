"""Notes against a real platform (galaxia.testing): installed from this folder, its backend a process of its
own, started by the platform as it is first needed -- an agent's tool call goes to it and the change is told to the
instance's panels; its panel's routes reach it on the app's own origin; a picture it keeps is served from its data
folder by the platform, ranges and all."""
import os
import struct
import unittest
import zlib

from galaxia.testing import Platform, HomeBase, Panel

from notes_backend import FOLDER


def png(w=3, h=2):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    rows = b"".join(b"\x00" + b"\x7f" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class PlatformTest(HomeBase):
    def setUp(self):
        super().setUp()
        self.d = Platform(apps=[FOLDER]).within(self)
        self.inst = self.d.open("notes", "g")

    def test_its_process_answers_an_agents_tool_and_its_panels_are_told_in_order(self):
        panel = Panel(self.d, "notes", self.inst)                            # a panel open
        self.addCleanup(panel.close)
        told_to = panel.call("ui.on_message")["stream"]                       # what its backend tells its panels
        got = self.d.post("/api/apps/call", {"app": "notes", "gatherer": "g", "instance": self.inst.id, "tool": "add",
                                             "args": {"title": "Plans", "markdown": "- [ ] ship it"}})
        self.assertFalse(got["isError"], got)
        self.assertTrue(got["content"][0]["text"].startswith("# Plans   (page "))
        told = panel.item(told_to)
        self.assertEqual((told["version"], [o["op"] for o in told["ops"]]), (1, ["page.new"]))
        self.assertNotIn(self.d.backend_pid("notes"), (None, self.d.pid))              # a process of its own
        state = self.d.app_get("notes", self.inst, "state")
        self.assertEqual([p["title"] for p in state["pages"]], ["Plans"])
        status, got, _ = self.d.app_ask("notes", self.inst, "POST", "ops", {"by": "p-one", "ops": [
            {"op": "page.set", "page": state["pages"][0]["id"], "title": "Plans, renamed"}]})
        self.assertEqual((status, got), (200, {"version": 2}))
        told = panel.item(told_to)                        # told after the agent's, never before
        self.assertEqual((told["version"], told["by"]), (2, "p-one"))

    def test_a_shared_notebook_updates_open_panels_and_survives_a_new_instance(self):
        other = self.d.open("notes", "other")
        panels = [Panel(self.d, "notes", instance) for instance in (self.inst, other)]
        for panel in panels:
            self.addCleanup(panel.close)
        streams = [panel.call("ui.on_message")["stream"] for panel in panels]

        status, _, _ = self.d.app_ask("notes", other, "POST", "ops", {"by": "other-panel", "ops": [
            {"op": "page.new", "page": {"id": "shared1", "title": "Shared plans"}}]})
        self.assertEqual(status, 200)
        for panel, stream in zip(panels, streams):
            self.assertEqual(panel.item(stream)["ops"][0]["page"]["id"], "shared1")
        result = self.d.post("/api/apps/call", {"app": "notes", "gatherer": "g", "instance": self.inst.id,
                                                "tool": "read", "args": {}})
        self.assertFalse(result["isError"], result)
        self.assertIn("Shared plans", result["content"][0]["text"])

        self.d.post("/api/apps/close", {"gatherer": "other", "instance": other.id})
        replacement = self.d.open("notes", "other")
        self.assertNotEqual(replacement.id, other.id)
        self.assertEqual(self.d.app_get("notes", self.inst, "state"), self.d.app_get("notes", replacement, "state"))

    def test_a_picture_it_keeps_is_served_from_its_data_folder(self):
        status, kept, _ = self.d.app_ask("notes", self.inst, "POST", "image", png(5, 4),
                                         headers={"Content-Type": "image/png"})
        self.assertEqual((status, kept["w"], kept["h"]), (200, 5, 4))
        status, body, headers = self.d.app_ask("notes", self.inst, "GET", f"file/{kept['file']}",
                                               headers={"Range": "bytes=0-7"})
        self.assertEqual((status, body), (206, b"\x89PNG\r\n\x1a\n"))
        self.assertIn("sandbox", headers.get("content-security-policy", ""))
        self.assertTrue(os.path.isfile(os.path.join(self.d.data_folder("notes"), "files", kept["file"])))
        status, _, _ = self.d.app_ask("notes", self.inst, "GET", "file/../g.json")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
