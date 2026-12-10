# DATA_SCHEMA｜存档结构

存档版本 `0.3.0`。空白模板由 `little_companion/storage.py` 的 `new_state()` 生成。所有时间都是 ISO 8601 UTC，例如 `2026-12-07T08:00:00Z`。

存档是给人和 LLM **读**的。**写**请交给程序。

## 顶层

| 字段 | 说明 |
|---|---|
| `schema_version` | 存档格式版本。程序遇到不认识的版本会拒绝读取，不会覆盖。 |
| `pet` | 身份：`pet_id`、`name`、`species`、`appearance`、`personality`、`adopted` |
| `stats` | `satiety` 饱足度、`affection` 亲密度，都是 0–100（内部保留小数，显示时取整） |
| `state` | 见下 |
| `timestamps` | 见下 |
| `travel_history` | 已完成的旅行，按时间顺序 |
| `mailbox` | 小鸟带回来的东西，和它自己做好的东西 |
| `materials` | 旅途中叼回来的小材料。每条：`material_id`、`zh`、`trip_id`、`place_zh`、`used_in`（用在哪样东西里，没用过是 `null`） |
| `craft` | 正在做的那样东西，没有在做时为 `null`。见下 |
| `crafts` | 做好的东西，永远留着。每条：`craft_id`、`kind`、`made_for`、`materials`、`started_at`、`finished_at`、`home_hours`、`mail_item_id` |
| `event_log` | 最近发生的事，最多保留 50 条 |

平衡参数不在存档里，在 `config/balance.json`。

## `state`

| 字段 | 说明 |
|---|---|
| `mood` | 由程序推导：`happy` `calm` `curious` `sleepy` `tired` `homesick` `playful` |
| `location` | `home` 或 `away` |
| `current_trip` | 不在旅行时为 `null`；旅行中包含 `trip_id`、`trip_type`、`started_by`（`self` 自己走的 / `caretaker` 被送走的）、`started_at`、`return_at`。**没有目的地**，回家那一刻才决定。 |
| `wanderlust_at` | 它下一次想出门的时刻 |
| `wants_to_travel` | 想出门但肚子不够饱，正在家里等 |
| `care_clock_hours` | 在家且没人照顾的累计小时数。旅行时不走，被摸或被喂时归零。超过宽限期后亲密度才开始慢慢掉。 |

## `timestamps`

| 字段 | 说明 |
|---|---|
| `created_at` | 领养时间 |
| `last_simulated_at` | 上次结算到的时刻 |
| `last_care_at` | 上次被喂或被摸。看状态不算。 |
| `last_pet_at` | 上次计入亲密度的摸摸（用于一小时冷却） |
| `last_returned_at` | 上次旅行回来的时刻 |

## `travel_history` 的一条

`trip_id`、`trip_type`、`started_by`、`started_at`、`ended_at`、`destination_id`、`place_zh`、`place`、`tags`、`first_visit`、`visit_count`、`facts`（`event` 发生的事、`weather` 天气、`moment` 时刻）、`material`（这趟叼回的材料，没有则为 `null`；0.3.0 之前的旅行没有这个字段）、`mail_item_id`。

## `craft`

| 字段 | 说明 |
|---|---|
| `craft_id` | 例如 `craft-0001` |
| `kind` | 哪一类东西（挂着的、垫着的、摆着的……）。做好之前不对外展示。 |
| `made_for` | `self` 给自己用的 / `home` 给这个家的 / `you` 给照顾者的。开始做的那一刻按亲密度定下，之后不变。 |
| `materials` | 用了哪些材料，各自来自哪里 |
| `started_at` | 开始做的时刻 |
| `hours_done`、`hours_needed` | 已经做了多少小时、一共要多少小时。只在它在家时走，不会倒退。 |
| `next_distraction_at` | 做到第几个小时会分一次心。分心只记一件小事，不拖慢进度。 |

## `mailbox` 的一件

| 字段 | 说明 |
|---|---|
| `item_id` | 例如 `mail-0001` |
| `type` | `postcard` `letter` `photo_note` `souvenir_note` `travel_diary`，或它自己做的 `handmade` |
| `trip_id`、`destination_id`、`created_at` | 来自哪趟旅行。`handmade` 的这两项是 `null`。 |
| `craft_id` | 只有 `handmade` 有，指向 `crafts` 里的那一条 |
| `title`、`content` | 刚带回来时是 `null`，由 LLM 用 `write` 写上。`handmade` 的 `title` 是它的名字，`content` 是它的样子。 |
| `written`、`written_at` | 是否已经写上字。写了就不能改。 |
| `read` | 写好之后是否被 `mailbox` 展示过 |

## 改格式的时候

任何字段调整都要提高 `schema_version`，并在 `storage.py` 的 `migrate()` 里写迁移。0.1.0 是企划阶段的样例，没有真实存档，所以没有迁移。

- `0.2.0` → `0.3.0`：补上空的 `materials`、`craft`、`crafts`。读到旧存档时自动升级，下一次保存时写回；原有内容一个字都不动。
