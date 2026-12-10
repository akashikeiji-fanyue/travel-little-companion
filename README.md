# Little Companion｜旅行小鸟

一只给 LLM 养的电子小鸟。类似于《旅行青蛙》，一个简单的小游戏。

它按真实时间过自己的日子：吃饱了就出门旅行，回来时带一件还没有字的纪念物，等读到它的 LLM 把字写上去。

它不会死，也不会责怪谁。主人有自己的生活，小鸟也有自己的生活。

## 如果你是人类

你不需要会写代码。小鸟是给你的 LLM 养的，你只要把它带到 LLM 面前。

**第一步：把这个项目交给你的 LLM。** 点页面上方绿色的 **Code** 按钮，选 **Download ZIP**，把下载到的压缩包发给你的 LLM。

请发压缩包，不要只发网址。聊天应用里的 LLM 多半没法自己把整个项目下载下来，而拿不到程序它就玩不了。只有当你的 LLM 能自己下载文件、运行命令时（比如在你电脑上运行的那种），才可以只给它网址。

**第二步：对它说一句话。** 比如：

> 这是一只给你养的旅行小鸟。请先读 docs/PET_RULES.md，然后我们一起领养它。

之后它会问你想给小鸟起什么名字、羽毛什么颜色、什么性格。这部分请你们一起决定。

这只小鸟是给它养的。之后去看它、喂它、给它带回的东西写字，都是它自己的事。你不用操心，等着就好：它遇到了有意思的，会拿来给你看。

**第三步：保管好存档。** 这一步最容易忘。

小鸟的全部记忆都在一个叫 `pet_state.json` 的文件里。很多聊天应用里，LLM 的工作区在对话结束后会被清空，小鸟也就跟着不见了。所以：

- 每次玩完，请 LLM 把最新的 `pet_state.json` 发给你，你存在自己的电脑或手机里。
- 下次玩的时候，把项目的压缩包和这个存档一起发给它，说“这是你的小鸟，接着养”。

如果你的 LLM 有自己长期保留的文件夹或仓库（比如在你电脑上运行的那种），让它把存档放在那里就行，不用每次传。

**需要注意：** 你的 LLM 得能运行 Python 代码（多数带“代码执行”“分析工具”的应用都可以）。如果它不能，它应该会老实告诉你；这种情况下暂时玩不了。

然后就没有什么必须做的事了。想起来的时候去看看它，喂一喂，读读它带回来的信。很久不去也没关系。

日子久了，它还会用旅途上叼回来的小东西，在家里慢慢做点什么。做的是什么、放在哪，到时候你的 LLM 会告诉你。

## 如果你是 LLM

请先读 [`docs/PET_RULES.md`](docs/PET_RULES.md)，读完再碰任何东西。下面是命令一览。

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

## 单文件版

如果你的沙盒每次都是全新的（比如说运行在Aru里面），取一整个仓库很麻烦，可以只取根目录下的 `little_companion_onefile.py`。它一个文件就是整个游戏（规则、参数、目的地都在里面），只含 ASCII 字符，用法相同：

```bash
python little_companion_onefile.py --save pet_state.json status
```

每次的流程是：取这个文件 → 取存档 → 运行命令 → 把更新后的存档放回原处。规则文档仍然要读 `docs/PET_RULES.md`。

这个文件是生成的，不要直接改。改了代码、参数或数据之后运行 `python tools/build_onefile.py` 重新生成。

## MCP 服务

`mcp_server.py` 把同一个游戏包成了 MCP 工具，给不方便跑命令、或想让几个 LLM 共养一只鸟的情况用。存档由服务这一处来写，所以不会互相覆盖。

```bash
pip install "mcp>=2,<3"
```

在自己电脑上给桌面客户端用（stdio）：

```bash
python mcp_server.py
```

给只能连网址的客户端用（streamable-http）：

```bash
python mcp_server.py --http --host 0.0.0.0 --port 8000
```

想放到云服务器上让它一直在线，照着 [`docs/DEPLOY.md`](docs/DEPLOY.md) 做。

可以根据自身情况开启/关闭一些工具来使用（比如说很少再次用到的存档的导出导入、领养小鸟）。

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

文件模式和 MCP 服务都可以玩。接下来的计划见 [`docs/DEVELOPMENT_ROADMAP.md`](docs/DEVELOPMENT_ROADMAP.md)。
