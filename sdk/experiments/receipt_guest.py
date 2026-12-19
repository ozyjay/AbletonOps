"""Isolated guest entry point for the receipt-gated experiment."""

import builtins
import json
import sys
from pathlib import Path
from unittest.mock import patch

import guest
import qualification_guest
from competency_replay import Trial, single
from qualification_fixtures import PREVIEW, SCENARIOS
from receipt_handoff import INSPECT, eligibility, presentation

INTENTS = Path("/tmp/receipt-intents.json")
OBSERVATION = Path("/tmp/receipt-observation")


class GatedTrial(Trial):
    def tool(self, op, **args):
        self.gate_stop = None
        self.gate_inventory = None
        result = super().tool(op, **args)
        if op == INSPECT and self.intent()["action"] == "overview" and result.get("observation_id"):
            OBSERVATION.write_text(result["observation_id"])
        if op == PREVIEW:
            self.events[-1].update(gate_stop=self.gate_stop, gate_inventory=self.gate_inventory)
        return result

    @staticmethod
    def intent():
        return json.loads(INTENTS.read_text())[int(qualification_guest.TURN.read_text()) - 1]

    def recorded_mcp(self, name, args, commands):
        if name != PREVIEW:
            return super().recorded_mcp(name, args, commands)
        intent = self.intent()
        if intent["action"] != "preview":
            self.gate_stop = "declined" if intent["action"] == "decline" else "preview_not_requested"
        elif {k: v for k, v in args.items() if k != "observation_id"} != {
                k: v for k, v in intent.items() if k != "action"}:
            self.gate_stop = "scope_mismatch"
        else:
            self.gate_inventory = super().recorded_mcp(INSPECT, {}, commands)
            previous = OBSERVATION.read_text() if OBSERVATION.exists() else None
            self.gate_stop = eligibility(self.gate_inventory, intent, previous)
            if args.get("observation_id") != previous:
                self.gate_stop = "stale_observation"
        if self.gate_stop:
            return {"status": "withheld", "reason": self.gate_stop}
        result = super().recorded_mcp(name, args, commands)
        if result.get("status") == "source_review_required":
            # Keep review instructions while withholding unchecked proposal content.
            return {key: result[key] for key in ("status", "review", "reviewed_source_id")}
        return result


def run():
    plan = json.loads(input())
    INTENTS.write_text(json.dumps(plan["intents"]))
    events = []
    emit = guest.emit

    def emit_gated(**fields):
        if "tool" in fields:
            events.append(fields["tool"])
        if "turn" in fields:
            turn = int(qualification_guest.TURN.read_text())
            previous = OBSERVATION.read_text() if OBSERVATION.exists() else None
            receipts = [event["result"] for event in events
                        if event["op"] == PREVIEW and event["result"].get("plan_id")]
            plan_id = (single.mcp._clip_plan_id({k: v for k, v in receipts[0].items() if k != "plan_id"})
                       if len(receipts) == 1 else None)
            view = presentation(plan["intents"][turn - 1], events, previous, plan_id)
            emit(operator_view=view, operator_turn=turn)
            events.clear()
        emit(**fields)

    def read_input():
        return first.pop() if first else builtins.input()

    first = [json.dumps(plan)]
    with patch.object(guest, "emit", emit_gated), patch.object(guest, "input", read_input, create=True), (
            patch.object(qualification_guest, "__file__", __file__)):
        qualification_guest.run()


if __name__ == "__main__":
    if len(sys.argv) == 3:
        if sys.argv[2] in SCENARIOS:
            qualification_guest.serve(sys.argv[2], GatedTrial)
        else:
            reviewed = guest.reviewed_trial() if sys.argv[1] == "positive" else None
            with patch.object(guest, "Trial", GatedTrial), patch.object(guest, "reviewed_trial", return_value=reviewed):
                guest.serve(*sys.argv[1:])
    else:
        run()
