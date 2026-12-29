"""Run with python -m unittest discover -s tests after installing yisheng-memory."""

from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase

from examples.hello_world import main


class HelloWorldTest(TestCase):
    def test_reopen_and_recall(self):
        output = StringIO()
        with redirect_stdout(output):
            main()
        last = output.getvalue().splitlines()[-2:]
        self.assertEqual(last, ["忆生 薄荷搬到南阳台了。", "记忆链 M1 → M3"])
