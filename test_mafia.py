"""ONE MAFIA — to'liq sinovlar (tarmoqsiz: faqat dvijok + statistika).

Ishga tushirish:  python3 test_mafia.py
Spetsifikatsiya bo'yicha:5/10/20 kishi,2 guruh parallel, chiqish, restart
(tiklash), vaqt tugashi, teng ovoz, doktor himoyasi, Don kelishuvi,
g'alaba → statistika, cheklash, takroriy ovoz bloki.
"""

import json
import random
import unittest

from api.modules.mafia import database, day_phase, statistics, voting
from api.modules.mafia import game_engine as eng
from api.modules.mafia import night_phase, role_manager
from api.modules.mafia.game_engine import EngineError

CID = -100111222333
CID2 = -100999888777
NOW = 1_000_000.0


def fresh() -> dict:
    return {"games": {}, "settings": {}}


def room_with(data: dict, cid: int = CID, n: int = 5, creator: int = 101,
              now: float = NOW) -> None:
    """creator101 → o'yinchilar aynan n ta:101..100+n (mapping bilan mos)."""
    eng.create_room(data, cid, creator, now)
    for i in range(n):
        u = 101 + i
        eng.join(data, cid, u, f"P{u}", now)


def started(data: dict, cid: int = CID, n: int = 10, now: float = NOW) -> dict:
    """To'liq boshlangan o'yin (rollar tasodifiy → keyin o'zgartiramiz)."""
    if cid not in data["games"]:
        room_with(data, cid=cid, n=n, now=now)
    fx = eng.start_request(data, cid, 101, as_admin=True)
    assert any(e["t"] == "need_start" for e in fx), fx
    eng.start_commit(data, cid, [], now)
    return data["games"][cid]


def set_roles(g: dict, mapping: dict) -> None:
    for u, r in mapping.items():
        g["players"][u]["role"] = r
        g["players"][u]["alive"] = True


def uids(g: dict) -> list:
    return list(g["players"].keys())


# ─────────────────────────── rollar ───────────────────────────

class TestRoles(unittest.TestCase):
    def test_assign_5(self):
        roles = role_manager.assign(5)
        self.assertEqual(len(roles), 5)
        self.assertEqual(roles.count("don"), 1)
        self.assertEqual(roles.count("mafia"), 0)   #5//4=1 → faqat Don
        self.assertEqual(roles.count("komissar"), 1)
        self.assertEqual(roles.count("doktor"), 1)
        self.assertEqual(roles.count("civ"), 2)

    def test_assign_10_spec(self):
        # spetsifikatsiya:10 kishi →1 Don,1 Mafia,1 Komissar,1 Doktor,6 Tinch
        roles = role_manager.assign(10, random.Random(42))
        self.assertEqual(roles.count("don"), 1)
        self.assertEqual(roles.count("mafia"), 1)
        self.assertEqual(roles.count("komissar"), 1)
        self.assertEqual(roles.count("doktor"), 1)
        self.assertEqual(roles.count("civ"), 6)

    def test_assign_20(self):
        roles = role_manager.assign(20, random.Random(7))
        self.assertEqual(roles.count("don"), 1)
        self.assertEqual(roles.count("mafia"), 4)   #20//4=5 →1+4
        self.assertEqual(roles.count("komissar"), 1)
        self.assertEqual(roles.count("doktor"), 1)
        self.assertEqual(roles.count("civ"), 13)

    def test_assign_min5(self):
        with self.assertRaises(ValueError):
            role_manager.assign(4)

    def test_family(self):
        self.assertEqual(role_manager.family("don"), "mafia")
        self.assertEqual(role_manager.family("mafia"), "mafia")
        self.assertEqual(role_manager.family("komissar"), "civ")
        self.assertEqual(role_manager.family("doktor"), "civ")
        self.assertEqual(role_manager.family("civ"), "civ")


# ─────────────────────────── xona ───────────────────────────

class TestRoom(unittest.TestCase):
    def test_create_and_join(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        self.assertEqual(d["games"][CID]["phase"], "join")
        eng.join(d, CID, 2, "Ali", NOW)   # xonochi avtomat qo'shilmaydi
        eng.join(d, CID, 3, "Vali", NOW)
        self.assertEqual(len(d["games"][CID]["players"]), 2)

    def test_double_join_blocked(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        eng.join(d, CID, 2, "Ali", NOW)
        with self.assertRaises(EngineError):
            eng.join(d, CID, 2, "Ali", NOW)

    def test_join_full(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        for i in range(2, 22):  # jami21 kishi →20 dan keyin to'xtaydi
            if len(d["games"][CID]["players"]) >= 20:
                break
            eng.join(d, CID, i, f"U{i}", NOW)
        with self.assertRaises(EngineError):
            eng.join(d, CID, 999, "Extra", NOW)

    def test_double_room_blocked(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        with self.assertRaises(EngineError):
            eng.create_room(d, CID, 2, NOW)

    def test_join_phase_leave(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        eng.join(d, CID, 2, "Ali", NOW)
        eng.leave(d, CID, 2, NOW)
        self.assertNotIn(2, d["games"][CID]["players"])

    def test_start_needs_min(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        eng.join(d, CID, 2, "Ali", NOW)  #2 kishi <5
        with self.assertRaises(EngineError):
            eng.start_request(d, CID, 1)

    def test_ban_blocks_join(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        eng.ban(d, CID, 500, "Banned")
        with self.assertRaises(EngineError):
            eng.join(d, CID, 500, "Banned", NOW)
        eng.unban(d, CID, 500, "Banned")
        eng.join(d, CID, 500, "Banned", NOW)
        self.assertIn(500, d["games"][CID]["players"])


# ─────────────────────────── boshlash + restart tiklash ───────────────────────────

class TestStart(unittest.TestCase):
    def test_need_start_and_commit(self):
        d = fresh()
        room_with(d, n=5)
        fx = eng.start_request(d, CID, 1, as_admin=True)
        self.assertTrue(any(e["t"] == "need_start" for e in fx))
        fx2 = eng.start_commit(d, CID, [])
        self.assertEqual(d["games"][CID]["phase"], "night")
        # rollar DM + tun promptlari + taxta
        self.assertTrue(any(e["t"] == "dm" for e in fx2))
        self.assertTrue(all(p["role"] for p in d["games"][CID]["players"].values()))

    def test_pm_failed_warning(self):
        d = fresh()
        room_with(d, n=5)
        eng.start_request(d, CID, 1, as_admin=True)
        fx = eng.start_commit(d, CID, [102])
        self.assertEqual(d["games"][CID]["phase"], "join")  # qayta join
        self.assertGreater(d["games"][CID]["join_end"], NOW)  # kechikish
        self.assertTrue(any("⚠️" in e.get("text", "") for e in fx))

    def test_restart_restore(self):
        """Bot qayta ishga tushganda o'yin holati tiklanadi (JSON round-trip)."""
        d = fresh()
        started(d, n=10)
        blob = json.dumps(d, ensure_ascii=False)
        d2 = database._norm_games(json.loads(blob))
        self.assertEqual(d2["games"][CID]["phase"], "night")
        self.assertEqual(
            len(d2["games"][CID]["players"]), len(d["games"][CID]["players"])
        )
        # davom ettirish mumkin (doktor harakati)
        g2 = d2["games"][CID]
        doc = next(u for u, p in g2["players"].items() if p["role"] == "doktor")
        night_phase.act(g2, doc, "save", doc, NOW + 1)
        self.assertIn(doc, g2["night"]["save"])


# ─────────────────────────── tun ───────────────────────────

class TestNight(unittest.TestCase):
    def _game(self, mapping: dict, n: int = 10) -> tuple:
        d = fresh()
        g = started(d, n=n)
        set_roles(g, mapping)
        night_phase.init(g, NOW, eng.DEFAULT_TIMES)
        return d, g

    def test_mafia_majority_kill(self):
        #10 kishi: don=101, mafia=102, komissar=103, doktor=104, civ=105..
        d, g = self._game({
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        self.assertIsNone(night_phase.act(g, 101, "kill", 105, NOW))
        self.assertIsNone(night_phase.act(g, 102, "kill", 105, NOW))
        night_phase.act(g, 103, "check", 102, NOW)
        night_phase.act(g, 104, "save", 106, NOW)
        self.assertTrue(night_phase.done(g))
        res = night_phase.resolve(g)
        self.assertEqual(res["victim"], 105)
        self.assertFalse(res["saved"])
        self.assertTrue(res["check"][103])  # komissar mafiya tekshirdi

    def test_don_tiebreak(self):
        d, g = self._game({
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        night_phase.act(g, 101, "kill", 105, NOW)   # Don →105
        night_phase.act(g, 102, "kill", 106, NOW)   # Mafia →106 (tenglik)
        res = night_phase.resolve(g)
        self.assertEqual(res["victim"], 105)        # Don's pick wins

    def test_stalemate_no_don_vote(self):
        #3 o'ldiruvchi: Don ovoz bermaydi, ikki mafiya teng ovoz beradi
        d, g = self._game({
            101: "don", 102: "mafia", 103: "mafia", 104: "komissar",
            105: "doktor", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        night_phase.act(g, 102, "kill", 107, NOW)
        night_phase.act(g, 103, "kill", 108, NOW)   # Don ovoz bermadi → tenglik
        res = night_phase.resolve(g)
        self.assertIsNone(res["victim"])
        self.assertEqual(res["reason"], "stalemate")

    def test_doctor_save(self):
        d, g = self._game({
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        night_phase.act(g, 101, "kill", 105, NOW)
        night_phase.act(g, 102, "kill", 105, NOW)
        night_phase.act(g, 104, "save", 105, NOW)   # himoya
        res = night_phase.resolve(g)
        self.assertIsNone(res["victim"])
        self.assertEqual(res["reason"], "saved")

    def test_double_action_blocked(self):
        d, g = self._game({
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        self.assertIsNone(night_phase.act(g, 101, "kill", 105, NOW))
        err = night_phase.act(g, 101, "kill", 106, NOW)
        self.assertIn("allaqachon", err)

    def test_wrong_actor_blocked(self):
        d, g = self._game({
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        err = night_phase.act(g, 105, "kill", 106, NOW)  # tinch aholi o'ldirolmaydi
        self.assertIsNotNone(err)

    def test_dead_cannot_act(self):
        d, g = self._game({
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        g["players"][104]["alive"] = False  # doktor o'lik
        err = night_phase.act(g, 104, "save", 105, NOW)
        self.assertIsNotNone(err)


# ─────────────────────────── kun + ovoz ───────────────────────────

class TestDay(unittest.TestCase):
    def _vote_game(self) -> dict:
        d = fresh()
        g = started(d, n=10)
        set_roles(g, {
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        day_phase.init_discuss(g, NOW, eng.DEFAULT_TIMES)
        return d

    def test_vote_unique_max(self):
        d = self._vote_game()
        g = d["games"][CID]
        day_phase.init_vote(g, NOW, eng.DEFAULT_TIMES)
        for u in (101, 102, 103, 104, 105, 106, 107, 108, 109, 110):
            target = 110 if u != 110 else 109
            self.assertIsNone(day_phase.cast(g, u, target, NOW))
        self.assertTrue(day_phase.all_voted(g))
        t = day_phase.tally(g)
        self.assertEqual(t["top"], 110)

    def test_tie_revote_then_nobody(self):
        d = self._vote_game()
        g = d["games"][CID]
        day_phase.init_vote(g, NOW, eng.DEFAULT_TIMES)
        #1-tur5-5 teng (o'ziga ovoz taqiqlanganligi hisobga olinib):
        #   →110: {101,102,103,104,109}   →109: {105,106,107,108} +110 (vote_action)
        for u in (101, 102, 103, 104, 109):
            self.assertIsNone(day_phase.cast(g, u, 110, NOW))
        for u in (105, 106, 107, 108):
            self.assertIsNone(day_phase.cast(g, u, 109, NOW))
        fx = eng.vote_action(d, CID, 110, 109, NOW)  # oxirgi ovoz → resolve
        self.assertEqual(g["phase"], "vote")
        self.assertEqual(g["day"]["round"], 2)
        self.assertEqual(sorted(g["day"]["cands"]), [109, 110])
        self.assertTrue(any("QAYTA" in e.get("text", "") for e in fx))
        #2-tur: faqat109/110 — yana teng (109 faqat110 ga,110 faqat109 ga ovoz bera oladi)
        for u in (101, 102, 103, 104):
            day_phase.cast(g, u, 110, NOW + 1)
        for u in (105, 106, 107, 108):
            day_phase.cast(g, u, 109, NOW + 1)
        day_phase.cast(g, 109, 110, NOW + 1)   # yagona variant
        day_phase.cast(g, 110, 109, NOW + 1)   # yagona variant
        self.assertTrue(day_phase.all_voted(g))
        fx = eng._resolve_vote(d, CID, g, NOW + 2)
        self.assertTrue(any("hech kim chiqmadi" in e.get("text", "") for e in fx))
        self.assertEqual(g["phase"], "night")  # hech kim chiqmadi → tun

    def test_double_vote_blocked(self):
        d = self._vote_game()
        g = d["games"][CID]
        day_phase.init_vote(g, NOW, eng.DEFAULT_TIMES)
        self.assertIsNone(day_phase.cast(g, 101, 110, NOW))
        err = day_phase.cast(g, 101, 109, NOW)
        self.assertIn("allaqachon", err)

    def test_dead_cannot_vote(self):
        d = self._vote_game()
        g = d["games"][CID]
        day_phase.init_vote(g, NOW, eng.DEFAULT_TIMES)
        g["players"][105]["alive"] = False
        err = day_phase.cast(g, 105, 110, NOW)
        self.assertIsNotNone(err)

    def test_self_vote_blocked(self):
        d = self._vote_game()
        g = d["games"][CID]
        day_phase.init_vote(g, NOW, eng.DEFAULT_TIMES)
        err = day_phase.cast(g, 105, 105, NOW)
        self.assertIsNotNone(err)

    def test_revote_only_tied_candidates(self):
        d = self._vote_game()
        g = d["games"][CID]
        day_phase.init_vote(g, NOW, eng.DEFAULT_TIMES, cands=[109, 110])
        tgts = day_phase.vote_targets(g, 101)
        self.assertEqual(sorted(tgts), [109, 110])


# ─────────────────────────── g'alaba + statistika ───────────────────────────

class TestWin(unittest.TestCase):
    def test_civ_wins_when_mafia_gone(self):
        d = fresh()
        g = started(d, n=10)
        set_roles(g, {
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        night_phase.init(g, NOW, eng.DEFAULT_TIMES)
        g["players"][101]["alive"] = False
        g["players"][102]["alive"] = False
        self.assertEqual(eng._winner(g), "civ")

    def test_mafia_wins_at_parity(self):
        d = fresh()
        g = started(d, n=10)
        set_roles(g, {
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        # o'liklar:103..108 → tirik:101,102,109,110 → mafia2 = tinch2 (tenglik)
        for u in (103, 104, 105, 106, 107, 108):
            g["players"][u]["alive"] = False
        self.assertEqual(eng._winner(g), "mafia")

    def test_finish_writes_stats(self):
        d = fresh()
        g = started(d, n=10)
        set_roles(g, {
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        g["players"][101]["alive"] = False
        g["players"][102]["alive"] = False
        fx = eng._finish(g, CID, "civ")
        stats_fx = [e for e in fx if e["t"] == "stats"]
        self.assertEqual(len(stats_fx), 1)
        results = stats_fx[0]["results"]
        self.assertEqual(len(results), 10)
        don = next(r for r in results if r["uid"] == 101)
        self.assertFalse(don["won"])
        kom = next(r for r in results if r["uid"] == 103)
        self.assertTrue(kom["won"])

    def test_stats_record_and_top(self):
        st = {"users": {}}
        statistics.record(st, [
            {"uid": 1, "name": "Ali", "role": "don", "won": True},
            {"uid": 1, "name": "Ali", "role": "civ", "won": False},
            {"uid": 2, "name": "Vali", "role": "komissar", "won": True},
            {"uid": 3, "name": "Zil", "role": "mafia", "won": True},
        ])
        self.assertEqual(st["users"]["1"]["games"], 2)
        self.assertEqual(st["users"]["1"]["wins"], 1)
        self.assertEqual(st["users"]["1"]["w_mafia"], 1)   # don g'alabasi
        self.assertEqual(st["users"]["1"]["losses"], 1)
        self.assertEqual(st["users"]["2"]["w_com"], 1)
        top = statistics.top(st, 10)
        self.assertEqual(top[0][0], "2")  #1 g'alaba,100% >1 g'alaba50%
        self.assertIn("TOP10", statistics.format_top(st))
        self.assertIn("G'alaba foizi", statistics.format_profile(st, 1))


# ─────────────────────────── parallel guruhlar + tick ───────────────────────────

class TestParallelAndTick(unittest.TestCase):
    def test_two_groups_independent(self):
        d = fresh()
        room_with(d, cid=CID, n=5, now=NOW)
        room_with(d, cid=CID2, n=7, now=NOW)
        eng.join(d, CID, 777, "Extra", NOW)
        self.assertNotIn(777, d["games"][CID2]["players"])
        self.assertEqual(len(d["games"][CID2]["players"]), 7)
        eng.cancel(d, CID, 1, as_admin=True, now=NOW)
        self.assertIn(CID2, d["games"])
        self.assertNotIn(CID, d["games"])

    def test_tick_join_auto_start(self):
        d = fresh()
        room_with(d, n=5, now=NOW)
        fx = eng.tick_games(d, NOW + 121)
        self.assertTrue(any(e["t"] == "need_start" for e in fx))

    def test_tick_join_expire_low(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        eng.join(d, CID, 2, "Ali", NOW)   #2 <5
        fx = eng.tick_games(d, NOW + 121)
        self.assertNotIn(CID, d["games"])
        self.assertTrue(any("⏰" in e.get("text", "") for e in fx))

    def test_tick_night_resolve(self):
        d = fresh()
        g = started(d, n=10)
        set_roles(g, {
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        night_phase.init(g, NOW, eng.DEFAULT_TIMES)
        night_phase.act(g, 101, "kill", 105, NOW)
        night_phase.act(g, 102, "kill", 105, NOW)
        fx = eng.tick_games(d, NOW + 31)   # timeout → resolve
        self.assertTrue(any("TONG" in e.get("text", "") for e in fx))
        self.assertFalse(g["players"][105]["alive"])
        self.assertEqual(g["phase"], "discuss")

    def test_tick_discuss_to_vote(self):
        d = fresh()
        g = started(d, n=10)
        night_phase.init(g, NOW, eng.DEFAULT_TIMES)
        # hech kim harakat qilmadi → timeout resolve → discuss
        eng.tick_games(d, NOW + 31)
        self.assertEqual(g["phase"], "discuss")
        fx = eng.tick_games(d, NOW + 31 + 61)   # munozara tugadi
        self.assertEqual(g["phase"], "vote")
        self.assertTrue(any(e.get("mark") == "vdm" for e in fx))

    def test_tick_vote_timeout(self):
        d = fresh()
        g = started(d, n=10)
        set_roles(g, {
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        night_phase.init(g, NOW, eng.DEFAULT_TIMES)
        eng.tick_games(d, NOW + 31)                    # → discuss
        eng.tick_games(d, NOW + 31 + 61)               # → vote
        day_phase.cast(g, 101, 110, NOW + 100)         # bitta ovoz
        fx = eng.tick_games(d, NOW + 31 + 61 + 31)     # timeout
        self.assertTrue(any("OVОZ NATIJASI" in e.get("text", "") for e in fx))
        self.assertFalse(g["players"][110]["alive"])
        self.assertEqual(g["phase"], "night")

    def test_auto_resolve_when_all_acted(self):
        d = fresh()
        g = started(d, n=10)
        set_roles(g, {
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        night_phase.init(g, NOW, eng.DEFAULT_TIMES)
        eng.night_action(d, CID, 101, "kill", 105, NOW)
        eng.night_action(d, CID, 102, "kill", 105, NOW)
        eng.night_action(d, CID, 103, "check", 102, NOW)
        fx = eng.night_action(d, CID, 104, "save", 106, NOW)  # oxirgisi → resolve
        self.assertTrue(any("TONG" in e.get("text", "") for e in fx))
        self.assertEqual(g["phase"], "discuss")


# ─────────────────────────── chiqish / bekor / qayta / sozlamalar ───────────────────────────

class TestMisc(unittest.TestCase):
    def test_leave_during_game_triggers_wincheck(self):
        d = fresh()
        g = started(d, n=10)
        set_roles(g, {
            101: "don", 102: "mafia", 103: "komissar", 104: "doktor",
            105: "civ", 106: "civ", 107: "civ", 108: "civ", 109: "civ", 110: "civ",
        })
        night_phase.init(g, NOW, eng.DEFAULT_TIMES)
        g["players"][102]["alive"] = False   # mafiya o'lik → don yolg'iz
        fx = eng.leave(d, CID, 101, NOW)     # don chiqdi → mf=0 → civ g'alaba
        self.assertTrue(any(e["t"] == "stats" for e in fx))
        self.assertEqual(g["phase"], "end")

    def test_cancel_by_creator_only(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        with self.assertRaises(EngineError):
            eng.cancel(d, CID, 2, as_admin=False, now=NOW)
        fx = eng.cancel(d, CID, 1, as_admin=False, now=NOW)
        self.assertTrue(any("bekor" in e.get("text", "") for e in fx))
        self.assertNotIn(CID, d["games"])

    def test_again_resets_room(self):
        d = fresh()
        g = started(d, n=10)
        g["phase"] = "end"
        g["winner"] = "civ"
        fx = eng.again(d, CID, NOW + 500)
        self.assertEqual(g["phase"], "join")
        self.assertIsNone(g["winner"])
        self.assertTrue(all(p["role"] is None for p in g["players"].values()))
        self.assertEqual(len(g["players"]), 10)  # o'yinchilar saqlanadi

    def test_limits_and_times(self):
        d = fresh()
        txt = eng.set_limit(d, CID, "min", 7)
        self.assertIn("7", txt)
        with self.assertRaises(EngineError):
            eng.set_limit(d, CID, "min", 3)   # min5 dan past
        with self.assertRaises(EngineError):
            eng.set_time(d, CID, "night", 5)  #15 dan past
        txt = eng.set_time(d, CID, "night", 45)
        self.assertIn("45", txt)

    def test_admin_panel_text(self):
        d = fresh()
        eng.create_room(d, CID, 1, NOW)
        t = eng.admin_panel(d, CID, NOW)
        self.assertIn("BOSHQARUV", t)
        self.assertIn("/vaqt", t)

    def test_voting_tally(self):
        t = voting.tally({1: 5, 2: 5, 3: 7, 4: 7})   # target5×2, target7×2
        self.assertIsNone(t["top"])
        self.assertEqual(sorted(t["tied"]), [5, 7])
        t2 = voting.tally({1: 50, 2: 50, 3: 50, 4: 99})
        self.assertEqual(t2["top"], 50)

    def test_settings_ban_persist_shape(self):
        d = fresh()
        eng.ban(d, CID, 42, "X")
        st = eng.settings(d, CID)
        self.assertIn(42, st["banned"])
        self.assertIn("42", eng.ban_list(d, CID))


if __name__ == "__main__":
    unittest.main(verbosity=2)
