#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Usage: tools/run_archive_check.sh DISTRIBUTION_DIR VERSION
# Run the archive checks in the released shared Living Proof image (compose service
# "packaging"), as the caller. DISTRIBUTION_DIR must be inside the checkout, which is mounted.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
dist=$(realpath --relative-to="$root" "$1")
case "$dist" in ..*) echo "Distribution directory must be inside the checkout" >&2; exit 1;; esac
docker compose run --rm --user "$(id -u):$(id -g)" packaging \
  bash tools/check_pypi_archives.sh "$dist" "$2"
