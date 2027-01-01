"""Replay the real NIA outing recognizer and first action without a device."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image


def load_image(path, crop=None):
    with Image.open(path) as src:
        frame = src.convert("RGB")
        if crop is not None:
            x, y, right, bottom = crop
            if not 0 <= x < right <= src.width or not 0 <= y < bottom <= src.height:
                raise ValueError("Window crop exceeds the capture")
            if (right - x) * 16 != (bottom - y) * 9:
                raise ValueError("Expected a complete 9:16 game window")
            frame = frame.crop(crop).resize((720, 1280), Image.Resampling.BILINEAR)
        elif frame.size not in ((720, 1279), (720, 1280)):
            raise ValueError("A non-native capture needs an explicit window crop")
        return np.ascontiguousarray(np.asarray(frame)[:, :, ::-1])


def cases_from(path):
    folder = path.parent.resolve()
    for entry in json.loads(path.read_text("utf-8"))["cases"]:
        image = (folder / entry["image"]).resolve()
        if not image.is_relative_to(folder) or hashlib.sha256(image.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError("Outing feedback file or checksum differs")
        yield image, entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--fixtures", required=True, type=Path)
    parser.add_argument("--feedback", action="append", type=Path, default=[])
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    from maa.controller import CustomController
    from maa.custom_action import CustomAction
    from maa.library import Library
    from maa.resource import Resource
    from maa.tasker import Tasker
    from maa.toolkit import Toolkit

    args.output.parent.mkdir(exist_ok=True, parents=True)
    # Initialize the native client API before importing AgentServer decorators.
    if "5.13." not in Library.version():
        raise RuntimeError("Outing replay requires MaaFramework 5.13")
    Toolkit.init_option(str(args.output.parent))
    root = args.source.resolve()
    assets = root / "assets" if (root / "assets").is_dir() else root
    resource = Resource()
    resource.use_cpu()
    assert resource.post_bundle(str(assets / "resource/base")).wait().succeeded

    def register(kind):
        def named(name):
            def decorate(cls):
                assert getattr(resource, "register_custom_" + kind)(name, cls())
                return cls
            return decorate
        return named

    sys.path.insert(0, str(root / "agent"))
    with patch("maa.agent.agent_server.AgentServer.custom_action", register("action")), \
            patch("maa.agent.agent_server.AgentServer.custom_recognition", register("recognition")):
        from custom import outing
        from custom.reco.options_fallback import STRICT_MEMO

    plain = args.fixtures / "day5-outing.png"
    preview = args.fixtures / "day5-outing-selected.png"
    cases = [(plain, dict(rows=3, selected=None, next_y=696)), (preview, dict(rows=3, selected=1, next_y=797))]
    for path in args.feedback:
        cases.extend(cases_from(path))
    other = load_image(args.fixtures / "day5-drink-unselected.png")
    clicks = []
    records = []
    negatives = []

    class Replay(CustomController):
        frame = other

        def connect(self):
            return True

        def request_uuid(self):
            return "offline-outing"

        def get_features(self):
            return 0

        def screencap(self):
            return self.frame.copy()

        def click(self, x, y):
            clicks.append((x, y))
            # No screenshot of the next preview is assumed. A scene change
            # must interrupt the action before it can submit any option.
            self.frame = other
            return True

    controller = Replay()
    assert controller.post_connection().wait().succeeded

    class Check(CustomAction):
        def run(self, context, argv):
            for path, expected in cases:
                image = load_image(path, expected.get("crop"))
                controller.frame = image
                clicks.clear()
                boxes, _, selected = outing._read_page(context, image)
                assert len(boxes) == expected["rows"]
                assert (None if selected is None else selected + 1) == expected["selected"]
                assert context.run_task("ProduceRecognitionWorkOptions")
                assert len(clicks) == 1 and abs(clicks[0][0] - 360) <= 3 and abs(clicks[0][1] - expected["next_y"]) <= 6
                record = {"image": path.name, "window_crop": expected.get("crop"), "rows": len(boxes),
                          "selected": expected["selected"], "offline_click": clicks[0]}
                if hasattr(outing, "recovered_page"):
                    # Exercise the real fallback node in isolation. A strict hit would mask it.
                    controller.frame = image
                    clicks.clear()
                    with patch.object(STRICT_MEMO, "recognize", return_value=None), \
                            patch.object(outing, "read_panel", side_effect=AssertionError("main reader used by recovery")):
                        fresh, _, active = outing.recovered_page(context, image)
                        assert len(fresh) == expected["rows"] and active == selected
                        assert context.run_task("ProduceWorkOptionsFallback")
                        assert len(clicks) == 1 and abs(clicks[0][0] - 360) <= 3 and abs(clicks[0][1] - expected["next_y"]) <= 6
                        record["recovery_click"] = clicks[0]
                records.append(record)
            for name in ("day5-drink-unselected.png", "day2-lessons.png", "exam1-turn1.png", "change-unselected.png"):
                image = load_image(args.fixtures / name)
                assert outing._read_page(context, image) is None and outing.selected_outing_box(context, image) is None
                if hasattr(outing, "recovered_page"):
                    assert outing.recovered_page(context, image) is None
                negatives.append(name)
            return True

    assert resource.register_custom_action("CheckOutingResume", Check())
    assert resource.override_pipeline({"ProduceEntryFlag": {"next": ["ProduceEntryNIA"]},
                                       "ProduceRecognitionWorkOptions": {"timeout": 4000, "next": [], "on_error": []}})
    assert resource.override_pipeline({"ProduceWorkOptionsFallback": {"timeout": 4000, "next": [], "on_error": []}})
    tasker = Tasker()
    assert tasker.bind(resource, controller)
    result = tasker.post_task("CheckOutingResume", {"CheckOutingResume": {
        "recognition": "DirectHit", "action": "Custom", "custom_action": "CheckOutingResume"}}).wait()
    # Callback exceptions can be swallowed by the native boundary.
    assert result.succeeded and len(records) == len(cases) and len(negatives) == 4, (records, clicks, negatives)
    report = {"framework": Library.version(), "cases": records, "negatives": negatives, "live_inputs": 0}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    print(f"Outing replay passed: {len(records)} previews, {len(negatives)} unrelated pages, no device input")


if __name__ == "__main__":
    main()
