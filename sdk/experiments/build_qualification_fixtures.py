"""Build qualification overlays on top of the frozen Condition G image."""
import argparse
import hashlib
import io
import subprocess
import tarfile
from pathlib import Path

from opencode.build import DOCKER, image_tag

FIXTURE_IMAGE = image_tag("G") + "-qualification"
HANDOFF_IMAGE = image_tag("G") + "-handoff"
RECEIPT_IMAGE = image_tag("G") + "-receipt"
HOST_RECEIPT_IMAGE = RECEIPT_IMAGE + "-host"
FILES = ("qualification_fixtures.py", "qualification_guest.py")
RECEIPT_FILES = (*FILES, "receipt_guest.py", "receipt_handoff.py", "qualification_receipt.md")
SOURCE = Path(__file__).resolve().parent
LABELS = ('{{ index .Config.Labels "abletonops.condition-g" }} '
          '{{ index .Config.Labels "abletonops.fixture-inputs" }}')
HANDOFF_GUIDANCE = "qualification_handoff.md"
HANDOFF_LABELS = ('{{ index .Config.Labels "abletonops.handoff-base" }} '
                  '{{ index .Config.Labels "abletonops.handoff-guide" }}')


def fixture_inputs():
    return source_inputs(FILES)


def source_inputs(files):
    value = hashlib.sha256()
    for name in files:
        value.update(name.encode() + b"\0" + (SOURCE / name).read_bytes())
    return value.hexdigest()


def guidance_inputs():
    return hashlib.sha256((SOURCE / HANDOFF_GUIDANCE).read_bytes()).hexdigest()


def image_id(tag):
    return subprocess.check_output([*DOCKER, "image", "inspect", tag, "--format", "{{.Id}}"],
                                   text=True).strip()


def overlay(tag, base, inputs, labels, instructions, files):
    frozen = image_id(base)
    dockerfile = (f"FROM {base}\n" + instructions.format(parent=frozen, inputs=inputs)).encode()
    pinned_tag = tag + "-" + hashlib.sha256(dockerfile).hexdigest()[:20]
    existing = subprocess.run([*DOCKER, "image", "inspect", pinned_tag, "--format", labels],
                              capture_output=True, text=True, check=False)
    if existing.returncode == 0:
        if existing.stdout.strip() != f"{frozen} {inputs}":
            raise ValueError("Existing content tag points at a different fixture bundle")
        subprocess.run([*DOCKER, "image", "tag", pinned_tag, tag], check=True)
        print(image_id(pinned_tag))
        return
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        entry = tarfile.TarInfo("Dockerfile")
        entry.size = len(dockerfile)
        archive.addfile(entry, io.BytesIO(dockerfile))
        for name in files:
            archive.add(SOURCE / name, arcname=name, recursive=False)
    subprocess.run([*DOCKER, "build", "-q", "--network=none", "-t", pinned_tag, "-t", tag, "-"],
                   input=buffer.getvalue(), check=True)
    if image_id(base) != frozen:
        raise ValueError("Frozen G image changed during fixture build")


def build(*, handoff=False, receipt=False, host=False):
    base = image_tag("G")
    if host:
        files = ("receipt_host_guest.py",)
        overlay(HOST_RECEIPT_IMAGE, RECEIPT_IMAGE, source_inputs(files), LABELS,
                "LABEL abletonops.condition-g={parent}\nLABEL abletonops.fixture-inputs={inputs}\n"
                "COPY receipt_host_guest.py /bench/sdk/experiments/\n"
                'ENTRYPOINT ["python","-Bu","/bench/sdk/experiments/receipt_host_guest.py"]\n', files)
        return
    if receipt:
        overlay(RECEIPT_IMAGE, base, source_inputs(RECEIPT_FILES), LABELS,
                "LABEL abletonops.condition-g={parent}\nLABEL abletonops.fixture-inputs={inputs}\n"
                f"COPY {' '.join(RECEIPT_FILES)} /bench/sdk/experiments/\n"
                "USER 0\nRUN echo >> /bench/skill.md && "
                "cat /bench/sdk/experiments/qualification_receipt.md >> /bench/skill.md\n"
                "USER 65534:65534\n"
                'ENTRYPOINT ["python","-Bu","/bench/sdk/experiments/receipt_guest.py"]\n', RECEIPT_FILES)
        return
    if handoff:
        overlay(HANDOFF_IMAGE, base, guidance_inputs(), HANDOFF_LABELS,
                "LABEL abletonops.handoff-base={parent}\nLABEL abletonops.handoff-guide={inputs}\n"
                f"COPY {HANDOFF_GUIDANCE} /bench/handoff-guidance.md\n"
                "USER 0\nRUN echo >> /bench/skill.md && cat /bench/handoff-guidance.md >> /bench/skill.md\n"
                "USER 65534:65534\n", (HANDOFF_GUIDANCE,))
        base = HANDOFF_IMAGE
    overlay(base + "-qualification", base, fixture_inputs(), LABELS,
            "LABEL abletonops.condition-g={parent}\nLABEL abletonops.fixture-inputs={inputs}\n"
            f"COPY {' '.join(FILES)} /bench/sdk/experiments/\n"
            'ENTRYPOINT ["python","-Bu","/bench/sdk/experiments/qualification_guest.py"]\n', FILES)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--handoff-guidance", action="store_true")
    mode.add_argument("--receipt-gated", action="store_true")
    mode.add_argument("--receipt-host", action="store_true")
    args = parser.parse_args()
    build(handoff=args.handoff_guidance, receipt=args.receipt_gated, host=args.receipt_host)
