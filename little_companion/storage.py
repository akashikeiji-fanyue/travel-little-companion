"""存档读写。文件是小鸟的家，所以这里宁可报错，也不悄悄覆盖。"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

SCHEMA_VERSION = "0.3.0"
ROOT = Path(__file__).resolve().parent.parent


class GameError(Exception):
    """规则不允许、或存档有问题时抛出。code 给程序看，message 给人和 LLM 看。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def default_save_path() -> Path:
    env = os.environ.get("LITTLE_COMPANION_SAVE")
    return Path(env) if env else ROOT / "save" / "pet_state.json"


def new_state() -> dict:
    """一份还没被领养的空白存档。"""
    return {
        "schema_version": SCHEMA_VERSION,
        "pet": {
            "pet_id": None,
            "name": None,
            "species": "travel_bird",
            "appearance": None,
            "personality": [],
            "adopted": False,
        },
        "stats": {"satiety": 0, "affection": 0},
        "state": {
            "mood": "calm",
            "location": "home",
            "current_trip": None,
            "wants_to_travel": False,
            "wanderlust_at": None,
            "care_clock_hours": 0,
        },
        "timestamps": {
            "created_at": None,
            "last_simulated_at": None,
            "last_care_at": None,
            "last_pet_at": None,
            "last_returned_at": None,
        },
        "travel_history": [],
        "mailbox": [],
        "materials": [],
        "craft": None,
        "crafts": [],
        "event_log": [],
    }


def migrate(state) -> dict:
    """把旧版本的存档升到当前版本。只补新字段，不动已有的东西。不认识的版本就拒绝。"""
    version = state.get("schema_version") if isinstance(state, dict) else None
    if version == "0.2.0":  # 0.3.0 加了材料和在家做的东西
        state.setdefault("materials", [])
        state.setdefault("craft", None)
        state.setdefault("crafts", [])
        state["schema_version"] = version = "0.3.0"
    if version != SCHEMA_VERSION:
        raise GameError(
            "unknown_schema",
            f"存档版本是 {version!r}，这个程序只认识 {SCHEMA_VERSION}。没有做任何改动，请先备份存档。",
        )
    return state


def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_state(path: Path) -> dict:
    if not path.exists():
        return new_state()
    try:
        state = load_json(path)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise GameError(
            "corrupt_save",
            f"存档 {path} 不是有效的 JSON（{e}）。没有做任何改动，请先手动检查或从备份恢复。",
        )
    return migrate(state)


def save_state(path: Path, state: dict) -> None:
    """先写到临时文件，再整体替换。写到一半断电也不会弄坏原来的存档。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".pet_state.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# 单文件版（little_companion_onefile.py）会把数据文件的内容塞进这里，这样它不需要旁边有别的文件。
EMBEDDED_DATA: dict | None = None


def _read_data(rel: str) -> dict:
    if EMBEDDED_DATA is not None:
        return json.loads(EMBEDDED_DATA[rel])
    return load_json(ROOT / rel)


def load_world() -> dict:
    """平衡参数、目的地、旅行事件。"""
    return {
        "cfg": _read_data("config/balance.json"),
        "destinations": _read_data("data/destinations.json")["destinations"],
        "trip_events": _read_data("data/trip_events.json"),
        "home": _read_data("data/home.json"),
    }
