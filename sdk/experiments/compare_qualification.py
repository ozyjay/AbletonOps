"""Compare measured configurations and derive the smallest passing tested context."""
import argparse
import re

from opencode.build import ROOT
from opencode.campaign import read_json, write_json
from report_qualification import distribution, report


def evidence(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", name):
        raise ValueError("Expected local evidence name")
    folder = ROOT / ".local-checks" / name
    if folder.resolve() != folder:
        raise ValueError("Expected local evidence directory")
    return folder


def context_losses(name):
    runtime = evidence(name + "-runtime")
    logs = [runtime / "stderr.log", *sorted(runtime.glob("resume-*/stderr.log"))]
    observed = [count for logfile in logs if logfile.is_file() for count in re.findall(
        r"stop processing: .*?truncated = (\d+)", logfile.read_text(encoding="utf-8", errors="replace"))]
    return sum(int(count) for count in observed) if observed else None


def comparison(names):
    series = {}
    for name in names:
        folder = evidence(name)
        plan = read_json(folder / "plan.json")
        report_data = report(folder)
        losses = context_losses(name)
        accounted = sum(stats["context_limit_turns"] for model in report_data["models"].values()
                        for stats in model["cases"].values())
        compatibility = [read_json(path) for path in sorted(folder.glob("*.compatibility.json"))]
        for tag, model in report_data["models"].items():
            key = f"{tag}@{model['digest']}"
            probe = [turn for row in compatibility if row["model"]["tag"] == tag for turn in row["turns"]]
            series.setdefault(key, []).append({"evidence": name, "settings": plan["settings"],
                                               "provider": plan["provider"], "image": plan["image"],
                                               "revision": plan["revision"], "truncated_turns": losses,
                                               "unattributed_truncation": None if losses is None
                                               else max(0, losses - accounted),
                                               "compatibility_cold_ms": distribution([
                                                   t["provider_ms"] for t in probe if t["before"] is None]),
                                               "compatibility_warm_ms": distribution([
                                                   t["provider_ms"] for t in probe if t["before"] is not None]),
                                               "cases": model["cases"], "stages": model["stages"]})
    return {key: {"runs": entries, "smallest_effective_tested": smallest(entries)}
            for key, entries in series.items()}


def smallest(entries):
    result = {}
    for case in ("positive", "offline"):
        passed = []
        for entry in entries:
            stats = entry["cases"].get(case)
            if not stats:
                continue
            observed = stats["effective_contexts"]
            settings = entry["settings"]
            if (observed == [settings["context_length"]] and stats["placements"] == [settings["placement"]]
                    and stats["scheduled"] == stats["verified"] and entry["unattributed_truncation"] == 0
                    and stats["length_finishes"] == 0):
                passed.append(observed[0])
        result[case] = min(passed) if passed else None
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", help="fresh local evidence name")
    parser.add_argument("campaigns", nargs="+")
    args = parser.parse_args()
    folder = evidence(args.output)
    folder.mkdir()
    write_json(folder / "comparison.json", comparison(args.campaigns))


if __name__ == "__main__":
    main()
