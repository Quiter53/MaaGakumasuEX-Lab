# HIF 选拔牌组实验

比较同一组起手和候选，换一条路线后留下哪些牌。工具直接加载主仓 `source/agent/custom/` 下的 `hif_deck.py`、`hif_exam.py` 和 `hif_cards.json`，不连接游戏，不消耗 AP。准备环境见[仓库首页](../README.md)。

## 运行

在 Lab 根目录运行。每次使用新的输出目录。

```powershell
.\.venv\Scripts\python.exe lab.py hif-qualifier --runs 1000 --seed 84673 --output outputs/hif-all
.\.venv\Scripts\python.exe lab.py hif-qualifier --scenario fixtures/hif-qualifier/national.json --runs 12 --output outputs/hif-national
.\.venv\Scripts\python.exe lab.py hif-qualifier --career 好印象 --route side --runs 100 --output outputs/hif-side
.\.venv\Scripts\python.exe lab.py hif-qualifier --scenario fixtures/hif-qualifier/review-matrix.json --runs 1080 --seed 1061208 --output outputs/hif-review
.\.venv\Scripts\python.exe lab.py hif-qualifier --scenario fixtures/hif-qualifier/star-matrix.json --runs 1080 --seed 1061208 --output outputs/hif-stars
```

全部职业包含好调、集中、好印象、干劲、强气、全力。每个种子各跑 `score` 打分压缩、`ss` 四金／五金 SS、`main` SSS 主卡和 `side` SS／SSS 副卡。第一条命令共跑 24,000 局。要对比本地开发分支，在 `lab.py` 后、子命令前加 `--source <源码目录>`。

- 双击 **index.html** 可以离线比较路线。按职业和种子看最终牌组、循环、目标版本、每一天的原候选与选择原因。每个职业最多内嵌 12 组样本。压力测试在至少 36 个种子时分层取样，覆盖三档起手。
- 其他局可展开「按种子读取其他局」，选择同目录的 `decks.jsonl`，填入种子后点「查看这局」。格式 4 的报告按职业和种子保存文件位置及 SHA-256。浏览器仅读取相应片段并校验，文件不上传。选错文件或校验不通过会保留原样本。
- 「本局链接」可定位同一份报告里的职业、路线和种子。例如在分层课表的 `index.html` 后加 `#career=集中&route=side&seed=1061209`。浏览器不会传递本地文件访问权限，非内嵌样本首次打开需手选同一份 JSONL。好调的打分压缩可分别看 1061209 和 1061608，前者普通课能补足第二场缺口，后者保留 SP 才能在第三场达线。
- **summary.json** 记录初始配置、规则与卡表摘要、每条路线的停止原因、均值、中位数和范围。比较优先用 `paired`，同一职业下只保留所有参评路线都走完的种子。每条路线自己的完成样本另算，停止局不当作零分。
- **decks.jsonl** 每行一局，含完整牌组、首次已带目标、本轮新增目标、缺牌、可复用牌、非核心可复用牌与逐日操作。停止局保留停下时的牌组。`alternative` 记录切换选课方式后的结果、最终牌组和分歧日期。

## 固定录像中的候选

复制[国民与脚光](../fixtures/hif-qualifier/national.json)，把 `career` 和 `setup` 改成要试的组合。未指定字段继承相应职业的示例值，示例不会读取本机的玩家配置。

| 字段 | 含义 |
| --- | --- |
| initial / targets | 起手牌名用末尾 `+` 标注强化。目标按 `name` 与 `upgrade` 指定，后者用 `base`、`upgraded`、`any` |
| combo / helper | 国民的搭档、选拔过渡打分牌。空字符串关闭，helper 设为 null 走职业推荐 |
| black / white / limited / replacement | 禁拿、优先、限一与允许换出的牌名 |
| switches / repeatable | 已切换到的新技能名，以及自定义后可反复使用的牌名 |
| max_hp / points / exam_hp | 最大体力、起始 P 点、前两场考试结束时的剩余体力 |
| sp_days / delete_days | 有 SP 的公开课日期、考后随机删除基本牌的日期 |
| refresh / remove / shop_delete | 起始重抽、除去次数及选拔咨询删牌开关 |
| guidance / start_gains | 特别指导目标、已触发获得技能加星的初始次数 |
| order / review | 审查属性从第一到第三的顺序，如 `["Da","Vi","Vo"]`。类型为 `balanced` 均衡、`peak` 单极、`either` 逐项取高 |
| training / course_priority | 主练颜色，填 `auto`、`Vo`、`Da` 或 `Vi`。选课取舍填 `review` 三色达线优先或 `sp` SP 优先 |
| stat_initial / rates / stat_cap | 起始属性、三色加成和单色上限，数值按 Vo、Da、Vi 排列。加成 420 表示 42.0% |
| star_bonus / pending / star_first | 亲爱度星数加成，500 表示 50%。预留支援给牌 0～6 次，另为本战留 1 次。优先补星默认关闭，开启填 `true` |
| sp_options / sub_colors | 公开课日期到 SP 色列表、三门课副属性的映射。例如 `"sp_options":{"2":["Da","Vi"]}`，`"sub_colors":{"2":["Vi","Vo","Da"]}`。空列表代表当天无 SP |
| extra_stats | 各日结束时额外获得的三色实际属性，已包含加成。决策前不可见 |
| exam_scores / exam_rewards | 三场的三色得分和加成前总属性奖励。足额样本可以用 `null`，低分时请录入实际合计 |
| review_sweep | 设为 `true` 自动生成分层压力场景，不能同时指定起始属性、审查类型、SP 和考试得分等被覆盖的值 |
| offers | 按 `天数.事件.轮次` 固定整行候选，首轮从 0 开始。事件为 supply、class、change、plus、outing、shop，商店只用第 0 轮 |
| grants | 按日期字符串列出当天结束时的额外收牌，用于模拟支援事件等 |

[奖励预览](../fixtures/hif-qualifier/reward-preview.json)可以指定候选与重抽。[缺少强化素材](../fixtures/hif-qualifier/missing-donor.json)用于检查只剩错误版本时能否停手。换入牌继承换出牌的强化状态，不能只看候选图。

## 怎么读结果

先对比目标版本和卡组规模，再看反复抽牌时留下的非核心牌，以及不在目标内的普通金彩牌种类。每条路线用同一个职业打分核心判别非核心循环。一次性牌只有打出后才离开循环，实际还会受抽牌顺序和剩余回合影响。「眠気」单独列出。切换牌、过渡牌在选拔结束时仍保留。

四条路线使用按种子、职业、日期和事件生成的相同候选顺序。已经持有的不可重复牌会改变展示行。未知候选在示例牌池均匀抽取，强化概率以二分之一作对照。具体掉率、P 图鉴加成和玩家支援均未知。假设考试通过，默认第 7、13 天各随机删至多两张基本牌。表中「基础星数」只含课程和徽章。考前星数另计已考场次的得分奖励和所填亲爱度加成。未推算出牌得分、实际评级、饮料、特别指导的消费或最终回忆生成。**不要把模拟完成率当作游戏通过率或 SS／SSS 产率。**

## 选课对照

主指标是第 7、13、20 天**考前**三色属性同时达到单圈线的情况。考后奖励从下一天起才影响路线。当前决策只用已知主副色、SP、加成、体力和本场前剩余课次。尚未出现的 SP、支援事件和考后奖励不会提前加入预测。

- **固定参照**按审查顺序优先选 SP，授业固定选第一色。这个对照只重算三色属性，直接沿用外部得分和额外属性，不推演另一套体力与牌组。
- **只切换选课取舍**保持职业、日程策略、起手、课表、候选抽样和考试输入相同。分别跑三色达线优先和 SP 优先，体力与牌组独立结算。两种设置都走完才进入对照。全程没有放弃过可选 SP 的达线路径可直接复用。页面显示达线比例、单独达线局数、平均 SP 次数和第三场考前 550 星比例。机器可读总数保存在 `summary.json` 中各路线的 `courses`，分母为 `completed`。
- **补星取舍**分别跑上面的第 4、5 条命令。[分层课表](../fixtures/hif-qualifier/review-matrix.json)每 36 个种子覆盖两种审查类型、六种属性顺序和三档属性／考试奖励。每节从 0、1、1、2 个 SP 等概率抽一种，再抽副属性。[补星场景](../fixtures/hif-qualifier/star-matrix.json)只开启优先补星。两份结果可以按职业、路线和种子对齐。
- **支援给牌**默认不额外赠牌。[四次支援](../fixtures/hif-qualifier/support-four.json)在第 2、5、11、15 天结束时各加入一张示例牌，预留一次后期给牌。可替换成自己的编成。压力场景的属性和得分输入在六职业间共享，副属性与奖励行按职业独立生成。同一套条件在四条路线反复使用，不能把它们当成四倍独立证据。

例如第二场设 `[118914,4605,16626]`，总计 140,145 分。按总属性奖励 440 分配，乘属性加成前得到 Vo +250、Da +86、Vi +104。低分段采用社区推算分配，需明确输入合计。星数和属性均按整数向下取加成。录像和实际支援配置不同，建议用自己的三色得分、SP 和额外给牌重跑。

## v2.4.13 对照结果

种子从 1,061,208 开始，每职业 1,080 组。六职业每条路线合计 6,480 组。使用上面的压力场景输入，默认没有额外支援给牌，亲爱度按 50% 加成。先看打分压缩，单独切换选课取舍。

| 选法 | 三场三色都达线 | 仅此选法全达线 | 每局平均 SP | 三场累计缺口均值 |
| --- | ---: | ---: | ---: | ---: |
| 三色达线优先 | 5,785 / 6,480（89.3%） | 989 | 4.15 | 6.62 |
| SP 优先 | 4,828 / 6,480（74.5%） | 32 | 4.51 | 17.23 |

保持「三色达线优先」，下表每格从关闭「优先补星」到开启。牌数、删牌数和非核心循环为每局均值。第三场参考星数为考前 550 星，只统计本场前的获得量。

| 路线 | 第三场星数达标 | 牌组张数 | 咨询删牌 | 非核心循环 |
| --- | ---: | ---: | ---: | ---: |
| 打分压缩 | 84.5% → 98.3% | 18.89 → 19.06 | 2.10 → 2.18 | 0.097 → 0.088 |
| 四金／五金 SS | 95.9% → 95.9% | 20.62 → 20.14 | 2.00 → 2.00 | 0.406 → 0.416 |
| SSS 主卡盲刷 | 62.9% → 95.2% | 18.05 → 19.90 | 2.00 → 2.00 | 0.460 → 0.462 |
| SS／SSS 副卡精刷 | 0.0% → 95.1% | 8.24 → 17.99 | 3.97 → 2.53 | 0.337 → 0.489 |

优先补星适合支援给牌少、打分或主卡缺星的场合。四金／五金在这批条件下原本就会多拿牌。副卡以精简为主时可保持关闭。再给副卡固定加入[四次支援](../fixtures/hif-qualifier/support-four.json)并预留 1 次支援给牌，用同一批种子把 `star_first` 分别设为 `false` 和 `true`，第三场星数达标从 5.0% 变为 99.4%，平均张数从 12.24 增到 19.22。上述结果对支援、亲爱度和考试分数输入很敏感。

想复盘具体分歧，可以在第 4 条命令改用 `--career 好调 --route score --seed 1061209 --runs 1`。第 11 天放弃 Vo SP 改练 Da，补上了第二场 66 点 Da 缺口。再用种子 `1061608`，三色优先在第三场还差 6 点 Vo，反而是 SP 优先全达线。第一场结果好也需要继续读后面的课表。

## 录像与推演的边界

- [初星网校 18](https://www.bilibili.com/video/BV13vGv6JEjQ/?t=1293)中 21:33 起讨论行动取舍，24:01 起讲考试分配，[26:06 的表](https://www.bilibili.com/video/BV13vGv6JEjQ/?t=1566)给出单圈线。不同日期的课程、星数和分数分段核对了 [H.I.F](https://seesaawiki.jp/gakumasu/d/H.I.F) 和 [HIF 基本情報](https://wikiwiki.jp/gakumas/HIF/%E5%9F%BA%E6%9C%AC%E6%83%85%E5%A0%B1)。第 18 天普通课副属性在两处记录有差异，模拟采用较低的 +40。

- 優奈的[四金／五金 SS](https://www.bilibili.com/video/BV1k1Em6QEyY/?t=53)展示目标原版、换牌、R 牌和外出补星。观察 00:53、01:31、02:11。[SSS 主卡](https://www.bilibili.com/video/BV1mhE16WEvS/?t=16)开头说明目标技能的自定义准备。[副卡精刷](https://www.bilibili.com/video/BV1fZJG6SE53/?t=90)开头介绍打分过渡和咨询删牌的 P 点压力。四次删牌预算与预留素材是针对这些情况设计的规则。
- [好印象打分](https://www.youtube.com/watch?v=VRT-g5GMTyk&t=29s)对比开头的五张循环和后段的一次性铺垫。[全力打分](https://www.youtube.com/watch?v=bu8kLS9cMVg&t=175s)后半段能看到同一批核心反复出现。集中可用[国民与脚光](https://sakigames.jp/kyakkou-guide/)测试缺哪张就补哪张。仅模拟能否收齐，不模拟战斗中好调是否足够。
- 日期和起手参考 [H.I.F 日程与基本牌](https://seesaawiki.jp/gakumasu/d/H.I.F)。不同记录对[第三场考后删牌](https://note.com/azhan1024/n/n368cae06669f)有差异，可改 `delete_days` 对照。做卡目标和星数可另查[竞技场育成资料](https://wikiwiki.jp/gakumas/HIF/%E3%82%B3%E3%83%B3%E3%83%86%E3%82%B9%E3%83%88%E8%82%B2%E6%88%90)。

## 离线回放开局和选牌

```powershell
.\.venv\Scripts\python.exe lab.py hif-opening --output outputs/hif-open
```

MaaFramework 5.13.0 通过离线控制器读取已有原图，记录识别、模拟点击与滑动。覆盖蓝 SP、授业、奖励行、换牌原牌版本、道具列表连续性、非目标提示和已知道具的阳性对照。结果保存在 `actions.json`。阳性对照只用于验证读图流程，没有假设已拿到小饮料。

可以加 `--opening-frames datasets/local/drink-opening --home datasets/local/home.png`。私有目录放同一日服窗口的 `first.png`、`menu.png`、`retire.png`，分别对应第 1 天、打开菜单、退局确认。主页必须处于无存档状态。不要提交未脱敏原图或玩家设置。

可选回放还串联两局。第一局优先使用清单里指定的普通蓝课，确认菜单、退局和回到主页。未提供普通蓝课时，仅借用同图普通 Vo 课的 −6 测试菜单流程，报告标明替代项。第二局沿用原图蓝 SP，临时以列表上能读到的「みちなるシグナル」作为命中对照。两局都要先选支给，再领牌。开局编成步骤由测试控制器替代。

### 复查本地实图

还可加 `--evidence datasets/local/opening-reference/frames.json`。清单和视频截帧放在本地忽略目录。使用有权使用的原图，记录出处、采集时刻和原文件 SHA-256。游戏目录中的 Da、SP 图标和 [Wiki 道具图](https://gamerch.com/gakumasu/850487)可辅助定位样本，图标相似度不能证明取得时间。带同名道具的支援详情、别的支援奖励和本战持有画面都应是阴性。

- 清单为非空帧数组，或含 `frames` 和可选 `normal_da`、`da_sequences`、`supply_receipt` 的对象。每帧需要唯一 `id`、相对清单的 `file`、原图 `sha256` 和 `expect`。可加 `source`、裁剪边界 `crop`（左、上、右、下，右下不含）、课前蓝属性 `dance_before` 和正在等的日程 `await_day`。
- `expect` 逐项核对 `supply`、`lessons`（依 Vo、Da、Vi 排列的已选属性数组）、`result`、`advance_result`、`receipt`、`retire_menu`、`retire_confirm` 和 `schedule`（空值或日期、蓝 SP、蓝属性三项）。指定 `await_day` 时另核对 `dialogue`。未读出的数值写 `null`，不能用 0 补齐。
- `actions.json` 分开记录原图尺寸、裁剪范围和是否缩放。仅对底部少量被裁掉的录像可设置 `bottom_clipped: true`，按宽度等比缩放并标记缺失行数。缺口留黑，不能当原生设备画面。
- `normal_da` 是同一天同一普通蓝课的帧标识数组，按拍摄顺序排列。每一帧都要独立读出第 2 日、非 SP 以及一致的日程。提供四张以上时，重试回放取不同画面做初读、复核及退局前检查，具体用图见 `retry_control.normal_reads`。
- 每条 `da_sequences` 记录 `id`、入课前的原图标识 `entry`、按时间排序的 `frames` 标识数组、先前选中蓝课的 `box`、`dance_before` 及 `expect`。先从 `entry` 核对体力、P 点和蓝属性，再从首次点蓝课后调用正式任务的 `reach(3)`，逐帧核对 `gain_at`、`obtained`、`last`、`taps`（帧标识、横坐标、纵坐标）和 `end`（第三日日程、`receipt`、`unconfirmed_date` 或 `clip_end`）。不会新开或放弃一局。

[副卡精刷 00:53](https://www.bilibili.com/video/BV1fZJG6SE53/?t=53) 的 +30、+60、+20 是预览，约 01:00 才出现属性结果。[日服进课事件 07:26](https://www.youtube.com/watch?v=9s4tn8hqnjI&t=446s) 的一段回放中，蓝属性从 292 经支援加到 304，课程再加 101，第三日日程读到 456。中途技能卡和支援对白都不能触发命中。连续 19 帧只模拟了预览确认、对白和完整结算三次点击。这里没有目标道具入手，不能用来证明目标命中率或实机退局成功率。

[普通蓝课和黄色 SP 同屏](https://www.youtube.com/watch?v=mVrVBwydlqQ&t=88s)时，取第 88.41、88.72、88.92、89.24 秒的画面，四次都确认蓝课为普通课，随后离线验证退局与重开。另取[目标道具入手](https://www.youtube.com/watch?v=BrgRjGLuvFk&t=116s)的三帧识别标题及效果。这是第 4 日，连续两帧确认为目标也应停在 `unconfirmed_date`，不计命中、不模拟点击。[课后事件](https://www.youtube.com/watch?v=z6WxOrrFIGM&t=98s)仍可能显示距考试 5 日，日期本身不足以证明课前取得。

### 首日拿到小饮料

[这局日服录像](https://www.youtube.com/watch?v=menYKwSUp3s&t=673s)先选支给。[11:16](https://www.youtube.com/watch?v=menYKwSUp3s&t=676s) 的支援事件弹出「ふわふわでもこもこ」，距考试 6 日，体力 35/35、230 P。[11:45](https://www.youtube.com/watch?v=menYKwSUp3s&t=705s) 距考试 5 日，35/35、310 P，Vo、Da 为 SP，Vi 为普通课。[12:40](https://www.youtube.com/watch?v=menYKwSUp3s&t=760s) 出现同一道具的效果和两瓶饮料，已是课程结束，不能算新入手。

要复查这样的样本，在同一清单中填写两对不同原图的标识。四张图都需要 `crop` 和 `header_crop`。对长屏录像，前者框住提示或课表，后者框住考试日期、体力和 P 点。都按原图标注，各自保持 9∶16，横向边界一致。程序核对同一原图的 SHA-256，分别识别日期和内容，保留两个裁剪框，不拼接界面。

```json
{
  "supply_receipt": {
    "receipt": ["psreceipt-676.50", "psreceipt-676.58"],
    "lessons": ["pslead-705.49", "pslead-706.37"]
  }
}
```

`supply_evidence` 要求首日两张图读到目标，第二日两张图各自认齐三门课、确认蓝 SP，同日状态相同。提供 `normal_da`、`--opening-frames` 和 `--home` 后还会执行 `supply_retry`。离线控制器将同一对真实提示分别放在两次选择支给后、领牌前。第一局接普通蓝课，应退局。第二局接蓝 SP，应在领完奖励后停止，不打开背包、不进入课程。这里仍替代了新开步骤，并组合了不同场次的奖励和日程，不能代表实机成功率。
