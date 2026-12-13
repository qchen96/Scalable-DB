# env.sh: load this project's environment into your CURRENT terminal.
#
# Usage (run it with "source", not "./env.sh"):
#     source env.sh
#
# Why "source"? Running a script normally starts a separate shell, and any
# settings it makes disappear when it ends. "source" runs the lines in your
# own terminal, so the settings below stay active there.
#
# Run this once in every new terminal before using python or cbt for the project.

# Tell the Python client and cbt to use the local emulator (started by
# setup.sh) instead of the real Google Cloud.
export BIGTABLE_EMULATOR_HOST=localhost:8086

# Activate the project's virtual environment, so "python" and "pip" use .venv
# and its installed packages. The path is relative to this file's folder, so
# it works no matter which folder you run "source" from.
source "$(dirname "${BASH_SOURCE[0]:-$0}")/.venv/bin/activate"

# Confirm what was set.
echo "BIGTABLE_EMULATOR_HOST=$BIGTABLE_EMULATOR_HOST, venv active ($(python --version))"