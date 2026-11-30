# HIF 首回合实验识别

`hiro125-first-turn.png` 是本次用户授权实机运行保存的广125本战首回合画面，尚未出牌。保持原 PNG 字节与 720×1279 尺寸，没有桌面、玩家昵称或账号信息。

固定预期：体力7、元气13、玩家分数0、剩余9回合；从左到右为「アイドル魂」#158、「本番前夜+」#131、「輝くキミへ+」#305。对手显示分数不应读成玩家分数；假名近似匹配仍须区分强化版本。

本组依赖外部实验源码和独立 Python，只在显式调用 `policy-frame` 时运行，不增加普通产品测试的安装依赖：

```powershell
.\.venv\Scripts\python.exe lab.py --source <实验分支源码> policy-frame --upstream <固定上游源码> --python <实验虚拟环境/python.exe> --output outputs/hif-policy-frame
```

入口先校验图像 SHA256，再执行真实 MaaFramework OCR、原 ONNX 手槽定位及实验适配，逐项检查固定预期。完整输出和外部依赖版本存于本次 outputs 目录，控制器不发送游戏输入。该图不证明完整培育或整场策略得分。
