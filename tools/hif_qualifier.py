"""Pair HIF qualifier routes using the product policy, with no game or controller."""

import argparse
import hashlib
import importlib.util
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import hif_review_trial as review

ROOT = Path(__file__).resolve().parents[1]
# Seven named basics in each HIF initial deck. Other slots are scenario inputs.
BASIC = {
    "好调": "ステージング ステップ ステップ 視線 視線 思考 タイミング",
    "集中": "リアクション パフォーマンス パフォーマンス 思考 落ち着き 落ち着き タイミング",
    "好印象": "盛り上げ ファンサ ファンサ 笑顔 笑顔 笑顔 セリフ",
    "干劲": "アイコンタクト 仕草 距離感 距離感 距離感 距離感 セルフケア",
    "强气": "ブランディング 魅せ方 魅せ方 魅せ方 立ち回り 立ち回り ウォームアップ",
    "全力": "アドリブ スピーチ スピーチ 自己管理 自己管理 レスポンス レスポンス",
}
# Illustrative loadouts, fixed within a paired trial. No inferred player data.
# Idol, two carried skills, two goals to search for, active switch cards.
EXAMPLES = {
    "好调": ("アドレナリン全開", "祝福", "ハイタッチ", "シュプレヒコール", "魅惑の視線", ["大胆不敵"]),
    "集中": ("それぞれの道", "脚光", "静かな意志", "国民的アイドル", "存在感", ["脚光", "スリリング"]),
    "好印象": (
        "心が跳ねるままに",
        "ゆめみごこち",
        "きらきら紙吹雪",
        "オトメゴコロ",
        "みんな大好き",
        ["成長痛", "びしっとキメ顔"],
    ),
    "干劲": ("本気の趣味", "せのびの魔法", "イメトレ", "届いて！", "私がスター", ["せのびの魔法", "成長痛"]),
    "强气": ("一番高い星", "心・技・体", "プライド", "総合芸術", "タフネス", ["形勢逆転"]),
    "全力": ("あふれ出る想い", "積み重ね", "トレンドリーダー", "輝け！", "全身全霊", ["羽ばたけ！"]),
}
# Replaces the base card when enabled. Only the preset switches are needed
# by the examples, but allow any pair from the same published snapshot.
SWITCHES = {
    "パンプアップ": "愛嬌",
    "大胆不敵": "スタートダッシュ",
    "スリリング": "決めポーズ",
    "再始動": "アドリブ",
    "衝動": "情熱ターン",
    "脚光": "コール＆レスポンス",
    "話題沸騰": "バズワード",
    "安定感": "深呼吸",
    "軌道修正": "バランス感覚",
    "競争原理": "楽観的",
    "一発勝負": "眼力",
    "おまもりミラクル": "今日もおはよう",
    "がむしゃら": "もう少しだけ",
    "気まぐれハート": "ハートの合図",
    "ごきげんスキップ": "ありがとうの言葉",
    "びしっとキメ顔": "200%スマイル",
    "せのびの魔法": "開花",
    "ロマンチック": "励まし",
    "メイクアップ": "パステル気分",
    "冒険心": "幸せな時間",
    "成長痛": "あふれる思い出",
    "天使の微笑み": "ふれあい",
    "ノンストップ": "ラッキー♪",
    "形勢逆転": "一歩",
    "ブースト": "オープニングアクト",
    "フルスロットル": "せーのっ！",
    "オーバードライブ": "はじけるパッション",
    "リスキーチャンス": "汗と成長",
    "ラッシュ": "アッチェレランド",
    "エンターテイナー": "総合芸術",
    "羽ばたけ！": "翔び立て！",
}
PRICES = {"R": (None, 100), "SR": (50, 110), "SSR": (100, 150)}
DAYS = {
    "supply": "支给",
    "class": "授业",
    "outing": "外出",
    "lesson": "公开课",
    "shop": "咨询",
    "guidance": "特别指导",
    "exam": "选拔考试",
}
ASSUMPTIONS = [
    "每条路线从相同起手出发。同种子、同日、同一奖励轮次共用预排候选，持有的不可重复牌会影响实际展示。",
    "未指定的候选在示例池均匀抽样，强化按二分之一试验。奖励分布和考试后体力均为输入，不代表游戏掉率。",
    "假设三场选拔都通过，三色得分作为输入。默认第 7、13 日后各随机删至多两张基本牌。基础星数仅计徽章与公开课，估计星数另算考试和亲爱度。",
    "单圈表示考前三色属性同时达线。参照组固定按审查顺序先选 SP、授业选第一色，仅比较属性。两组共享事件、考试分配和奖励输入，达线率不等于通关概率。",
    "选课取舍另作配对。仅改变三色达线优先或 SP 优先，各自结算体力、星数、换牌和咨询。只比较两种设置都走完的相同种子。",
    "默认每个 SP 日均匀抽一个 SP 色，副属性从另两色均匀抽取。固定场景可覆盖。未模拟出牌、指导消费、饮料、额外折扣或随机支援。",
    "循环数按打完所有一次性牌后仍可复用的牌计算。眠気单列，仍占首次抽牌。换入继承换出强化，不增加获得计数。",
    "金彩杂牌按最终持有的非目标普通 SR / SSR 名称去重。保留过渡牌与切换牌，未假定本战前手动关闭。结果不能预测 SS 或 SSS。",
    "所有路线用同一套打分核心计算非核心循环。指定的目标版本在起手和新增时分别记录，未明确指定时沿用白名单。",
    "默认筛选仅比较所有路线都走完的同一批种子。每个职业展示至多 12 组，压力场景优先覆盖三档起手。全部记录保存在 decks.jsonl。",
]


def load_policy(source):
    def load(name):
        path = source / "agent/custom" / (name + ".py")
        if not path.is_file():
            raise ValueError(f"需要包含 agent/custom/{name}.py 的主仓库，请指定 --source")
        spec = importlib.util.spec_from_file_location("_lab_" + name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    policy = load("hif_deck")
    policy.exam = load("hif_exam")
    return policy


def named(card):
    return card.facts.name + ("+" if card.upgraded else "")


def read_card(policy, value, career):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("卡片应为日文牌名，已强化用尾缀 +")
    card = policy.Card(value, value.strip().endswith(("+", "＋")))
    if not card.facts or card.facts.plan not in (1, policy.PLANS[career]):
        raise ValueError(f"{career} 的卡片名称或类型不符 {value}")
    return card


def default_setup(career):
    idol, first, second, goal1, goal2, switches = EXAMPLES[career]
    return {
        **review.DEFAULTS,
        "initial": [w + "の基本" for w in BASIC[career].split()] + [idol + "+", first + "+", second + "+"],
        "targets": [{"name": n, "upgrade": "upgraded"} for n in (first, second, goal1, goal2)],
        "switches": switches,
        "combo": "脚光" if career == "集中" else "",
        "helper": None,
        "black": [],
        "white": [],
        "limited": [],
        "replacement": [],
        "guidance": [],
        "max_hp": 42,
        "points": 200,
        "exam_hp": [17, 23],
        "refresh": 4,
        "remove": 2,
        "sp_days": [2, 4, 9, 11, 15, 18],
        "delete_days": [7, 13],
        "shop_delete": True,
        "star_first": False,
        "offers": {},
        "grants": {},
        "repeatable": [],
        "start_gains": 0,
    }


def checked_setup(policy, career, inputs):
    setup = default_setup(career)
    if not isinstance(inputs, dict) or inputs.keys() - setup.keys():
        raise ValueError("场景存在未知字段")
    setup.update(inputs)
    review.validate(policy.exam, setup, inputs)

    def parse(value):
        return read_card(policy, value, career)

    for k in ("max_hp", "points", "refresh", "remove", "start_gains"):
        if type(setup[k]) is not int or setup[k] < (1 if k == "max_hp" else 0):
            raise ValueError(f"{k} 数值无效")
    for name in ("exam_hp", "delete_days", "sp_days"):
        values = setup[name]
        if not isinstance(values, list) or any(type(i) is not int for i in values):
            raise ValueError(f"{name} 应为整数数组")
        if name != "exam_hp" and len(set(values)) != len(values):
            raise ValueError(f"{name} 中日期重复")
    if len(setup["exam_hp"]) != 2 or any(not 0 <= i <= setup["max_hp"] for i in setup["exam_hp"]):
        raise ValueError("exam_hp 应为前两场后的剩余体力")
    if set(setup["delete_days"]) - {7, 13, 20} or set(setup["sp_days"]) - {2, 4, 9, 11, 15, 18}:
        raise ValueError("请检查考试与 SP 日期")
    if type(setup["star_first"]) is not bool:
        raise ValueError("star_first 须为布尔值")
    if type(setup["shop_delete"]) is not bool or not setup["initial"]:
        raise ValueError("请检查咨询删除开关与初始牌组")
    for name in ("initial", "black", "white", "limited", "replacement", "guidance", "repeatable", "switches"):
        if not isinstance(setup[name], list):
            raise ValueError(f"{name} 应为牌名数组")
        for value in setup[name]:
            parse(value)
    if set(setup["switches"]) - SWITCHES.keys() or len(set(setup["switches"])) != len(setup["switches"]):
        raise ValueError("switches 只接受切换后的牌名")
    for name in ("combo", "helper"):
        if not isinstance(setup[name], str) and not (name == "helper" and setup[name] is None):
            raise ValueError(f"{name} 应填写牌名或空字符串")
        if setup[name]:
            parse(setup[name])
    if setup["combo"] and (policy.PLANS[career] != 2 or policy.key(setup["combo"]) == policy.NATIONAL):
        raise ValueError("国民搭档限感性职业且不能是国民自己")
    if not isinstance(setup["targets"], list) or len(setup["targets"]) > 6:
        raise ValueError("至多设置六张目标牌")
    for row in setup["targets"]:
        if not isinstance(row, dict) or row.keys() - {"name", "upgrade"} or not row.get("name"):
            raise ValueError("请检查目标牌名和强化条件")
        parse(row["name"])
        policy.Target(**row)
    if len({policy.key(row["name"]) for row in setup["targets"]}) != len(setup["targets"]):
        raise ValueError("目标按牌名统计，同一张只设一次")
    for name in ("offers", "grants"):
        if not isinstance(setup[name], dict):
            raise ValueError(f"{name} 应为按事件索引的对象")
        for event, row in setup[name].items():
            if not isinstance(event, str):
                raise ValueError(f"{name} 的事件名应为字符串")
            fields = event.split(".")
            if fields[0] not in {str(i) for i in range(1, 21)} or not isinstance(row, list) or not row:
                raise ValueError(f"{name} 日期或卡组无效 {event}")
            if name == "grants" and len(fields) != 1:
                raise ValueError(f"grants 使用日期索引 {event}")
            if name == "offers":
                day = int(fields[0])
                legal = {
                    "supply": (1, 8, 14, 16),
                    "class": (3, 6),
                    "change": (3, 6, 10, 17),
                    "outing": (5, 8, 14, 16),
                    "plus": (5, 8, 14, 16),
                    "shop": (5, 12, 16, 19),
                }
                if (
                    len(fields) != 3
                    or day not in legal.get(fields[1], ())
                    or fields[2] not in ("0", "1", "2", "3")
                    or (fields[1] == "shop" and fields[2] != "0")
                    or len(row) > (4 if fields[1] == "shop" else 3)
                ):
                    raise ValueError(f"候选事件或槽数无效 {event}")
            for value in row:
                card = parse(value)
                if name != "offers":
                    continue
                if fields[1] == "shop" and (
                    card.facts.rarity not in PRICES or (card.facts.rarity == "R" and not card.upgraded)
                ):
                    raise ValueError(f"咨询无此商品 {value}")
                if (fields[1] == "class" and card.upgraded) or (fields[1] == "plus" and not card.upgraded):
                    raise ValueError(f"强化状态与事件不符 {event}")
    return setup


class Trial:
    def __init__(self, policy, setup, career, route, seed):
        setup = review.conditions(policy.exam, setup, seed)
        self.policy, self.cfg, self.seed, self.career = policy, setup, seed, career
        self.plan = policy.Plan(
            route,
            career,
            tuple(policy.Target(**t) for t in setup["targets"]),
            setup["black"],
            setup["white"],
            setup["combo"],
            setup["limited"],
            setup["helper"],
            star_first=setup["star_first"],
        )
        self.replacement = policy.names(setup["replacement"])
        self.guidance = policy.names(setup["guidance"])
        self.repeatable = policy.names(setup["repeatable"])
        self.deck = [self.parse(n, customized=True) for n in setup["initial"]]
        self.initial_matches = {c.name for c in self.deck if self.plan.matches(c)}
        self.hp, self.points = setup["max_hp"], setup["points"]
        self.refresh, self.remove = setup["refresh"], setup["remove"]
        self.gains, self.lesson_stars, self.deletes = setup["start_gains"], 0, 0
        self.history = []
        self.guided = False
        self.day = 0
        self.blocked = ""
        self.removed = set()
        off = policy.names(SWITCHES[n] for n in setup["switches"])
        on = policy.names(setup["switches"])
        self.pool = [
            n
            for n, f in policy.CARDS.items()
            if f.rarity in PRICES
            and f.plan in (1, policy.PLANS[career])
            and f.origin == "none"
            and n not in off
            and (not f.conversion or n in on)
        ]
        related = policy.names(policy.RELATED[career].split())
        self.related = [n for n in self.pool if n in related]
        self.owned = Counter(c.name for c in self.deck)
        self.review = review.Projection(policy.exam, setup)
        self.needs = policy.Needs()

    def parse(self, value, *, customized=False):
        card = read_card(self.policy, value, self.career)
        if customized and card.upgraded and card.name in self.repeatable:
            return self.policy.Card(card.name, True, True)
        return card

    def rng(self, event):
        # Never consume a shared RNG in branch-dependent order.
        return random.Random(f"hif-1/{self.seed}/{self.career}/{self.day}/{event}")

    def event(self, action, reason, *, row=None, take=None, drop=None, key=None):
        self.events.append(
            {
                "action": action,
                "reason": reason,
                "offers": [named(c) for c in row or []],
                "take": named(take) if take else "",
                "drop": named(drop) if drop else "",
                "key": key,
            }
        )

    def gain(self, card, *, acquisition=True):
        self.deck.append(card)
        self.owned[card.name] += 1
        self.gains += int(acquisition)

    def drop(self, card):
        self.deck.remove(card)
        self.owned[card.name] -= 1

    def row(self, kind, attempt):
        event = f"{self.day}.{kind}.{attempt}"
        if event in self.cfg["offers"]:
            return event, [self.parse(value) for value in self.cfg["offers"][event]]
        rng = self.rng(event)
        pool = self.related if kind in ("outing", "plus", "class", "change") else self.pool
        # Pair the whole candidate permutation *before* inventory filtering.
        order = rng.sample(pool, len(pool))
        result = []
        for n in order:
            f = self.policy.CARDS[n]
            upgraded = rng.randrange(2) == 1
            if n in self.removed or (f.unique and self.owned[n]):
                continue
            if kind in ("class", "change"):
                upgraded = False
            if kind == "plus" or (kind == "shop" and f.rarity == "R"):
                upgraded = True
            result.append(self.policy.Card(n, upgraded))
            if len(result) == (4 if kind == "shop" else 3):
                break
        return event, result

    def pick(self, kind):
        turn = 0
        event, row = self.row(kind, turn)
        while row:
            choice = self.plan.choose(
                row,
                self.owned,
                day=self.day,
                attempts=turn,
                refresh=self.refresh,
                remove=self.remove if len(row) > 1 and not turn else 0,
                needs_source=self.plan.last_supply(self.day) and not self.discards(True),
            )
            if choice.action == "refresh":
                self.refresh -= 1
                self.event("重抽", choice.reason, row=row, key=event)
                turn += 1
                event, row = self.row(kind, turn)
                continue
            card = row[choice.index]
            if choice.action == "remove":
                self.remove -= 1
                self.removed.add(card.name)
                self.event("除去候选", choice.reason, row=row, drop=card, key=event)
                row = [c for c in row if c.name != card.name]
                continue
            self.gain(card)
            self.event("拿牌", choice.reason, row=row, take=card, key=event)
            return
        self.blocked = "未找到可领取候选"

    def discards(self, exchange):
        eligible = []
        for i, card in enumerate(self.deck):
            score = self.plan.discard(
                card, self.owned[card.name], replacement=exchange and card.name in self.replacement, exchange=exchange
            )
            if score is not None:
                eligible.append((score, -i, card))
        ranked = [c for _, _, c in sorted(eligible, reverse=True)]
        if not exchange and self.plan.save_donors(self.day, ranked):
            ranked = [c for c in ranked if c.name == "眠気" or c.name in self.plan.limited]
            self.event("留牌", "保留下次授业的换出牌")
        return ranked

    def change(self):
        sources = self.discards(True)
        for attempt in range(4):
            event, row = self.row("change", attempt)
            offers = self.plan.exchange_offers(row, sources, held=self.deck)
            choice = self.plan.choose(
                offers, self.owned, day=self.day, exchange=True, refresh=self.refresh, attempts=attempt, held=self.deck
            )
            if choice.action != "refresh":
                break
            self.refresh -= 1
            self.event("换牌重抽", choice.reason, row=row, key=event)
        if choice.index is None:
            self.blocked = choice.reason
            self.event("停留", self.blocked, row=row, key=event)
            return
        target = offers[choice.index]
        requirement = self.plan.exchange_version(target.name)
        if (target.name in self.plan.limited or target.facts.unique) and self.owned[target.name]:
            sources = [c for c in self.deck if c.name == target.name and c.name != "眠気"]
        source = next((c for c in sources if requirement is None or c.upgraded is requirement), None)
        if not source:
            self.blocked = "无可验证的换出牌或强化版本，需人工核对"
            self.event("停留", self.blocked, row=row, key=event)
            return
        self.drop(source)
        # A customization is lost on change, even for the same title.
        card = self.policy.Card(target.name, source.upgraded)
        self.gain(card, acquisition=False)
        self.event("换牌", choice.reason, row=row, take=card, drop=source, key=event)

    def shop(self):
        cost = 100 + self.deletes * 25
        if self.cfg["shop_delete"] and self.points >= cost and (safe := self.discards(False)):
            self.drop(safe[0])
            self.deletes += 1
            self.points -= cost
            self.event("删除", f"支付 {cost} P", drop=safe[0])
        event, row = self.row("shop", 0)
        offers = []
        for i, card in enumerate(row):
            cost = PRICES[card.facts.rarity][int(card.upgraded)]
            if not i:
                cost = cost * 7 // 10
            rating = self.plan.rate(card, self.owned, day=self.day)
            offers.append((rating.value, -cost, -i, card, rating))
        reserve = self.plan.reserve(self.day) if self.cfg["shop_delete"] else 0
        for _, neg_price, _, card, rating in sorted(offers, reverse=True):
            if not rating.buy or self.owned[card.name] or self.points - reserve < -neg_price:
                reason = (
                    "已持有" if self.owned[card.name] else "点数不足" if self.points < -neg_price else rating.reason
                )
                if rating.buy and not self.owned[card.name] and self.points >= -neg_price:
                    reason = f"为后续删牌预留 {reserve} P"
                self.event("跳过", reason, row=[card], key=event)
                continue
            self.points += neg_price
            self.gain(card)
            self.event("购买", f"{rating.reason}，{-neg_price} P", take=card, key=event)

    def exam(self):
        self.review.exam(self)
        if self.day in self.cfg["delete_days"]:
            basics = [c for c in self.deck if "基本" in c.name and c.facts.rarity == "N"]
            for card in self.rng("exam").sample(basics, min(2, len(basics))):
                self.drop(card)
                self.event("自动删除", "考试后随机移除基本牌", drop=card)
        if self.day != 20:
            self.hp = self.cfg["exam_hp"][int(self.day == 13)]

    def spend(self, amount):
        if self.hp < amount:
            self.blocked = f"体力不足，需 {amount} 点"
            return False
        self.hp -= amount
        return True

    def act(self, action):
        if action == "supply":
            self.points += 80
            self.pick("supply")
        elif action == "lesson":
            self.review.train(self)
        elif action == "outing":
            self.hp = min(self.cfg["max_hp"], self.hp + int(self.cfg["max_hp"] * 0.6))
            if self.plan.prefer_sleep(self.day, self.needs):
                sleepy = self.policy.Card("眠気", False)
                self.gain(sleepy)
                self.event("外出", "拿眠気补星", take=sleepy)
                self.pick("plus")
            elif self.points >= 50 and self.plan.route != "side":
                self.points -= 50
                self.event("外出", "支付 50 P，先拿强化牌")
                self.pick("plus")
            else:
                self.event("外出", "选免费且无麻烦牌的一项")
            if not self.blocked:
                self.pick("outing")
        elif action == "class":
            if not self.review.train(self):
                return
            if self.plan.trouble_class(self.day, self.hp, self.needs):
                sleepy = self.policy.Card("眠気", False)
                self.gain(sleepy)
                self.event("授业", "麻烦标记已确认，换牌不扣体力", take=sleepy)
                self.change()
            elif self.spend(5):
                if self.day < 10:
                    self.pick("class")
                else:
                    self.change()
        elif action == "shop":
            self.shop()
        elif action == "guidance":
            self.guided = True
            self.event("指导", "不推算定制成功或点数花费")
        elif action == "exam":
            self.exam()
        else:
            raise ValueError(action)

    def run(self):
        for self.day in range(1, 21):
            self.events = []
            ready = {
                c.name
                for c in self.deck
                if c.upgraded
                and c.name in self.guidance
                and c.name in self.plan.core
                and self.plan.exchange_version(c.name) is not False
            }
            guide = self.plan.ready_for_guidance(self.day, len(ready))
            if self.day in (5, 8, 10, 14, 16, 17):
                self.needs = self.review.needs(self)
                if n := self.plan.star_need(self.day, self.needs):
                    self.event("补星", f"扣除后续课程和预留，今天争取 {min(n, 1 if self.day in (10, 17) else 3)} 次")
            action = self.plan.activity(self.day, self.hp, guidance=guide, guided=self.guided, needs=self.needs)
            self.act(action)
            if not self.blocked:
                self.review.end_day(self)
                for value in self.cfg["grants"].get(str(self.day), []):
                    card = self.parse(value, customized=True)
                    self.gain(card)
                    self.event("额外获得", "场景指定", take=card)
            self.history.append(
                {
                    "day": self.day,
                    "activity": DAYS[action],
                    "stats": self.review.stats,
                    "stars": self.review.stars(self.gains),
                    "patch": max(0, 20 - self.gains),
                    "events": self.events,
                    "hp": self.hp,
                    "points": self.points,
                    "size": len(self.deck),
                    "refresh": self.refresh,
                    "remove": self.remove,
                }
            )
            if self.blocked:
                break
        return self.report()

    def report(self):
        policy = self.policy
        # One fixed reference engine, independent of which route is measured.
        core = policy.Plan(
            "score", self.career, combo=self.cfg["combo"], white=self.cfg["white"], black=self.cfg["black"]
        ).core
        remaining = [c for c in self.deck if not c.once]
        off = [c for c in remaining if c.name not in core and c.facts.origin != "idol"]
        targets = self.plan.requested
        matches = {c.name for c in self.deck if self.plan.matches(c)}
        outside = sorted(
            {
                c.facts.name
                for c in self.deck
                if c.name not in targets and c.facts.origin == "none" and c.facts.rarity in ("SR", "SSR")
            }
        )
        gains = min(self.gains, 20) * 10
        measures = {
            **self.review.metrics(self.gains),
            "size": len(self.deck),
            "once": len(self.deck) - len(remaining),
            "repeat": len(remaining),
            "noncore_repeat": len(off),
            "trouble": self.owned["眠気"],
            "outside_gold": len(outside),
            "goal_hits": len(matches & targets),
            "goals": len(targets),
            "duplicates": sum(max(n - 1, 0) for n in self.owned.values()),
            "stars": gains + self.lesson_stars,
            "patch_stars": gains,
            "rerolls": self.cfg["refresh"] - self.refresh,
            "deletes": self.deletes,
            "points": self.points,
            "new_goals": len(matches - self.initial_matches),
            "all_goals": int(bool(targets) and targets <= matches),
            "national_pair": int(bool(self.plan.combo and self.owned[self.plan.combo] and self.owned[policy.NATIONAL])),
        }
        return {
            "seed": self.seed,
            "conditions": {
                k: self.cfg[k]
                for k in ("review", "order", "stat_initial", "rates", "exam_scores", "exam_rewards", "sp_options")
            },
            "career": self.career,
            "route": self.plan.route,
            "stopped": self.blocked,
            "measures": measures,
            "deck": [named(c) for c in self.deck],
            "loop": [named(c) for c in remaining],
            "noncore": [named(c) for c in off],
            "outside": outside,
            "missing": sorted(targets - matches),
            "days": self.history,
            "exams": self.review.records,
            "initial_goals": sorted(self.initial_matches),
            "new_goals": sorted(matches - self.initial_matches),
        }


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def run_pair(policy, setup, career, route, seed):
    """Change just the course switch. Never feed a future offer to either arm."""
    current = setup["course_priority"]
    other = "sp" if current == "review" else "review"
    normal = Trial(policy, dict(setup, course_priority="review"), career, route, seed).run()
    # SP mode only removes ordinary lessons from the final set of choices.
    # A run that never passed up an available SP has the same path by induction.
    strict = normal
    if normal["measures"]["sp_skipped"]:
        strict = Trial(policy, dict(setup, course_priority="sp"), career, route, seed).run()
    a, b = (normal, strict) if current == "review" else (strict, normal)

    def courses(sample):
        return {d["day"]: e["review"]["selected"] for d in sample["days"] for e in d["events"] if "review" in e}

    first, second = courses(a), courses(b)
    a["alternative"] = {
        "course_priority": other,
        "stopped": b["stopped"],
        "measures": b["measures"],
        "deck": b["deck"],
        "missing": [exam["missing"] for exam in b["exams"]],
        "changes": [
            {"day": d, "current": color, "other": second[d]}
            for d, color in first.items()
            if d in second and second[d] != color
        ],
    }
    return a


def course_summary(records):
    """Both runs must finish for the same seed, role and deck strategy."""
    complete = [r for r in records if not r["stopped"] and not r["other_stop"]]
    result = {"completed": len(complete), "runs": len(records)}
    if not complete:
        return result
    fields = ("all_circles", "sp_taken", "gap", "stars_q3", "total_stars", "goal_hits", "noncore_repeat")
    for key in ("review", "sp"):
        rest = "sp" if key == "review" else "review"
        result[key] = {k: sum(r[key][k] for r in complete) for k in fields}
        result[key]["exclusive"] = sum(r[key]["all_circles"] > r[rest]["all_circles"] for r in complete)
    return result


def summarize(records):
    complete = [r["measures"] for r in records if not r["stopped"]]
    stats = {}
    for name in complete[0] if complete else ():
        values = [r[name] for r in complete]
        stats[name] = {
            "mean": round(statistics.mean(values), 3),
            "median": statistics.median(values),
            "min": min(values),
            "max": max(values),
        }
    return {
        "runs": len(records),
        "completed": len(complete),
        "stops": dict(Counter(r["stopped"] for r in records if r["stopped"])),
        "metrics": stats,
        "courses": course_summary(records),
    }


def write_report(output, meta, examples, index):
    """Keep large logs on disk. Each index entry covers one career/seed and all its routes."""
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    payload = dumps({**meta, "examples": examples, "blocks": index}).replace("<", r"\u003c")
    (output / "index.html").write_text(template.replace("/*DATA*/null", payload), encoding="utf-8")


def simulate(source, career, route, runs, seed, inputs, output):
    policy = load_policy(source)
    if not isinstance(inputs, dict) or inputs.keys() - {"career", "setup"}:
        raise ValueError("场景仅包含 career 和 setup")
    if inputs.get("career"):
        if career not in ("all", inputs["career"]):
            raise ValueError("场景与 --career 不一致")
        career = inputs["career"]
    if (
        type(runs) is not int
        or not 1 <= runs <= 10000
        or type(seed) is not int
        or abs(seed) + runs > 2**53 - 1
        or not isinstance(career, str)
        or (career != "all" and career not in policy.PLANS)
        or not isinstance(route, str)
        or (route != "all" and route not in policy.ROUTES)
    ):
        raise ValueError("路线职业或试验次数无效")
    careers = list(policy.PLANS) if career == "all" else [career]
    routes = list(policy.ROUTES) if route == "all" else [route]
    setups = {c: checked_setup(policy, c, inputs.get("setup", {})) for c in careers}
    sweep = setups[careers[0]]["review_sweep"]
    sample_seeds = [seed + i for i in range(min(12, runs))]
    if sweep and runs >= 36:
        sample_seeds = sorted(seed + i + 12 * (i % 3) for i in range(12))
    meta = {
        "format": 4,
        "seed": seed,
        "runs": runs,
        "sample_seeds": sample_seeds,
        "policySHA256": hashlib.sha256(Path(policy.__file__).read_bytes()).hexdigest(),
        "examSHA256": hashlib.sha256(Path(policy.exam.__file__).read_bytes()).hexdigest(),
        "catalogSHA256": hashlib.sha256(Path(policy.__file__).with_name("hif_cards.json").read_bytes()).hexdigest(),
        "assumptions": ASSUMPTIONS
        + (
            [
                "启用 36 组分层压力场景。每个职业同种子共用属性和得分，每个课程日的 SP 项数从 0、1、1、2 中等概率抽取，覆盖默认样例。"
            ]
            if sweep
            else []
        ),
        "setups": setups,
        "routes": {r: policy.ROUTES[r] for r in routes},
        "summary": {},
    }
    examples = []
    index = {role: [] for role in careers}
    with (output / "decks.jsonl").open("wb") as stream:
        for role in careers:
            results = defaultdict(list)
            paired = defaultdict(list)
            for n in range(seed, seed + runs):
                samples = [run_pair(policy, setups[role], role, r, n) for r in routes]
                if n in sample_seeds:
                    examples.extend(samples)
                ok = all(not sample["stopped"] for sample in samples)
                block = b"".join((dumps(sample) + "\n").encode("utf-8") for sample in samples)
                start = stream.tell()
                stream.write(block)
                index[role].append([start, stream.tell(), hashlib.sha256(block).hexdigest()])
                for sample in samples:
                    alt = sample["alternative"]
                    record = {
                        "measures": sample["measures"],
                        "stopped": sample["stopped"],
                        "other_stop": alt["stopped"],
                        setups[role]["course_priority"]: sample["measures"],
                        alt["course_priority"]: alt["measures"],
                    }
                    results[sample["route"]].append(record)
                    if ok:
                        paired[sample["route"]].append(record)
            meta["summary"][role] = {r: {**summarize(results[r]), "paired": summarize(paired[r])} for r in routes}
            print(role, " | ".join(f"{r} {s['completed']}/{runs}" for r, s in meta["summary"][role].items()))
    (output / "summary.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_report(output, meta, examples, index)
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--career", default="all")
    parser.add_argument("--route", default="all")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--runs", type=int, default=100)
    parser.add_argument("--scenario", type=Path)
    args = parser.parse_args()
    inputs = json.loads(args.scenario.read_text("utf-8-sig")) if args.scenario else {}
    simulate(args.source, args.career, args.route, args.runs, args.seed, inputs, Path.cwd())


if __name__ == "__main__":
    main()
