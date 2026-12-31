import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.hello_world import encode
from yisheng import Engine, MemoryEngine


def respond(prompt, ctx):
    if "user" not in ctx:
        return {
            "idea": [["拍鸟前检查设备", 1, 2], ["错误", 1, 50]],
            "link": [["拍鸟", 1, 2]],
        }, [0, 0]
    t = ctx["user"]
    return {"a": "ok", "m": [[t, t]]}, [0, 0]


class IntegratedTest(unittest.TestCase):
    def test_roundtrip(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            with MemoryEngine(path, encode, respond) as e:
                e.observe("2025-01-01", "拍鸟前充电")
                e.observe("2025-01-02", "拍鸟前插卡")
                self.assertEqual(e.sleep(), ["S1", "S2"])
                self.assertEqual(e.sleep(), [])
                self.assertFalse(e.context("2025-01-03", "拍鸟")["hints"])
                self.assertEqual(
                    e.review("S2", 2, "插卡", "支持")["result"], "同源或非后续证据"
                )
            with MemoryEngine(path, encode, respond) as e:
                e.observe("2025-01-03", "拍鸟前试拍")
                self.assertEqual(
                    e.review("S2", 3, "假话", "支持")["result"], "未取得有效证据"
                )
                e.review("S2", 3, "试拍", "支持")
                self.assertIn("S2", e.context("2025-01-03", "拍鸟")["hints"])
                self.assertEqual(
                    e.profile("2025-01-04", "了解我吗")["hints"]["S2"]["refs"],
                    [1, 2, 3],
                )
                e.observe("2025-01-04", "其实我并不检查设备")
                e.review("S2", 4, "并不检查", "反驳")
            with MemoryEngine(path, encode, respond) as e:
                self.assertEqual(e.claims()["S2"]["state"], "已撤销")
                self.assertFalse(e.context("2025-01-05", "拍鸟")["hints"])
                self.assertEqual(
                    len(e.profile("2025-01-05", "了解我吗", 2)["quotes"]), 2
                )

    def test_roster(self):
        with MemoryEngine(":memory:", encode, respond) as e:
            for i, t in enumerate(
                ["小林现在上晚班。", "小琳现在上早班。", "小林换到白班了。"], 1
            ):
                e.observe(f"2025-0{i}-01", t)
            for q, v in [
                ("小林上什么班", "白班"),
                ("小林一月上什么班", "晚班"),
                ("小琳上什么班", "早班"),
            ]:
                ctx = e.context("2025-03-03", q)
                self.assertEqual(len(ctx["history"]), 1)
                self.assertIn(v, next(iter(ctx["quotes"].values())))
            self.assertFalse(e.recall("他上什么班"))
            self.assertEqual(
                e.find("2025-03-03", "", "小林什么班"), e.recall("小林什么班")
            )

    def test_legacy_replace(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            with Engine(path, encode, respond, lambda d: []) as e:
                e.observe("2025-01-01", "薄荷在厨房")
            with MemoryEngine(path, encode, respond) as e:
                e.observe("2025-01-02", "薄荷长新叶")
                e.sleep()
                e.observe("2025-01-03", "薄荷还在厨房")
                e.review("S2", 3, "厨房", "支持")
                e.generate = lambda p, c: (
                    {"a": "ok", "replace": [["M1", "薄荷在阳台", "阳台"]]},
                    [0, 0],
                )
                e.observe("2025-01-04", "搬到阳台")
                self.assertEqual(e.claims()["S2"]["state"], "已撤销")
                self.assertEqual(e.nodes["M1"]["status"], "superseded")

    def test_analysis(self):
        with MemoryEngine(":memory:", encode, respond) as e:
            e.observe("2025-01-01", "小林在北湖")
            people, graph, logic = e.analyze(
                identity=lambda n, u, v: {
                    "fact": u,
                    "people": [["小林", [1]]],
                    "pending": [],
                },
                cognition=lambda n, u, v: {"nodes": [["C1", u, u]]},
                atoms=lambda n, d, u: [(("地点", "小林", "北湖"), u)],
                rules=[
                    {
                        "name": "有人",
                        "if": [("地点", "?人", "?地方")],
                        "then": ("有人", "?地方"),
                    }
                ],
            )
            self.assertIn(("有人", "北湖"), logic.proof)
            self.assertEqual(graph.quotes(), {1: "小林在北湖"})
            self.assertEqual(people.view()["facts"], graph.quotes())
            self.assertFalse(e.claims())

    def test_paused_snapshot_after_restart(self):
        queue = [
            {"tool": "lookup", "arg": "桥"},
            {"a": "暂停", "task": [["T1", "桥", "找到", "制卡", "paused", "O1_0"]]},
            {"tool": "card", "arg": "T1"},
            {"a": "已保存", "task": [["T1", "桥", "制卡", "", "done", ""]]},
        ]

        def generate(prompt, ctx):
            return queue.pop(0), [0, 0]

        def library(day):
            return [{"subject": "桥", "quote": "旧桥", "source": {"date": day}}]

        with TemporaryDirectory() as folder:
            path = Path(folder) / "work.db"
            with MemoryEngine(path, encode, generate, library) as e:
                e.observe("2025-01-01", "帮我查桥，先暂停")
            with MemoryEngine(path, encode, generate) as e:
                self.assertEqual(
                    e.context("2025-03-01", "继续上次任务")["work"]["T1"]["ref"], "O1_0"
                )
                e.observe("2025-03-01", "接着制卡")
                self.assertEqual(e.data["CT1"]["back"], {"date": "2025-01-01"})
                self.assertEqual(e.data["T1"]["status"], "done")

    def test_automatic_idea_is_quarantined(self):
        with MemoryEngine(":memory:", encode, respond) as e:
            e.observe("2025-01-01", "去北湖")
            e.observe("2025-01-02", "去东湖")
            e.generate = lambda p, c: (
                {"a": "ok", "idea": [["总爱散步", "M1", "M3"]]},
                [0, 0],
            )
            e.observe("2025-01-03", "嗯")
            self.assertEqual(e.claims()["M5"]["state"], "隔离")
            ctx = e.context("2025-01-04", "总爱散步")
            self.assertFalse(ctx["hints"])
            self.assertNotIn("M5", ctx["history"])
