"""Send only the fixed benchmark inputs to the local Docker build."""
import argparse
import hashlib
import io
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CLIENT = ".local-checks/oc243/opencode"
IMAGE = "abletonops-bench:2.4.3"
DOCKER = ["docker", "--context", "desktop-linux"]
BASE = "efbc553f0e249a6384929c79a5eb41ca50d0adb4"
SKILL = "livecontrol/.agents/skills/livecontrol-session/SKILL.md"
DIAGNOSTICS = {"livecontrol/src/livecontrol/notes.py", "livecontrol/src/livecontrol/cli.py",
               "sdk/experiments/abletonops_mcp.py"}
ARMS_REV = "286fec40fbf7087f24aca13cbfa121ce5c65545c"
CONDITIONS = tuple("ABCDEFG")
GUIDANCE_REV = "153e5ee08c3878a6d67caaf77db31d9f373d0e96"
DIAGNOSTICS_REV = "d097b305b4f0ff5895cab6814f66f83353f3b944"


def image_tag(condition):
    return IMAGE if condition == "A" else IMAGE + "-" + condition.lower()


def revision(condition, name):
    if condition in ("D", "E", "F") and name == "sdk/experiments/opencode/guest.py":
        return ARMS_REV
    if condition in ("E", "F") and name != SKILL:
        return ARMS_REV
    if condition == "D" and name == "livecontrol/src/livecontrol/notes.py":
        return ARMS_REV
    if condition in ("B", "F") and name == SKILL:
        return GUIDANCE_REV
    if condition == "C" and name in DIAGNOSTICS:
        return DIAGNOSTICS_REV
    return BASE


def archive_input(tar, path, condition):
    name = path.relative_to(ROOT).as_posix()
    pinned = "F" if condition == "G" else condition
    if name == "sdk/experiments/clip_variation.py" and pinned not in ("E", "F"):
        return
    if name == CLIENT:
        tar.add(path, arcname=name, recursive=False)
        return
    content = subprocess.check_output(["git", "show", revision(pinned, name) + ":" + name], cwd=ROOT)
    if condition == "G" and name == SKILL:
        content += b"\n" + Path(__file__).with_name("variation-report.md").read_bytes()
    entry = tarfile.TarInfo(name)
    entry.size = len(content)
    tar.addfile(entry, io.BytesIO(content))


def build(condition):
    with (ROOT / CLIENT).open("rb") as client:
        if hashlib.file_digest(client, "sha256").hexdigest() != "a96b460eb050b92ae49ab6598d6652790870c8e211c325ad907f89ebd54ea184":
            raise ValueError("Expected OpenCode Linux x64 2.4.3")
    folder = Path(__file__).parent
    with subprocess.Popen([*DOCKER, "build", "-q", "--network=none", "-t", image_tag(condition), "-"], stdin=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdin, mode="w|", format=tarfile.GNU_FORMAT) as tar:
            tar.add(folder / "Dockerfile", arcname="Dockerfile")
            for pattern in (folder / "Dockerfile.dockerignore").read_text().splitlines():
                if pattern.startswith("!"):
                    for path in ROOT.glob(pattern[1:]):
                        if not path.is_file() or path.resolve() != path:
                            raise ValueError("Unexpected build input")
                        archive_input(tar, path, condition)
        proc.stdin.close()
        if proc.wait():
            raise SystemExit("Build failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--condition", choices=CONDITIONS, default="A")
    build(parser.parse_args().condition)
