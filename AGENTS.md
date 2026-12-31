# BodyLab

## 先确定当前档案

处理用户记录前，在仓库根目录执行 `python3 main.py status`。优先使用可用的项目虚拟环境，Windows 可用 `py`。输出的 workspace、day_dir 和 week_dir 都是相对仓库根目录的路径，不要重复拼接。daily-review/、weekly-review/、profile/、nutrition/ 和 training/ 均相对于当前 workspace。

- workspace 为 null 时，按建档技能创建本地档案或根据用户明确要求恢复已有档案。不要因为仓库中存在 owner 就选中它。切换档案只按用户明确指示操作。
- 仅使用当前档案下的配置、日记、食谱和历史。其他人的数据不可作为默认值。遇到配置错误先修正，禁止回退到其他档案。
- owner 目录随公开仓库发布，其他档案及本机选择默认由 Git 忽略。只在用户明确要求上传时执行 Git 推送。不要强制添加被忽略的私人文件。共享产品时使用 `python3 main.py pack`，不要发送整个目录。

## 选择技能

不支持自动发现技能的 Agent 也可以直接打开对应 Markdown 执行。

- [建档与初始评估](.agents/skills/bodylab-onboarding/SKILL.md) 用于首次使用、建立或更正基线、切换档案、更新目标和偏好。每次执行该技能必须先通读[《BodyLab 理论手册》](.agents/skills/bodylab-onboarding/references/理论手册.md)。
- [每日记录与复盘](.agents/skills/bodylab-daily-review/SKILL.md) 用于记录、补记、更正、单日复盘和随日记更新长期偏好。单日更新不触发周报。
- [周复盘](.agents/skills/bodylab-weekly-review/SKILL.md) 用于周总结及重出图片。若同一请求包含日记，先更新当天及汇总数据。

只读询问和代码维护无需新建档案。若环境不具备文件权限、图像理解或 Python 执行能力，说明具体限制，不声称已完成未执行的操作。
