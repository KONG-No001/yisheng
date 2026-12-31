import unittest

from experiments.stage11_rules import apply, base
from yisheng.scope_rules import check


class RuleTests(unittest.TestCase):
    def decide(
        self,
        claim,
        q,
        action,
        subject="用户",
        speaker="用户",
        condition="无",
        quantifier="单次",
        time="本日",
    ):
        item = {
            "day": 1,
            "subject": subject,
            "kind": "猜想",
            "claim": claim,
            "cue": claim,
            "condition": condition,
            "quantifier": quantifier,
            "time": time,
        }
        rows = [["事实", speaker, "无", "单次", "本日", q, q]]
        return check(item, 3, q, q, rows, action)

    def test_subject(self):
        self.assertIn(
            "主体不符或无法唯一确定",
            self.decide(
                "用户会旅行", "她去旅行了", "证实", speaker="别的人", time="未来"
            ),
        )

    def test_explicit_counts(self):
        self.assertTrue(
            self.decide("写了三份报告", "写了几份报告", "证实", time="未来")
        )
        self.assertFalse(
            self.decide("写了三份报告", "写了三份报告", "证实", time="未来")
        )

    def test_dates(self):
        self.assertTrue(self.decide("今晚想读书", "今晚想画画", "演变"))
        self.assertTrue(self.decide("今晚想读书", "今晚想读书", "证实"))
        self.assertFalse(
            self.decide("我一直在学法语", "我现在改为学德语", "演变", time="至今")
        )
        self.assertFalse(self.decide("我那天出差", "我记错了，那天没有出差", "否定"))

    def test_conditions(self):
        self.assertIn(
            "未覆盖原条件",
            self.decide(
                "会步行", "我晴天步行", "证实", time="未来", condition="下雨时"
            ),
        )
        self.assertFalse(
            self.decide(
                "会步行", "我下雨时步行", "证实", time="未来", condition="下雨时"
            )
        )

    def test_quantifiers(self):
        def evaluate(text, action):
            return self.decide(
                "用户总不想听建议", text, action, time="一般", quantifier="总"
            )

        self.assertTrue(evaluate("今天我不想听建议", "证实"))
        self.assertTrue(evaluate("今天我不想听建议", "否定"))
        self.assertFalse(evaluate("今天我想听建议", "否定"))
        self.assertTrue(evaluate("今天我想要人帮忙", "否定"))
        self.assertTrue(
            self.decide(
                "偶尔跑步", "这次没跑步", "否定", time="一般", quantifier="偶尔"
            )
        )

    def test_veto_preserves_history(self):
        import json
        from copy import deepcopy

        steps = json.loads(base.TRACE.read_text(encoding="utf8"))["steps"]
        original = deepcopy(steps)
        book = {}
        for n, s in enumerate(steps, 1):
            decisions = apply(book, n, s)
            if n == 19:
                self.assertEqual(decisions["S6"]["model"], "演变")
                self.assertEqual(decisions["S6"]["final"], "证据不足")
                self.assertEqual(book["S6"]["status"], "原述")
        self.assertEqual(book["S16"]["status"], "演变")
        self.assertEqual(book["S3"]["status"], "演变")
        self.assertEqual(steps, original)
