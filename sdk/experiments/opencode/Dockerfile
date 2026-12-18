FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d
COPY --chmod=755 .local-checks/oc243/opencode /usr/local/bin/opencode
COPY livecontrol/src /bench/livecontrol/src
COPY livecontrol/tests/memory_backend.py /bench/livecontrol/tests/
COPY livecontrol/.agents/skills/livecontrol-session/SKILL.md /bench/skill.md
COPY sdk/experiments/*.py /bench/sdk/experiments/
COPY sdk/experiments/opencode/guest.py /bench/sdk/experiments/
USER 65534:65534
WORKDIR /tmp
ENV HOME=/tmp/home
ENTRYPOINT ["python","-Bu","/bench/sdk/experiments/guest.py"]
