"""Every advertised parser route has a named workflow and rejects invalid CLI input."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from liveops.cli import build_parser, dispatch, UsageError
from liveops.live_set_identity import integration, SetPathError
from liveops.render import RenderError


def leaves(parser, prefix=()):
    for option in parser._actions:
        if isinstance(option, argparse._SubParsersAction):
            for key, child in option.choices.items():
                yield from leaves(child, (*prefix, key))
            return
    yield " ".join(prefix)


class CliContract(unittest.TestCase):
    def invoke(self, *args, status=0):
        installed = os.environ.get("LIVEOPS_TEST_EXE")
        command = [installed] if installed else [sys.executable, "-m", "liveops"]
        proc = subprocess.run([*command, *args, "--json"], capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, status, proc.stderr)
        return json.loads(proc.stdout)

    def test_capabilities_and_matrix(self):
        self.assertTrue(self.invoke("capabilities")["operations"])
        rows = Path(__file__).with_name("command-matrix.tsv").read_text().splitlines()[1:]
        matrix = [row.split("\t") for row in rows]
        self.assertCountEqual([name for name, _ in matrix], list(leaves(build_parser())))
        for command, case in matrix:
            with self.subTest(command=command):
                suite = unittest.defaultTestLoader.loadTestsFromName(case)
                self.assertEqual(suite.countTestCases(), 1)
                self.assertNotEqual(type(next(iter(suite))).__name__, "_FailedTest", case)
                error = self.invoke(*command.split(), "--unknown-argument", status=2)
                self.assertEqual(error["error"]["code"], "usage")

    def test_unknown_routes_do_not_fall_through(self):
        for group in ("archive", "set", "library", "other"):
            with self.assertRaises(UsageError):
                dispatch(argparse.Namespace(command=group, action="unhandled"))

    def test_optional_integration_errors(self):
        with patch.dict(sys.modules, {"livecontrol": None}):
            with self.assertRaisesRegex(RenderError, "Install"):
                integration(RenderError)
        with patch("livecontrol.integration.API_VERSION", 99):
            with self.assertRaisesRegex(SetPathError, "API 1"):
                integration(SetPathError)
