"""The guides only name options that exist and link to places that exist."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

from pdf2doc.cli import build_parser, build_table_parser

ROOT = Path(__file__).parents[2]
GUIDES = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", *sorted((ROOT / "docs").glob("*.md"))]
ON_GITHUB = re.compile(
    r"https://github\.com/HenokAsaye/pdf_to_doc_converter/(?:blob|tree|raw)/main/"
)
"""README links are absolute, since PyPI shows the README too."""

guides = pytest.mark.parametrize("guide", GUIDES, ids=lambda path: path.name)


@guides
def test_links_lead_to_files_and_headings_that_exist(guide):
    for link in re.findall(r"\]\(([^)\s]+)\)", guide.read_text(encoding="utf-8")):
        name, _, anchor = link.partition("#")
        in_repository = ON_GITHUB.match(name)
        if in_repository:
            target = ROOT / name[in_repository.end() :]
        elif "://" in name:
            continue
        else:
            target = guide.parent / name if name else guide
        assert target.exists(), link
        assert not anchor or anchor in _anchors(target), link


@guides
def test_commands_use_options_that_exist(guide):
    for command in re.findall(r"^pdf2doc .*", guide.read_text(encoding="utf-8"), re.MULTILINE):
        arguments = shlex.split(command, comments=True)[1:]
        parser = build_table_parser() if arguments[0] == "table" else build_parser()
        for option in (item for item in arguments if item.startswith("-")):
            assert option in parser.format_help(), command


def _anchors(guide: Path) -> set[str]:
    """The anchors GitHub gives the headings of guide."""
    text = re.sub(r"^```.*?^```", "", guide.read_text(encoding="utf-8"), flags=re.M | re.S)
    headings = re.findall(r"^#+ (.+)$", text, re.MULTILINE)
    return {re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-") for heading in headings}
