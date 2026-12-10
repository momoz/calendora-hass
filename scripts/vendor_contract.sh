#!/usr/bin/env bash
# Re-vendor the /api/v1 contract from a Calendora commit:
#   scripts/vendor_contract.sh <calendora-sha>
#
# Copies exactly two artefacts, byte for byte, and nothing else from that repo:
#   docs/api-v1-extract-for-hass.md -> docs/API-SURFACE.md
#   fixtures/api-v1/*               -> fixtures/
# Both come from the commit itself (git show / git archive), never from the
# working tree, so whatever is checked out over there cannot leak in. Done by
# hand four times in October; the doc and the fixtures were once taken from
# different commits, which is what the fingerprint check below now catches
# before the test suite has to.
#
# Then it recomputes the §10 fingerprint over what landed and runs the contract
# tests. It does not commit: read the delta first.
set -euo pipefail

sha="${1:?usage: scripts/vendor_contract.sh <calendora-sha>}"
src="${CALENDORA_REPO:-$HOME/dev/calendora}"
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"

git -C "$src" cat-file -e "$sha^{commit}" 2>/dev/null \
  || { echo "no commit $sha in $src (fetch there first)" >&2; exit 1; }
full="$(git -C "$src" rev-parse --short "$sha")"

before_doc="$(git hash-object docs/API-SURFACE.md)"
before_list="$(cd fixtures && ls *.json | sort)"

git -C "$src" show "$full:docs/api-v1-extract-for-hass.md" > docs/API-SURFACE.md

# Replace, don't merge: a fixture Calendora deleted must disappear here too.
find fixtures -maxdepth 1 -type f -delete
git -C "$src" archive "$full" fixtures/api-v1 | tar -x --strip-components=2 -C fixtures

after_list="$(cd fixtures && ls *.json | sort)"

# §10: SHA-256 over every *.json in name order (plain string sort), feeding the
# file name then its raw bytes; first 16 hex chars. README.md is not hashed.
computed="$(.venv/bin/python - <<'EOF'
import hashlib, pathlib
h = hashlib.sha256()
for p in sorted(pathlib.Path("fixtures").glob("*.json"), key=lambda p: p.name):
    h.update(p.name.encode()); h.update(p.read_bytes())
print(h.hexdigest()[:16])
EOF
)"
stated="$(grep -o 'Contract fingerprint:\*\* `[0-9a-f]*`' docs/API-SURFACE.md | grep -o '[0-9a-f]\{16\}' || true)"

echo "source:       $src @ $full"
echo "extract:      $( [ "$before_doc" = "$(git hash-object docs/API-SURFACE.md)" ] && echo unchanged || git diff --shortstat -- docs/API-SURFACE.md)"
echo "fixtures:     $(echo "$before_list" | wc -l | tr -d ' ') -> $(echo "$after_list" | wc -l | tr -d ' ') json"
comm -13 <(echo "$before_list") <(echo "$after_list") | sed 's/^/  added    /'
comm -23 <(echo "$before_list") <(echo "$after_list") | sed 's/^/  removed  /'
git diff --name-only --diff-filter=M -- fixtures | sed 's/^/  changed  /'
echo "fingerprint:  stated $stated, computed $computed"
[ -n "$stated" ] && [ "$stated" = "$computed" ] \
  || { echo "FINGERPRINT MISMATCH: doc and fixtures are not from the same contract" >&2; exit 1; }

.venv/bin/pytest -q tests/test_vendored_contract_is_current.py tests/test_contract_fixtures.py
