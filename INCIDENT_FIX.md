# 两种错播的根因与修复简记

## 现象与根因

1. **回包丢失后的表外组合（A1/B1 实显）**
   - 俯拍 A1 的 `/take` 已在画面端实显，但场控回包丢失，场控库里该单仍是
     `pending`。
   - 旧 `desk/switches.py` 授权新切换时只取对端“最近已确认”画面
     （`latest_confirmed_target`，失答时回落开场画面 A0），于是侧拍 B1 按
     A0/B1 通过校样并直接实显，产生固定配对表外的 A1/B1。
   - 根因：授权只看对端的单一“确认画面”，没有把对端待查单的可能画面纳入。

2. **确定未切后迟到指令仍被实显**
   - `/settle` 当时只回一帧 `not_applied`，画面端不留任何痕迹。
   - 服务重开后，网络中滞留的原 `/take` 到达，端侧照常追加 `display_events`，
     迟到指令再次实显，破坏“not_applied 以后迟到原指令复领同一结局”的约定。
   - 根因：端侧缺少持久的“未实显围栏”。

## 修复

### 场控（desk）

- 新增 `desk/resolution.py`，保守授权：一次切换只有在与对端**所有可能画面**
  （已确认画面 + 对端全部待查目标）都能在本课固定配对表内成组时才实显；
  全部不相容判 `incompatible`；存在部分相容则保持 `pending` 等待查实。
- `desk/switches.py` 改用 `judge_request` 授权；每次 `/switch` 与 `/status`
  结局更新后调用 `resolve_pending`，按**原号**重判所有待查单，相容的级联办理、
  不相容的落 `incompatible`。样例中 B1 因与 A1 不相容而等待，B2 与 A0/A1
  都相容故照常实显；查实 A1 已切后 A1 按原号领回实际画面与实显号，B1 判
  不相容；查实未切后 B1 自动重判为可实显。
- 本次调用刚尝试过的原单（回包丢失场景）不在同轮级联里重试，保留失答语义，
  由后续显式 `/status` 或同参续办查结。
- 同号同参续办/复领、同号异参 `request_conflict` 的既有规则保持不变。

### 画面端（output）

- 输出库新增 `settled_takes` 表（`studio_db.OUTPUT_SCHEMA`），`/settle` 把
  `not_applied` 落成持久围栏（`output/settlement.py`）。
- `output/take.py` 的 `/take`、`/outcome` 在查询实显前先查围栏：命中则复领
  `not_applied`，同号异参返回 409；迟到原指令因此永远不能再实显，重开后仍然
  有效。学员 `/watch` 与课后复盘只读取真实 `display_events`，故只反映实际画面。

## 实测

- `python3 -B check_project.py`：20 个用例全部通过（原 15 个回归/演示保留，
  新增 `tests/test_conservative_switch.py` 5 个回归 v10–v14）。
- `python3 -B incident.py`：两个时点的观看、回执、复盘与期望完全一致，退出码 0。
  - reply：B1 等待（观看保持 A1/B0），B2 实显（A1/B2），查实后 B1 `incompatible`，
    复盘为 A0/B0 → A1/B0 → A1/B2，无 A1/B1。
  - late：B1 先等待，`not_applied` 后实显（A0/B1），重开后迟到 A1 复领
    `not_applied`，俯拍历史仅 `@opening`，复盘为 A0/B0 → A0/B1。
- `python3 -B -m tests.scenario`：原环回演示（A1、B2、A0 四段）不变。
