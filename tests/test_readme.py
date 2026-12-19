"""Số liệu trong README phải đúng bằng số trong runs/."""

from helpdesk.config import ROOT
from scripts.update_readme import render


def test_readme_matches_runs():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert render(text) == text, "Chạy: python scripts/update_readme.py"
