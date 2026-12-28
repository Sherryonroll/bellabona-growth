import unittest

from app.research import verification as v
from app.research.provider import Gap


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.g = dict(closed=False, targets=[dict(initial=True, quantity=65),dict(initial=False, quantity=80)],
                      requests=[], direct=[], decision=None, cooldown=0, probes=[],
                      reading=dict(at=10, left=753, position=0))
        self.a = dict(slot=0, phase="initial", reason="Operator")

    def test_provider_backoff_and_deduplication(self):
        from unittest.mock import patch, Mock
        import httpx
        provider = Mock()
        req = httpx.Request("GET","https://example.org/usage")
        report = dict(account=dict(current_plan="Researcher",plan_limit=1000,paygo_usage=0,
                                   plan_usage=203),key=dict(limit=None,usage=200))
        provider.client.get.side_effect = [
            httpx.Response(429, headers={"Retry-After":"23"}, request=req),
            httpx.Response(200, json=report, request=req)]
        clock = [1000]
        self.g.update(run="trial", reading=None)
        def record(sql, args):
            entry, reading, cooldown = args
            self.g["probes"].extend(entry.obj)
            self.g.update(reading=reading.obj, cooldown=cooldown)
        with patch.object(v.store, "tx") as tx, patch.object(v, "ledger", return_value=(
                self.g, dict(tickets=243, measured=213))), patch.object(v.time, "time", lambda: clock[0]), patch.object(
                    v.time, "sleep", side_effect=lambda n: clock.__setitem__(0,clock[0]+n)) as pause:
            tx.return_value.__enter__.return_value.execute.side_effect = record
            v.observe(provider,"trial")
            pause.assert_called_once_with(23)
            self.g["requests"].append(self.a)
            v.observe(provider,"trial")
            self.assertEqual(provider.client.get.call_count,2)
            self.assertEqual(self.g["reading"]["left"],753)
            self.g.update(closed=True)
            with self.assertRaises(Gap):
                v.observe(provider,"trial")

    def test_nontransferable_caps(self):
        for phase in ("people","second","lunch","recovery"):
            a = dict(self.a, slot=1, phase=phase)
            self.g.update(decision={"reviewed": True}, requests=[a]*v.CAPS[phase])
            with self.assertRaises(Gap):
                v.check(self.g,a,len(self.g["requests"]))

    def test_scope_and_priority(self):
        from datetime import date, timedelta
        from app.research import prospect, workforce_scope as scope
        day = date(2026,1,1)
        directory = dict(scope="site", count=65, associated=True, directory=True, explicit=True,
                         ref="directory", url="https://example.org/directory")
        official = dict(directory, official=True, measured=day, verified=True, directory=False)
        for claim, code in [(official,"A"),(dict(official, approximate=True),"B"),
                            (dict(official, measured=day-timedelta(days=366)),"C"),(directory,"D"),
                            (dict(directory, scope="multi"),"E"),(dict(directory, scope="company"),"F"),
                            (dict(directory, scope="capacity"),"G"),(dict(directory, scope="fte"),"H"),
                            (dict(directory, conflict=True),"I"),(dict(directory, associated=False),"J")]:
            self.assertEqual(scope.classify(claim, day), code)
        facts = dict(resolved=True, local=True, minimum=50, industry=directory,
                     address=dict(ref="office", url="https://example.org/office"))
        reviewed = dict(directory, perimeter_reviewed=True)
        for updates, claim, expected in [({}, directory, False), ({}, reviewed, True),
                (dict(incumbent=True), reviewed, False), (dict(local=False), reviewed, False),
                (dict(conflict=True), reviewed, False), ({}, dict(reviewed, count=49), False)]:
            p = prospect.evaluate(scope.review(dict(facts, **updates), claim, day), prospect.WEIGHTS)
            self.assertEqual(p["stages"]["potential"], expected)
            self.assertFalse(p["stages"]["export_ready"])
            self.assertEqual(p["components"]["workforce"]["points"], 0)

    def test_checkpoints(self):
        v.check(self.g, self.a, 0)
        for a in [dict(self.a, slot=1), dict(self.a, phase="people"), dict(self.a, reason="")]:
            with self.assertRaises(Gap):
                v.check(self.g, a, 0)
        self.g["requests"] = [self.a]*3
        for pos in [0,3]:
            with self.assertRaises(Gap):
                v.check(self.g, self.a, pos)
        self.g["decision"] = {"reviewed": True}
        v.check(self.g, dict(self.a, phase="second", slot=1), 3)
        self.g["closed"] = True
        with self.assertRaises(Gap):
            v.check(self.g, dict(self.a, phase="people"), 3)

    def test_reuse(self):
        self.assertTrue(v.usable(self.g, 10))
        self.assertFalse(v.usable(self.g, 9))
        self.assertFalse(v.usable(self.g, 130))
        self.g["requests"] = [self.a]*5
        self.assertFalse(v.usable(self.g, 30))
        self.g["reading"].update(position=4, left=709)
        self.assertFalse(v.usable(self.g, 30))

    def test_cooldown(self):
        self.g.update(cooldown=55)
        self.assertFalse(v.usable(self.g, 30))
        self.assertEqual(v.delay(self.g, 30), 25)
        self.g.update(probes=[dict(at=i) for i in range(9)])
        self.assertEqual(v.delay(self.g, 30), 571)
        self.assertEqual(v.delay(self.g, 620), 0)
