import argparse
import csv
from pathlib import Path
import unittest

from livecontrol.cli import parser


def leaves(command, path=()):
    for action in command._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                yield from leaves(child, (*path, name))
            return
        if action.dest == "operation" and action.choices:
            for operation in action.choices:
                yield " ".join((*path, operation))
            return
    yield " ".join(path)


class CommandMatrix(unittest.TestCase):
    def test_each_parser_leaf_has_named_success_and_failure_cases(self):
        path = Path(__file__).with_name("command-matrix.tsv")
        with path.open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file, delimiter="\t"))
        self.assertCountEqual([row["command"] for row in rows], list(leaves(parser())))
        for row in rows:
            with self.subTest(command=row["command"]):
                self.assertTrue(row["success case"])
                self.assertTrue(row["failure case"])
                self.assertIn(row["layer"], {"loopback CLI", "local CLI", "loopback CLI and local dispatch"})
                for column in ("success test", "failure test"):
                    test = unittest.defaultTestLoader.loadTestsFromName(row[column])
                    self.assertEqual(test.countTestCases(), 1)
                    self.assertNotEqual(next(iter(test)).__class__.__name__, "_FailedTest", row[column])
