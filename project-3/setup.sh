#!/usr/bin/env bash
# The shebang line above tells the OS to run this script with bash,
# not sh, so we can use bash features like arrays and [[ ... ]].
# setup.sh: Stage 1 deliverable. Builds the whole local environment with one command.
#
# Usage:
#     ./setup.sh
#
# What it does, in order:
#   1. Makes sure the Google Cloud CLI (gcloud) is installed.
#   2. Makes sure the gcloud components beta, bigtable (the emulator) and cbt are installed.
#   3. Starts the Bigtable emulator on localhost:8086 in the background.
#   4. Creates the Python virtual environment (.venv) and installs requirements.txt.
#   5. Writes ~/.cbtrc so the cbt tool knows which project and instance to use.
#   6. Verifies the connection from Python (verify_connection.py) and from cbt.
#
# Safe to run again: each step skips work that's already done. Run it again
# after a restart, because the emulator keeps data in memory only.

# Stop at the first error (-e), treat unset variables as errors (-u), and fail
# a pipeline if any command in it fails (-o pipefail).
set -euo pipefail

# Run from this script's folder, so relative paths (.venv, requirements.txt) work
# no matter where the script is started from.
cd "$(dirname "$0")"

# Emulator address. Keep in sync with EMULATOR_HOST in config.py and env.sh.
HOST=localhost
PORT=8086

# Bigtable names written into ~/.cbtrc. Keep in sync with config.py.
PROJECT_ID=scalable-db-course
INSTANCE_ID=smart-grid-emulator

# Print a visible header before each step.
step() { printf "\n==> %s\n" "$1"; }

# ---------------------------------------------------------------------------
# 1. Google Cloud CLI
#    Installs it with Homebrew if missing, then loads it into this shell's PATH.
# ---------------------------------------------------------------------------
step "Google Cloud CLI"
if ! command -v gcloud >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then
    brew install --cask google-cloud-sdk
    # shellcheck disable=SC1091
    source "$(brew --prefix)/share/google-cloud-sdk/path.bash.inc"
  else
    echo "gcloud not found. Install it from https://cloud.google.com/sdk/docs/install and re-run."
    exit 1
  fi
fi
gcloud --version | head -1

# ---------------------------------------------------------------------------
# 2. gcloud components
#    beta     = needed for "gcloud beta emulators ..." commands
#    bigtable = the Bigtable emulator itself
#    cbt      = the Bigtable command-line tool
#    Lists what's installed and installs only what's missing.
# ---------------------------------------------------------------------------
step "gcloud components: beta, bigtable, cbt"
installed=$(gcloud components list --filter="state.name=Installed" --format="value(id)" 2>/dev/null || true)
missing=()
for c in beta bigtable cbt; do
  grep -qx "$c" <<<"$installed" || missing+=("$c")
done
if ((${#missing[@]})); then
  gcloud components install "${missing[@]}" --quiet
else
  echo "All installed."
fi

# ---------------------------------------------------------------------------
# 3. Bigtable emulator
#    "nc -z" checks whether something is already listening on the port.
#    If not, starts the emulator in the background (nohup ... &) so it keeps
#    running after this script ends, logs to emulator.log, saves its process ID
#    to emulator.pid (stop it later with: kill $(cat emulator.pid)), then waits
#    up to 30 seconds for it to accept connections.
# ---------------------------------------------------------------------------
step "Bigtable emulator on $HOST:$PORT"
if nc -z "$HOST" "$PORT" 2>/dev/null; then
  echo "Already running."
else
  nohup gcloud beta emulators bigtable start --host-port="$HOST:$PORT" > emulator.log 2>&1 &
  echo $! > emulator.pid
  for _ in $(seq 1 30); do
    nc -z "$HOST" "$PORT" 2>/dev/null && break
    sleep 1
  done
  nc -z "$HOST" "$PORT" 2>/dev/null || { echo "Emulator did not start. See emulator.log"; exit 1; }
  echo "Started (log: emulator.log). Note: the emulator keeps data in memory only."
fi

# Point the verification steps below at the emulator. This only lasts while the
# script runs; in your own terminals, use "source env.sh".
export BIGTABLE_EMULATOR_HOST="$HOST:$PORT"

# ---------------------------------------------------------------------------
# 4. Python virtual environment
#    .venv keeps this project's packages separate from the rest of your Mac.
#    Creates it only if missing, then installs or updates the packages and
#    prints the Bigtable library version to prove the import works.
# ---------------------------------------------------------------------------
step "Python venv + packages"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -c "import google.cloud.bigtable as b; print('google-cloud-bigtable', b.__version__)"

# ---------------------------------------------------------------------------
# 5. cbt configuration
#    cbt reads its default project and instance from ~/.cbtrc, so you can type
#    "cbt ls" instead of "cbt -project ... -instance ... ls".
# ---------------------------------------------------------------------------
step "cbt config (~/.cbtrc)"
cat > "$HOME/.cbtrc" <<EOF
project = $PROJECT_ID
instance = $INSTANCE_ID
EOF
cat "$HOME/.cbtrc"

# ---------------------------------------------------------------------------
# 6. Verify connectivity
#    Python: create a table, write and read a row, delete the table.
#    cbt:    list tables. An empty list still proves the connection works.
# ---------------------------------------------------------------------------
step "Verify: Python client"
.venv/bin/python verify_connection.py

step "Verify: cbt"
cbt ls && echo "cbt connected (an empty list just means no tables yet)."

printf "\nSetup complete. In each new terminal, run:  source env.sh\n"
