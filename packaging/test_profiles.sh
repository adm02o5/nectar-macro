#!/usr/bin/env bash
# Test only non-mutating installer entry points, without access to package managers.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
bash_bin=$(command -v bash)
test_names=(arch cachyos debian endeavouros fedora manjaro mint opensuse popos ubuntu)
for name in "${test_names[@]}"; do
    profile="$root/$name/install.sh"
    "$bash_bin" -n "$profile"
    implicit=$(LC_ALL=C PATH=/nonexistent "$bash_bin" "$profile")
    dry=$(LC_ALL=C PATH=/nonexistent "$bash_bin" "$profile" --dry-run)
    [[ -n $dry && $implicit == "$dry" ]]
    LC_ALL=C PATH=/nonexistent "$bash_bin" "$profile" --help >/dev/null
    if LC_ALL=C PATH=/nonexistent "$bash_bin" "$profile" --not-a-mode >/dev/null 2>&1; then
        printf 'Invalid arguments passed for %s\n' "$name" >&2
        exit 1
    fi
    printf 'OK %s\n' "$name"
done
