"""运行方式：python -m unittest discover -s tests -v"""

import json
import random
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from little_companion import engine
from little_companion.storage import GameError, load_state, load_world, new_state, save_state

T0 = engine.parse_time("2026-12-07T00:00:00Z")


def later(**kw):
    return T0 + timedelta(**kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.world = load_world()
        self.cfg = self.world["cfg"]
        self.rng = random.Random(7)
        self.state = new_state()
        engine.adopt(self.state, self.world, self.rng, T0, "啾", "灰蓝色", ["好奇"])

    def stay_home(self):
        """让小鸟不会自己出门，方便单独测别的规则。"""
        self.state["state"]["wanderlust_at"] = None

    def advance(self, now):
        return engine.advance(self.state, self.world, self.rng, now)


class TimeTests(Base):
    def test_two_days_at_home(self):
        self.stay_home()
        self.advance(later(days=2))
        self.assertAlmostEqual(self.state["stats"]["satiety"], 80 - 8, places=2)
        self.assertEqual(self.state["stats"]["affection"], 50)  # 还在 48 小时宽限期内

    def test_affection_decays_slowly_after_grace(self):
        self.stay_home()
        self.advance(later(days=5))
        self.assertAlmostEqual(self.state["stats"]["affection"], 50 - 3, places=2)

    def test_settling_in_pieces_equals_settling_at_once(self):
        self.stay_home()
        other = json.loads(json.dumps(self.state))
        for d in range(1, 41):
            self.advance(later(days=d))
        engine.advance(other, self.world, random.Random(1), later(days=40))
        self.assertAlmostEqual(self.state["stats"]["satiety"], other["stats"]["satiety"], places=1)
        self.assertAlmostEqual(self.state["stats"]["affection"], other["stats"]["affection"], places=1)

    def test_never_dies_forages_alone(self):
        self.stay_home()
        events = self.advance(later(days=365))
        forages = [e for e in events if e["type"] == "self_forage"]
        self.assertGreater(len(forages), 10)
        self.assertGreaterEqual(self.state["stats"]["satiety"], self.cfg["self_forage_threshold"])
        self.assertGreaterEqual(self.state["stats"]["affection"], 0)
        self.assertLessEqual(len(self.state["event_log"]), self.cfg["event_log_max"])

    def test_reading_is_not_care(self):
        self.stay_home()
        self.advance(later(days=1))
        self.assertEqual(self.state["timestamps"]["last_care_at"], engine.fmt_time(T0))

    def test_clock_going_back_is_refused(self):
        with self.assertRaises(GameError) as cm:
            self.advance(later(hours=-1))
        self.assertEqual(cm.exception.code, "clock_went_back")
        self.assertEqual(self.state["timestamps"]["last_simulated_at"], engine.fmt_time(T0))

    def test_bad_timestamp(self):
        with self.assertRaises(GameError):
            engine.parse_time("明天")


class CareTests(Base):
    def test_feed_and_clamp(self):
        self.stay_home()
        for _ in range(5):
            engine.feed(self.state, self.world, self.rng, T0, "浆果")
        self.assertEqual(self.state["stats"]["satiety"], 100)

    def test_pet_has_cooldown(self):
        self.stay_home()
        engine.pet(self.state, self.world, T0, "gentle")
        engine.pet(self.state, self.world, later(minutes=5), "gentle")
        self.assertEqual(self.state["stats"]["affection"], 52)
        engine.pet(self.state, self.world, later(minutes=61), None)
        self.assertEqual(self.state["stats"]["affection"], 54)

    def test_cannot_touch_bird_that_is_away(self):
        engine.send_off(self.state, self.world, self.rng, T0, "short")
        for action in (lambda: engine.pet(self.state, self.world, T0, None),
                       lambda: engine.feed(self.state, self.world, self.rng, T0, None)):
            with self.assertRaises(GameError) as cm:
                action()
            self.assertEqual(cm.exception.code, "away")


class TripTests(Base):
    def test_leaves_by_itself_when_fed(self):
        events = self.advance(later(hours=25))
        self.assertEqual(events[0]["type"], "departed")
        self.assertEqual(events[0]["trip_id"], "trip-0001")

    def test_unfed_bird_takes_a_few_trips_then_waits(self):
        self.advance(later(days=365))
        self.assertIn(len(self.state["travel_history"]), (2, 3))  # 80 的饱足度够走两三趟
        self.assertIsNone(self.state["state"]["current_trip"])
        self.assertTrue(self.state["state"]["wants_to_travel"])

    def test_hungry_bird_stays_home_until_fed(self):
        self.state["stats"]["satiety"] = 30
        events = self.advance(later(days=3))
        self.assertIn("wants_to_travel", [e["type"] for e in events])
        self.assertIsNone(self.state["state"]["current_trip"])
        self.assertTrue(self.state["state"]["wants_to_travel"])
        engine.feed(self.state, self.world, self.rng, later(days=3), "虫子")
        self.assertFalse(self.state["state"]["wants_to_travel"])
        events = self.advance(later(days=3, hours=4))
        self.assertEqual(events[0]["type"], "departed")

    def test_self_forage_is_never_enough_to_travel(self):
        self.assertLess(self.cfg["self_forage_restore_to"],
                        self.cfg["short_trip_satiety_cost"] + self.cfg["trip_satiety_reserve"])

    def test_send_off_and_return(self):
        engine.send_off(self.state, self.world, self.rng, T0, "short")
        trip = self.state["state"]["current_trip"]
        hours = (engine.parse_time(trip["return_at"]) - T0).total_seconds() / 3600
        self.assertTrue(8 <= hours <= 12)
        self.assertNotIn("destination_id", trip)  # 回家前谁也不知道它去了哪
        sat, aff = self.state["stats"]["satiety"], self.state["stats"]["affection"]
        self.assertEqual(sat, 80 - 15)

        self.assertEqual(self.advance(later(hours=7)), [])
        self.assertEqual(self.state["stats"]["satiety"], sat)  # 旅行中数值暂停

        events = self.advance(engine.parse_time(trip["return_at"]))
        self.assertEqual(events[0]["type"], "returned")
        self.assertEqual((self.state["stats"]["satiety"], self.state["stats"]["affection"]), (sat, aff))
        record = self.state["travel_history"][0]
        self.assertTrue(record["first_visit"])
        self.assertEqual(self.state["mailbox"][0]["trip_id"], record["trip_id"])
        self.assertFalse(self.state["mailbox"][0]["written"])
        self.assertEqual(self.state["state"]["location"], "home")

    def test_long_trip_does_not_cost_affection(self):
        engine.send_off(self.state, self.world, self.rng, T0, "long")
        back = engine.parse_time(self.state["state"]["current_trip"]["return_at"])
        self.advance(back)
        self.assertEqual(self.state["stats"]["affection"], 50)

    def test_too_hungry_to_send(self):
        self.state["stats"]["satiety"] = 39
        with self.assertRaises(GameError) as cm:
            engine.send_off(self.state, self.world, self.rng, T0, "short")
        self.assertEqual(cm.exception.code, "too_hungry")

    def test_short_goes_near_long_goes_far(self):
        ranges = {d["destination_id"]: d["range"] for d in self.world["destinations"]}
        for kind, expect in (("short", "near"), ("long", "far")):
            self.state["stats"]["satiety"] = 100
            engine.send_off(self.state, self.world, self.rng, T0, kind)
            engine._complete_trip(self.state, self.world, self.rng, T0)
            self.assertEqual(ranges[self.state["travel_history"][-1]["destination_id"]], expect)

    def test_events_and_weather_fit_the_place(self):
        te = self.world["trip_events"]
        by_zh = {x["zh"]: x for x in te["events"] + te["weather"]}
        for _ in range(600):
            self.state["state"]["current_trip"] = {"trip_id": "x", "trip_type": self.rng.choice(["short", "long"]),
                                                   "started_by": "self", "started_at": "2026-12-07T00:00:00Z",
                                                   "return_at": "2026-12-07T09:00:00Z"}
            engine._complete_trip(self.state, self.world, self.rng, T0)
            trip = self.state["travel_history"][-1]
            for key in ("event", "weather"):
                only = by_zh[trip["facts"][key]].get("only_tags")
                self.assertTrue(not only or set(only) & set(trip["tags"]), (trip["place_zh"], trip["facts"][key]))

    def test_data_is_well_formed(self):
        ids = [d["destination_id"] for d in self.world["destinations"]]
        self.assertEqual(len(ids), len(set(ids)))
        for d in self.world["destinations"]:
            self.assertIn(d["range"], ("near", "far"))
            self.assertTrue(d["tags"] and d["city_zh"] and d["country_zh"])
        te = self.world["trip_events"]
        self.assertTrue(any("only_tags" not in e for e in te["events"]))
        self.assertTrue(any("only_tags" not in w for w in te["weather"]))

    def test_revisits_are_rarer_but_possible(self):
        near = [d for d in self.world["destinations"] if d["range"] == "near"]
        favourite = near[0]["destination_id"]
        self.state["travel_history"] = [{"destination_id": favourite}] * 3
        hits = 0
        for _ in range(4000):
            self.state["state"]["current_trip"] = {"trip_id": "x", "trip_type": "short", "started_by": "self",
                                                   "started_at": "2026-12-07T00:00:00Z", "return_at": "2026-12-07T09:00:00Z"}
            before = len(self.state["travel_history"])
            engine._complete_trip(self.state, self.world, self.rng, T0)
            hits += self.state["travel_history"][-1]["destination_id"] == favourite
            del self.state["travel_history"][before:]
            self.state["mailbox"].clear()
        fair = 4000 / len(near)
        self.assertGreater(hits, 0)
        self.assertLess(hits, fair / 3)


class MailTests(Base):
    def come_back(self):
        engine.send_off(self.state, self.world, self.rng, T0, "short")
        back = engine.parse_time(self.state["state"]["current_trip"]["return_at"])
        self.advance(back)
        return back

    def test_mailbox_never_invents_things(self):
        self.assertEqual(engine.mailbox(self.state, unread_only=False), [])
        self.assertEqual(self.state["mailbox"], [])

    def test_write_then_read(self):
        back = self.come_back()
        listed = engine.mailbox(self.state, unread_only=True)
        self.assertIn("facts", listed[0]["trip"])
        self.assertFalse(self.state["mailbox"][0]["read"])  # 没字的东西不算读过
        engine.write_note(self.state, self.world, back, "mail-0001", "海边", "今天风很大。")
        with self.assertRaises(GameError):
            engine.write_note(self.state, self.world, back, "mail-0001", "改写", "不行")
        self.assertEqual(engine.mailbox(self.state, unread_only=True)[0]["content"], "今天风很大。")
        self.assertEqual(engine.mailbox(self.state, unread_only=True), [])

    def test_cannot_write_for_a_trip_that_never_happened(self):
        with self.assertRaises(GameError) as cm:
            engine.write_note(self.state, self.world, T0, "mail-0099", "假的", "假的")
        self.assertEqual(cm.exception.code, "no_such_item")


class StorageTests(unittest.TestCase):
    def test_round_trip_and_safety(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "pet_state.json"
            state = new_state()
            state["pet"]["name"] = "啾"
            save_state(path, state)
            self.assertEqual(load_state(path)["pet"]["name"], "啾")
            self.assertEqual([p.name for p in Path(d).iterdir()], ["pet_state.json"])

            path.write_text("{ 坏掉了", encoding="utf-8")
            with self.assertRaises(GameError) as cm:
                load_state(path)
            self.assertEqual(cm.exception.code, "corrupt_save")
            self.assertEqual(path.read_text(encoding="utf-8"), "{ 坏掉了")

            path.write_text('{"schema_version": "9.9.9"}', encoding="utf-8")
            with self.assertRaises(GameError) as cm:
                load_state(path)
            self.assertEqual(cm.exception.code, "unknown_schema")


class CommandLineTests(unittest.TestCase):
    """从命令行入口走一遍，检查“有没有保存”说得对不对。"""

    def setUp(self):
        from little_companion.__main__ import build_parser, main, run
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.save = Path(self.dir.name) / "pet_state.json"
        self.main = main
        self.go = lambda when, *a: run(build_parser().parse_args(
            ["--save", str(self.save), "--now", when, *a]), random.Random(5))
        self.go("2026-12-07T00:00:00Z", "adopt", "--name", "啾")

    def test_looking_twice_does_not_charge_time_twice(self):
        first = self.go("2026-12-07T03:00:00Z", "status")
        before = self.save.read_bytes()
        second = self.go("2026-12-07T03:00:00Z", "status")
        self.assertFalse(first["saved"] or second["saved"])
        self.assertEqual(first["pet"], second["pet"])
        self.assertEqual(self.save.read_bytes(), before)
        petted = self.go("2026-12-07T03:00:00Z", "pet")
        self.assertTrue(petted["saved"])
        self.assertAlmostEqual(load_state(self.save)["stats"]["satiety"], 79.5, places=2)

    def test_opening_the_mailbox_saves_only_when_a_letter_is_first_read(self):
        self.go("2026-12-07T01:00:00Z", "send", "--type", "short")
        self.assertTrue(self.go("2026-12-08T01:00:00Z", "status")["saved"])  # 它回来了，要记下
        before = self.save.read_bytes()
        self.assertFalse(self.go("2026-12-08T01:00:00Z", "mailbox")["saved"])  # 没有字的东西，看了不算读
        self.assertEqual(self.save.read_bytes(), before)
        self.go("2026-12-08T01:00:00Z", "write", "--item", "mail-0001", "--title", "信", "--content", "到了。")
        self.assertTrue(self.go("2026-12-08T01:00:00Z", "mailbox")["saved"])   # 第一次读到写好的信
        self.assertFalse(self.go("2026-12-08T01:00:00Z", "mailbox", "--all")["saved"])  # 再看就不用存了

    def test_long_trips_last_one_to_two_days(self):
        lo, hi = load_world()["cfg"]["long_trip_hours"]
        self.assertEqual((lo, hi), (24, 48))
        self.go("2026-12-07T01:00:00Z", "feed")
        trip = self.go("2026-12-07T01:00:00Z", "send", "--type", "long")["pet"]["trip"]
        self.assertTrue(24 <= trip["hours_left"] <= 48)

    def test_looking_saves_when_something_happened(self):
        out = self.go("2026-12-08T06:00:00Z", "status")
        self.assertEqual(out["while_you_were_away"][0]["type"], "departed")
        self.assertTrue(out["saved"])
        self.assertIsNotNone(load_state(self.save)["state"]["current_trip"])

    def test_failed_action_leaves_no_trace(self):
        self.go("2026-12-07T01:00:00Z", "send", "--type", "short")
        before = self.save.read_bytes()
        for action in ("feed", "pet"):
            code = self.main(["--save", str(self.save), "--now", "2026-12-07T02:00:00Z", action])
            self.assertEqual(code, 1)
        self.assertEqual(self.save.read_bytes(), before)

    def test_save_survives_being_carried_elsewhere(self):
        self.go("2026-12-07T01:00:00Z", "send", "--type", "short")
        self.go("2026-12-08T01:00:00Z", "write", "--item", "mail-0001", "--title", "信", "--content", "到了。")
        original = load_state(self.save)
        moved = Path(self.dir.name) / "elsewhere" / "pet_state.json"
        save_state(moved, json.loads(self.save.read_text(encoding="utf-8")))
        self.assertEqual(load_state(moved), original)
        self.assertEqual(original["mailbox"][0]["trip_id"], original["travel_history"][0]["trip_id"])


class OneFileTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parent.parent

    def test_onefile_is_up_to_date(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_onefile", self.ROOT / "tools" / "build_onefile.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        committed = (self.ROOT / "little_companion_onefile.py").read_text(encoding="ascii")
        self.assertEqual(committed, builder.build(), "单文件版过期了，请运行 python tools/build_onefile.py")

    def test_onefile_runs_alone(self):
        import shutil
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(self.ROOT / "little_companion_onefile.py", d)
            run = lambda *a: json.loads(subprocess.run(
                [sys.executable, "little_companion_onefile.py", "--save", "s.json", "--now", "2026-12-07T00:00:00Z", *a],
                cwd=d, capture_output=True, text=True).stdout)
            self.assertEqual(run("adopt", "--name", "锟斤拷烫烫烫")["pet"]["name"], "锟斤拷烫烫烫")
            self.assertEqual(run("pet")["pet"]["affection"], 52)


if __name__ == "__main__":
    unittest.main()
