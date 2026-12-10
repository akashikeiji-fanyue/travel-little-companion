"""命令行入口：python -m little_companion <动作>

每个动作都是同一个流程：读存档 → 按真实时间结算 → 做动作 → 安全写回 → 打印 JSON。
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import engine
from .storage import GameError, default_save_path, load_state, load_world, save_state


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m little_companion", description="旅行小鸟")
    p.add_argument("--save", help="存档路径（默认 save/pet_state.json，或环境变量 LITTLE_COMPANION_SAVE）")
    p.add_argument("--now", help="手动指定现在的时间（ISO 8601）。只在这台机器读不到正确时间时使用。")
    sub = p.add_subparsers(dest="action", required=True)

    sub.add_parser("status", help="看看小鸟。只是看，不算照顾。")

    a = sub.add_parser("adopt", help="领养")
    a.add_argument("--name", required=True)
    a.add_argument("--appearance", help="羽毛和样子")
    a.add_argument("--personality", default="", help="性格关键词，用逗号隔开")

    f = sub.add_parser("feed", help="喂食（吃的、喝的都算）")
    f.add_argument("--food", help="喂了什么，只用于讲故事")

    t = sub.add_parser("pet", help="摸摸")
    t.add_argument("--style", choices=["gentle", "playful", "hug"])

    s = sub.add_parser("send", help="送它出门旅行")
    s.add_argument("--type", dest="trip_type", default="random", choices=["short", "long", "random"])

    m = sub.add_parser("mailbox", help="看邮箱")
    m.add_argument("--all", action="store_true", help="连已读的也列出来")

    w = sub.add_parser("write", help="给它带回的东西写上字")
    w.add_argument("--item", required=True, help="例如 mail-0001")
    w.add_argument("--title", required=True)
    g = w.add_mutually_exclusive_group(required=True)
    g.add_argument("--content", help="正文")
    g.add_argument("--content-file", help="从文件读正文（长文更方便）")

    sub.add_parser("history", help="旅行记录")
    return p


def run(args, rng=None) -> dict:
    rng = rng or random.Random()
    path = Path(args.save) if args.save else default_save_path()
    now = engine.parse_time(args.now) if args.now else datetime.now(timezone.utc).replace(microsecond=0)
    world = load_world()
    state = load_state(path)

    result: dict = {"ok": True, "action": args.action}
    result["while_you_were_away"] = engine.advance(state, world, rng, now)

    if args.action == "adopt":
        result["event"] = engine.adopt(state, world, rng, now, args.name, args.appearance, args.personality.split(","))
    elif args.action == "feed":
        result["event"] = engine.feed(state, world, rng, now, args.food)
    elif args.action == "pet":
        result["event"] = engine.pet(state, world, now, args.style)
    elif args.action == "send":
        result["event"] = engine.send_off(state, world, rng, now, args.trip_type)
    elif args.action == "mailbox":
        read_before = [m["read"] for m in state["mailbox"]]
        result["mailbox"] = engine.mailbox(state, unread_only=not args.all)
        nothing_newly_read = read_before == [m["read"] for m in state["mailbox"]]
    elif args.action == "write":
        content = args.content
        if args.content_file:
            content = Path(args.content_file).read_text(encoding="utf-8")
        result["event"] = engine.write_note(state, world, now, args.item, args.title, content)
    elif args.action == "history":
        result["travel_history"] = state["travel_history"]

    result["pet"] = engine.summary(state, world, now)
    # 只是看了一眼、期间也什么都没发生时，不必写存档：下次从同一个时刻接着算，结果一样。
    only_reading = args.action in ("status", "history") or (args.action == "mailbox" and nothing_newly_read)
    just_looked = only_reading and not result["while_you_were_away"]
    result["saved"] = bool(state["pet"]["adopted"] and not just_looked)
    if result["saved"]:
        save_state(path, state)
        result["saved_to"] = str(path)
    return result


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        out, code = run(args), 0
    except GameError as e:
        out, code = {"ok": False, "error": e.code, "message": e.message, "saved": False}, 1
    except OSError as e:
        out, code = {"ok": False, "error": "io_error", "message": f"读写文件失败：{e}", "saved": False}, 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
