#!/bin/sh
set -eu

bindir="$HOME/.local/bin"
mkdir -p "$bindir"
tmp=$(mktemp "$bindir/.herdr.XXXXXX")
trap 'rm -f "$tmp"' EXIT
install -m 755 "$(dirname "$0")/herdr.py" "$tmp"
mv -f "$tmp" "$bindir/herdr.py"
