# HIF 三槽饮料满额回放

两张图来自用户授权的本机 HIF 实机运行，保存于 2026-11-30 UTC：`overflow-top.png` 是饮料上限弹窗顶部，`overflow-bottom.png` 是滚动后的底部。底部三瓶已有饮料均被选中，按钮下方显示「あと0個選択」；该角色此时只有三个饮料槽。

保持原 PNG 字节与 720×1279 尺寸，未裁切、未缩放。画面只含游戏内容，没有玩家昵称、签名、账号标识或桌面内容。`cases.json` 保存来源与预期，`SHA256.json` 保存固定摘要。

回归应按真实可见卡槽和选择状态处理满额弹窗，不能固定凑四瓶。两张静态图可检查识别和离线动作目标，连续滚动与点击由离线控制器模拟。

所选产品源码包含 `tools/replay_drink_overflow.py` 时，`lab.py test` 自动执行。单独回放：

```powershell
.\.venv\Scripts\python.exe <产品源码>/tools/replay_drink_overflow.py --top fixtures/hif-drink-capacity/overflow-top.png --bottom fixtures/hif-drink-capacity/overflow-bottom.png --output outputs/hif-drink-capacity.json
```
