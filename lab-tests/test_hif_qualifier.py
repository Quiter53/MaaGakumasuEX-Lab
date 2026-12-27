"""Offline qualifier simulator invariants. Uses the selected product policy."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import hif_qualifier as sim

SOURCE = Path(os.environ.get("HIF_SOURCE", ROOT / "source"))


def scenario(name):
    return json.loads((ROOT / "fixtures/hif-qualifier" / (name + ".json")).read_text("utf-8"))


class QualifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = sim.load_policy(SOURCE)
        (ROOT / "outputs/test-tmp").mkdir(exist_ok=True, parents=True)

    def trial(self, route, seed=0, name=None, career="好印象", **settings):
        if name:
            config = scenario(name)
            career = config["career"]
            settings = dict(config["setup"], **settings)
        return sim.Trial(self.policy, sim.checked_setup(self.policy, career, settings), career, route, seed)

    def test_last_supply_provides_a_source_when_the_exams_took_all_remaining_basics(self):
        # Fix the day-16 hand explicitly. Earlier outing decisions no longer
        # leave this seed without donors on all versions of the calendar.
        trial = self.trial(
            "ss",
            84761,
            career="全力",
            initial=["あふれ出る想い+", "輝け！+", "積み重ね+"],
            refresh=1,
            offers={
                "16.supply.0": ["カウントダウン", "羽ばたけ！", "はじけるパッション+"],
                "16.supply.1": ["ジャストアピール+"],
                "17.change.0": ["全身全霊"],
            },
        )
        trial.events, trial.day = [], 16
        self.assertFalse(trial.discards(True))
        action = trial.plan.activity(16, trial.hp, needs=self.policy.Needs(patch=3, stars=540))
        self.assertEqual(action, "supply")
        trial.act(action)
        self.assertEqual(trial.refresh, 0)
        self.assertEqual(trial.events[0]["action"], "重抽")
        picked = trial.events[-1]["take"]
        trial.day = 17
        trial.act("class")
        self.assertFalse(trial.blocked)
        self.assertEqual(picked, trial.events[-1]["drop"])
        self.assertEqual("全身全霊+", trial.events[-1]["take"])
        self.assertFalse(self.trial("ss", 84761, career="全力").run()["stopped"])

    def test_all_careers_share_days_and_pre_filtered_choices(self):
        for career in self.policy.PLANS:
            for seed in (0, 1, 9):
                opening = None
                for route in self.policy.ROUTES:
                    with self.subTest(career=career, seed=seed, route=route):
                        trial = self.trial(route, seed, career=career)
                        row = trial.run()
                        self.assertFalse(row["stopped"], row["stopped"])
                        self.assertEqual(len(row["days"]), 20)
                        first = row["days"][0]
                        self.assertEqual(first["activity"], "支给")
                        opening = opening or first["events"][0]["offers"]
                        self.assertEqual(first["events"][0]["offers"], opening)
                        m = row["measures"]
                        self.assertEqual(m["repeat"] + m["once"], len(row["deck"]))
                        self.assertEqual(m["noncore_repeat"], len(row["noncore"]))
                        self.assertEqual(m["new_goals"], len(row["new_goals"]))
                        self.assertEqual(m["goal_hits"] + len(row["missing"]), m["goals"])
                        self.assertLessEqual(m["patch_stars"], 200)
                        self.assertTrue(
                            all(min(d["hp"], d["points"], d["refresh"], d["remove"]) >= 0 for d in row["days"])
                        )
                        self.assertEqual([d["day"] for d in row["days"] if d["activity"] == "选拔考试"], [7, 13, 20])
                        self.assertEqual(
                            m["deletes"], sum(e["action"] == "删除" for d in row["days"] for e in d["events"])
                        )

    def test_late_classes_keep_donors_and_emergency_redraws(self):
        for career, route, seed in [
            ("好调", "side", 121),
            ("集中", "side", 127),
            ("干劲", "side", 283),
            ("集中", "main", 85344),
            ("全力", "side", 195),
        ]:
            with self.subTest(route=route, career=career, seed=seed):
                row = self.trial(route, seed, career=career).run()
                self.assertFalse(row["stopped"], row["stopped"])
                self.assertEqual(row["days"][-1]["day"], 20)

    def test_national_carry_is_not_counted_as_earned(self):
        for route in self.policy.ROUTES:
            row = self.trial(route, name="national").run()
            self.assertEqual(row["days"][0]["events"][0]["take"], "国民的アイドル+")
            self.assertEqual(row["days"][2]["events"][-1]["take"], "存在感")
            self.assertEqual(row["initial_goals"], ["脚光"])
            self.assertCountEqual(row["new_goals"], ["国民的アイドル", "存在感"])
            self.assertEqual(row["measures"]["national_pair"], 1)

    def test_replayed_rewards_differ_by_mode(self):
        for route in self.policy.ROUTES:
            result = self.trial(route, name="reward-preview").run()
            chosen = result["days"][0]["events"][0]
            self.assertEqual(chosen["key"], "1.supply.0")
            self.assertEqual(chosen["take"], "止められない想い" if route == "score" else "ふれあい+")

    def test_switches_and_customization_apply_only_to_matching_cards(self):
        trial = self.trial("score", career="全力", initial=["輝け！+", "輝け！", "積み重ね"], repeatable=["輝け！"])
        self.assertFalse(trial.deck[0].once)
        self.assertTrue(trial.deck[1].once)
        self.assertTrue(trial.parse("輝け！+").once)
        self.assertIn(self.policy.key("羽ばたけ！"), trial.pool)
        self.assertNotIn(self.policy.key("翔び立て！"), trial.pool)

    def test_exchange_inherits_from_donor_without_gain(self):
        trial = self.trial("side", name="missing-donor", initial=["愛嬌+", "静かな意志"])
        trial.day = 3
        trial.events = []
        trial.change()
        self.assertFalse(trial.blocked)
        self.assertEqual(trial.events[-1]["take"], "存在感+")
        self.assertEqual(trial.events[-1]["drop"], "愛嬌+")
        self.assertEqual((len(trial.deck), trial.gains), (2, 0))

    def test_mismatched_versions_stop_without_inventing_a_card(self):
        side = self.trial("side", name="missing-donor").run()
        self.assertIn("强化版本", side["stopped"])
        self.assertEqual(len(side["days"]), 3)
        self.assertNotIn("存在感+", side["deck"])

    def test_partial_runs_are_reported_and_excluded_from_paired_means(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "outputs/test-tmp") as temp:
            output = Path(temp)
            result = sim.simulate(SOURCE, "all", "all", 3, 0, scenario("missing-donor"), output)
            self.assertEqual(result["summary"]["集中"]["score"]["completed"], 3)
            self.assertEqual(result["summary"]["集中"]["side"]["completed"], 0)
            for s in result["summary"]["集中"].values():
                self.assertEqual(s["paired"]["metrics"], {})
                self.assertEqual(s["paired"]["courses"]["completed"], 0)
            self.assertEqual(result["summary"]["集中"]["score"]["courses"]["completed"], 3)
            self.assertEqual(result["summary"]["集中"]["side"]["courses"]["completed"], 0)
            self.assertEqual(len((output / "decks.jsonl").read_text("utf-8").splitlines()), 12)
            page = (output / "index.html").read_text("utf-8")
            self.assertNotIn("/*DATA*/null", page)
            self.assertIn(result["catalogSHA256"], page)
            self.assertIn("没有符合目标强化版本", page)

    def test_report_lookup_indexes_real_utf8_bytes_for_every_seed_and_role(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "outputs/test-tmp") as temp:
            output = Path(temp)
            result = sim.simulate(SOURCE, "all", "all", 14, -3, {}, output)
            page = (output / "index.html").read_text(encoding="utf-8")
            data = json.loads(page.split("const data=", 1)[1].split(";\nconst byId=", 1)[0])
            self.assertEqual(len(data["examples"]), 12 * 6 * 4)
            self.assertNotIn(10, data["sample_seeds"])
            payload = (output / "decks.jsonl").read_bytes()
            offset = 0
            for role, blocks in data["blocks"].items():
                self.assertEqual(len(blocks), result["runs"])
                for seed, (start, end, digest) in enumerate(blocks, result["seed"]):
                    self.assertEqual(start, offset)
                    block = payload[start:end]
                    self.assertEqual(hashlib.sha256(block).hexdigest(), digest)
                    samples = [json.loads(line) for line in block.splitlines()]
                    self.assertEqual([s["route"] for s in samples], list(result["routes"]))
                    self.assertTrue(all(s["seed"] == seed and s["career"] == role for s in samples))
                    offset = end
            self.assertEqual(offset, len(payload))

    def test_determinism_and_stars(self):
        a = self.trial("side", 32).run()
        b = self.trial("side", 32).run()
        self.assertEqual(a, b)
        self.assertEqual(a["measures"]["deletes"], 4)
        capped = self.trial("side", start_gains=20, sp_days=[]).run()
        self.assertEqual(capped["measures"]["stars"], 275)
        self.assertTrue(all(e["action"] != "SP" for d in capped["days"] for e in d["events"]))

    def test_exam_projection_is_paired_before_awarding_post_exam_stats(self):
        sample = self.trial(
            "score",
            2,
            rates=[0, 0, 0],
            star_bonus=0,
            stat_initial=[100, 150, 170],
            sp_options={"2": ["Da"]},
            sub_colors={"2": ["Da", "Vi", "Vo"]},
            extra_stats={"7": [100, 0, 0]},
        ).run()
        self.assertEqual(len(sample["exams"]), 3)
        d2 = sample["days"][1]
        self.assertEqual(d2["stats"], (100, 210, 190))
        self.assertEqual(d2["events"][0]["review"]["selected"], "Da")
        q1, q2, q3 = sample["exams"]
        self.assertEqual(q2["gain"], (250, 86, 104))
        self.assertEqual([q["star_gain"] for q in sample["exams"]], [39, 108, 109])
        self.assertEqual(q1["stats"], sample["days"][5]["stats"])
        self.assertEqual(q1["stats"][0] + q1["gain"][0] + 100, sample["days"][6]["stats"][0])
        self.assertEqual(q3["stars"], sample["days"][18]["stars"])
        self.assertEqual(q3["stars"] + 109, sample["measures"]["total_stars"])
        self.assertEqual(sample["measures"]["gap"], sum(sum(q["missing"]) for q in sample["exams"]))
        self.assertEqual(sample["measures"]["all_circles"], int(sample["measures"]["gap"] == 0))
        self.assertEqual(sample["measures"]["fixed_circles"], int(sample["measures"]["fixed_gap"] == 0))

    def test_future_sp_and_additional_events_are_not_observed_early(self):
        a = self.trial("score", 11, sp_options={"18": ["Vo"]}, extra_stats={"18": [0, 0, 500]}).run()
        b = self.trial("score", 11, sp_options={"18": []}).run()
        self.assertEqual(a["days"][:17], b["days"][:17])
        self.assertNotEqual(a["exams"][-1]["stats"], b["exams"][-1]["stats"])

    def test_stratified_boards_are_shared_across_routes(self):
        groups = set()
        for n in range(36):
            a = self.trial("score", n, review_sweep=True).run()
            b = self.trial("ss", n, review_sweep=True).run()
            self.assertEqual(a["conditions"], b["conditions"])
            cfg = a["conditions"]
            groups.add((cfg["review"], tuple(cfg["order"]), sum(cfg["exam_scores"][0])))

            def choices(trial):
                return [e["review"]["choices"] for d in trial["days"] for e in d["events"] if "review" in e]

            self.assertEqual(choices(a), choices(b))
            self.assertEqual(len(choices(a)), 10)
        self.assertEqual(len(groups), 36)

    def test_both_types_and_training_overrides_run_without_an_assumed_score_floor(self):
        for mode in ("review", "sp"):
            sample = self.trial(
                "score",
                11,
                order=["Vi", "Vo", "Da"],
                review="peak",
                training="Da",
                course_priority=mode,
                exam_scores=[[6010, 0, 0], [51000, 0, 0], [0, 90000, 70000]],
                exam_rewards=[95, 355, 461],
                pending=2,
            ).run()
            self.assertEqual(sample["exams"][0]["line"], (208, 174, 312))
            self.assertEqual(sample["exams"][2]["line"], (691, 576, 1036))
            if mode == "sp":
                self.assertEqual(sample["measures"]["sp_skipped"], 0)

    def test_course_pair_matches_independent_trials_in_both_directions(self):
        role = "好印象"
        different = same = 0
        for seed in range(36):
            trials = {m: self.trial("side", seed, course_priority=m, review_sweep=True).run() for m in ("review", "sp")}
            for mode, other in (("review", "sp"), ("sp", "review")):
                setup = sim.checked_setup(self.policy, role, {"review_sweep": True, "course_priority": mode})
                pair = sim.run_pair(self.policy, setup, role, "side", seed)
                alternative = pair.pop("alternative")
                self.assertEqual(pair, trials[mode])
                self.assertEqual(alternative["course_priority"], other)
                self.assertEqual(alternative["measures"], trials[other]["measures"])
                self.assertEqual(alternative["deck"], trials[other]["deck"])
                self.assertEqual(alternative["missing"], [q["missing"] for q in trials[other]["exams"]])
                if alternative["changes"]:
                    different += 1
                else:
                    same += 1
        self.assertGreater(different, 0)
        self.assertGreater(same, 0)

    def test_course_pair_counts_exclude_single_sided_stops(self):
        full = self.trial("score").run()["measures"]
        ok = dict(full, all_circles=1)
        gap = dict(full, all_circles=0)
        rows = [
            {"stopped": "", "other_stop": "", "review": a, "sp": b}
            for a, b in ((ok, gap), (gap, ok), (ok, gap), (ok, ok), (gap, gap))
        ]
        rows.extend([dict(rows[0], other_stop="HP"), dict(rows[1], stopped="换牌")])
        result = sim.course_summary(rows)
        self.assertEqual((result["runs"], result["completed"]), (7, 5))
        self.assertEqual((result["review"]["exclusive"], result["sp"]["exclusive"]), (2, 1))
        self.assertEqual((result["review"]["all_circles"], result["sp"]["all_circles"]), (3, 2))

    def test_star_option_replans_without_looking_up_untriggered_supports(self):
        lean = self.trial("side", 12, review_sweep=True).run()
        more = self.trial("side", 12, **scenario("star-matrix")["setup"]).run()
        self.assertEqual(lean["conditions"], more["conditions"])
        self.assertEqual(lean["days"][:4], more["days"][:4])
        self.assertEqual(lean["days"][4]["activity"], "咨询")
        self.assertEqual(more["days"][4]["activity"], "外出")
        self.assertGreater(more["exams"][2]["stars"], lean["exams"][2]["stars"])
        self.assertGreater(more["measures"]["size"], lean["measures"]["size"])
        cfg = scenario("support-four")["setup"]
        supported = self.trial("side", 12, star_first=True, **cfg).run()
        future = self.trial(
            "side", 12, star_first=True, **dict(cfg, grants=dict(cfg["grants"], **{"15": ["おアツイ視線"]}))
        ).run()
        self.assertEqual(supported["days"][:14], future["days"][:14])
        self.assertNotEqual(supported["days"][14], future["days"][14])

    def test_invalid_input_never_silently_changes_the_experiment(self):
        for bad in [
            {"initial": []},
            {"points": True},
            {"helper": False},
            {"shop_delete": 0},
            {"star_first": "false"},
            {"exam_hp": [900, 20]},
            {"sp_days": [2, 2]},
            {"sp_days": [7]},
            {"delete_days": [8]},
            {"combo": "脚光"},
            {"black": ["未知牌"]},
            {"switches": ["ふれあい"]},
            {"offers": {"19.supply.0": ["ふれあい"]}},
            {"offers": {"1.supply.4": ["ふれあい"]}},
            {"offers": {"3.class.0": ["ふれあい+"]}},
            {"offers": {"5.plus.0": ["ふれあい"]}},
            {"targets": [{"name": "ふれあい"}, {"name": "ふれあい+"}]},
            {"targets": [{"name": "ふれあい", "upgrade": "never"}]},
            {"grants": {"9.class": ["ふれあい"]}},
            {"rates": [0, 0, 0.5]},
            {"order": ["Da", "Da", "Vi"]},
            {"training": "bad"},
            {"pending": True},
            {"sp_options": {"3": ["Da"]}},
            {"sp_options": {"4": ["Da", "Da"]}},
            {"sub_colors": {"4": ["Da", "Da", "Vi"]}},
            {"star_bonus": 501},
            {"exam_scores": [[1, 0, 0]] * 3},
            {"exam_rewards": [True, 440, 520]},
            {"extra_stats": {"3": [10, 20, -1]}},
            {"review_sweep": True, "order": ["Vo", "Da", "Vi"]},
            {"review_sweep": 1},
            {"career": "集中"},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.trial("score", **bad) if "career" not in bad else sim.checked_setup(self.policy, "好印象", bad)


if __name__ == "__main__":
    unittest.main()
