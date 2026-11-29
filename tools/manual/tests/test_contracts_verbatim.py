# SPDX-License-Identifier: Apache-2.0
"""The sealed contract manual copies schema and example JSON word for word."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CONTRACTS = ROOT / "artifacts/manual/source/contracts.md"


def test_contracts_page_copies_every_schema_and_example_verbatim() -> None:
    page = CONTRACTS.read_text()
    assert "Generated verbatim from the schemas and examples in this revision." in page
    found = []
    for directory in ("schema", "examples"):
        for path in sorted((ROOT / directory).rglob("*.json")):
            relative = str(path.relative_to(ROOT))
            body = path.read_text().strip()
            assert f"## {relative}" in page, relative
            assert f"```json\n{body}\n```" in page, relative
            found.append(relative)
    assert found
    for relative in found:
        assert page.count(f"## {relative}") == 1, relative
