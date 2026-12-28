---
name: bodylab-onboarding
description: 在 BodyLab 首次建档、切换或恢复档案、更新个人目标和饮食偏好。新用户发来第一条日记且尚未建档时也适用。已选档案的日常记录和周报交给对应技能。
---

# BodyLab 建档

在项目根目录运行 `python3 main.py status`，Windows 可用 `py main.py`。以下命令只操作本机。每次依据命令返回的 workspace 访问文件，禁止从其他档案借用历史、目标、照片或默认习惯。

## 选择或创建

- 已有活动档案就复用。用户明确要求切换或恢复时执行 `python3 main.py use 名称`，不要自动切换到 owner。owner 是仓库公开数据，只有明确要求使用这份历史时才能选择。
- 没选档案时，若用户说延续旧档案，只列 workspaces/ 下的目录名供选择，不要猜测身份。首次建档运行 `python3 main.py init`，默认 local。独立新增使用 `python3 main.py init 名称`。重名时先核对，不覆盖。用 --timezone 指定用户提供的 IANA 时区，例如 Europe/Paris。用 --start YYYY-MM-DD 指定首次记录日期，默认今天。日期按用户当地时间。首周从该日期所在周一算起。
- 用户已发来一餐或睡眠时，先用空目标档案记录已知事实，不要用问卷阻塞。用户只问功能时不建档。

## 最少信息

用简短对话了解目标、训练经验、可用时间和器械、偏好与限制。按需了解年龄、身高、体重、活动量和适用的估算方式。已有信息不重复问，敏感信息可跳过。不要求真实姓名、照片或证件。未提供的信息不填，不将示例目标写为用户目标。

只编辑返回目录中的 settings.json，保留已有字段。

- timezone 为 system 或 IANA 名称。start_date 为实际开始日，修改会影响周次，先核对已有周报。
- goal 写用户目标。profile 可放 age_at_start、height_cm、activity 和训练条件。preferences 可放 meals、supplement、water、training、measurements 等约定。提供固定餐的份量和营养时记入当前档案食谱/。
- nutrition 是目标历史数组。用户确定目标时按生效日新增一项，from 用 YYYY-MM-DD，kcal、protein_g、carbs_g、fat_g 为数值，未知项省略。更正同一天时合并。不要把建议直接变成执行目标。无目标也能记录和统计。
- 仅用户希望制定计划时，根据本人情况提出建议，说明依据和假设。涉及疾病、用药、伤痛等不自行诊断或开处方。不要照搬别人的热量和减重周期。

重新运行 `python3 main.py status` 验证档案、日期及目标。说明当前数据是否会被 Git 跟踪，提供一句可直接使用的记录示例。用户已提供数据时，继续执行每日技能。
