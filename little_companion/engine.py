"""游戏规则本体。这里不碰文件、不读系统时钟：给它存档、现在几点、一个骰子，它算出结果。"""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timedelta, timezone

from .storage import GameError

EPS = 1e-9

MOOD_ZH = {
    "happy": "开心",
    "calm": "平静",
    "curious": "好奇",
    "sleepy": "困倦",
    "tired": "疲倦",
    "homesick": "想念",
    "playful": "爱玩",
}


# ---------- 时间 ----------

def parse_time(text: str) -> datetime:
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        raise GameError("bad_timestamp", f"看不懂这个时间：{text!r}。请用 ISO 8601，例如 2026-12-07T08:00:00Z。")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0)


def fmt_time(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _hours(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600


def _after(t: datetime, hours: float) -> datetime:
    return t + timedelta(seconds=round(hours * 3600))


# ---------- 小工具 ----------

def _clamp(x: float) -> float:
    return round(max(0.0, min(100.0, x)), 3)


def _log(state: dict, cfg: dict, at: datetime, kind: str, text: str, **extra) -> dict:
    event = {"at": fmt_time(at), "type": kind, "text": text, **extra}
    state["event_log"].append(event)
    del state["event_log"][: -cfg["event_log_max"]]
    return event


def _require_adopted(state: dict) -> None:
    if not state["pet"]["adopted"]:
        raise GameError("not_adopted", "这只小鸟还没有被领养。请先用 adopt 给它起名字。")


def _require_home(state: dict, doing: str) -> None:
    if state["state"]["current_trip"]:
        raise GameError("away", f"小鸟出门旅行了，现在不在家，没办法{doing}。等它回来吧。")


def _trip_need(cfg: dict, trip_type: str) -> float:
    return cfg[f"{trip_type}_trip_satiety_cost"] + cfg["trip_satiety_reserve"]


def _weighted(rng, items: list, weights: list):
    return rng.choices(items, weights=weights, k=1)[0]


# ---------- 旅行 ----------

def _depart(state: dict, world: dict, rng, at: datetime, trip_type: str, by: str) -> dict:
    cfg = world["cfg"]
    lo, hi = cfg[f"{trip_type}_trip_hours"]
    trip_no = len(state["travel_history"]) + 1
    state["stats"]["satiety"] = _clamp(state["stats"]["satiety"] - cfg[f"{trip_type}_trip_satiety_cost"])
    state["state"].update(
        current_trip={
            "trip_id": f"trip-{trip_no:04d}",
            "trip_type": trip_type,
            "started_by": by,
            "started_at": fmt_time(at),
            "return_at": fmt_time(_after(at, rng.uniform(lo, hi))),
        },
        location="away",
        wants_to_travel=False,
        wanderlust_at=None,
    )
    kind_zh = "短途" if trip_type == "short" else "长途"
    who = "自己" if by == "self" else "被送着"
    return _log(state, cfg, at, "departed", f"小鸟{who}出门了，是一趟{kind_zh}旅行。它没说要去哪。",
                trip_id=state["state"]["current_trip"]["trip_id"])


def _complete_trip(state: dict, world: dict, rng, at: datetime) -> dict:
    """到家的那一刻才掷骰子决定它去了哪——出门期间连存档也不知道。"""
    cfg = world["cfg"]
    trip = state["state"]["current_trip"]
    wanted_range = "near" if trip["trip_type"] == "short" else "far"
    pool = [d for d in world["destinations"] if d.get("range", "far") == wanted_range] or world["destinations"]

    visits = {}
    for past in state["travel_history"]:
        visits[past["destination_id"]] = visits.get(past["destination_id"], 0) + 1
    weights = [1 / (1 + cfg["revisit_weight_factor"] * visits.get(d["destination_id"], 0)) for d in pool]
    dest = _weighted(rng, pool, weights)
    count = visits.get(dest["destination_id"], 0) + 1

    te = world["trip_events"]
    fits = lambda x: not x.get("only_tags") or set(x["only_tags"]) & set(dest["tags"])
    facts = {
        "event": rng.choice([e for e in te["events"] if fits(e)])["zh"],
        "weather": rng.choice([w for w in te["weather"] if fits(w)])["zh"],
        "moment": rng.choice(te["moments"])["zh"],
    }
    kinds = list(cfg["souvenir_weights"])
    item_type = _weighted(rng, kinds, [cfg["souvenir_weights"][k] for k in kinds])
    item_id = f"mail-{len(state['mailbox']) + 1:04d}"
    place_zh = f"{dest['country_zh']}·{dest['city_zh']}"
    material = None  # 不是每趟都会顺手叼点什么回来
    if rng.random() < cfg["material_chance"]:
        material = rng.choice([m for m in world["home"]["materials"] if fits(m)])["zh"]
        state["materials"].append({
            "material_id": f"mat-{len(state['materials']) + 1:04d}",
            "zh": material,
            "trip_id": trip["trip_id"],
            "place_zh": place_zh,
            "used_in": None,
        })

    state["travel_history"].append({
        "trip_id": trip["trip_id"],
        "trip_type": trip["trip_type"],
        "started_by": trip["started_by"],
        "started_at": trip["started_at"],
        "ended_at": fmt_time(at),
        "destination_id": dest["destination_id"],
        "place_zh": place_zh,
        "place": f"{dest['city']}, {dest['country']}",
        "tags": dest["tags"],
        "first_visit": count == 1,
        "visit_count": count,
        "facts": facts,
        "material": material,
        "mail_item_id": item_id,
    })
    state["mailbox"].append({
        "item_id": item_id,
        "type": item_type,
        "trip_id": trip["trip_id"],
        "destination_id": dest["destination_id"],
        "created_at": fmt_time(at),
        "title": None,
        "content": None,
        "written": False,
        "read": False,
    })
    state["state"].update(
        current_trip=None,
        location="home",
        wanderlust_at=fmt_time(_after(at, rng.uniform(*cfg["rest_at_home_hours"]))),
    )
    state["timestamps"]["last_returned_at"] = fmt_time(at)
    return _log(state, cfg, at, "returned",
                f"小鸟从{place_zh}回来了，带回一件东西（{item_id}），上面还没有字。"
                + (f"还顺手叼回了{material}。" if material else ""),
                trip_id=trip["trip_id"], item_id=item_id)


# ---------- 在家做东西 ----------

MADE_FOR_ZH = {"self": "给自己用的", "home": "给这个家的", "you": "给照顾它的人的"}


def _maybe_start_craft(state: dict, world: dict, rng, at: datetime):
    """攒够了材料，它就会自己开始做一样东西。亲密度只决定是为谁做的。"""
    cfg = world["cfg"]
    spare = [m for m in state["materials"] if not m["used_in"]]
    if state["craft"] or len(spare) < cfg["craft_materials_needed"]:
        return None
    used = rng.sample(spare, cfg["craft_materials_needed"])
    affection = state["stats"]["affection"]
    made_for = ("you" if affection >= cfg["craft_for_you_affection"]
                else "home" if affection >= cfg["craft_for_home_affection"] else "self")
    craft_id = f"craft-{len(state['crafts']) + 1:04d}"
    for m in used:
        m["used_in"] = craft_id
    state["craft"] = {
        "craft_id": craft_id,
        "kind": rng.choice(world["home"]["kinds"])["zh"],
        "made_for": made_for,
        "materials": [{"zh": m["zh"], "place_zh": m["place_zh"]} for m in used],
        "started_at": fmt_time(at),
        "hours_done": 0,
        "hours_needed": round(rng.uniform(*cfg["craft_home_hours"]), 1),
        "next_distraction_at": round(rng.uniform(*cfg["craft_distraction_every_hours"]), 1),
    }
    names = "和".join(m["zh"] for m in used)
    return _log(state, cfg, at, "craft_started", f"小鸟把攒下的{names}摆在一起，开始做一样东西。", craft_id=craft_id)


def _finish_craft(state: dict, world: dict, at: datetime) -> dict:
    craft = state["craft"]
    item_id = f"mail-{len(state['mailbox']) + 1:04d}"
    state["crafts"].append({
        "craft_id": craft["craft_id"],
        "kind": craft["kind"],
        "made_for": craft["made_for"],
        "made_for_zh": MADE_FOR_ZH[craft["made_for"]],
        "materials": craft["materials"],
        "started_at": craft["started_at"],
        "finished_at": fmt_time(at),
        "home_hours": round(craft["hours_needed"]),
        "mail_item_id": item_id,
    })
    state["mailbox"].append({
        "item_id": item_id,
        "type": "handmade",
        "trip_id": None,
        "destination_id": None,
        "craft_id": craft["craft_id"],
        "created_at": fmt_time(at),
        "title": None,
        "content": None,
        "written": False,
        "read": False,
    })
    state["craft"] = None
    return _log(state, world["cfg"], at, "craft_finished",
                f"小鸟做好了一样东西（{item_id}），是{MADE_FOR_ZH[craft['made_for']]}。它还没有名字。",
                craft_id=craft["craft_id"], item_id=item_id)


# ---------- 时间结算 ----------

def advance(state: dict, world: dict, rng, now: datetime) -> list:
    """把存档从上次结算的时刻推进到 now。返回这段时间里发生的事。"""
    if not state["pet"]["adopted"]:
        return []
    cfg, st, stats, ts = world["cfg"], state["state"], state["stats"], state["timestamps"]
    t = parse_time(ts["last_simulated_at"])
    if now < t:
        raise GameError(
            "clock_went_back",
            f"现在（{fmt_time(now)}）比上次结算（{fmt_time(t)}）还早，时钟可能不对。没有做任何改动。",
        )
    happened = []
    rate = cfg["home_satiety_decay_per_24h"] / 24
    threshold = cfg["self_forage_threshold"]
    grace = cfg["affection_grace_period_hours"]

    while True:
        trip = st["current_trip"]
        if trip:
            # 旅行期间饱足度和亲密度都不动，照顾的钟也停着。
            back = parse_time(trip["return_at"])
            if back > now:
                break
            happened.append(_complete_trip(state, world, rng, back))
            t = back
            continue

        started = _maybe_start_craft(state, world, rng, t)
        if started:
            happened.append(started)
        craft = state["craft"]

        nxt = now
        if rate > 0:
            nxt = min(nxt, _after(t, max(0.0, (stats["satiety"] - threshold) / rate)))
        if craft:  # 手上的活只在它在家时往前走，不会倒退
            upcoming = min(craft["hours_needed"], craft["next_distraction_at"])
            nxt = min(nxt, _after(t, max(0.0, upcoming - craft["hours_done"])))
        wander = parse_time(st["wanderlust_at"]) if st["wanderlust_at"] else None
        if wander:
            nxt = min(nxt, max(wander, t))
        nxt = max(nxt, t)

        h = _hours(t, nxt)
        if h > 0:
            stats["satiety"] = _clamp(max(threshold if stats["satiety"] > threshold else 0, stats["satiety"] - rate * h))
            before = st["care_clock_hours"]
            st["care_clock_hours"] = round(before + h, 4)
            lonely = max(0.0, st["care_clock_hours"] - grace) - max(0.0, before - grace)
            stats["affection"] = _clamp(stats["affection"] - lonely / 24 * cfg["affection_decay_per_24h_after_grace"])
            if craft:
                craft["hours_done"] = round(craft["hours_done"] + h, 4)
        t = nxt

        if stats["satiety"] <= threshold + EPS:
            stats["satiety"] = _clamp(cfg["self_forage_restore_to"])
            happened.append(_log(state, cfg, t, "self_forage", "小鸟自己出去找了点吃的，喝了水，歇了一会儿。"))
            continue
        if craft and craft["hours_done"] >= craft["hours_needed"] - 1e-3:
            happened.append(_finish_craft(state, world, t))
            continue
        if craft and craft["hours_done"] >= craft["next_distraction_at"] - 1e-3:
            # 分心只是被记下来的小事，不拖慢进度。
            happened.append(_log(state, cfg, t, "distracted", rng.choice(world["home"]["distractions"])["zh"] + "。"))
            craft["next_distraction_at"] = round(craft["hours_done"] + rng.uniform(*cfg["craft_distraction_every_hours"]), 1)
            continue
        if wander and wander <= t:
            if stats["satiety"] >= _trip_need(cfg, "short"):
                long_ok = stats["satiety"] >= _trip_need(cfg, "long")
                kind = "long" if long_ok and rng.random() < cfg["auto_long_trip_probability"] else "short"
                happened.append(_depart(state, world, rng, t, kind, "self"))
            else:
                st["wanderlust_at"] = None
                st["wants_to_travel"] = True
                happened.append(_log(state, cfg, t, "wants_to_travel", "小鸟望着海那边，想出门，但肚子不够饱，就先留在家里了。"))
            continue
        if t >= now:
            break

    ts["last_simulated_at"] = fmt_time(now)
    return happened


# ---------- 动作 ----------

def adopt(state: dict, world: dict, rng, now: datetime, name: str, appearance: str | None, personality: list) -> dict:
    if state["pet"]["adopted"]:
        raise GameError("already_adopted", f"这个存档里已经住着{state['pet']['name']}了。")
    if not name or not name.strip():
        raise GameError("need_name", "领养需要给小鸟起一个名字。")
    cfg = world["cfg"]
    state["pet"].update(
        pet_id=f"bird-{uuid.UUID(int=rng.getrandbits(128)).hex[:8]}",
        name=name.strip(),
        appearance=appearance,
        personality=[p.strip() for p in personality if p.strip()],
        adopted=True,
    )
    state["stats"].update(satiety=cfg["initial_satiety"], affection=cfg["initial_affection"])
    state["state"]["wanderlust_at"] = fmt_time(_after(now, rng.uniform(*cfg["rest_at_home_hours"])))
    state["timestamps"].update(created_at=fmt_time(now), last_simulated_at=fmt_time(now), last_care_at=fmt_time(now))
    return _log(state, cfg, now, "adopted", f"{name.strip()}来到了这个家。")


def _cared(state: dict, now: datetime) -> None:
    state["timestamps"]["last_care_at"] = fmt_time(now)
    state["state"]["care_clock_hours"] = 0


def feed(state: dict, world: dict, rng, now: datetime, food: str | None) -> dict:
    _require_adopted(state)
    _require_home(state, "喂它")
    cfg, st, stats = world["cfg"], state["state"], state["stats"]
    stats["satiety"] = _clamp(stats["satiety"] + cfg["feed_satiety_gain"])
    _cared(state, now)
    if st["wants_to_travel"] and stats["satiety"] >= _trip_need(cfg, "short"):
        st["wants_to_travel"] = False
        st["wanderlust_at"] = fmt_time(_after(now, rng.uniform(*cfg["after_feed_departure_hours"])))
    return _log(state, cfg, now, "fed", f"喂了小鸟{('：' + food) if food else ''}。", food=food)


def pet(state: dict, world: dict, now: datetime, style: str | None) -> dict:
    _require_adopted(state)
    _require_home(state, "摸它")
    cfg, ts = world["cfg"], state["timestamps"]
    last = parse_time(ts["last_pet_at"]) if ts["last_pet_at"] else None
    counted = last is None or _hours(last, now) * 60 >= cfg["pet_cooldown_minutes"]
    if counted:
        state["stats"]["affection"] = _clamp(state["stats"]["affection"] + cfg["pet_affection_gain"])
        ts["last_pet_at"] = fmt_time(now)
    _cared(state, now)
    text = "摸了摸小鸟。" if counted else "又摸了摸小鸟。它很受用，不过刚刚才被摸过，亲密度没有再变。"
    return _log(state, cfg, now, "petted", text, style=style, affection_changed=counted)


def send_off(state: dict, world: dict, rng, now: datetime, trip_type: str) -> dict:
    _require_adopted(state)
    _require_home(state, "送它出门")
    cfg, sat = world["cfg"], state["stats"]["satiety"]
    if trip_type == "random":
        can_long = sat >= _trip_need(cfg, "long")
        trip_type = "long" if can_long and rng.random() < 0.5 else "short"
    if trip_type not in ("short", "long"):
        raise GameError("bad_trip_type", "旅行类型只能是 short、long 或 random。")
    need = _trip_need(cfg, trip_type)
    if sat < need:
        raise GameError(
            "too_hungry",
            f"小鸟现在的饱足度是 {math.floor(sat)}，这趟旅行至少要 {need}。先喂饱它吧。",
        )
    return _depart(state, world, rng, now, trip_type, "caretaker")


def _trip_of(state: dict, trip_id: str) -> dict | None:
    return next((t for t in state["travel_history"] if t["trip_id"] == trip_id), None)


def mailbox(state: dict, unread_only: bool) -> list:
    """列出邮箱。只是看，不会变出新东西；写好的信被看到后标记为已读。"""
    _require_adopted(state)
    shown = []
    for item in state["mailbox"]:
        if unread_only and item["read"]:
            continue
        entry = dict(item)
        trip = _trip_of(state, item["trip_id"])
        if trip:
            entry["trip"] = {k: trip.get(k) for k in ("place_zh", "place", "tags", "trip_type", "started_at", "ended_at", "first_visit", "visit_count", "facts", "material")}
        made = next((c for c in state["crafts"] if c["craft_id"] == item.get("craft_id")), None)
        if made:
            entry["made"] = {k: made[k] for k in ("kind", "made_for_zh", "materials", "started_at", "finished_at", "home_hours")}
        shown.append(entry)
        if item["written"]:
            item["read"] = True
    return shown


def write_note(state: dict, world: dict, now: datetime, item_id: str, title: str, content: str) -> dict:
    _require_adopted(state)
    item = next((m for m in state["mailbox"] if m["item_id"] == item_id), None)
    if item is None:
        raise GameError("no_such_item", f"邮箱里没有 {item_id}。只能给小鸟真的带回来的东西写字。")
    if item["written"]:
        raise GameError("already_written", f"{item_id} 上已经有字了，不能改写。")
    if not (title or "").strip() or not (content or "").strip():
        raise GameError("empty_note", "标题和正文都不能是空的。")
    item.update(title=title.strip(), content=content.strip(), written=True, written_at=fmt_time(now))
    return _log(state, world["cfg"], now, "note_written", f"{item_id} 上的字写好了：《{title.strip()}》。", item_id=item_id)


# ---------- 心情与摘要 ----------

def derive_mood(state: dict, now: datetime) -> str:
    """心情不是第三个数值，是从现状推出来的。"""
    st, stats, ts = state["state"], state["stats"], state["timestamps"]
    if st["current_trip"]:
        return "curious"
    if ts["last_returned_at"] and _hours(parse_time(ts["last_returned_at"]), now) < 6:
        return "sleepy"
    if stats["satiety"] < 30:
        return "tired"
    if st["care_clock_hours"] < 12:
        return "happy" if stats["affection"] >= 60 else "playful"
    if st["care_clock_hours"] > 72:
        return "homesick"
    return "calm"


def summary(state: dict, world: dict, now: datetime) -> dict:
    if not state["pet"]["adopted"]:
        return {"adopted": False, "hint": "这里还没有小鸟。和你的人一起想好名字、羽毛和性格，然后用 adopt 领养它。"}
    cfg, st, stats = world["cfg"], state["state"], state["stats"]
    mood = derive_mood(state, now)
    st["mood"] = mood
    trip = st["current_trip"]
    out = {
        "adopted": True,
        "name": state["pet"]["name"],
        "now": fmt_time(now),
        "satiety": math.floor(stats["satiety"]),
        "affection": math.floor(stats["affection"]),
        "mood": mood,
        "mood_zh": MOOD_ZH[mood],
        "location": st["location"],
        "trip": None,
        "wants_to_travel": st["wants_to_travel"],
        "mail_awaiting_writing": [m["item_id"] for m in state["mailbox"] if not m["written"]],
        "mail_unread": [m["item_id"] for m in state["mailbox"] if m["written"] and not m["read"]],
        "trips_taken": len(state["travel_history"]),
        "materials_on_hand": [m["zh"] for m in state["materials"] if not m["used_in"]],
        "making": None,
        "things_made": len(state["crafts"]),
    }
    craft = state["craft"]
    if craft:
        done = craft["hours_done"] / craft["hours_needed"]
        progress = ("刚开始" if done < 0.15 else "做了一小半" if done < 0.4 else "做了一半"
                    if done < 0.6 else "做了一大半" if done < 0.85 else "快做好了")
        out["making"] = {"materials": [m["zh"] for m in craft["materials"]], "progress": progress,
                         "note": "是什么要等它做好才知道。它不在家时这件事就先放着。"}
    hints = []
    if trip:
        left = _hours(now, parse_time(trip["return_at"]))
        out["trip"] = {"trip_type": trip["trip_type"], "started_at": trip["started_at"],
                       "return_at": trip["return_at"], "hours_left": round(left, 1)}
        hints.append("小鸟不在家。去了哪里要等它回来才知道。")
    elif st["wants_to_travel"]:
        hints.append(f"小鸟想出门，但要饱足度到 {_trip_need(cfg, 'short')} 才会动身。")
    if out["mail_awaiting_writing"]:
        hints.append("邮箱里有还没有字的东西。用 mailbox 看它带回的事实，再用 write 把字写上去。")
    out["hints"] = hints
    return out
