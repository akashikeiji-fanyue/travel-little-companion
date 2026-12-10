"""旅行小鸟的 MCP 服务。它只是给同一个游戏引擎开了一扇门，规则一行都没有重写。

需要先安装官方 SDK（2.x）：  pip install "mcp>=2,<3"

在自己电脑上给桌面客户端用（stdio）：
    python mcp_server.py

给只能连网址的客户端用（streamable-http）：
    python mcp_server.py --http --host 0.0.0.0 --port 8000

环境变量：
    LITTLE_COMPANION_SAVE           存档路径（和命令行版相同）
    LITTLE_COMPANION_MCP_PATH       网址里的路径，默认 /mcp。放到公网时请换成一串别人猜不到的字符，
                                    例如 /bird-3f9a...，它就是钥匙。
    LITTLE_COMPANION_GITHUB_REPO    没有持久磁盘时，把存档放进一个 GitHub 仓库。详见 github_store.py 开头。
    LITTLE_COMPANION_ALLOWED_HOSTS  放到公网时填你的域名，多个用逗号隔开，例如 bird.example.com
"""

from __future__ import annotations

import argparse
import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from little_companion.__main__ import build_parser, run
from little_companion.storage import GameError, default_save_path, load_state, migrate, save_state

import github_store

ROOT = Path(__file__).resolve().parent
_lock = threading.Lock()  # 这个服务是存档唯一的写入者，一次只做一件事
_store = github_store.from_env()  # 没设置就是 None：存档放在本机文件里
if _store:
    os.environ["LITTLE_COMPANION_SAVE"] = str(_store.local)


@contextmanager
def _session():
    """一次只做一件事。存档在 GitHub 上时：做之前取最新的，做完有变化就写回。写回失败会让整个动作报错。"""
    with _lock:
        if _store:
            _store.pull()
        yield
        if _store:
            _store.push()


def _failed(e: Exception) -> dict:
    if isinstance(e, GameError):
        return {"ok": False, "error": e.code, "message": e.message, "saved": False}
    return {"ok": False, "error": "io_error", "message": f"读写存档失败：{e}", "saved": False}

server = MCPServer(
    "little-companion",
    title="旅行小鸟",
    instructions=(
        "一只按真实时间生活的旅行小鸟。它有自己的日子：吃饱了会自己出门，回来时带一件还没有字的东西。"
        "每次来，先调用 pet_status：返回里的 while_you_were_away 是你不在时它真实经历的事，hints 会告诉你现在有什么可做。"
        "它在家时可以 feed_pet、pet_pet，它自己也会用旅途带回的材料慢慢做些小东西；mail_awaiting_writing 不为空时，用 check_mailbox 看它带回的事实，"
        "再用 write_travel_note 把字写上去。其余工具很少用到。"
        "从没照顾过它的话，先调用一次 read_rules。"
        "数值、时间和它去了哪都由服务决定，不要自己编；你负责讲故事和写信。"
        "ok 为 false 表示没有成功、没有保存，请照实说。很久不来也没关系，它不会有事。"
    ),
)


def _play(*argv: str) -> dict:
    try:
        with _session():
            result = run(build_parser().parse_args(list(argv)))
        result.pop("saved_to", None)
        if _store:
            result["saved"] = _store.last_pushed
        result["storage"] = _store.where if _store else "local file"
        return result
    except (GameError, OSError) as e:
        return _failed(e)


@server.tool()
def read_rules() -> str:
    """【只需读一次】完整的规则。第一次照顾小鸟之前读；之后不必每次都读。"""
    return (ROOT / "docs" / "PET_RULES.md").read_text(encoding="utf-8")


@server.resource("pet://rules", mime_type="text/markdown")
def rules_resource() -> str:
    """旅行小鸟的规则"""
    return read_rules()


@server.tool()
def pet_status() -> dict:
    """【每次来先用这个】看看小鸟现在怎么样、你不在时发生了什么、现在有什么可做。只是看，不算照顾。"""
    return _play("status")


@server.tool()
def adopt_pet(name: str, appearance: str = "", personality: str = "") -> dict:
    """【只在还没有小鸟时用】领养。名字、羽毛样子、性格请和你的人一起决定。personality 用逗号隔开几个关键词。领养后请读一次 read_rules。"""
    argv = ["adopt", "--name", name, "--personality", personality]
    if appearance:
        argv += ["--appearance", appearance]
    return _play(*argv)


@server.tool()
def feed_pet(food: str = "") -> dict:
    """【日常】喂小鸟（吃的喝的都算）。吃饱了它才会出门旅行，所以喂它就是在给它攒下一趟旅行。food 只用于讲故事。它不在家时喂不到。"""
    return _play("feed", *(["--food", food] if food else []))


@server.tool()
def pet_pet(style: str = "gentle") -> dict:
    """【日常】摸摸小鸟，增加亲密度（一小时内只算一次）。style: gentle / playful / hug。它不在家时摸不到。"""
    if style not in ("gentle", "playful", "hug"):
        style = "gentle"
    return _play("pet", "--style", style)


@server.tool()
def send_pet_off(trip_type: str = "random") -> dict:
    """【偶尔】送小鸟出门旅行。通常不需要：吃饱了它会自己走。trip_type: short（8–12 小时）/ long（24–48 小时）/ random。去哪里要等它回来才知道。"""
    if trip_type not in ("short", "long", "random"):
        return {"ok": False, "error": "bad_trip_type", "message": "旅行类型只能是 short、long 或 random。", "saved": False}
    return _play("send", "--type", trip_type)


@server.tool()
def check_mailbox(include_read: bool = False) -> dict:
    """【它回来之后用】看邮箱：小鸟从旅途带回来的东西和那趟旅行的事实（去了哪、天气、时刻、发生的一件事、顺手叼回的材料），以及它在家自己做好的东西和它的事实（哪一类、为谁做的、用了哪些材料）。还没有字的等你来写。不会凭空多出东西。"""
    return _play("mailbox", *(["--all"] if include_read else []))


@server.tool()
def write_travel_note(item_id: str, title: str, content: str) -> dict:
    """【它回来之后用】给邮箱里的一件东西写上字（例如 item_id=mail-0001）。旅途带回的，写信或日记；它自己做的（type 是 handmade），title 写你给它起的名字，content 写它长什么样。先用 check_mailbox 看事实，事实不能改，其余都是你的。写了就不能改，所以写之前可以先给你的人看看。"""
    return _play("write", "--item", item_id, "--title", title, "--content", content)


@server.tool()
def travel_history() -> dict:
    """【偶尔】小鸟去过的所有地方。想回顾旅程时用。"""
    return _play("history")


@server.tool()
def export_save() -> dict:
    """【很少用】取出完整的存档，用来备份或搬家。只是读，不结算时间，也不改任何东西。日常照顾不需要它。"""
    try:
        with _session():
            return {"ok": True, "save": load_state(default_save_path())}
    except (GameError, OSError) as e:
        return _failed(e)


@server.tool()
def import_save(save_json: str) -> dict:
    """【很少用】把一只已经领养的小鸟搬进来。save_json 是完整存档的 JSON 文本。只有这里还没有小鸟时才能用，不会覆盖已有的小鸟。日常照顾不需要它。"""
    try:
        incoming = json.loads(save_json)
    except json.JSONDecodeError as e:
        return {"ok": False, "error": "corrupt_save", "message": f"不是有效的 JSON：{e}", "saved": False}
    try:
        incoming = migrate(incoming)
    except GameError as e:
        return _failed(e)
    if not (incoming.get("pet") or {}).get("adopted"):
        return {"ok": False, "error": "not_adopted", "message": "这份存档里没有已领养的小鸟。", "saved": False}
    try:
        with _session():
            if load_state(default_save_path())["pet"]["adopted"]:
                return {"ok": False, "error": "already_adopted", "message": "这里已经住着一只小鸟了，不能覆盖它。", "saved": False}
            save_state(default_save_path(), incoming)
    except (GameError, OSError) as e:
        return _failed(e)
    return {"ok": True, "message": f"{incoming['pet']['name']}搬进来了。", **_play("status"), "saved": True}


def main() -> None:
    p = argparse.ArgumentParser(description="旅行小鸟 MCP 服务")
    p.add_argument("--http", action="store_true", help="用 streamable-http（默认是 stdio）")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = p.parse_args()
    if not args.http:
        server.run("stdio")
        return
    hosts = [h.strip() for h in os.environ.get("LITTLE_COMPANION_ALLOWED_HOSTS", "").split(",") if h.strip()]
    security = TransportSecuritySettings(allowed_hosts=hosts) if hosts else None
    server.run(
        "streamable-http",
        host=args.host,
        port=args.port,
        streamable_http_path=os.environ.get("LITTLE_COMPANION_MCP_PATH", "/mcp"),
        stateless_http=True,
        json_response=True,
        transport_security=security,
    )


if __name__ == "__main__":
    main()
