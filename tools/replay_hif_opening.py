"""Real MaaFramework HIF recognition and action regression. No device connection."""

import argparse
import hashlib
import json
import sys
import traceback
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from maa.controller import CustomController
from maa.custom_action import CustomAction
from maa.library import Library
from maa.resource import Resource
from maa.tasker import Tasker
from maa.toolkit import Toolkit
from PIL import Image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--opening-frames", type=Path)
    parser.add_argument("--home", type=Path)
    parser.add_argument("--evidence", type=Path, help="Local SHA-256-pinned opening frame manifest")
    args = parser.parse_args()
    if bool(args.opening_frames) != bool(args.home):
        parser.error("--opening-frames and --home must be provided together")
    if not __debug__:
        parser.error("This replay requires Python assertions")
    root = args.source.resolve()
    out = Path.cwd()
    tools = Path(__file__).resolve().parent
    if args.evidence:
        # The portable Windows interpreter uses an isolated ._pth file.
        # It does not add this script's directory to the module search path.
        sys.path.insert(0, str(tools))
    fixtures = tools.parent / "fixtures/hif-selection-route"
    manifest = json.loads((fixtures / "SHA256.json").read_text("utf-8"))
    Toolkit.init_option(str(out))
    evidence = {"framework": Library.version(), "inputs_sent": 0, "frames": {}, "checks": {}}
    resource = Resource()
    resource.use_cpu()
    # Import after initializing the native framework. AgentServer alone
    # loads an RPC client without local controller or resource support.
    from maa.agent.agent_server import AgentServer

    def register(custom):
        def decorator(name):
            def register_type(cls):
                assert custom(name, cls()), name
                return cls

            return register_type

        return decorator

    sys.path.insert(0, str(root / "agent"))
    with (
        patch.object(AgentServer, "custom_action", register(resource.register_custom_action)),
        patch.object(AgentServer, "custom_recognition", register(resource.register_custom_recognition)),
    ):
        from custom import hif, hif_review, hif_selection_route, owned_deck
        from custom.hif_build import save_exchange
        from custom.hif_deck import Plan, Target
        from custom.policy_reward import selected_detail
        from custom.produce import drink_opening as d
        from custom.produce.memory.modes import upgrade_badge
        from custom.produce.rewards import (
            ProduceHIFChangeAuto,
            ProduceHIFChangeSourceAuto,
        )
        from custom.removal import read_selected_card, selected_card_box_matches

    # A portable package ships the contents of assets/ at its root.
    assets = root if (root / "PORTABLE_BUILD.json").is_file() else root / "assets"
    assert resource.post_bundle(str(assets / "resource/base")).wait().succeeded

    def load(name, local=None):
        path = local or (fixtures / name)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        if local is None:
            assert manifest[name] == sha, name
        evidence["frames"][name] = sha
        with Image.open(path) as opened:
            image = opened.convert("RGB")
        if image.size == (724, 1327) and local is not None:
            image = image.crop((2, 45, 722, 1325))  # DMM window chrome only
        assert image.size in ((720, 1279), (720, 1280)), image.size
        return np.asarray(image)[:, :, ::-1].copy()

    daily = load("day2-lessons.png")

    class Offline(CustomController):
        def __init__(self):
            super().__init__()
            self.clicks = []
            self.frame = daily
            self.hook = None
            self.scroll = None
            self.capture = None

        def connect(self):
            return True

        def request_uuid(self):
            return "hif-lab-offline"

        def screencap(self):
            return (self.capture() if self.capture else self.frame).copy()

        def get_features(self):
            return 0

        def click(self, x, y):
            self.clicks.append([x, y])
            if self.hook:
                self.hook(x, y)
            return True

        def swipe(self, *args):
            return bool(self.scroll and self.scroll(*args))

    ctrl = Offline()
    assert ctrl.post_connection().wait().succeeded
    tasker = Tasker()
    assert tasker.bind(resource, ctrl)
    error = []
    checks = evidence["checks"]

    def details(c, row_name, prefix, expected, kind):
        reader = d.ProduceChooseRewardAuto()
        row = load(row_name + ".png")
        frames = [load(f"{prefix}{i}.png") for i in range(3)]
        candidates = reader._evaluate(
            c, row, verified_boxes=hif.read_hif_change(c, row) if kind == "change" else None, diagnostics=False
        )
        assert len(candidates) == 3, candidates

        def tap(x, y):
            index = next(i for i, v in enumerate(candidates) if inside(x, y, v["box"]))
            ctrl.frame = frames[index]

        ctrl.frame, ctrl.hook = row, tap
        ctrl.clicks.clear()
        signature = reader._scene_signature(row, candidates)
        for i, card in enumerate(candidates):
            detail = selected_detail(c, row, candidates, card, layout=kind)
            assert detail is not None and selected_card_box_matches(detail, card["box"])
            assert reader._reward_frames_stable(signature, reader._scene_signature(detail, candidates))
            roi = [100, 485 if kind == "reward" else 500, 470, 65]
            title = read_selected_card(c, detail, roi=roi)
            assert title and title["name_key"] == expected[i].rstrip("+"), (title, i)
            assert upgrade_badge(row, card["box"]) is expected[i].endswith("+")
            if kind == "change":
                assert ProduceHIFChangeAuto._target_verified(c, detail, card)
                assert not ProduceHIFChangeAuto._target_verified(c, detail, candidates[(i + 1) % 3])
        checks[kind] = {"titles": expected, "offline_clicks": ctrl.clicks.copy()}
        return row, frames, candidates

    def inside(x, y, box):
        a, b, w, h = box
        return a <= x < a + w and b <= y < b + h

    def receive(c, row, frames, candidates):
        deck = load("selection3-initial-deck.png")
        assert owned_deck.drawer_info(c, deck)

        def tap(x, y):
            if x > 500 and y > 1135:
                ctrl.frame = deck
            elif ctrl.frame is deck and 250 < x < 450 and y > 1120:
                ctrl.frame = row
            elif 700 < y < 1000:
                index = next(i for i, v in enumerate(candidates) if inside(x, y, v["box"]))
                ctrl.frame = frames[index]
            elif 1040 < y < 1120 and ctrl.frame is frames[1]:
                ctrl.frame = daily
            else:
                error.append(f"unexpected gift action {x}, {y}")

        ctrl.frame, ctrl.hook = row, tap
        ctrl.clicks.clear()
        # A deterministic goal exercises the real '+' detail, bag and selection
        # checks. Never depend on the operator's saved deck/preference files.
        plan = Plan("main", "好印象", (Target("ふれあい", "upgraded"),))
        with patch.object(d, "current_plan", return_value=plan):
            assert d.Opening(c).receive(row)
        assert ctrl.frame is daily and len(ctrl.clicks) >= 4
        checks["goal_receipt"] = {"goal": "ふれあい+", "offline_clicks": ctrl.clicks.copy()}
        ctrl.clicks.clear()
        ctrl.hook = None
        return tap, plan

    def exchange_sources(c):
        # These real main-round frames use the same exchange diagram.
        # Feed preselected cards directly to the submit guard. They do
        # not imply permission for the deck policy to remove gold cards.
        base = fixtures.parent / "hif-main-inventory"

        def read(name):
            path = base / (name + ".png")
            frame = load(path.name, path)
            assert evidence["frames"][path.name] == json.loads((base / "SHA256.json").read_text("utf-8"))[path.name]
            return frame

        later = read("exchange-no-selection-after")
        result = {}
        for idx in (136, 585, 713):
            ctrl.frame = read(f"exchange-source-{idx}")
            ctrl.clicks.clear()
            scanner = ProduceHIFChangeSourceAuto()
            scanner._interrupted = False
            scanner._hif_plan = Plan("side", "干劲", (Target("やる気は満点", "base" if idx == 136 else "upgraded"),))
            exact = read_selected_card(c, ctrl.frame, change=True)
            assert exact and hif.is_hif_change_source(c, ctrl.frame)
            detected = c.run_recognition("ProduceRecognitionCards", ctrl.frame)
            [chosen] = [b for b in scanner._boxes(detected.all_results) if selected_card_box_matches(ctrl.frame, b)]

            def submit(x, y):
                if 385 < x < 620 and 1120 < y < 1200:
                    ctrl.frame = later
                else:
                    error.append(f"unexpected exchange action {x}, {y}")

            ctrl.hook = submit
            expected = idx != 136
            for required in (not expected, expected):
                assert save_exchange(c, "やる気は満点", required)
                scanner._upgrade_intent = c.get_node_data("ProduceHIFChangeSourceFlag")["attach"]["hif_version"]
                actual = scanner._submit(c, dict(exact, box=chosen, detail_selected=True, delete_rank=0))
                assert actual == (required == expected)
                assert len(ctrl.clicks) == int(actual)
            result[str(idx)] = {"source": exact["name_key"], "upgraded": expected, "offline_clicks": ctrl.clicks.copy()}
            assert save_exchange(c)
            assert not c.get_node_data("ProduceHIFChangeSourceFlag")["attach"].get("hif_version")
        ctrl.clicks.clear()
        ctrl.frame = daily
        ctrl.hook = None
        checks["selected_exchange_guard"] = result

    def launch_graph(c):
        # Exercise actual Maa task traversal and task detail semantics, not
        # the unobserved idol-picker screenshots. No device actions allowed.
        paths = {}
        for skip, low in ((True, False), (False, False), (True, True)):
            ctx = c.clone()
            if skip:
                assert ctx.override_pipeline(
                    {"ProduceChooseDifficulty": {"next": ["ProduceLackAP", "ProduceChooseIdolNext"]}}
                )
            assert ctx.override_pipeline(d.setup_overrides(ctx)) and d.qualifier_task(ctx)
            names = (
                "ProduceStart",
                "ProduceMainPage",
                "ProduceChooseScenario",
                "ProduceChooseDifficulty",
                "ProduceLackAP",
                "ProduceChooseIdolNext",
                "ProduceChooseIdolFlag",
                "ProduceChooseIdolFirst",
                "ProduceChooseIdolFirstDecide",
                "ProduceChooseIdol",
                "ProduceChooseSupport",
                "ProduceChooseSupportNext",
                "ProduceChooseMemoryNext",
                "ProduceUseItem",
                "ProduceLauncher",
            )
            graph = {
                name: {
                    "action": "DoNothing",
                    "recognition": "DirectHit",
                    "pre_delay": 0,
                    "post_delay": 0,
                    "post_wait_freezes": 0,
                    "timeout": 900,
                }
                for name in names
            }
            graph["ProduceLackAP"]["enabled"] = low
            graph["ProduceChooseSupportCheckBox"] = {"enabled": False}
            assert ctx.override_pipeline(graph)
            result = ctx.run_task("ProduceStart")
            assert d.verify_launch(result) != low
            paths["no_ap" if low else "skip" if skip else "select"] = [n.name for n in result.nodes]
        assert not ctrl.clicks
        checks["direct_hit_preparation_paths"] = paths

    def review_choice(c):
        ctx = c.clone()
        assert ctx.override_pipeline(
            {
                "ProduceHIFSelectionStrategy": {"attach": {"mode": "score", "review": "auto"}},
                "ProduceChooseIdol": {
                    "recognition": {"param": {"custom_recognition_param": {"idol_name": "篠澤広", "song_name": "test"}}}
                },
                "ProduceChooseNIAEventFlag": {
                    "action": {"param": {"custom_action_param": {"first": "Vo", "second": "Da", "effect": "感性·集中"}}}
                },
                "ProduceChooseDifficulty": {"next": ["ProduceLackAP", "ProduceChooseIdolFlag"]},
            }
        )
        assert hif_review.read_order(daily) == ("Vo", "Da", "Vi")
        assert hif_review.review_board(ctx, hif_review.read_order(daily)).kind == "balanced"
        assert hif_review.stats(ctx, daily) == ((242, 391, 275), 3000)
        assert hif_review.read_rates(ctx, daily) == (549, 546, 230)
        assert hif_review.read_patch(ctx, daily) == 19 and hif_review.read_stars(ctx, daily) == 15
        tiles = hif.read_hif_events(ctx, daily, "レッスン")
        secondary = [hif_review.secondary(daily, row) for row in tiles]
        assert secondary == ["Da", "Vi", "Vo"]
        ctrl.frame = daily
        decisions = {}
        # On this real board both Da and Vi are SP. Vi has a Vo secondary
        # for the current shortfall. Explicit Da focus still wins a safe tie.
        for focus, column in (("auto", 2), ("Da", 1)):
            current = ctx.clone()
            assert current.override_pipeline({"ProduceHIFSelectionStrategy": {"attach": {"training": focus}}})
            ctrl.clicks.clear()
            assert hif_selection_route.schedule(current, daily)
            assert len(ctrl.clicks) == 1 and inside(*ctrl.clicks[0], tiles[column][1])
            assert hif_selection_route._state(current)["chosen_attribute"] == tiles[column][0]
            decisions[focus] = {"choice": tiles[column][0], "offline_clicks": ctrl.clicks.copy()}
        checks["review_choice"] = {
            "day": 2,
            "stats": [242, 391, 275],
            "patch": 19,
            "secondary": secondary,
            "focus": decisions,
        }
        ctrl.clicks.clear()
        for name in ("selection3-day1-reward.png", "qualifier-home-confirm.png", "class-motivation-preview.png"):
            image = load(name)
            assert not hif_review.read_patch(ctx, image)
            assert not hif_selection_route.ProduceHIFSelectionSchedule().analyze(ctx, SimpleNamespace(image=image))
        assert not ctrl.clicks

    def opening(c, gift_row, gift_tap, goal, receipts):
        rows = hif.read_hif_events(c, daily, "レッスン")
        sp = [d.lesson_sp(c, daily, rows, box) for _, box, *_ in rows]
        assert sp == [False, True, True]
        lesson = d.schedule_screen(c, daily)
        assert lesson and lesson.sp and lesson.dance == 391
        o = d.Opening(c)
        o.launched = o.supplied = True
        try:
            o.retire(lesson, "normal")
        except d.OpeningStop:
            pass
        else:
            raise AssertionError("SP lesson allowed normal-course retirement")
        assert not ctrl.clicks
        checks["blue_sp"] = {"courses": sp, "dance": lesson.dance, "retire_clicks": 0}
        panels = []
        for name in (
            "selection3-exam2-pitems",
            "selection3-exam2-pitems-bottom",
            "selection3-exam3-pitems",
            "selection3-exam3-pitems-final",
        ):
            image = load(name + ".png")
            page = d.items.page(c, image)
            panels.append(page)
            assert page and d.items.classify([page]) == d.items.ItemState.UNKNOWN, (name, page)
        assert d.items.classify(panels[:2]) == d.items.ItemState.MISSING
        assert d.items.classify(panels[2:]) == d.items.ItemState.UNKNOWN
        checks["partial_item_pages"] = 4
        # Real drawer pages from exam 2 with exact title overlap. They are
        # deliberately unrelated to day 2, and never authorize a retirement.
        deck = load("selection3-initial-deck.png")
        top = load("selection3-exam2-pitems.png")
        bottom = load("selection3-exam2-pitems-bottom.png")
        swipes = []

        def bag_tap(x, y):
            if ctrl.frame is daily and 520 < x < 600 and y > 1160:
                ctrl.frame = deck
            elif ctrl.frame is deck and 410 < x < 620 and 1005 < y < 1090:
                ctrl.frame = top
            elif (ctrl.frame is bottom or ctrl.frame is top) and 230 < x < 480 and y > 1120:
                ctrl.frame = daily
            else:
                error.append(f"unexpected inventory action {x}, {y}")

        def swipe(x, y, end_x, end_y, duration):
            if (ctrl.frame is top or ctrl.frame is bottom) and x == end_x == 600 and y > end_y:
                swipes.append([x, y, end_x, end_y, duration])
                ctrl.frame = bottom
                return True
            return False

        ctrl.hook, ctrl.scroll = bag_tap, swipe
        assert o.inventory(lesson) == d.items.ItemState.MISSING
        assert ctrl.frame is daily and len(swipes) == 2 and len(ctrl.clicks) == 3
        checks["unrelated_inventory"] = {"offline_clicks": ctrl.clicks.copy(), "offline_swipes": swipes}
        # Repeat with an actual visible title as a positive control. Do not
        # report this as a real acquisition of the requested P item.
        with patch.object(d.items, "TARGET", "みちなるシグナル"):
            assert d.items.classify([d.items.page(c, top)]) == d.items.ItemState.FOUND
            assert d.items.classify([d.items.page(c, bottom)]) == d.items.ItemState.UNKNOWN
        checks["positive_control"] = "みちなるシグナル"
        ctrl.hook = ctrl.scroll = None
        ctrl.clicks.clear()
        for image in (
            daily,
            load("selection3-day1-reward.png"),
            load("qualifier-home-confirm.png"),
            load("class-motivation-preview.png"),
        ):
            assert not d.retire_menu(c, image) and not d.retire_confirm(c, image)
            assert not d.items.acquired(c, image) and not d.advance(c, image, 3) and not d.gain_overlay(c, image)
        checks["non_targets"] = 4
        preview = load("class-motivation-preview.png")
        stage, options = hif.read_hif_choices(c, preview)
        assert stage == "option" and len(options) == 3
        for day, hp, expected in ((3, 42, 2), (6, 13, 0), (10, 12, 2), (17, 13, 0)):
            ctx = c.clone()
            plan = Plan("side", "好印象")
            hif_selection_route._save_state(
                ctx, {"day": day, "action": "class", "trouble_class": plan.trouble_class(day, hp)}
            )
            handler = hif_selection_route.lesson_handler(None, day, "class")
            with patch.object(hif_selection_route, "current_plan", return_value=plan):
                assert handler._lesson_option(ctx, preview, options, 1) == options[expected]
                if expected == 2:
                    assert handler._lesson_option(ctx, daily, options, 1) is None
        checks["class_badge_and_hp"] = 4
        if not args.home:
            return
        home = load("home.png", args.home)
        first, menu, confirm = (
            load(name, args.opening_frames / name) for name in ("first.png", "menu.png", "retire.png")
        )
        screen = d.schedule_screen(c, first)
        assert hif_review.stats(c, first) == ((230, 352, 235), 3000)
        assert hif_review.read_order(first) == ("Vo", "Da", "Vi")
        assert hif_review.read_rates(c, first) == (469, 546, 361)
        assert hif_review.read_patch(c, first) == 20
        for overlay in (menu, confirm):
            assert not hif_review.stats(c, overlay) and not hif_review.read_patch(c, overlay)
            assert not hif_selection_route.ProduceHIFSelectionSchedule().analyze(c, SimpleNamespace(image=overlay))
        assert screen and screen.day == 1 and inside(360, 1078, screen.box), screen
        ctrl.frame = first
        assert hif_selection_route.schedule(c, first)
        assert len(ctrl.clicks) == 1 and inside(*ctrl.clicks[0], screen.box)
        checks["day1_supply"] = ctrl.clicks.copy()
        ctrl.clicks.clear()
        ctrl.frame = daily
        assert d.retire_menu(c, menu) and d.retire_confirm(c, confirm)
        for image in (first, home):
            assert not d.retire_menu(c, image) and not d.retire_confirm(c, image)
            assert not d.items.acquired(c, image)

        normal = None
        if args.evidence:
            from hif_opening_evidence import normal_lesson

            normal = normal_lesson(args.evidence, c, d)
        normal_frame = next(iter(normal.values())) if normal else daily
        ctrl.frame = normal_frame

        def tap(x, y):
            if ctrl.frame is normal_frame and x > 610 and y > 1150:
                ctrl.frame = menu
            elif ctrl.frame is menu and 396 <= x <= 530 and 1080 <= y <= 1135:
                ctrl.frame = confirm
            elif ctrl.frame is confirm and 390 <= x <= 615 and 1130 <= y <= 1185:
                ctrl.frame = home
            else:
                error.append(f"unexpected menu action {x}, {y}")

        ctrl.hook = tap
        # Without local normal-Da evidence only verify the menu chain,
        # explicitly marking the use of the ordinary Vo tile as a control.
        with nullcontext() if normal else patch.object(d, "lesson_sp", return_value=sp[0]):
            ordinary = d.schedule_screen(c, normal_frame)
            assert ordinary and ordinary.day == 2 and ordinary.sp is False
            if not normal:
                assert ordinary == replace(lesson, sp=False)
            o.retire(ordinary, "normal")
            assert ctrl.frame is home and len(ctrl.clicks) == 3 and not o.launched
        checks["menu_chain"] = {
            "course_substitution": None if normal else "Vo -6",
            "normal_da": list(normal or {}),
            "supply": screen.box,
            "offline_clicks": ctrl.clicks.copy(),
        }

        # Exercise the product's entire retry boundary on original screens.
        # Both attempts must start at the verified home. Retain the named
        # item control for the second attempt, independently of Da evidence.
        starts = []
        normal_reads = []
        real_sp = d.lesson_sp
        ctrl.clicks.clear()

        def capture():
            if normal and ctrl.frame is normal_frame and len(starts) == 1:
                # Use separate captures for the first read, confirmation
                # and two fresh checks before the destructive menu action.
                keys = list(normal)
                index = round((len(keys) - 1) * min(len(normal_reads), 3) / 3)
                key = keys[index]
                normal_reads.append(key)
                return normal[key]
            return ctrl.frame

        def launch(run):
            assert ctrl.frame is home
            run.stable(run.idle, "offline home")
            starts.append(len(ctrl.clicks))
            run.launched = True
            ctrl.frame = first

        def course(*args):
            return sp[0] if len(starts) == 1 else real_sp(*args)

        def retry_tap(x, y):
            if ctrl.frame is first and inside(x, y, screen.box):
                ctrl.frame = gift_row
            elif ctrl.frame is menu or ctrl.frame is confirm or (ctrl.frame is normal_frame and len(starts) == 1):
                tap(x, y)
            elif ctrl.frame is daily or ctrl.frame is top or ctrl.frame is bottom or ctrl.frame is deck:
                bag_tap(x, y)
            else:
                gift_tap(x, y)
                if ctrl.frame is daily and len(starts) == 1:
                    ctrl.frame = normal_frame

        ctrl.hook, ctrl.scroll, ctrl.capture = retry_tap, swipe, capture
        with (
            patch.object(d.Opening, "prepare", launch),
            nullcontext() if normal else patch.object(d, "lesson_sp", course),
            patch.object(d.items, "TARGET", "みちなるシグナル"),
            patch.object(d, "current_plan", return_value=goal),
        ):
            assert d.ProduceDrinkOpening().run(c, SimpleNamespace(custom_action_param={"attempts": 3}))
        assert ctrl.frame is daily and len(starts) == 2
        if normal:
            assert len(normal_reads) >= 4 and len(set(normal_reads)) == min(4, len(normal))
        prefix = checks["day1_supply"] + checks["goal_receipt"]["offline_clicks"]
        assert ctrl.clicks[: starts[1]] == prefix + checks["menu_chain"]["offline_clicks"]
        assert ctrl.clicks[starts[1] :] == prefix + checks["unrelated_inventory"]["offline_clicks"]
        checks["retry_control"] = {
            "fresh_launch_substituted": True,
            "course_substitution": None if normal else "Vo -6 first attempt only",
            "normal_reads": normal_reads.copy(),
            "item_substitution": "みちなるシグナル",
            "starts": starts.copy(),
            "offline_clicks": ctrl.clicks.copy(),
        }

        if receipts is None or not normal:
            return
        # Both attempts see the same two genuine receipt crops, before
        # claiming the supply reward. Keep the PC schedules for all inputs.
        # A receipt alone may neither finish the first attempt (ordinary Da)
        # nor cause the second (Da SP) to enter the course or reopen the bag.
        ctrl.frame = home
        ctrl.clicks.clear()
        starts.clear()
        normal_reads.clear()
        shown = []

        def after_supply():
            if ctrl.frame is gift_row and len(shown) < 2 * len(starts):
                shown.append(len(starts))
                return receipts[(len(shown) - 1) % 2]
            return capture()

        ctrl.capture = after_supply
        with patch.object(d.Opening, "prepare", launch), patch.object(d, "current_plan", return_value=goal):
            assert d.ProduceDrinkOpening().run(c, SimpleNamespace(custom_action_param={"attempts": 2}))
        assert ctrl.frame is daily and len(starts) == 2 and shown == [1, 1, 2, 2]
        assert normal_reads == checks["retry_control"]["normal_reads"]
        assert ctrl.clicks[: starts[1]] == prefix + checks["menu_chain"]["offline_clicks"]
        assert ctrl.clicks[starts[1] :] == prefix
        checks["supply_retry"] = {
            "fresh_launch_substituted": True,
            "combined_sources": True,
            "target": d.items.TARGET,
            "receipt_attempts": shown,
            "normal_reads": normal_reads,
            "starts": starts,
            "offline_clicks": ctrl.clicks.copy(),
            "blue_sp_clicks_after_reward": 0,
        }

    class Probe(CustomAction):
        def run(self, context, argv):
            try:
                launch_graph(context)
                assert context.override_pipeline(d.setup_overrides(context))
                assert d.qualifier_task(context)
                with patch("time.sleep", lambda _: None):
                    details(
                        context,
                        "change-unselected",
                        "change-detail-",
                        ["ゆるふわおしゃべり", "イメトレ", "本番前夜"],
                        "change",
                    )
                    gift = details(
                        context,
                        "selection3-day1-reward",
                        "selection3-day1-reward-detail-",
                        ["やる気は満点", "ふれあい+", "止められない想い"],
                        "reward",
                    )
                    gift_tap, goal = receive(context, *gift)
                    exchange_sources(context)
                    review_choice(context)
                    receipts = None
                    if args.evidence:
                        from hif_opening_evidence import (
                            check_frames,
                            check_sequences,
                            supply_evidence,
                        )

                        clicks = ctrl.clicks.copy()
                        checks["extra_frames"] = check_frames(args.evidence, context, d)
                        checks["da_sequences"] = check_sequences(args.evidence, context, d, ctrl)
                        if early := supply_evidence(args.evidence, context, d):
                            checks["supply_evidence"], receipts = early
                        assert ctrl.clicks == clicks
                    opening(context, gift[0], gift_tap, goal, receipts)
                return True
            except BaseException:
                error.append(traceback.format_exc())
                return False

    assert resource.register_custom_action("Probe", Probe())
    assert resource.override_pipeline(
        {"Probe": {"action": "Custom", "custom_action": "Probe", "pre_delay": 0, "post_delay": 0}}
    )
    result = tasker.post_task("Probe").wait().get()
    assert result and result.status.succeeded and not error, "\n".join(error)
    (out / "actions.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print("PASS", evidence["framework"], *checks)


if __name__ == "__main__":
    main()
