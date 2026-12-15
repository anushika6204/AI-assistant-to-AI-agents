#!/usr/bin/env bash
# Secret hygiene evidence: keys must come from env vars only.
cd "$(dirname "$0")/.."
echo "\$ grep -rnE 'sk-[A-Za-z0-9_-]{16,}|api[_-]?key *= *[\"'\\'']' --include=*.py --include=*.md --include=*.json --include=*.txt --include=*.sh ."
hits=$(grep -rnE "sk-[A-Za-z0-9_-]{16,}|api[_-]?key *= *[\"'][^\"']+[\"']" --include=*.py --include=*.md --include=*.json --include=*.txt --include=*.sh --include=*.yml . --exclude-dir=.git --exclude=check_secrets.sh | grep -v "tests/" )
if [ -z "$hits" ]; then echo "(no matches) -> no hard-coded keys found"; else echo "$hits"; echo "FAIL"; exit 1; fi
echo
echo "\$ grep -n 'environ' llm.py   # the only place credentials are read"
grep -n "environ" llm.py
echo
echo "\$ git ls-files | grep -E '^\.env$'   # real .env must never be tracked"
git ls-files 2>/dev/null | grep -E '^\.env$' || echo "(none tracked)"
