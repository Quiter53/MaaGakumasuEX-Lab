# HIF 偶像选择回放

`hiro-michinaru.png` 来自用户授权的本机 HIF 实机运行，保存于 2026-11-30 UTC。画面为篠澤広「みちなるひろがる」的 HIF 准备页；没有玩家昵称、签名、账号标识或桌面内容。保持原 PNG 字节与 720×1279 尺寸，未裁切、未缩放。

`cases.json` 记录来源、大小、摘要和预期；`SHA256.json` 用于自动校验。覆盖旧偶像列表模板无法识别、HIF 页面与目标能识别，以及目标换成「ガラクタロード」后不应命中。负样本复用 Lab 的手牌和编队图片。

所选产品源码包含 `tests/run_hif_idol_selection_replay.py` 时，`lab.py test` 自动执行实际 MaaFramework 识别和调用链。也可单独运行：

```powershell
.\.venv\Scripts\python.exe <产品源码>/tests/run_hif_idol_selection_replay.py --image fixtures/hif-idol-selection/hiro-michinaru.png --fixtures fixtures --output outputs/hif-idol-replay
```

离线控制器只记录点击，不发送实机输入。该图用于回归，不作为独立识别准确率评估或 YOLO 训练集。
