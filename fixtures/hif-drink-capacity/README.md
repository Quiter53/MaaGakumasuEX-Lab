# HIF 三槽饮料满额回放

两张图来自用户授权的本机 HIF 实机运行，保存于 2026-11-30 UTC：`overflow-top.png` 是饮料上限弹窗顶部，`overflow-bottom.png` 是滚动后的底部。底部三瓶已有饮料均被选中，按钮下方显示「あと0個選択」；该角色此时只有三个饮料槽。

保持原 PNG 字节与 720×1279 尺寸，未裁切、未缩放。画面只含游戏内容，没有玩家昵称、签名、账号标识或桌面内容。`cases.json` 保存来源与预期，`SHA256.json` 保存固定摘要。

回归应按真实可见卡槽和选择状态处理满额弹窗，不能固定凑四瓶。两张静态图可检查识别和离线动作目标，连续滚动与点击由离线控制器模拟。

所选产品源码包含 `tools/replay_drink_overflow.py` 时，`lab.py test` 自动执行。单独回放：

```powershell
.\.venv\Scripts\python.exe <产品源码>/tools/replay_drink_overflow.py --top fixtures/hif-drink-capacity/overflow-top.png --bottom fixtures/hif-drink-capacity/overflow-bottom.png --output outputs/hif-drink-capacity.json
```

## 重复黑醋与列表末端

`duplicate-vinegar-window.png` 为 2026-12-08 用户反馈的窗口截图（570×1017），不是设备原图。没有昵称、签名或账号标识，右下角保留远程画面性能浮层。回放明确裁切 `(8,35,558,1013)` 后缩放为 720×1280；验证上限页、未勾选果汁、两瓶已勾选黑醋及滚动条，不能据此声称验证了未提供的滚动后原图。日志确认末端文字移动约 27 像素而瓶间距约 252 像素；产品测试覆盖重复行的多解位移、稳定滚动条消歧、弹性变化拒绝，以及外层失败回跳。

回放同时将这三帧交给实际错误恢复路径：Maa 识别剩余数量和「残す」按钮，记录模拟点击坐标，再用非目标实图检查退出判定与误点拒绝。没有连接用户设备；点击和页面切换由离线控制器模拟。
