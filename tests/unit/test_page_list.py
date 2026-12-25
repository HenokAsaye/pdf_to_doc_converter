from __future__ import annotations

import pytest

from pdf2doc.errors import count_from_one, page_failed
from pdf2doc.page_list import parse_page_list


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("4", [4]),
        ("0,2,4", [0, 2, 4]),
        ("1,3,5-8", [1, 3, 5, 6, 7, 8]),
        ("7-7", [7]),
        (" 1 , 3 - 4 ", [1, 3, 4]),
    ],
)
def test_numbers_and_ranges_are_read(text, expected):
    assert [page for numbers in parse_page_list(text) for page in numbers] == expected


@pytest.mark.parametrize("text", ["", "a", "1,,2", "1,", "-3", "3-", "1-2-3", "1.5", "1 2"])
def test_other_text_is_rejected_with_an_example(text):
    with pytest.raises(ValueError, match="such as 1,3,5-8"):
        parse_page_list(text)


def test_range_that_goes_down_is_rejected():
    with pytest.raises(ValueError, match="'8-5': it ends before it starts"):
        parse_page_list("1,8-5")


def test_message_can_count_pages_from_one():
    message = page_failed(9, "error 4")

    assert message == "Page 9 (counting from 0) could not be converted (error 4)"
    assert count_from_one(message) == "Page 10 could not be converted (error 4)"
