"""Send only the fixed benchmark inputs to the local Docker build."""
import hashlib
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CLIENT = ".local-checks/oc243/opencode"
IMAGE = "abletonops-bench:2.4.3"
DOCKER = ["docker", "--context", "desktop-linux"]


def build():
    with (ROOT / CLIENT).open("rb") as client:
        if hashlib.file_digest(client, "sha256").hexdigest() != "a96b460eb050b92ae49ab6598d6652790870c8e211c325ad907f89ebd54ea184":
            raise ValueError("Expected OpenCode Linux x64 2.4.3")
    folder = Path(__file__).parent
    with subprocess.Popen([*DOCKER, "build", "-q", "--network=none", "-t", IMAGE, "-"], stdin=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdin, mode="w|", format=tarfile.GNU_FORMAT) as tar:
            tar.add(folder / "Dockerfile", arcname="Dockerfile")
            for pattern in (folder / "Dockerfile.dockerignore").read_text().splitlines():
                if pattern.startswith("!"):
                    for path in ROOT.glob(pattern[1:]):
                        if not path.is_file() or path.resolve() != path:
                            raise ValueError("Unexpected build input")
                        tar.add(path, arcname=path.relative_to(ROOT), recursive=False)
        proc.stdin.close()
        if proc.wait():
            raise SystemExit("Build failed")


if __name__ == "__main__":
    build()
