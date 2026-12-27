"""Private frame crops and digests must be explicit and reproducible."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from hif_opening_evidence import check_sequences, normal_lesson, read_frames


class OpeningEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.manifest = self.folder / "frames.json"
        frame = self.folder / "scene.png"
        Image.new("RGB", (724, 1327), (0, 20, 90)).save(frame)
        self.row = {
            "id": "test",
            "file": frame.name,
            "sha256": hashlib.sha256(frame.read_bytes()).hexdigest(),
            "crop": [2, 45, 722, 1325],
        }

    def read(self, entries):
        self.manifest.write_text(json.dumps(entries), "utf-8")
        return list(read_frames(self.manifest))

    def test_native_and_scaled_are_kept_separate(self):
        native, scaled = self.read([self.row, dict(self.row, id="smaller", crop=[2, 45, 362, 685])])
        self.assertFalse(native[-1]["resized"])
        self.assertTrue(scaled[-1]["resized"])
        for _, image, _, info in [native, scaled]:
            self.assertEqual(image.shape, (1280, 720, 3))
            self.assertEqual(image[0, 0].tolist(), [90, 20, 0])
            self.assertEqual(info["original"], [724, 1327])

    def test_rejects_moved_or_unpinned_inputs(self):
        for bad in [
            [self.row, self.row],
            [dict(self.row, file="../scene.png")],
            [dict(self.row, id="../scene")],
            [dict(self.row, sha256="0" * 64)],
            [dict(self.row, crop=[2, 45, 725, 1325])],
            [dict(self.row, crop=[12, 12, 524, 222])],
            [dict(self.row, bottom_clipped=True)],
            [dict(self.row, bottom_clipped="yes")],
            [],
        ]:
            with self.subTest(data=bad), self.assertRaises(ValueError):
                self.read(bad)

    def test_partial_recording_keeps_visible_scale_and_marks_lost_rows(self):
        frames = [dict(self.row, crop=[2, 45, 418, 760], bottom_clipped=True)]
        _, image, _, info = self.read({"frames": frames})[0]
        self.assertEqual(info["missing_bottom_px"], 42)
        self.assertEqual(image[1237, 360].tolist(), [90, 20, 0])
        self.assertFalse(image[1238:].any())

    def test_sequence_has_to_use_a_list_of_distinct_pinned_frames(self):
        for keys in ([], ["test", "test"], ["unknown"], "test"):
            clip = {"id": "clip", "entry": "test", "frames": keys}
            self.read({"frames": [self.row], "da_sequences": [clip]})
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                check_sequences(self.manifest, None, None, None)

    def test_normal_da_control_rejects_uncertainty_and_changed_screens(self):
        opening = Mock()
        frames = [self.row, dict(self.row, id="second")]
        self.read(frames)
        self.assertIsNone(normal_lesson(self.manifest, None, opening))
        for keys in ([], ["test", "test"], ["missing"], "test"):
            self.read({"frames": frames, "normal_da": keys})
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                normal_lesson(self.manifest, None, opening)
        self.read({"frames": frames, "normal_da": ["test", "second"]})
        normal = SimpleNamespace(day=2, sp=False, dance=349)
        opening.same_screen.side_effect = lambda left, right: left == right
        for second in (
            None,
            SimpleNamespace(day=2, sp=True),
            SimpleNamespace(day=2, sp=None),
            SimpleNamespace(day=3, sp=False),
            SimpleNamespace(day=2, sp=False, dance=355),
        ):
            opening.schedule_screen.side_effect = [normal, second]
            with self.subTest(second=second), self.assertRaises(AssertionError):
                normal_lesson(self.manifest, None, opening)
        opening.schedule_screen.side_effect = [normal, normal]
        images = normal_lesson(self.manifest, None, opening)
        self.assertEqual(list(images), ["test", "second"])
        self.assertEqual(images["second"].shape, (1280, 720, 3))
