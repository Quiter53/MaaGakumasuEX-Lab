# HIF 本战自动资料读取样本

游戏原图为 DMM PrintWindow 的 720×1279 帧，未裁切或缩放。包含组曲广的持有卡、专精、回忆能力、P 道具、当前属性、回合顺序、状态和饮料详情。

`inventory.json`、`profile.json`、`battle.json` 引用同目录原图，回归时重新运行 MaaFramework OCR，不直接信任保存的文字。额外样本覆盖动画遮挡、头像边框与舞台灯光相连、回合指针、手帐关闭动画和第一场结算接续。

运行：`python lab.py --source <实验源码> policy-frame --python <策略Python> --upstream <固定上游源码> --output <输出目录>`。

来源与预期结果见 `provenance.json`，文件摘要见 `SHA256.json`。本数据集只包含游戏画面，不含桌面、日志或账号资料。

`round2.json` 保存第二场的 22 张持有牌及多页回合表；回放核对完整 12 回合，包含效果图标与文字框重叠的 OCR 样本。
