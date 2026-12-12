"""Report existing Ruff findings and reject new or larger unexplained ones."""

import json
from pathlib import Path
import re
import subprocess
import sys


def findings(ruff):
    if subprocess.check_output([ruff, "--version"], text=True).strip() != "ruff 0.17.6":
        raise SystemExit("Use ruff==0.17.6 for comparable results.")
    result = subprocess.check_output([ruff, "check", "--config", ".github/ruff-design-smells.toml",
                                      "--output-format", "json", "--exit-zero", "livecontrol/src",
                                      "liveops/src", "sdk/max-for-live/articulation-stepper/build.py"])
    for item in json.loads(result):
        path = Path(item["filename"]).relative_to(Path.cwd())
        name = path.read_text(encoding="utf-8").splitlines()[item["location"]["row"] - 1]
        function = re.search(r"def (\w+)", name)[1]
        score = int(re.search(r"\((\d+) >", item["message"])[1])
        yield f"{path.as_posix()} {function} {item['code']}", score


if __name__ == "__main__":
    baseline = json.loads(Path(__file__).with_name("complexity-baseline.json").read_text())
    increased = []
    for key, score in findings(sys.argv[1]):
        print(key, score)
        if score > baseline.get(key, 0):
            increased.append(key)
    if increased:
        raise SystemExit("Review increased complexity and document any accepted change: " + ", ".join(increased))
