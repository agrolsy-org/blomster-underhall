"""Release-kontrakt: manifestets version ska stämma med cache-URL och dokumentation."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
COMPONENT = ROOT / "custom_components/blomster_maintenance"


def manifest_version() -> str:
    return json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))["version"]


def test_card_cache_version_matches_manifest():
    frontend = (COMPONENT / "frontend.py").read_text(encoding="utf-8")
    match = re.search(r'CARD_URL = ".*\?v=([^"]+)"', frontend)
    assert match, "CARD_URL saknar ?v=-version"
    assert match.group(1) == manifest_version()


def test_documentation_claims_match_manifest():
    version = manifest_version()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"Version {version} hanterar" in readme
    architecture = (ROOT / "docs/architecture.md").read_text(encoding="utf-8")
    assert f"Avstämd mot integration {version}." in architecture


CANONICAL_REPO = "agrolsy-org/blomster-underhall"


def test_repository_urls_use_canonical_repo():
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["documentation"] == f"https://github.com/{CANONICAL_REPO}"
    assert manifest["issue_tracker"] == f"https://github.com/{CANONICAL_REPO}/issues"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"https://github.com/{CANONICAL_REPO}\n" in readme
    assert "github.com/agrolsy/" not in readme


def test_servicebook_lists_all_interval_types():
    text = (ROOT / "SERVICEBOOK.md").read_text(encoding="utf-8")
    for kind in ("days", "weeks", "months", "years", "meter", "liters", "hours", "starts"):
        assert f"- `{kind}`" in text
