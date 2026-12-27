"""Load pinned, locally held opening evidence without changing the game."""

import hashlib
import json
import re
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image


def read_frames(manifest: Path, only=None, *, header=False):
    """Resolve only local files under the manifest and record any game crop."""
    root = manifest.resolve().parent
    entries = json.loads(manifest.read_text("utf-8"))
    if isinstance(entries, dict):
        entries = entries.get("frames")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Expected a non-empty array of frame checks")
    seen = set()
    for entry in entries:
        key = entry["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,79}", key) or key in seen:
            raise ValueError(f"Duplicate or invalid frame id {key}")
        seen.add(key)
        if only is not None and key not in only:
            continue
        relative = Path(entry["file"])
        path = (root / relative).resolve()
        if relative.anchor or not path.is_relative_to(root):
            raise ValueError(f"{key} is not a local frame")
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"Frame checksum mismatch for {key}")
        with Image.open(BytesIO(raw)) as image:
            size = image.size
            if header and ("header_crop" not in entry or entry.get("bottom_clipped")):
                raise ValueError(f"Expected a separate, unclipped header view for {key}")
            crop = entry["header_crop"] if header else entry.get("crop", [0, 0, *size])
            x, y, right, bottom = crop
            if (
                not all(type(v) is int for v in crop)
                or not 0 <= x < right <= size[0]
                or not 0 <= y < bottom <= size[1]
                or abs((right - x) / (bottom - y) - 9 / 16) > 0.025
            ):
                raise ValueError(f"Invalid game crop for {key}")
            frame = image.crop(crop).convert("RGB")
        clipped = entry.get("bottom_clipped", False)
        if not isinstance(clipped, bool):
            raise ValueError(f"Invalid clip marker for {key}")
        resized = frame.size not in ((720, 1279), (720, 1280))
        if clipped:
            # Keep the scale of an otherwise full-width recording if its
            # last few lines are outside the player. Never extend the artwork.
            height = round(720 * frame.height / frame.width)
            if not 1230 <= height < 1279:
                raise ValueError(f"Invalid bottom clipping for {key}")
            frame = frame.resize((720, height), Image.Resampling.LANCZOS)
        elif resized:
            # Retain a separate record of scaled video frames. They never
            # count as native device captures in the replay report.
            frame = frame.resize((720, 1280), Image.Resampling.LANCZOS)
        info = {"sha256": digest, "original": list(size), "crop": crop, "resized": resized}
        pixels = np.asarray(frame)[:, :, ::-1].copy()
        if clipped:
            info["missing_bottom_px"] = 1280 - height
            pixels = np.pad(pixels, ((0, 1280 - height), (0, 0), (0, 0)))
        yield key, pixels, entry, info


def check_frames(manifest, context, opening):
    """Exercise the same predicates shipped by source or a portable package."""
    results = {}
    for key, image, entry, info in read_frames(manifest):
        # Coordinates are of the pending action, not extra hints to the OCR.
        # Check all three alternatives to catch neighbour falsely confirming.
        checks = {
            "supply": opening.selected_opening(context, image, 1, (302, 1060, 116, 30)),
            "lessons": [
                attr
                for attr, x in (("Vo", 173), ("Da", 360), ("Vi", 547))
                if opening.selected_opening(context, image, 2, (x - 75, 950, 150, 164), attr)
            ],
            "result": opening.gain_overlay(context, image, entry.get("dance_before")),
            "advance_result": bool(opening.result_box(context, image)),
            "receipt": opening.items.acquired(context, image),
            "retire_menu": bool(opening.retire_menu(context, image)),
            "retire_confirm": bool(opening.retire_confirm(context, image)),
        }
        screen = opening.schedule_screen(context, image)
        checks["schedule"] = [screen.day, screen.sp, screen.dance] if screen else None
        if "await_day" in entry:
            dialogue = opening.event_dialogue(context, image, entry["await_day"])
            checks["dialogue"] = dialogue[0] if dialogue else None
        expected = entry["expect"]
        if checks != expected:
            delta = {
                k: (expected.get(k), checks.get(k))
                for k in expected.keys() | checks.keys()
                if k not in checks or k not in expected or checks[k] != expected[k]
            }
            raise AssertionError(f"{key} expected vs observed {delta}")
        results[key] = {**info, "observed": checks}
    return results


def supply_evidence(manifest, context, opening):
    """Check a real first-day receipt and the next day's course options.

    A tall recording has separate header and content crops of the *same*
    original. Never paste them into an artificial PC screen or use the
    phone's coordinates for the controller.
    """
    data = json.loads(manifest.read_text("utf-8"))
    if not isinstance(data, dict) or "supply_receipt" not in data:
        return None
    trace = data["supply_receipt"]
    if not isinstance(trace, dict) or set(trace) != {"receipt", "lessons"}:
        raise ValueError("Expected receipt and lesson frame pairs")
    pairs = [trace["receipt"], trace["lessons"]]
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(name, str) for name in pair):
            raise ValueError("Expected two frame IDs per observation")
    keys = pairs[0] + pairs[1]
    ids = set(keys)
    frames = {k: (img, meta) for k, img, _, meta in read_frames(manifest, ids)}
    if len(ids) != 4 or frames.keys() != ids or len({meta["sha256"] for _, meta in frames.values()}) != 4:
        raise ValueError("Use four distinct, pinned supply and lesson frames")
    headers = {k: (img, meta) for k, img, _, meta in read_frames(manifest, ids, header=True)}
    observations = {}
    for day, pair in enumerate(pairs, 1):
        for key in pair:
            content, info = frames[key]
            top, header = headers[key]
            if info["sha256"] != header["sha256"] or header["crop"][::2] != info["crop"][::2]:
                raise ValueError(f"Inconsistent header and content views for {key}")
            progress = opening.read_progress(context, top)
            stamp = opening.lesson_stamp(context, top)
            if not progress or progress.exam != 1 or progress.day != day or not stamp:
                raise AssertionError(f"{key} missing day {day} or HP / points")
            result = {"day": day, "stamp": list(stamp)}
            if day == 1:
                if not opening.items.acquired(context, content):
                    raise AssertionError(f"{key} is not a receipt for {opening.items.TARGET}")
                result["receipt"] = opening.items.TARGET
            else:
                rows = opening.hif.read_hif_events(context, content, "レッスン")
                courses = {row[0]: opening.lesson_sp(context, content, rows, row[1]) for row in rows}
                if (
                    len(rows) != 3
                    or set(courses) != {"Vo", "Da", "Vi"}
                    or None in courses.values()
                    or courses["Da"] is not True
                ):
                    raise AssertionError(f"{key} does not confirm Da SP: {courses}")
                result["courses"] = courses
            observations[key] = {**result, "header_crop": header["crop"]}
        if observations[pair[0]] != observations[pair[1]]:
            raise AssertionError(f"Unstable supply evidence for day {day}")
    return observations, [frames[k][0] for k in pairs[0]]


def normal_lesson(manifest, context, opening):
    """Supply a real day-2 normal Da screen for the offline retry control."""
    data = json.loads(manifest.read_text("utf-8"))
    if not isinstance(data, dict) or "normal_da" not in data:
        return None
    keys = data["normal_da"]
    if not isinstance(keys, list) or not keys or len(set(keys)) != len(keys):
        raise ValueError("Expected distinct normal Da frame IDs")
    samples = {key: im for key, im, *_ in read_frames(manifest, set(keys))}
    if set(keys) != samples.keys():
        raise ValueError("Unknown normal Da frame ID")
    screens = [opening.schedule_screen(context, samples[key]) for key in keys]
    for screen in screens:
        if not screen or screen.day != 2 or screen.sp is not False or not opening.same_screen(screens[0], screen):
            raise AssertionError(f"Normal Da frames disagree: {screens}")
    return {key: samples[key] for key in keys}


def check_sequences(manifest, context, opening, controller):
    """Replay ordered, preselected Da clips on the offline controller only.

    A sequence starts *after* the first tap. It cannot prepare or retire a
    run. It uses the real reach loop, including the two-frame confirmation.
    """
    data = json.loads(manifest.read_text("utf-8"))
    sequences = data.get("da_sequences", []) if isinstance(data, dict) else []
    results = {}
    for trace in sequences:
        name, keys = trace["id"], trace["frames"]
        if not isinstance(keys, list) or not keys or len(keys) != len(set(keys)) or name in results:
            raise ValueError(f"Invalid sequence {name}")
        required = set(keys) | {trace["entry"]}
        images = {key: image for key, image, *_ in read_frames(manifest, required)}
        if required != images.keys():
            raise ValueError(f"Missing frames for {name}")
        trial = opening.Opening(context)
        trial.selection = trial.entered = opening.Screen(2, tuple(trace["box"]), True, trace["dance_before"])
        trial.entry_stamp = opening.lesson_stamp(context, images[trace["entry"]])
        if not trial.entry_stamp or opening.dance_score(context, images[trace["entry"]]) != trace["dance_before"]:
            raise ValueError(f"Could not verify lesson start for {name}")
        frame = trial.frame
        position = 0
        gain_at = None
        taps = []

        class EndOfClip(Exception):
            pass

        def record():
            nonlocal gain_at
            if trial.gain_seen and gain_at is None:
                gain_at = keys[position - 1]

        def next_frame():
            nonlocal position
            record()
            if position == len(keys):
                raise EndOfClip
            controller.frame = images[keys[position]]
            position += 1
            return frame()

        trial.frame = next_frame
        old_frame, old_hook = controller.frame, controller.hook
        start = len(controller.clicks)
        controller.hook = lambda x, y: taps.append([keys[position - 1], x, y])
        try:
            screen = trial.reach(3)
            end = [screen.day, screen.sp, screen.dance] if screen else "receipt"
        except EndOfClip:
            end = "clip_end"
        except opening.UndatedReceipt:
            end = "unconfirmed_date"
        finally:
            controller.frame, controller.hook = old_frame, old_hook
            del controller.clicks[start:]
        record()
        actual = {"end": end, "last": keys[position - 1], "taps": taps, "gain_at": gain_at, "obtained": trial.obtained}
        if actual != trace["expect"]:
            raise AssertionError(f"{name} expected {trace['expect']}, got {actual}")
        results[name] = actual
    return results
