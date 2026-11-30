# 历史四槽饮料奖励页

`reward-four-slots-20261014.png` 来自 2026-10-14 饮料识别问题的用户反馈。历史 `probe.py` 从窗口截图按 `[2,45,722,1325]` 裁出 720×1280 游戏区域；本次迁移原样复制已有 `incident.png`，不再裁切或缩放。画面没有玩家昵称、签名、账号标识或桌面内容。

此图的四个饮料槽全部占用，预期 `_scan_drink_state` 返回 `full=true`、`occupied=[0,1,2,3]`、`unknown_inventory=[]`。它用于检查原有四槽兼容性，不能代替本次三槽奖励页正样本。固定摘要及来源见 `SHA256.json`、`cases.json`。

所选源码包含 `tools/replay_drink_reward.py` 时，`lab.py test` 自动执行实际 MaaFramework 和原扫描调用链；单独回放：

```powershell
.\.venv\Scripts\python.exe <产品源码>/tools/replay_drink_reward.py --image fixtures/hif-drink-reward/reward-four-slots-20261014.png --output outputs/hif-drink-reward.json
```

控制器不发送实机输入。
