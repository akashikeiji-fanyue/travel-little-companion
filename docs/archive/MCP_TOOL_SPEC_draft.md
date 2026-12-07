# MCP_TOOL_SPEC｜本地 MCP 接口草案

本文件描述目标接口，不代表工具已经实现。所有工具在执行前都必须调用统一的 `advance_time()` 结算流程。

## Resources

### `pet://rules`
返回 `docs/PET_RULES.md` 内容，供模型理解玩法规则。

### `pet://state`
返回当前宠物存档的只读视图。读取前应执行时间结算，但查询不能更新 `last_care_at`。

### `pet://destinations`
返回当前启用的旅行目的地列表。

## Tools

### `get_pet_status`
**作用：** 结算时间并返回当前状态、当前地点、旅行状态和近期事件。

输入：无。

返回建议字段：`pet_name`、`satiety`、`affection`、`mood`、`location`、`current_trip`、`recent_events`、`unread_mail_count`。

### `pet_pet`
**作用：** 抚摸小鸟。

输入：
- `style`（可选）：`gentle` / `playful` / `hug`

效果：增加亲密度，更新 `last_care_at`，记录事件。亲密度增量由 config 控制。

### `feed_pet`
**作用：** 喂食。

输入：
- `food`（可选）：食物名称或类别

效果：增加饱足度并记录事件。食物名称可以被用于叙述，不应影响未定义的复杂营养系统。

### `offer_water`
**作用：** 提供饮水。

输入：无。

效果：增加饱足度并记录事件。

### `let_pet_rest`
**作用：** 让小鸟休息。

输入：无。

效果：恢复少量饱足度或记录休息事件。若小鸟正在旅行，不应凭空将其传送回家；是否允许休息由游戏规则决定。

### `start_trip`
**作用：** 开始旅行。

输入：
- `trip_type`：`short` / `long` / `random`

效果：仅在小鸟位于家中且没有进行中的旅行时可用。服务器选择旅行时长与目的地，保存 `current_trip`，返回出发信息和预计返家时间。

### `check_mailbox`
**作用：** 查看收件箱。

输入：
- `unread_only`（可选，默认 true）

效果：返回已保存的纪念物列表。读取操作可标记 `read`，但不改变亲密度。

### `save_travel_note`
**作用：** 保存 LLM 根据结构化旅行事件创作的日记 / 信件正文。

输入：
- `trip_id`
- `item_type`：`postcard` / `letter` / `photo_note` / `travel_diary`
- `title`
- `content`

效果：将内容存入邮箱或旅行档案。服务端必须验证 `trip_id` 存在且已完成，防止为不存在的旅行保存纪念物。

## 通用约束

1. 工具返回应同时包含成功状态和最新状态摘要。
2. 数值变化由服务端计算，不接受 LLM 直接传入任意 `satiety` / `affection` 新值。
3. 所有数值限制在 0–100。
4. 所有写入使用原子写文件（临时文件 + rename），避免写入中断损坏 JSON。
5. 第一版单用户、单存档、单写入者；暂不支持并发写入。
6. 不要在工具失败时返回成功叙述。
