"""Paired HIF stat projections. The product makes the actual course decision.

The control arm differs only in the choice of color. Both arms receive the
same offers and exogenous exam scores. Neither arm simulates playing a hand.
"""

import random
from itertools import permutations

DEFAULTS = {
    "review_sweep": False,
    "order": ["Vo", "Da", "Vi"],
    "review": "balanced",
    "training": "auto",
    "course_priority": "review",
    "stat_initial": [220, 300, 190],
    "rates": [420, 520, 320],
    "stat_cap": 3000,
    "star_bonus": 500,
    "pending": 0,
    "sp_options": {},
    "sub_colors": {},
    "extra_stats": {},
    "exam_scores": [[9000, 3000, 2000], [118914, 4605, 16626], [260000, 90000, 40000]],
    "exam_rewards": [None, None, None],
}


def validate(e, cfg, inputs):
    if type(cfg["review_sweep"]) is not bool:
        raise ValueError("review_sweep 必须为布尔值")
    if cfg["review_sweep"] and set(inputs).intersection(
        ("order", "review", "stat_initial", "stat_cap", "rates", "exam_scores", "exam_rewards", "sp_options", "sp_days")
    ):
        raise ValueError("审查压力场景与指定属性、SP、考试得分冲突")

    def vector(x, limit):
        return isinstance(x, list) and len(x) == 3 and all(type(v) is int and 0 <= v <= limit for v in x)

    if (
        not isinstance(cfg["order"], list)
        or any(not isinstance(c, str) for c in cfg["order"])
        or not isinstance(cfg["review"], str)
        or not isinstance(cfg["training"], str)
        or cfg["course_priority"] not in ("review", "sp")
    ):
        raise ValueError("审查与选课设置无效")
    board(e, cfg)
    for name, low, high in (("stat_cap", 1, 9998), ("star_bonus", 0, 500), ("pending", 0, 6)):
        if type(cfg[name]) is not int or not low <= cfg[name] <= high:
            raise ValueError(f"{name} 应在 {low} 至 {high} 之间")
    if not vector(cfg["stat_initial"], cfg["stat_cap"]) or not vector(cfg["rates"], 2000):
        raise ValueError("初始属性或加成无效，请按 Vo、Da、Vi 输入")
    for name in ("exam_scores", "exam_rewards"):
        if not isinstance(cfg[name], list) or len(cfg[name]) != 3:
            raise ValueError(f"{name} 需填写三场考试")
    for index, scores in enumerate(cfg["exam_scores"]):
        if not vector(scores, 10**9):
            raise ValueError("每场考试需提供三色得分")
        e.exam_gains(index, scores, cfg["rates"], cfg["exam_rewards"][index])
    for name in ("sp_options", "sub_colors", "extra_stats"):
        if not isinstance(cfg[name], dict):
            raise ValueError(f"{name} 需使用按天索引的对象")
        days = range(1, 21) if name == "extra_stats" else e.COURSES
        for day, values in cfg[name].items():
            if day not in {str(d) for d in days} or not isinstance(values, list):
                raise ValueError(f"{name} 日期或内容错误")
            if name == "extra_stats":
                if not vector(values, cfg["stat_cap"]):
                    raise ValueError("额外事件属性无效")
            elif name == "sp_options":
                if any(c not in e.COLORS for c in values) or len(values) != len(set(values)):
                    raise ValueError("SP 颜色有误或重复")
            elif len(values) != 3 or any(same == c or c not in e.COLORS for same, c in zip(e.COLORS, values)):
                raise ValueError("每门课的副属性必须与主属性不同")


def board(e, cfg):
    return e.Board(tuple(cfg["order"]), cfg["review"], cfg["training"], cfg["course_priority"] == "sp")


def conditions(e, cfg, seed):
    """36 stratified cases per block. No dependence on route or decisions."""
    if not cfg["review_sweep"]:
        return cfg
    rng = random.Random(f"hif-review-v1/{seed}")
    order = list(list(permutations(e.COLORS))[seed % 6])
    kind = ("balanced", "peak")[seed // 6 % 2]
    band = seed // 12 % 3
    lo, hi, minimum, maximum = ((110, 215, 120, 350), (145, 280, 225, 470), (200, 340, 330, 620))[band]
    initial = [rng.randint(lo, hi) for _ in e.COLORS]
    rates = [rng.randint(minimum, maximum) for _ in e.COLORS]
    # Only the paired totals and raw stat rewards come from public samples.
    # The color split deliberately includes very lopsided scores.
    totals, rewards = (
        ((7506, 52479, 158365), (124, 362, 461)),
        ((10463, 80611, 204894), (140, 440, 520)),
        ((14001, 150000, 390910), (140, 440, 520)),
    )[band]
    scores = []
    for total in totals:
        carry = rng.randint(total // 2, 9 * total // 10)
        other = rng.randint(0, total - carry)
        row = [carry, other, total - carry - other]
        rng.shuffle(row)
        scores.append(row)
    return dict(
        cfg,
        order=order,
        review=kind,
        stat_initial=initial,
        rates=rates,
        exam_scores=scores,
        exam_rewards=list(rewards),
        sp_options={str(d): rng.sample(e.COLORS, rng.choice((0, 1, 1, 2))) for d in e.COURSES},
    )


def triplet(values):
    return "/".join(map(str, values))


class Projection:
    def __init__(self, exam, cfg):
        self.e, self.cfg = exam, cfg
        self.board = board(exam, cfg)
        self.stats = self.control = tuple(cfg["stat_initial"])
        self.cap = cfg["stat_cap"]
        self.rates = tuple(cfg["rates"])
        self.records = []
        self.sp = self.possible_sp = self.lesson_stars = self.awarded = 0

    def stars(self, gains):
        return self.awarded + self.lesson_stars + min(20, gains) * self.e.boosted(10, self.cfg["star_bonus"])

    def needs(self, trial):
        at_risk = trial.day == 5 and trial.plan.route == "side" and self.e.first_at_risk(self.board, self.stats)
        # Counter.get returns None for missing keys. Here the entire deck
        # is known, unlike a visual scan. Supply explicit zero counts.
        observed = {name: trial.owned[name] for name in trial.plan.core}
        related, general = trial.plan.missing_goals(observed) if trial.day == 8 else (0, 0)
        return trial.policy.Needs(
            max(0, 20 - trial.gains),
            self.stars(trial.gains),
            self.cfg["pending"],
            related,
            general,
            at_risk,
            trial.points if self.cfg["shop_delete"] else None,
        )

    def choices(self, trial):
        day, e = trial.day, self.e
        if day in e.CLASSES:
            return tuple(e.Choice(c) for c in e.COLORS)
        sp = self.cfg["sp_options"].get(str(day))
        if sp is None:
            sp = [trial.rng("sp").choice(e.COLORS)] if day in self.cfg["sp_days"] else []
        subs = self.cfg["sub_colors"].get(str(day))
        if subs is None:
            rng = trial.rng("subs")
            subs = [rng.choice([s for s in e.COLORS if s != c]) for c in e.COLORS]
        return tuple(e.Choice(c, c in sp, sub) for c, sub in zip(e.COLORS, subs))

    def train(self, trial):
        day, e = trial.day, self.e
        choices = self.choices(trial)
        decision = e.decide(
            self.board, day, self.stats, self.rates, self.cap, choices, trial.hp, trial.plan.course_reserve(day)
        )
        if decision is None:
            trial.blocked = "已确认课程的体力均不足"
            return False
        chosen = decision.choice
        fixed = max(choices, key=lambda c: (c.sp, -self.board.order.index(c.color)))
        if day in e.COURSES:
            if not trial.spend(8 if chosen.sp else 6):
                return False
            stars = e.lesson_stars(day, chosen.sp)
            trial.lesson_stars += stars
            self.lesson_stars += e.boosted(stars, self.cfg["star_bonus"])
            trial.points += 30
            self.possible_sp += int(any(c.sp for c in choices))
            self.sp += int(chosen.sp)
            label = "SP" if chosen.sp else "普通课"
            detail = f"副 {chosen.sub}，基础星数 +{stars}，30 P"
        else:
            label, detail = "授业属性", "不乘属性加成"
        gain = e.gains(day, chosen, self.rates)
        self.stats = e.add(self.stats, gain, self.cap)
        self.control = e.add(self.control, e.gains(day, fixed, self.rates), self.cap)
        trial.event(
            label, f"{chosen.color}，{detail}。{decision.reason}，当前 {triplet(self.stats)}，参考选 {fixed.color}"
        )
        trial.events[-1]["review"] = {
            "choices": [{"color": c.color, "sp": c.sp, "sub": c.sub} for c in choices],
            "selected": chosen.color,
            "fixed": fixed.color,
            "line": decision.line,
            "gap": decision.missing,
            "forecast": decision.forecast,
        }
        return True

    def add(self, values):
        self.stats = self.e.add(self.stats, values, self.cap)
        self.control = self.e.add(self.control, values, self.cap)

    def exam(self, trial):
        e, i = self.e, self.e.stage(trial.day)
        line = self.board.line(i)
        scores = self.cfg["exam_scores"][i]
        gain = e.exam_gains(i, scores, self.rates, self.cfg["exam_rewards"][i])
        stars = self.stars(trial.gains)
        bonus = e.boosted(e.exam_stars(i, sum(scores)), self.cfg["star_bonus"])
        gap, fixed = e.gaps(self.stats, line), e.gaps(self.control, line)
        record = {
            "exam": i + 1,
            "stats": self.stats,
            "line": line,
            "missing": gap,
            "control": self.control,
            "control_missing": fixed,
            "focus": self.board.scoring_color(self.stats, self.rates, i),
            "stars": stars,
            "star_goal": e.STARS[i],
            "scores": scores,
            "star_gain": bonus,
            "gain": gain,
        }
        self.records.append(record)
        state = "三色单圈" if not any(gap) else "缺口 " + triplet(gap)
        trial.event(
            "审查",
            f"{state}，考前星数 {stars}/{e.STARS[i]}。输入 {sum(scores):,} 分，属性 +{triplet(gain)}，星数 +{bonus}",
        )
        self.awarded += bonus
        self.add(gain)

    def end_day(self, trial):
        if extra := self.cfg["extra_stats"].get(str(trial.day)):
            self.add(extra)
            trial.event("额外属性", "场景指定 +" + triplet(extra))

    def metrics(self, gains):
        totals = {
            "total_stars": self.stars(gains),
            "sp_taken": self.sp,
            "sp_available": self.possible_sp,
            "sp_skipped": self.possible_sp - self.sp,
            "gap": sum(sum(q["missing"]) for q in self.records),
            "fixed_gap": sum(sum(q["control_missing"]) for q in self.records),
        }
        for q in self.records:
            key = "q" + str(q["exam"])
            totals[key] = int(not any(q["missing"]))
            totals["fixed_" + key] = int(not any(q["control_missing"]))
            totals["stars_" + key] = int(q["stars"] >= q["star_goal"])
        totals["all_circles"] = int(len(self.records) == 3 and not totals["gap"])
        totals["fixed_circles"] = int(len(self.records) == 3 and not totals["fixed_gap"])
        totals["saved"] = int(totals["all_circles"] > totals["fixed_circles"])
        totals["lost"] = int(totals["all_circles"] < totals["fixed_circles"])
        return totals
