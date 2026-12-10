"""Run the station archiver and push new readings to GitHub. Works on a Windows PC and on an
Android phone (Termux).

Why not on GitHub: the EPA site refuses GitHub's servers (docs/PROJECT_LOG.md, problem 26),
but accepts an ordinary connection in Pakistan.

Run it twice an hour on ONE device at a time (two devices would race each other):
  - Windows PC (in use), from Task Scheduler ("Saans station archiver"), without a console window:
        .venv\\Scripts\\pythonw.exe jobs\\run_archiver.py --device PC
  - A spare Android phone (not in use; set up by jobs/phone_setup.sh), from cron:
        python ~/saans/jobs/run_archiver.py --device phone

Each run:
  1. (--update-code only) pulls the latest code from main first. Off by default: a device
     that runs whatever was pushed last, unattended, is a risk if the GitHub account is misused,
  2. updates archive/ (a git worktree of the station-archive branch),
  3. saves new readings and latest.json there (jobs/archive_stations.py --latest),
  4. commits and pushes them.
If the device is offline, the readings wait in archive/ and go up with the next push.
Everything is logged to logs/archiver.log. Standard library only.
"""
from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "archive"
ARCHIVER = ROOT / "jobs" / "archive_stations.py"
LOG = ROOT / "logs" / "archiver.log"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows: no console flashing up

log = logging.getLogger("archiver")


def run(*cmd: str | Path, cwd: Path = ARCHIVE, quiet: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW, timeout=300)
    out = (p.stdout + p.stderr).strip()
    if out and not quiet:
        log.info("%s\n    %s", " ".join(map(str, cmd[:3])), out.replace("\n", "\n    "))
    return p


def git(*args: str, cwd: Path = ARCHIVE) -> subprocess.CompletedProcess:
    return run("git", *args, cwd=cwd)


def update_archive() -> bool:
    """Bring archive/ up to date with GitHub.

    If another device pushed a file this one also changed (latest.json, during a switch-over),
    keep this device's copy rather than stopping. Never leave a half-finished rebase behind.
    """
    if git("pull", "--rebase", "-X", "theirs", "--quiet").returncode == 0:
        return True
    if run("git", "rev-parse", "-q", "--verify", "REBASE_HEAD", quiet=True).returncode == 0:
        git("rebase", "--abort")
    return False


def push() -> bool:
    for _ in range(3):
        if git("push", "--quiet").returncode == 0:
            return True
        update_archive()
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--device", default="PC", help="name shown in commit messages, e.g. PC or phone")
    ap.add_argument("--update-code", action="store_true", help="pull the latest code from main first")
    args = ap.parse_args()

    LOG.parent.mkdir(exist_ok=True)
    handler = RotatingFileHandler(LOG, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.info("--- run start (%s)", args.device)

    if args.update_code and git("pull", "--ff-only", "--quiet", cwd=ROOT).returncode != 0:
        log.warning("could not update the code (offline?); using the copy already here")

    if not (ARCHIVE / ".git").exists():
        log.error("archive/ is missing. Set it up with: git worktree add archive station-archive")
        return 1

    if not update_archive():
        log.warning("could not update archive/ (offline?); carrying on with the local copy")

    saved = run(sys.executable, ARCHIVER, "--out", ARCHIVE, "--latest", cwd=ROOT)
    if saved.returncode != 0:
        log.error("archiver reported a problem (exit %s); anything it saved is still committed", saved.returncode)

    git("add", "stations", "latest.json")
    if git("diff", "--cached", "--quiet").returncode == 0:
        log.info("nothing new to commit")
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        git("commit", "--quiet", "-m", f"Station readings {stamp} ({args.device})")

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
