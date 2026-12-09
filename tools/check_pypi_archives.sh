#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Check the metadata of the two original distributions, then install the wheel and the source
# archive separately, each in a fresh environment, and exercise them. Runs inside the released
# shared Living Proof image.
set -euo pipefail
dist=$(realpath "$1")
version=$2
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
uvx --no-config --index-url https://pypi.org/simple --from twine==7.0.0 \
  --with packaging==26.2 twine check --strict "$dist"/*.whl "$dist"/*.tar.gz
cd "$scratch"
for extension in whl tar.gz; do
  venv=$(mktemp -d -p "$scratch")
  if [[ "$version" == *.dev* ]]; then
    # Candidate forecasts may contain a decimal serial wider than uv supports.
    python3.12 -m venv "$venv"
    "$venv/bin/python" -m pip install --index-url https://pypi.org/simple "$dist"/*."$extension"
    "$venv/bin/python" -m pip check
  else
    uv --no-config venv --python 3.12 --no-python-downloads "$venv"
    uv --no-config --no-cache pip install --python "$venv/bin/python" \
      --index-url https://pypi.org/simple "$dist"/*."$extension"
    uv --no-config pip check --python "$venv/bin/python"
  fi
  "$venv/bin/python" -I "$root/tools/installed_archive.py" check "$version"
done
