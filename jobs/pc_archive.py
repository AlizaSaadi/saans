"""Run the station archiver on this PC and push new readings to GitHub.

Why on this PC: the EPA site refuses GitHub's servers (docs/PROJECT_LOG.md, problem 26),
but accepts an ordinary home connection in Pakistan.

Windows Task Scheduler runs this twice an hour (task "Saans station archiver") with the
project's own Python, without a console window:

    .venv\\Scripts\\pythonw.exe jobs\\pc_archive.py

Each run:
  1. updates archive/ (a local copy of the station-archive branch),
  2. saves new readings and latest.json there (jobs/archive_stations.py --latest),
  3. commits and pushes them, using this project's own GitHub login.
If the PC is offline, the readings wait in archive/ and go up with the next push.
Everything is logged to logs/pc_archive.log.
"""
from __future__ import annotations

import logging
import subprocess
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "archive"
ARCHIVER = ROOT / "jobs" / "archive_stations.py"
LOG = ROOT / "logs" / "pc_archive.log"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console flashing up (Windows)

log = logging.getLogger("pc_archive")


def run(*cmd: str | Path, cwd: Path = ARCHIVE, quiet: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW, timeout=300)
    out = (p.stdout + p.stderr).strip()
    if out and not quiet:
        log.info("%s\n    %s", " ".join(map(str, cmd[:3])), out.replace("\n", "\n    "))
    return p


def git(*args: str) -> subprocess.CompletedProcess:
    return run("git", *args)


def push() -> bool:
    for _ in range(3):
        if git("push", "--quiet").returncode == 0:
            return True
        git("pull", "--rebase", "--quiet")
    return False


def main() -> int:
    LOG.parent.mkdir(exist_ok=True)
    handler = RotatingFileHandler(LOG, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.info("--- run start")

    if not (ARCHIVE / ".git").exists():
        log.error("archive/ is missing. Set it up with: git worktree add archive station-archive")
        return 1

    if git("pull", "--rebase", "--quiet").returncode != 0:
        log.warning("could not update archive/ (offline?); carrying on with the local copy")

    saved = run(sys.executable, ARCHIVER, "--out", ARCHIVE, "--latest", cwd=ROOT)
    if saved.returncode != 0:
        log.error("archiver reported a problem (exit %s); anything it saved is still committed", saved.returncode)

    git("add", "stations", "latest.json")
    if git("diff", "--cached", "--quiet").returncode == 0:
        log.info("nothing new to commit")
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        git("commit", "--quiet", "-m", f"Station readings {stamp} (PC)")

    ahead = run("git", "rev-list", "--count", "@{u}..HEAD", quiet=True).stdout.strip()
    if ahead not in ("", "0"):
        if push():
            log.info("pushed %s commit(s)", ahead)
        else:
            log.error("push failed; the commits stay in archive/ and go up next time")
            return 1
    return saved.returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log.exception("crashed")
        sys.exit(1)
