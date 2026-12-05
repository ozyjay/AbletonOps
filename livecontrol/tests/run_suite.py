"""Run and measure CLI tests from a dedicated virtual environment."""

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import sysconfig


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "livecontrol" / "src"
SUITE = ROOT / "livecontrol" / "tests"


def python(*args, env=None, **kwargs):
    return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, env=env, check=False, **kwargs)


def write_matrix_results(log, output):
    outcomes = {}
    for line in log.splitlines():
        description, separator, outcome = line.rpartition(" ... ")
        if separator and description.endswith(")") and " (" in description and not description.startswith(" "):
            method, qualified = description[:-1].split(" (", 1)
            test_id = qualified if qualified.endswith(f".{method}") else f"{qualified}.{method}"
            outcomes[test_id] = outcome
    with (SUITE / "command-matrix.tsv").open(encoding="utf-8", newline="") as matrix:
        rows = list(csv.DictReader(matrix, delimiter="\t"))
    with (output / "command-results.tsv").open("w", encoding="utf-8", newline="") as results:
        columns = list(rows[0]) + ["success result", "failure result"]
        writer = csv.DictWriter(results, fieldnames=columns, delimiter="\t")
        writer.writeheader()
        for row in rows:
            writer.writerow(row | {f"{case} result": outcomes.get(row[f"{case} test"], "no pass recorded")
                                   for case in ("success", "failure")})


def check_coverage(coverage, mode):
    baselines = SUITE / "coverage-baseline.json"
    job = f"{sys.version_info.major}.{sys.version_info.minor}-{mode}"
    baseline = json.loads(baselines.read_text(encoding="utf-8")).get(job, {}) if baselines.exists() else {}
    totals = coverage["totals"]
    for statistic, count, total, floor in (("statement", "covered_lines", "num_statements", 85),
                                           ("branch", "covered_branches", "num_branches", 75)):
        measured = 100 * totals[count] / totals[total]
        minimum = max(floor, baseline.get(statistic, floor))
        if measured < minimum:
            raise SystemExit(f"{job} {statistic} coverage is {measured:.2f}%, below the {minimum:.2f}% floor.")


def measure(mode, output):
    if sys.version_info[:2] != (3, 15):
        raise SystemExit("Use the latest stable Python 3.15 patch release.")
    if sys.prefix == sys.base_prefix:
        raise SystemExit("Use a dedicated virtual environment with coverage.py installed.")
    output.mkdir(parents=True, exist_ok=False)
    config = output / "coveragerc"
    config.write_text("[run]\nbranch = True\nparallel = True\nsource_pkgs = livecontrol\n"
                      "[paths]\nsource =\n    livecontrol/src/livecontrol\n    */site-packages/livecontrol\n",
                      encoding="utf-8")
    env = os.environ.copy()
    for variable in ("PYTHONPATH", "LIVECONTROL_TEST_EXE", "COVERAGE_PROCESS_START", "LIVECONTROL_TEST_CHILDREN"):
        env.pop(variable, None)
    env["COVERAGE_FILE"] = str(output / ".coverage")
    if mode == "installed":
        scripts = Path(sysconfig.get_path("scripts"))
        env["LIVECONTROL_TEST_EXE"] = str(scripts / ("livecontrol.exe" if os.name == "nt" else "livecontrol"))
        if not Path(env["LIVECONTROL_TEST_EXE"]).is_file():
            raise SystemExit("Install the built wheel in the dedicated environment before running this mode.")
    else:
        env["PYTHONPATH"] = str(SOURCE)

    probe = python("-c", "import livecontrol; print(livecontrol.__file__)", env=env, capture_output=True, text=True)
    probe.check_returncode()
    package = Path(probe.stdout.strip()).resolve()
    expected = SOURCE if mode == "checkout" else Path(sysconfig.get_path("purelib")).resolve()
    if package.parent.parent != expected:
        raise SystemExit(f"Expected {mode} package under {expected}, imported {package}.")
    identity = {"python": sys.version, "executable": env.get("LIVECONTROL_TEST_EXE", sys.executable),
                "package": str(package), "mode": mode}
    print(json.dumps(identity, indent=2), flush=True)
    (output / "environment.json").write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")

    child_log = output / "cli-children.txt"
    hook = Path(sysconfig.get_path("purelib")) / "livecontrol_test_coverage.pth"
    with hook.open("x", encoding="utf-8") as file:
        file.write("import coverage; coverage.process_startup()\n")
    try:
        test_env = env | {"COVERAGE_PROCESS_START": str(config), "LIVECONTROL_TEST_CHILDREN": str(child_log)}
        result = python("-m", "unittest", "discover", "-s", SUITE, "-v", env=test_env,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                        errors="replace")
    finally:
        hook.unlink()
    print(result.stdout, end="", flush=True)
    (output / "tests.txt").write_text(result.stdout, encoding="utf-8")
    write_matrix_results(result.stdout, output)

    data_files = list(output.glob(".coverage.*"))
    children = len(child_log.read_text(encoding="utf-8").splitlines()) if child_log.exists() else 0
    counts = {"cli_children": children, "coverage_data_files": len(data_files), "expected_files": children + 1}
    (output / "processes.json").write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
    python("-m", "coverage", "combine", "--rcfile", config, env=env).check_returncode()
    python("-m", "coverage", "json", "--rcfile", config, "-o", output / "coverage.json", env=env).check_returncode()
    report = python("-m", "coverage", "report", "--rcfile", config, "--show-missing", env=env,
                    capture_output=True, text=True)
    print(report.stdout, end="")
    report.check_returncode()
    (output / "coverage.txt").write_text(report.stdout, encoding="utf-8")

    coverage = json.loads((output / "coverage.json").read_text(encoding="utf-8"))
    dispatch_line = next(i for i, line in enumerate((SOURCE / "livecontrol" / "cli.py").read_text(encoding="utf-8").splitlines(), 1)
                         if line.strip() == "return report()")
    cli_data = [module for name, module in coverage["files"].items() if Path(name).name == "cli.py"]
    if children == 0 or len(data_files) != children + 1:
        raise SystemExit(f"Missing or unexpected coverage process files: {counts}.")
    if len(cli_data) != 1 or dispatch_line not in cli_data[0]["executed_lines"]:
        raise SystemExit("Coverage did not record the child-only capabilities dispatch in the combined CLI source.")
    check_coverage(coverage, mode)
    return result.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("checkout", "installed"))
    parser.add_argument("output", type=Path, help="new directory for the evidence files")
    args = parser.parse_args()
    raise SystemExit(measure(args.mode, args.output.resolve()))
