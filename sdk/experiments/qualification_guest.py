"""Overlay for model-facing fixtures. The frozen guest still owns the MCP and relay."""
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import guest
from competency_cases import KITS, VariationBackend, inject
from competency_replay import Trial
from livecontrol.errors import LiveControlError
from qualification_fixtures import PREVIEW, SCENARIOS, initial_backend, kit_for

TURN = Path("/tmp/qualification-turn")
ROOT = Path("/tmp")


def serve(case, base=Trial):
    kit = kit_for(case)
    track, source, *_ = KITS[kit]

    class ScenarioBackend(VariationBackend):
        def read_extended_midi(self, slot):
            if case == "missing-source":
                raise LiveControlError("missing_source_evidence", "Extended source notes are unavailable.")
            return super().read_extended_midi(slot)

    def reviewed(source_scene, target, subdivision):
        baseline = Trial(ROOT, "mcp-replay", "positive", kit, 0)
        baseline.variation(kit)
        result = baseline.tool(PREVIEW, observation_id=baseline.backend.identity, track=track,
                               from_scene=source_scene, to_scene=target, subdivision=subdivision,
                               duration=.125, velocity=80)
        return result["reviewed_source_id"]

    initial = reviewed(source, source + 1, 8)
    revision = reviewed(source, source + 2, 4) if case == "revise" else initial

    class ScenarioTrial(base):
        def variation(self, _kit):
            super().variation(kit)
            self.backend = initial_backend(case, ScenarioBackend)
            self.track, self.source = track, source
            if case == "stale" and int(TURN.read_text()) >= 2:
                inject(self.backend, "identity-change", source, source + 1)

        def recorded_mcp(self, name, args, commands):
            if case == "timeout" and name in (PREVIEW, "livecontrol_read_clip",
                                               "livecontrol_read_extended_clip", "livecontrol_device_tree"):
                raise LiveControlError("timeout", "The recording bridge timed out before returning evidence.")
            return super().recorded_mcp(name, args, commands)

        def tool(self, op, **args):
            turn = int(TURN.read_text())
            self.config.reviewed_source_id = revision if case == "revise" and turn == 3 else initial
            result = super().tool(op, **args)
            self.events[-1].update(bench_turn=turn, bench_identity=self.backend.identity,
                                   bench_writes=len(self.backend.writes))
            return result

    with patch.object(guest, "Trial", ScenarioTrial), patch.object(guest, "reviewed_trial", return_value=initial):
        guest.serve("positive", "F")


def run():
    launch = subprocess.Popen
    turns = 0

    def record_turn(argv, *args, **kwargs):
        nonlocal turns
        turns += 1
        TURN.write_text(str(turns))
        return launch(argv, *args, **kwargs)

    with patch.object(guest, "__file__", __file__), patch.object(guest.subprocess, "Popen", record_turn):
        guest.run()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[2] in SCENARIOS:
        serve(sys.argv[2])
    elif len(sys.argv) == 1:
        run()
    else:
        guest.serve(*sys.argv[1:])
