import pytest

from kn.quality.markdown_fences import unclosed_fences, without_fences


@pytest.mark.parametrize(
    "fence",
    [
        pytest.param("```text\n# x\n```", id="backticks"),
        pytest.param("~~~text\n# x\n~~~", id="tildes"),
        pytest.param("````text\n```\n# x\n```\n# x\n````", id="nested"),
        pytest.param("~~~text\n```\n# x\n~~~", id="backticks-in-tildes"),
        pytest.param("```text\n# x\n`````", id="longer-closing-mark"),
        pytest.param("```text\n```text\n# x\n```", id="closing-mark-with-a-word"),
        pytest.param("- ```text\n  # x\n  ```", id="list"),
        pytest.param("> ```text\n> # x\n> ```", id="quotation"),
        pytest.param("```\n```", id="empty"),
        pytest.param("```text\n<!--\n# x\n```", id="comment-mark-in-a-fence"),
    ],
)
def test_a_closed_fence_is_blanked_and_keeps_the_lines_around_it(fence: str) -> None:
    blank = "\n" * fence.count("\n")

    assert without_fences(f"before\n\n{fence}\n\n# After") == f"before\n\n{blank}\n\n# After"
    assert unclosed_fences(f"before\n\n{fence}\n\n# After") == []
    assert unclosed_fences(f"before\n\n{fence}") == []


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("```code``` starts the line\n\n# After\n", id="inline-code"),
        pytest.param("text\n\n    ```\n\n# After\n", id="indented-code"),
        pytest.param("``\n\n# After\n", id="two-backticks"),
        pytest.param("", id="empty"),
    ],
)
def test_text_that_opens_no_fence_stays(text: str) -> None:
    assert without_fences(text) == text
    assert unclosed_fences(text) == []


@pytest.mark.parametrize(
    "fence",
    [
        pytest.param("```text\n# x\n", id="backticks"),
        pytest.param("~~~text\n# x\n", id="tildes"),
        pytest.param("````text\n# x\n```\n", id="shorter-closing-mark"),
        pytest.param("```text\n# x\n~~~\n", id="other-closing-mark"),
        pytest.param("```text\n# x\n    ```\n", id="indented-closing-mark"),
        pytest.param("```", id="only-the-opening-mark"),
        pytest.param("```text\n# x", id="no-final-newline"),
        pytest.param("  ```text\n  ", id="final-spaces"),
        pytest.param("- ```text\n  # x\n", id="list"),
        pytest.param("> ```text\n> # x\n", id="quotation"),
    ],
)
def test_an_unclosed_fence_is_found_at_its_opening_line(fence: str) -> None:
    text = f"# Before\n\n```text\nclosed\n```\n\n{fence}"

    assert unclosed_fences(text) == [7]
    assert set(without_fences(text).split("\n")[6:]) == {""}


def test_a_fence_that_ends_with_its_list_leaves_the_next_heading() -> None:
    text = "- ```text\n  # x\n\n# After\n"

    assert unclosed_fences(text) == [1]
    assert without_fences(text) == "\n\n\n# After\n"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "<!--\n~~~\n# x\n~~~\n# y\n-->\n# z", "<!--\n\n\n\n# y\n-->\n# z", id="comment"
        ),
        pytest.param("<!--\n```\n# x\n-->\n# z", "<!--\n\n\n-->\n# z", id="unclosed-fence"),
        pytest.param("<!--\n```\n# x\n```\n# y", "<!--\n\n\n\n# y", id="unclosed-comment"),
        pytest.param("<!--\n```\n# x", "<!--\n\n", id="both-unclosed"),
        pytest.param("<div>\n```\n# x\n\n# y", "<div>\n\n\n\n# y", id="unclosed-fence-in-html"),
        pytest.param("# w\n\n<!--\n```\n```\n-->", "# w\n\n<!--\n\n\n-->", id="text-before"),
        pytest.param("<!--\n``` -->\n# z", "<!--\n``` -->\n# z", id="comment-end-on-the-mark"),
        pytest.param("<div>\n```\n# x\n```\n</div>", "<div>\n\n\n\n</div>", id="html"),
        pytest.param("> <!--\n> ```\n> # x\n> ```\n> -->", "> <!--\n\n\n\n> -->", id="quotation"),
    ],
)
def test_only_the_fences_of_a_comment_or_html_are_blanked(text: str, expected: str) -> None:
    assert without_fences(text) == expected
    assert unclosed_fences(text) == []


def test_other_line_separators_do_not_shift_the_lines() -> None:
    text = "a\fb\u2028c\n```text\n# x\n```\n# After\n"

    assert without_fences(text) == "a\fb\u2028c\n\n\n\n# After\n"
