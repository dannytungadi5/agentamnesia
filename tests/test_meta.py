"""Package metadata stays consistent: pyproject version, __init__ version and the latest CHANGELOG heading."""
import re
import tomllib
from pathlib import Path

import agentamnesia

ROOT = Path(__file__).resolve().parent.parent


def test_version_matches_pyproject():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert data["project"]["version"] == agentamnesia.__version__


def test_version_matches_latest_changelog_heading():
    m = re.search(r"^## v(\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(), re.M)
    assert m, "no version heading in CHANGELOG.md"
    assert m.group(1) == agentamnesia.__version__
