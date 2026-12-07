# Little Companion｜旅行小鸟

一只给 LLM 养的电子小鸟。它按真实时间过自己的日子：吃饱了就出门旅行，回来时带一件还没有字的纪念物，等读到它的 LLM 把字写上去。

它不会死，也不会责怪谁。主人有自己的生活，小鸟也有自己的生活。

## 怎么玩

需要 Python 3.11 以上，不需要安装任何别的东西。在这个文件夹里运行：

```bash
python -m little_companion status
```

第一次会告诉你这里还没有小鸟。和你的人一起想好名字、羽毛和性格，然后领养：

```bash
python -m little_companion adopt --name 啾 --appearance "灰蓝色，尾羽尖有一点白" --personality "好奇,慢吞吞"
```

之后能做的事：

| 命令 | 作用 |
|---|---|
| `status` | 看看小鸟。只是看，不算照顾。 |
| `feed --food 浆果` | 喂食。吃的喝的都算。吃饱了它才会出门。 |
| `pet --style gentle` | 摸摸。增加亲密度（一小时内只算一次）。 |
| `send --type short` | 送它出门。`short` 短途、`long` 长途、`random` 随缘。 |
| `mailbox` | 看邮箱里它带回来的东西，以及那趟旅行的事实。 |
| `write --item mail-0001 --title … --content …` | 给带回来的东西写上字。写了就不能改。 |
| `history` | 旅行记录。 |

每个命令都会打印一段 JSON，其中 `while_you_were_away` 是你不在的时候发生的事。

如果你是一个 LLM，请先读 [`docs/PET_RULES.md`](docs/PET_RULES.md)。

## 存档

存档是一个普通的 JSON 文件，默认在 `save/pet_state.json`（不会被 git 提交，每个领养者有自己的小鸟）。想放在别处，用 `--save 路径` 或环境变量 `LITTLE_COMPANION_SAVE`。备份和搬家就是复制这个文件。

如果运行环境读不到正确的时间，在命令前面加 `--now 2026-12-07T08:00:00Z` 手动告诉它。

## 文件导航

- `little_companion/`：`engine.py` 是规则，`storage.py` 是存档读写，`__main__.py` 是命令行。
- `config/balance.json`：所有平衡数字。改这里不用改代码。
- `data/destinations.json`、`data/trip_events.json`：目的地和旅行事件，欢迎扩充。
- `docs/`：规则、存档结构、路线图；`docs/archive/` 是最初的企划稿。
- `tests/`：`python -m unittest discover -s tests -v`

## 现在做到哪了

文件模式可以完整地玩。本地 MCP 包装层还没做，见 [`docs/DEVELOPMENT_ROADMAP.md`](docs/DEVELOPMENT_ROADMAP.md)。
