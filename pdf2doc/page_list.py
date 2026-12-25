"""Read the page lists given on the command line."""

from __future__ import annotations

import re

_PART = re.compile(r"\s*([0-9]+)\s*(?:-\s*([0-9]+)\s*)?")


def parse_page_list(text: str) -> list[range]:
    """The page numbers in text, such as "1,3,5-8", as one range per part. Both
    ends of a range in text are included.

    Raises ValueError if text is not a list of numbers and ranges.
    """
    ranges = []
    for part in text.split(","):
        match = _PART.fullmatch(part)
        if match is None:
            raise ValueError(
                f"invalid page list {text!r}: give numbers and ranges, such as 1,3,5-8"
            )
        first, last = int(match[1]), int(match[2] or match[1])
        if last < first:
            raise ValueError(f"invalid page range '{part.strip()}': it ends before it starts")
        ranges.append(range(first, last + 1))
    return ranges
