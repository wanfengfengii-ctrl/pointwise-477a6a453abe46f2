# 双景陶艺示范课

这套服务帮助社区陶艺教室核对两路样片、组织远程示范，并从实际画面为学员制作课后复盘。素材是带原号和操作步骤的元数据。学员观看入口返回当前实际采用的画面出处与实显号。

## 运行

需要 Python 3.11 标准库。在物化后的项目根目录执行完整回归和环回演示。

```sh
python3 -B check_project.py
python3 -B -m tests.scenario
```

服务可分别启动。以下命令各使用一个终端，在同一项目根目录执行。两个画面端使用同一实显库，场控使用自己的业务库。

```sh
python3 -B -m output.service --db ./outputs.sqlite --channel overhead --port 8111
python3 -B -m output.service --db ./outputs.sqlite --channel side --port 8112
python3 -B -m desk.service --db ./desk.sqlite --port 8110 --overhead-port 8111 --side-port 8112
```

服务绑定 `127.0.0.1`。各入口使用 JSON，POST 请求发送 JSON 对象。`overhead` 为俯拍，`side` 为侧拍。业务状态见响应的 `status` 字段。未知记录使用 HTTP 404，非法输入使用 400，身份或业务状态冲突使用 409。待查、确定未切、不相容和复盘未就绪各有独立状态。

## 备课与校样

| 方法与路径 | 输入 | 结果 |
| --- | --- | --- |
| `POST /materials` | `asset`、`batch`、`channel`、`name`、`steps` | 登记及原样复领素材 |
| `GET /materials` | `asset` | 按原号读取素材和步骤 |
| `POST /freeze` | `batch` | 固定批次精确素材快照 |
| `GET /candidates` | `batch` | 共同步骤非空的两路组合与出处 |
| `POST /decisions` | `batch`、`overhead`、`side`、布尔值 `approved` | 保存或撤销确切组合的审定 |
| `POST /releases` | `batch`，可选 `pairs` | 固定指定批准组合。省略 `pairs` 时使用当前批准集 |
| `GET /releases` | `release` | 按整数发布号查固定表 |
| `POST /sample` | `{}` | 初始化并领回固定样例发布 |

`pairs` 为数组，每项按 `[俯拍原号, 侧拍原号]` 提交。共同步骤按俯拍第一次出现的顺序列出，位置从 1 起算，保留每次重复位置。发布校验全部组合，空集合、无共同步骤、错通道、跨批或未经批准的组合均使发布整体失败。素材原号同参可复领，冻结后不能追加新素材。样例初始化与成功标记一起提交，重开后复领原发布号。已有同号异参素材会使首次初始化整体回滚。

## 开课、切换与观看

场控用 `POST /start` 提交 `lesson`、整数 `release`、`overhead` 和 `side`。两路首显完成后返回 `opened` 和 `opening`，中途失答返回 `pending`，可同参续办。开场用过的发布及初始组合保存在课次内。表外开场退回 `opening_incompatible`。

场控用 `POST /switch` 提交 `lesson`、`request`、`channel` 和 `target`。课内请求号 `@opening` 保留给首显。成功返回 `applied`、目标和原 `position`。配对不明返回 `pending`，查实不相容返回 `incompatible`。原号异参返回 `request_conflict`。

`POST /status` 接收 `lesson`、`request` 和可选布尔值 `settle`。查已授权原单时，默认只查询端侧已有结局。显式 `settle: true` 要求端侧查结。已有实显时复领 `applied`。未实显时可取得排他的 `not_applied`，以后迟到的原指令仍复领该结局。尚未授权的待查单按本课的配对表重新判定，可在相容时继续同一原单。已完成的原单保持原结果，即使后来另一次切换改变了画面。

学员直接从各画面端请求 `GET /watch?lesson=课次`。首显齐备前返回 `not_visible`。`visible` 带课次、端别、原单、实显号和出处。内置样例允许 A0/B0、A1/B0、A0/B1、A0/B2 和 A1/B2。

## 收场与复盘

场控用 `POST /close` 提交 `lesson`。未结清时返回 `pending` 和原单清单，待相关原单查实后重试。关闭结果含俯拍和侧拍各自最后实显号，重复关闭复领原界限。

助教请求 `GET /review?lesson=课次`。成功交付固定复盘号、实际组合段、段内两路实显及原步骤索引。各段以两路齐备后的整数实显位置表示闭区间。同一素材再次切入会留下实显记录，组合未变化时延续原段。通过 `GET /review/sources?lesson=课次&step=提壁` 可查指定步骤在各段所用原片里的位置。没有正式收场或界内历史不齐时返回 `not_ready`。

画面端内部 HTTP 路径由场控调用。`POST /load` 接收课次、发布号与 `source`，`POST /opening` 接收课次并提交首显。`POST /take`、`GET /outcome`、`POST /settle` 都以课次、通道、原单和目标核对身份，`/take` 同时携带 `source`。`GET /boundary` 按课次读取该端历史上界，`GET /history` 以 `lesson`、`through` 读取上界内的实显事件。这些端侧入口由课次场控协调，学员读取使用 `/watch`。

回归按登记、校样、开课、切换、学员观看、收场、复盘走完整 HTTP 链。演示在临时目录内开课，按 A1、B2、A0 切换并收场，重开服务后查回四段实显及其出处。
