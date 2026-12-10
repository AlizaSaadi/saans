#!/data/data/com.termux/files/usr/bin/bash
# One-time setup of the Saans station archiver on an Android phone (Termux).
#
# NOT IN USE: the archiver runs on the owner's PC. This is kept for a SPARE phone with nothing
# personal on it. Don't run it on a daily phone: it installs an app from outside the Play Store,
# turns off battery limits for Termux and holds a wake lock (docs/PROJECT_LOG.md, problem 31).
#
# The scheduled job does NOT download new code by itself. To update the code on the phone,
# do it deliberately: git -C ~/saans pull
#
# In Termux, type this one line:
#   pkg install -y git && git clone https://github.com/AlizaSaadi/saans.git ~/saans && bash ~/saans/jobs/phone_setup.sh
#
# Safe to run again: anything already done is skipped.
# What it sets up:
#   ~/saans             the code (main branch), updated only when you run git pull
#   ~/saans/archive     the station-archive branch, where readings are saved
#   ~/.ssh/saans_deploy an upload key that can only push to this one repo (a GitHub "deploy key")
#   cron                runs jobs/run_archiver.py at :17 and :47 past every hour
# Nothing else on the phone is changed.
set -euo pipefail

REPO_URL=https://github.com/AlizaSaadi/saans.git
PUSH_URL=git@github-saans:AlizaSaadi/saans.git
GIT_NAME=AlizaSaadi
GIT_EMAIL=172171265+AlizaSaadi@users.noreply.github.com
DIR="$HOME/saans"
KEY="$HOME/.ssh/saans_deploy"
# GitHub's published SSH host key (checked against ssh-keyscan and api.github.com/meta, 10 Dec 2026)
GITHUB_HOST_KEY="github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl"

echo "== 1/5 Installing Python, git, ssh and cron (a few minutes the first time)"
apt-get update -q
apt-get -y -q -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold full-upgrade
apt-get -y -q install python git openssh cronie procps

echo "== 2/5 Getting the code and the archive"
[ -d "$DIR/.git" ] || git clone "$REPO_URL" "$DIR"
git -C "$DIR" config user.name "$GIT_NAME"
git -C "$DIR" config user.email "$GIT_EMAIL"
git -C "$DIR" remote set-url --push origin "$PUSH_URL"   # read over https, write with the upload key
[ -e "$DIR/archive/.git" ] || git -C "$DIR" worktree add archive station-archive

echo "== 3/5 Upload key (lets this phone add readings to the repo, nothing else)"
mkdir -p "$HOME/.ssh" && chmod 700 "$HOME/.ssh"
[ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -C "saans-phone" -f "$KEY"
if ! grep -q "^Host github-saans" "$HOME/.ssh/config" 2>/dev/null; then
  cat >> "$HOME/.ssh/config" <<EOF

Host github-saans
    HostName github.com
    HostKeyAlias github.com
    User git
    IdentityFile $KEY
    IdentitiesOnly yes
EOF
fi
chmod 600 "$HOME/.ssh/config"
grep -qF "$GITHUB_HOST_KEY" "$HOME/.ssh/known_hosts" 2>/dev/null || echo "$GITHUB_HOST_KEY" >> "$HOME/.ssh/known_hosts"

echo "== 4/5 Schedule: :17 and :47 past every hour"
JOB="17,47 * * * * $PREFIX/bin/python $DIR/jobs/run_archiver.py --device phone >/dev/null 2>&1"
{
  crontab -l 2>/dev/null | grep -v -e 'run_archiver.py' -e '^PATH=' -e '^HOME=' || true
  echo "PATH=$PREFIX/bin:/system/bin"
  echo "HOME=$HOME"
  echo "$JOB"
} | crontab -

echo "== 5/5 Keep it running in the background"
# Opening Termux (re)starts the scheduler and holds a wake lock, so Android doesn't freeze it.
if ! grep -q "saans archiver" "$HOME/.bashrc" 2>/dev/null; then
  cat >> "$HOME/.bashrc" <<'EOF'
# saans archiver: keep the scheduler running and stop Android from freezing it
termux-wake-lock
pgrep -x crond >/dev/null || crond
EOF
fi
# Same after a restart, if the optional Termux:Boot app is installed.
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/saans-archiver" <<'EOF'
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
crond
EOF
chmod +x "$HOME/.termux/boot/saans-archiver"
termux-wake-lock
pgrep -x crond >/dev/null || crond

cat <<EOF

Setup done. One step left: give the upload key permission on GitHub.
  github.com/AlizaSaadi/saans > Settings > Deploy keys > Add deploy key
    Title: saans phone
    Key:   the line below
    Tick:  Allow write access
------------------------------------------------------------------------
$(cat "$KEY.pub")
------------------------------------------------------------------------
Then test it (takes about 10 seconds):
  python ~/saans/jobs/run_archiver.py --device phone; tail -n 5 ~/saans/logs/archiver.log
EOF
