# HIF 选拔路线回放

2026-12-01 DMM PrintWindow 原图，720 × 1279，无裁切缩放。已检查没有昵称、账号或桌面内容。

覆盖奖励选择、领取展示、星星奖励、公开课程、授业效果预览、外出未选择和已选择页面。`cases.json` 保存逐图断言，`SHA256.json` 用于迁移校验。未选中与已选中的外出页面均含遮挡按钮模板的「トラブル追加」标记。

在产品实验分支运行 `tests/run_hif_selection_replay.py --fixtures <本目录> --output <新目录>`。使用真实 MaaFramework 5.13 识别和奖励选择调用链，输入仅记录到内存，不连接游戏。

exam1-turn1/turn2：同一次选拔考试的第 1、2 回合，覆盖三张手牌、强化标记和描边数字。原始 PrintWindow 游戏帧，720×1279，无桌面及玩家昵称。

exam1-turn3、exam1-turn4-memory 与 support-preview-*：连续考试中的支援临时强化、回忆再动与抽牌。数字标注：第3回合体力9、元气26、分数157；第4回合回忆触发后体力18、元气34、分数397。预览图中的 HUD 是待执行效果，不能当作当前状态。

exam1-five-hand 与 five-hand-detail-0..4：五张遮挡手牌及各槽位选中详情，核对卡名、强化状态与执行候选交接。support-preview-summer 覆盖效果说明单字换行、考试「スコア」与课程「パラメータ」同义表达，以及临时费用 4→3；support-preview-icon-overlap 覆盖图标 OCR 框和正文重叠。exam1-turn6 为 16 体力、39 元气、1241 分、剩余 5 回合，分数字形遮住头像下边框。

实验源码提供 `run_auto_gakumas_detail_replay.py` 时，Lab `policy-frame` 自动运行这些真实图片、完整手牌、HUD 与模拟器状态回归。外部库和 Python 由 `--upstream`、`--python` 指定。

reward-unknown 与 reward-unknown-detail-0..2：第 2 次选拔首日奖励，原小卡识别缺失，完整详情依次为ひなたぼっこ+、キラメキ、励まし。回放验证完整卡名与选中位置补全身份，以及错名、错位置拒绝。原始 720×1279 游戏截图，无裁切、昵称或桌面内容。

generation-before/after 与 generation-detail-0..3：第二次选拔第一场考试，青汁已确认消耗后，手牌新增手書きのメッセージ+。回放完整开局、饮料回执、四张详情及实际牌组 16→17；小标题 OCR 将末尾 + 误读为ャ时，由位置绑定的完整详情与唯一牌族校验确认。原始 720×1279 游戏帧，无账号或桌面内容。

support-preview-added-genki 与 support-preview-signature-ratio：支援追加元气 +1，以及心が跳ねるままに++ 的好印象转分倍率 320%→360%。回放保留原有满体力条件，只更新详情明确显示的效果。

covered-generated-hand 与 covered-generated-detail-0..3：四张重叠手牌，手書きのメッセージ+ 的浊点被邻牌遮挡，小标题识别为手書きのメッセーシ。以选中详情确认卡名和强化，再核对唯一牌族的可见前缀。无裁切缩放、账号或桌面内容。

final-turn-hand 与 final-turn-detail-0..4：五张重叠手牌，ゆめみごこち+ 的缩略名多识别一个浊点，选中详情名称正确。验证完整手牌及日文浊点交叉校验，无裁切缩放、账号或桌面内容。

pouch-unselected / green / yellow / red：首次选拔考试后的三选一 P 道具，实际颜色顺序为绿、黄、红。名称只在选中详情显示；真实 OCR 与四角选择框确认位置后领取。原始 720×1279 PrintWindow，无账号及桌面内容。

change-unselected / detail-0..2：第 10 日授业的换卡目标页，ゆるふわおしゃべり、イメトレ、本番前夜。验证选拔换卡入口与库拿卡评分，不把该页当普通领取页。原始 720×1279 PrintWindow。

owned-top-sixteen / owned-final-upgrade-badge：第 12 日 17 张持有卡，顶部 16 张和底部含最后一张强化 Tea 的画面。最后一张检测框因强化标记上移，需用前行已测边缘确定行位置，再验证四边，不能误取上一行边缘。原始 720×1279 PrintWindow，无裁切缩放。

exam2-initial-hand-detail：第二场考试开局本番前夜++，验证库中的レッスン開始時与游戏中的試験・ステージ開始時等义，保留触发时机、次数和效果。原始 720×1279 PrintWindow。

exam2-copies-hand / detail-0..4：第二场剩 11 回合，手中三张イメチェン+，永久牌库为两张普通、两张强化，其中额外强化来自支援。验证完整详情与副本数量绑定；临时效果不新增持有副本、不永久改写原牌。原始 720×1279 PrintWindow。

exam2-extra-turn：第二场使用私がスター后，主圆盘 10、胶囊 +1，总剩余 11 回合。用于策略 HUD 与 EX 计数一致性回归。原始 720×1279 PrintWindow。

exam2-wrapped-trigger：ワクワクが止まらない+ 的触发条件跨行，使用后面的「時、」不得被单字符图标过滤。原始 720×1279 PrintWindow。

exam2-base-cost-with-discount：ファンサの基本+ 的详情基础费用为 2，减费后的卡面费用为 1；模型应只应用一次减费，不能把详情费用当实付费用反推。原始 720×1279 PrintWindow。

exam2-five-digit-score：五位数分数遮挡头像下边框，用上边框与两侧定位：分数 15547、体力 40、元气 0、剩余 3+1。原始 720×1279 PrintWindow。

selection3-initial-deck：第三轮第一日、行动前的十张牌。selection3-day1-reward 及三张详情：やる気は満点、ふれあい+、止められない想い；剩余再抽选四次，原库完整奖励决策选择第一项。原始 720×1279 PrintWindow，无桌面内容。

selection3-exam1-*：第三轮首场考试，开局体力 9、元气 7、分数 0、剩余 10 回合；回忆首次用牌追加次数与抽牌，センブリソーダ、厳選初星ティー，以及实际属性和十回合倍率表。原始 720×1279 PrintWindow，仅游戏画面。

selection3-exam1-after-tea / after-smile：首场使用茶后及第一张笑顔の基本后。やる気均为 6，好印象从 0 到 2；原库比例坐标曾在前图错读やる気为 2。保存 720×1279 原图，用于状态栏坐标回归。

selection3-exam1-result：第三轮首场突破，14268 分，与确认历史终局回放一致。selection3-exam2-*：第二场开局，体力 9、元气 11、好印象 4、やる気 10、12 回合；实际属性、顺序、道具、饮料和回忆说明。720×1279 PrintWindow 原图。结果列表为游戏内 NPC，不含用户昵称或签名。

selection3-exam2-timed-percent：びしっとキメ顔++，好印象强化 270% 持续四回合，直接增加好印象后的倍率 130%。固定库为 200% / 100%；回放验证可见百分比改写 AST，保留条件、四回合时限和拥有牌身份。720×1279 原图。

selection3-exam2-zero-cost：两次支援强化后的盛り上げの基本++，详情标题费用区留白，卡面明确显示 0。回放同时要求空白费用标记区域和正确卡格的数字 0；不能把标题 OCR 空字符串单独当作零费。720×1279 原图。

selection3-exam2-result：第二场突破，190679 分。selection3-exam2-same-title-ratio：びしっとキメ顔+ 的当前触发倍率为 130%，固定库为 100%；即使名称完全相同，也核对已展开的效果文字。720×1279 原图，结果列表仅游戏内 NPC。

mascot-*：第二场选拔结束后的 P 道具定制，按钮为「実行する」，上下分别为旧、新道具。720×1279 PrintWindow 原图，包含未选中和三种候选详情；回放新道具标题、颜色后缀、选中框与确认流程。

selection3-exam3-*：第三轮选拔第三场，720×1279 PrintWindow 原图。包含 18 张实际牌组详情、回合表、属性、四瓶饮料、记忆、支援道具和首手。寝心地は良好在 Da 回合直接增加やる気后给予两回合好印象／やる気增量 +50%，每场一次。split-plus 中虹色ドリーマー+ 的小标题被 OCR 拆段并把 + 读成十；完整详情确定版本后再交叉核名。截图只包含游戏画面和 NPC。

selection3-exam3-select-tail：止められない想い选中后，SELECT 后方背景被 OCR 多读为 O；同一候选范围的标记判断须与运行时采集规则一致。720×1279 原图。

selection3-exam3-clipped-title/detail：五张重叠手牌的邻卡边界切断「オトメゴコロ」末尾可见字，OCR 将 コ 读为 ニ。完整详情与 SELECT 定位仍正确。保留完整手牌和五个对应详情，720×1279 原图。

selection3-exam3-followup-animation/after-followup：心が跳ねるままに触发后续强化，动画卡落在手牌区但 SKIP 尚未出现；结束后恢复五张手牌。用于验证每次决策前的可操作状态检查。720×1279 原图。

decoration-ribbon/flower/wing：第三场后饰品定制的三个预览；花ロボ 的 ロ 被 OCR 读为同形的 口，标题归一后按花、羽优先顺序选择。720×1279 原图，完整选择及确认调用链回放。
