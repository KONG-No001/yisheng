import unittest

from yisheng.ledger import IdentityLedger


class LedgerTests(unittest.TestCase):
    def test_retraction(self):
        book = IdentityLedger()
        book.apply("甲养猫", {"fact": "养猫", "people": [["甲", [1]]], "pending": []})
        book.apply(
            "乙养狗",
            {"fact": "养狗", "people": [["甲", [1]], ["乙", [2]]], "pending": []},
        )
        before = book.view()
        self.assertEqual(
            book.apply(
                "同一人", {"fact": "", "people": [["甲乙", [1, 2]]], "pending": []}
            )["joined"],
            [(1, 2)],
        )
        self.assertEqual(
            book.apply(
                "其实是同名", {"fact": "", "people": before["people"], "pending": []}
            )["revoked"],
            [(1, 2)],
        )
        self.assertEqual(before, book.view())

    def test_unconfirmed_and_invalid(self):
        book = IdentityLedger()
        book.apply("她回家了", {"fact": "回家了", "people": [], "pending": [1]})
        for ids in [[1, 1], [2], [True], []]:
            with self.assertRaises(ValueError):
                book.apply("澄清", {"fact": "", "people": [], "pending": ids})
        self.assertEqual(len(book.turns), 1)
        book.apply("是姐姐", {"fact": "", "people": [["姐姐", [1]]], "pending": []})
        self.assertEqual(book.people, [["姐姐", [1]]])

    def test_archived_transitions(self):
        from experiments.stage10_repair_score import MODES, replay

        for folder in MODES.values():
            histories = replay(folder)
            self.assertEqual(sum(map(len, histories.values())), 59)
