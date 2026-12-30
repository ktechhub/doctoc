from unittest.mock import patch, MagicMock

import pytest
from click.testing import CliRunner
from doctoc.cli import main
from doctoc.markdown import MarkdownError, as_link, escape, get_links, headers, toc
from doctoc.core import (
    ExistingUnmanagedTocError,
    is_current,
    modify_and_write,
    render_diff,
    write_combined_toc,
    TOC_START_TAG,
    TOC_END_TAG,
)

# ---------------------------------------------------------------------------
# headers()
# ---------------------------------------------------------------------------


def test_headers_basic():
    md = "# H1\n## H2\n### H3"
    assert list(headers(md)) == [(1, "H1"), (2, "H2"), (3, "H3")]


def test_headers_skips_fenced_backtick():
    md = "# Real\n```\n# Fake\n```\n## Also Real"
    assert list(headers(md)) == [(1, "Real"), (2, "Also Real")]


def test_headers_skips_fenced_tilde():
    md = "# Real\n~~~\n# Fake\n~~~\n## Also Real"
    assert list(headers(md)) == [(1, "Real"), (2, "Also Real")]


def test_headers_fence_requires_matching_marker():
    # A backtick fence is NOT closed by a tilde fence
    md = "```\n# Fake\n~~~\n# Still Fake\n```\n# Real"
    assert list(headers(md)) == [(1, "Real")]


def test_headers_ignores_indented_code_block():
    # Indented-only (non-fenced) lines that look like headers are still parsed
    # because the HEADER_PAT allows up to 3 spaces of indent
    md = "# H1\n    # not a header (4 spaces)"
    result = list(headers(md))
    assert (1, "H1") in result
    assert not any(h == "not a header (4 spaces)" for _, h in result)


def test_headers_unterminated_fence_raises():
    md = "# Real\n```\n# Fake\n## Still Fake"
    with pytest.raises(MarkdownError, match="line 2"):
        list(headers(md))


def test_headers_unterminated_fence_names_path():
    md = "# Real\n```\n# Fake"
    with pytest.raises(MarkdownError, match="notes.md"):
        list(headers(md, path="notes.md"))


def test_headers_unterminated_fence_omits_path_when_absent():
    md = "# Real\n```\n# Fake"
    with pytest.raises(MarkdownError) as excinfo:
        list(headers(md))
    assert str(excinfo.value).startswith("unterminated code fence")


# ---------------------------------------------------------------------------
# as_link()
# ---------------------------------------------------------------------------


def test_as_link_basic():
    assert as_link("Header with spaces") == "header-with-spaces"


def test_as_link_special_chars():
    assert as_link("Hello, World!") == "hello-world"


def test_as_link_numbers():
    assert as_link("Section 1.2") == "section-1-2"


def test_as_link_leading_trailing_hashes():
    assert as_link("## My Header ##") == "my-header"


def test_as_link_numbered_heading():
    # GitHub converts periods between numbers to hyphens too, not just spaces.
    assert as_link("1.1 My first header") == "1-1-my-first-header"


def test_as_link_numbered_heading_no_double_hyphen():
    # A period immediately followed by a space must not produce a double hyphen.
    assert as_link("1. My first header") == "1-my-first-header"


# ---------------------------------------------------------------------------
# escape()
# ---------------------------------------------------------------------------


def test_escape_brackets():
    assert escape("Example [String]") == "Example \\[String\\]"


def test_escape_no_brackets():
    assert escape("No brackets here") == "No brackets here"


# ---------------------------------------------------------------------------
# get_links()
# ---------------------------------------------------------------------------


def test_get_links_basic():
    md = "[Link](#header)"
    links = list(get_links(md))
    assert len(links) == 1
    assert links[0][0] == "Link"
    assert links[0][1] == "#header"


def test_get_links_multiple():
    md = "[A](#a) and [B](https://example.com)"
    links = list(get_links(md))
    assert len(links) == 2
    assert links[0][1] == "#a"
    assert links[1][1] == "https://example.com"


def test_get_links_line_numbers():
    md = "line1\n[Link](#h)\nline3"
    links = list(get_links(md))
    assert links[0][2] == 2


# ---------------------------------------------------------------------------
# toc()
# ---------------------------------------------------------------------------


def test_toc_basic():
    md = "# H1\n## H2\n### H3"
    result = toc(md)
    assert "* [H1](#h1)" in result
    assert "  * [H2](#h2)" in result
    assert "    * [H3](#h3)" in result


def test_toc_duplicate_headers():
    md = "# Intro\n# Intro\n# Intro"
    result = toc(md)
    assert "* [Intro](#intro)" in result
    assert "* [Intro](#intro-1)" in result
    assert "* [Intro](#intro-2)" in result


def test_toc_max_depth():
    md = "# H1\n## H2\n### H3\n#### H4"
    result = toc(md, max_depth=2)
    assert "H1" in result
    assert "H2" in result
    assert "H3" not in result
    assert "H4" not in result


def test_toc_max_depth_single_level():
    md = "# A\n## B\n# C"
    result = toc(md, max_depth=1)
    assert "A" in result
    assert "C" in result
    assert "B" not in result


def test_toc_indentation_starts_at_first_level():
    # When document starts at H2, indentation should be relative (no leading spaces)
    md = "## First\n### Second"
    result = toc(md)
    lines = result.split("\n")
    assert lines[0].startswith("* ")
    assert lines[1].startswith("  * ")


def test_toc_skips_code_fence_headers():
    md = "# Real\n```\n# Fake\n```\n## Also Real"
    result = toc(md)
    assert "Real" in result
    assert "Also Real" in result
    assert "Fake" not in result


def test_toc_special_chars_in_header():
    md = "# Hello [World]"
    result = toc(md)
    assert "\\[World\\]" in result


def test_toc_exclude_no_match():
    md = "# H1\n## H2"
    result = toc(md, exclude=["Appendix"])
    assert "H1" in result
    assert "H2" in result


def test_toc_exclude_one_match():
    md = "# H1\n## Appendix\n## H2"
    result = toc(md, exclude=["Appendix"])
    assert "H1" in result
    assert "H2" in result
    assert "Appendix" not in result


def test_toc_exclude_multiple_values():
    md = "# H1\n## Appendix\n## Notes\n## H2"
    result = toc(md, exclude=["Appendix", "Notes"])
    assert "H1" in result
    assert "H2" in result
    assert "Appendix" not in result
    assert "Notes" not in result


def test_toc_exclude_preserves_nesting_of_remaining_headers():
    # Excluding the top-level header should not shift the indentation
    # baseline for the remaining (deeper) headers.
    md = "# Appendix\n## H1\n### H2"
    result = toc(md, exclude=["Appendix"])
    lines = result.split("\n")
    assert lines[0].startswith("* [H1]")
    assert lines[1].startswith("  * [H2]")


def test_toc_numbered_default_unchanged():
    md = "# H1\n## H2"
    assert toc(md) == toc(md, numbered=False)


def test_toc_numbered_flat():
    md = "# H1\n# H2\n# H3"
    result = toc(md, numbered=True)
    lines = result.split("\n")
    assert lines[0] == "1. [H1](#h1)"
    assert lines[1] == "2. [H2](#h2)"
    assert lines[2] == "3. [H3](#h3)"


def test_toc_numbered_nested_restarts_per_level():
    md = "# First\n## Alpha\n## Beta\n# Second\n## Gamma"
    result = toc(md, numbered=True)
    lines = result.split("\n")
    assert lines[0] == "1. [First](#first)"
    assert lines[1] == "  1. [Alpha](#alpha)"
    assert lines[2] == "  2. [Beta](#beta)"
    assert lines[3] == "2. [Second](#second)"
    assert lines[4] == "  1. [Gamma](#gamma)"


def test_toc_sort_default_unchanged():
    md = "# Charlie\n# Alpha\n# Bravo"
    assert toc(md) == toc(md, sort=None) == toc(md, sort="none")
    result = toc(md)
    lines = result.split("\n")
    assert lines[0] == "* [Charlie](#charlie)"
    assert lines[1] == "* [Alpha](#alpha)"
    assert lines[2] == "* [Bravo](#bravo)"


def test_toc_sort_alpha_flat():
    md = "# Charlie\n# Alpha\n# Bravo"
    result = toc(md, sort="alpha")
    lines = result.split("\n")
    assert lines[0] == "* [Alpha](#alpha)"
    assert lines[1] == "* [Bravo](#bravo)"
    assert lines[2] == "* [Charlie](#charlie)"


def test_toc_sort_alpha_preserves_nesting():
    # Siblings under each parent are sorted independently; nesting/indentation
    # is preserved rather than flattened.
    md = "# Zeta\n## Yankee\n## Xray\n# Alpha\n## Delta\n## Charlie"
    result = toc(md, sort="alpha")
    lines = result.split("\n")
    assert lines[0] == "* [Alpha](#alpha)"
    assert lines[1] == "  * [Charlie](#charlie)"
    assert lines[2] == "  * [Delta](#delta)"
    assert lines[3] == "* [Zeta](#zeta)"
    assert lines[4] == "  * [Xray](#xray)"
    assert lines[5] == "  * [Yankee](#yankee)"


# ---------------------------------------------------------------------------
# modify_and_write()
# ---------------------------------------------------------------------------


def test_modify_and_write_inserts_toc(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n\n## Subtitle 1.1\n")

    modify_and_write(md_file)
    content = md_file.read_text()
    assert content.startswith(TOC_START_TAG)
    assert TOC_END_TAG in content
    assert "Title 1" in content


def test_modify_and_write_updates_existing_toc(tmp_path):
    md_file = tmp_path / "test.md"
    initial = (
        f"{TOC_START_TAG}\n\n"
        "**Table of Contents**\n\n"
        "<!---toc start-->\n\n* [Old](#old)\n\n<!---toc end-->\n\n"
        f"{TOC_END_TAG}\n"
        "# New Header\n"
    )
    md_file.write_text(initial)

    modify_and_write(md_file)
    content = md_file.read_text()
    assert "New Header" in content
    assert "Old" not in content


def test_modify_and_write_outfile(tmp_path):
    src = tmp_path / "src.md"
    dest = tmp_path / "out.md"
    src.write_text("# Title\n")

    modify_and_write(src, outfile=str(dest))
    assert dest.exists()
    assert not src.read_text().startswith(TOC_START_TAG)
    assert dest.read_text().startswith(TOC_START_TAG)


def test_modify_and_write_custom_title(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n")

    modify_and_write(md_file, title="My Custom Title")
    assert "My Custom Title" in md_file.read_text()


def test_modify_and_write_max_depth(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n## H2\n### H3\n")

    modify_and_write(md_file, max_depth=2)
    content = md_file.read_text()
    assert "H1" in content
    assert "H2" in content
    assert "H3" not in content.split(TOC_END_TAG)[0]


def test_modify_and_write_backup_creates_bak_file(tmp_path):
    md_file = tmp_path / "test.md"
    original = "# Title 1\n\n## Subtitle 1.1\n"
    md_file.write_text(original)

    modify_and_write(md_file, backup=True)

    bak_file = tmp_path / "test.md.bak"
    assert bak_file.exists()
    assert bak_file.read_text() == original


def test_modify_and_write_no_backup_by_default(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n")

    modify_and_write(md_file)

    assert not (tmp_path / "test.md.bak").exists()


def test_modify_and_write_backup_multiple_files(tmp_path):
    first = tmp_path / "first.md"
    second = tmp_path / "second.md"
    first.write_text("# First\n")
    second.write_text("# Second\n")

    modify_and_write(first, backup=True)
    modify_and_write(second, backup=True)

    assert (tmp_path / "first.md.bak").read_text() == "# First\n"
    assert (tmp_path / "second.md.bak").read_text() == "# Second\n"


def test_modify_and_write_is_idempotent(tmp_path):
    # Re-running on a file that already has a current TOC must not change it
    # (previously each re-run inserted an extra blank line, growing the file
    # without bound).
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n\n## Subtitle 1.1\n")

    modify_and_write(md_file)
    once = md_file.read_text()
    modify_and_write(md_file)
    twice = md_file.read_text()

    assert once == twice


def test_modify_and_write_after_places_toc_past_marker(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n\nSome intro text.\n\n## Subtitle\n")

    modify_and_write(md_file, after="Some intro text.")
    content = md_file.read_text()

    assert content.startswith("# Title\n\nSome intro text.\n")
    assert not content.startswith(TOC_START_TAG)
    assert content.index("Some intro text.") < content.index(TOC_START_TAG)


def test_modify_and_write_after_falls_back_to_top_when_not_found(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n\n## Subtitle 1.1\n")

    modify_and_write(md_file, after="nonexistent marker")
    content = md_file.read_text()

    assert content.startswith(TOC_START_TAG)


def test_modify_and_write_after_only_affects_first_run(tmp_path):
    # Once TOC markers exist, --after is ignored and the TOC updates in
    # place wherever the markers already are.
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n\nSome intro text.\n\n## Subtitle\n")

    modify_and_write(md_file, after="Some intro text.")
    first_position = md_file.read_text().index(TOC_START_TAG)

    modify_and_write(md_file, after="Some intro text.")
    second_position = md_file.read_text().index(TOC_START_TAG)

    assert first_position == second_position


# ---------------------------------------------------------------------------
# is_current() / --check
# ---------------------------------------------------------------------------


def test_is_current_false_when_no_toc_yet(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n\n## Subtitle 1.1\n")

    assert is_current(md_file) is False


def test_is_current_true_after_write(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n\n## Subtitle 1.1\n")

    modify_and_write(md_file)
    assert is_current(md_file) is True


def test_is_current_false_when_toc_stale(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n\n## Subtitle 1.1\n")

    modify_and_write(md_file)
    with md_file.open("a") as fp:
        fp.write("\n## New Section\n")

    assert is_current(md_file) is False


def test_is_current_does_not_write(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n")

    is_current(md_file)
    assert md_file.read_text() == "# Title 1\n"


def test_cli_check_exits_zero_when_current(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n")
    modify_and_write(md_file)

    result = CliRunner().invoke(main, ["--check", str(md_file)])
    assert result.exit_code == 0
    assert "OK" in result.output


def test_cli_check_exits_nonzero_when_stale(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n")

    result = CliRunner().invoke(main, ["--check", str(md_file)])
    assert result.exit_code != 0
    assert "STALE" in result.output
    assert str(md_file) in result.output


def test_cli_check_does_not_write(tmp_path):
    md_file = tmp_path / "test.md"
    original = "# Title 1\n"
    md_file.write_text(original)

    CliRunner().invoke(main, ["--check", str(md_file)])
    assert md_file.read_text() == original


def test_cli_exclude_option(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n## Appendix\n## Notes\n")

    result = CliRunner().invoke(main, ["--exclude", "Appendix", str(md_file)])
    assert result.exit_code == 0
    toc_section = md_file.read_text().split(TOC_END_TAG)[0]
    assert "Notes" in toc_section
    assert "Appendix" not in toc_section


def test_cli_sort_alpha_option(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Charlie\n# Alpha\n# Bravo\n")

    result = CliRunner().invoke(main, ["--sort", "alpha", str(md_file)])
    assert result.exit_code == 0
    toc_section = md_file.read_text().split(TOC_END_TAG)[0]
    assert (
        toc_section.index("Alpha")
        < toc_section.index("Bravo")
        < toc_section.index("Charlie")
    )


def test_cli_backup_option(tmp_path):
    md_file = tmp_path / "test.md"
    original = "# Title\n## Appendix\n"
    md_file.write_text(original)

    result = CliRunner().invoke(main, ["--backup", str(md_file)])
    assert result.exit_code == 0
    bak_file = tmp_path / "test.md.bak"
    assert bak_file.exists()
    assert bak_file.read_text() == original


def test_cli_exclude_option_multiple_values(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n## Appendix\n## Notes\n## Keep\n")

    result = CliRunner().invoke(
        main, ["--exclude", "Appendix", "--exclude", "Notes", str(md_file)]
    )
    assert result.exit_code == 0
    toc_section = md_file.read_text().split(TOC_END_TAG)[0]
    assert "Keep" in toc_section
    assert "Appendix" not in toc_section
    assert "Notes" not in toc_section


def test_cli_after_option(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n\nIntro text.\n\n## Subtitle\n")

    result = CliRunner().invoke(main, ["--after", "Intro text.", str(md_file)])
    assert result.exit_code == 0
    content = md_file.read_text()
    assert not content.startswith(TOC_START_TAG)
    assert content.index("Intro text.") < content.index(TOC_START_TAG)


# ---------------------------------------------------------------------------
# render_diff() / --dry-run
# ---------------------------------------------------------------------------


def test_render_diff_shows_accurate_diff(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n\n## Subtitle 1.1\n")

    diff = render_diff(md_file)
    assert diff.startswith("---")
    assert f"+{TOC_START_TAG}" in diff
    assert (
        "+Title 1" not in diff
    )  # the heading itself is untouched, only TOC lines are added


def test_render_diff_empty_when_current(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n")
    modify_and_write(md_file)

    assert render_diff(md_file) == ""


def test_render_diff_does_not_write(tmp_path):
    md_file = tmp_path / "test.md"
    original = "# Title 1\n\n## Subtitle 1.1\n"
    md_file.write_text(original)
    mtime_before = md_file.stat().st_mtime

    render_diff(md_file)

    assert md_file.read_text() == original
    assert md_file.stat().st_mtime == mtime_before


def test_cli_dry_run_does_not_write(tmp_path):
    md_file = tmp_path / "test.md"
    original = "# Title 1\n\n## Subtitle 1.1\n"
    md_file.write_text(original)

    result = CliRunner().invoke(main, ["--dry-run", str(md_file)])

    assert result.exit_code == 0
    assert md_file.read_text() == original
    assert f"+{TOC_START_TAG}" in result.output


def test_cli_dry_run_reports_up_to_date(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title 1\n")
    modify_and_write(md_file)
    current = md_file.read_text()

    result = CliRunner().invoke(main, ["--dry-run", str(md_file)])

    assert result.exit_code == 0
    assert "OK" in result.output
    assert md_file.read_text() == current


def test_cli_dry_run_multiple_files(tmp_path):
    stale_file = tmp_path / "stale.md"
    stale_file.write_text("# Title 1\n")
    other_stale = tmp_path / "other.md"
    other_stale.write_text("# Title 2\n")

    result = CliRunner().invoke(main, ["--dry-run", str(stale_file), str(other_stale)])

    assert result.exit_code == 0
    assert stale_file.read_text() == "# Title 1\n"
    assert other_stale.read_text() == "# Title 2\n"
    assert str(stale_file) in result.output
    assert str(other_stale) in result.output


def test_cli_check_reports_multiple_files(tmp_path):
    stale_file = tmp_path / "stale.md"
    stale_file.write_text("# Title 1\n")
    current_file = tmp_path / "current.md"
    current_file.write_text("# Title 2\n")
    modify_and_write(current_file)

    result = CliRunner().invoke(main, ["--check", str(stale_file), str(current_file)])
    assert result.exit_code != 0
    assert f"STALE: {stale_file}" in result.output
    assert f"OK: {current_file}" in result.output


# ---------------------------------------------------------------------------
# existing unmanaged TOC detection / --wrap-existing
# ---------------------------------------------------------------------------


def test_modify_and_write_refuses_on_existing_unmanaged_toc(tmp_path):
    md_file = tmp_path / "test.md"
    original = (
        "## Table of Contents\n\n" "* [H1](#h1)\n" "* [H2](#h2)\n\n" "# H1\n## H2\n"
    )
    md_file.write_text(original)

    with pytest.raises(ExistingUnmanagedTocError):
        modify_and_write(md_file)

    # Refusing to write means the file is left completely untouched -- no
    # second TOC block gets inserted above the hand-written one.
    assert md_file.read_text() == original


def test_modify_and_write_wrap_existing_wraps_section(tmp_path):
    md_file = tmp_path / "test.md"
    original = (
        "## Table of Contents\n\n" "* [H1](#h1)\n" "* [H2](#h2)\n\n" "# H1\n## H2\n"
    )
    md_file.write_text(original)

    modify_and_write(md_file, wrap_existing=True)
    content = md_file.read_text()

    assert content.count(TOC_START_TAG) == 1
    assert content.count(TOC_END_TAG) == 1
    assert content.index(TOC_START_TAG) < content.index("## Table of Contents")
    assert content.index("## Table of Contents") < content.index(TOC_END_TAG)
    assert "[H1](#h1)" in content
    assert "[H2](#h2)" in content


def test_modify_and_write_wrapped_toc_updates_normally_on_next_run(tmp_path):
    md_file = tmp_path / "test.md"
    original = "## Table of Contents\n\n* [Old](#old)\n\n# New Header\n"
    md_file.write_text(original)

    modify_and_write(md_file, wrap_existing=True)
    modify_and_write(md_file)
    content = md_file.read_text()

    assert "New Header" in content
    assert "Old" not in content


def test_modify_and_write_heading_without_links_is_not_treated_as_toc(tmp_path):
    # A heading literally titled "Table of Contents" that isn't actually
    # followed by a list of links is a false positive and must not trigger
    # the refusal -- doctoc just inserts its own TOC block as usual.
    md_file = tmp_path / "test.md"
    original = (
        "## Table of Contents\n\n"
        "This document covers three topics in detail.\n\n"
        "# H1\n## H2\n"
    )
    md_file.write_text(original)

    modify_and_write(md_file)
    content = md_file.read_text()

    assert content.count(TOC_START_TAG) == 1
    assert "This document covers three topics in detail." in content


def test_cli_existing_unmanaged_toc_without_flag_errors(tmp_path):
    md_file = tmp_path / "test.md"
    original = "## Table of Contents\n\n* [H1](#h1)\n\n# H1\n"
    md_file.write_text(original)

    result = CliRunner().invoke(main, [str(md_file)])

    assert result.exit_code != 0
    assert md_file.read_text() == original


def test_cli_unterminated_fence_errors(tmp_path):
    md_file = tmp_path / "test.md"
    original = "# H1\n```\n# Fake\n## Still Fake\n"
    md_file.write_text(original)

    result = CliRunner().invoke(main, [str(md_file)])

    assert result.exit_code != 0
    assert "unterminated code fence" in result.output
    assert str(md_file) in result.output
    assert md_file.read_text() == original


def test_cli_wrap_existing_option(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("## Table of Contents\n\n* [H1](#h1)\n\n# H1\n")

    result = CliRunner().invoke(main, ["--wrap-existing", str(md_file)])

    assert result.exit_code == 0
    content = md_file.read_text()
    assert content.count(TOC_START_TAG) == 1
    assert content.count(TOC_END_TAG) == 1


def _mock_response(status_code=200, history=None, url="https://example.com"):
    response = MagicMock()
    response.status_code = status_code
    response.history = history or []
    response.url = url
    return response


def test_check_links_shows_status_code_for_invalid(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n\n[broken](https://example.com/broken)\n")

    with patch("doctoc.cli.requests.get", return_value=_mock_response(404)):
        result = CliRunner().invoke(main, ["--check-links", str(md_file)])

    assert result.exit_code == 0
    assert "INVALID (404)" in result.output


def test_check_links_reports_redirect(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n\n[moved](https://example.com/moved)\n")

    redirected = _mock_response(
        200, history=[_mock_response(301)], url="https://example.com/final"
    )
    with patch("doctoc.cli.requests.get", return_value=redirected):
        result = CliRunner().invoke(main, ["--check-links", str(md_file)])

    assert result.exit_code == 0
    assert "redirected to https://example.com/final" in result.output


def test_check_links_summary_line(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text(
        "# H1\n\n[good](https://example.com/good)\n[bad](https://example.com/bad)\n"
    )

    responses = [_mock_response(200), _mock_response(404)]
    with patch("doctoc.cli.requests.get", side_effect=responses):
        result = CliRunner().invoke(main, ["--check-links", str(md_file)])

    assert result.exit_code == 0
    assert "Summary: 1 valid, 1 invalid" in result.output


def test_check_links_on_invalid_link_default_warn_exits_zero(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n\n[broken](https://example.com/broken)\n")

    with patch("doctoc.cli.requests.get", return_value=_mock_response(404)):
        result = CliRunner().invoke(main, ["--check-links", str(md_file)])

    assert result.exit_code == 0
    assert "INVALID" in result.output


def test_check_links_on_invalid_link_error_exits_nonzero(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n\n[broken](https://example.com/broken)\n")

    with patch("doctoc.cli.requests.get", return_value=_mock_response(404)):
        result = CliRunner().invoke(
            main, ["--check-links", "--on-invalid-link", "error", str(md_file)]
        )

    assert result.exit_code != 0
    assert "INVALID" in result.output


def test_check_links_on_invalid_link_ignore_suppresses_output(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n\n[broken](https://example.com/broken)\n")

    with patch("doctoc.cli.requests.get", return_value=_mock_response(404)):
        result = CliRunner().invoke(
            main, ["--check-links", "--on-invalid-link", "ignore", str(md_file)]
        )

    assert result.exit_code == 0
    assert "INVALID" not in result.output
    assert "Checking hyperlinks" not in result.output


def test_cli_verbose_off_by_default(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n\n## H2\n")

    result = CliRunner().invoke(main, [str(md_file)])

    assert result.exit_code == 0
    assert "Headers found" not in result.output
    assert "TOC block" not in result.output


def test_cli_verbose_reports_header_count_and_insert(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n\n## H2\n")

    result = CliRunner().invoke(main, ["--verbose", str(md_file)])

    assert result.exit_code == 0
    assert "Headers found: 2" in result.output
    assert "inserted new TOC block" in result.output


def test_cli_verbose_reports_update_on_existing_toc(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text(f"{TOC_START_TAG}\n\nstale\n\n{TOC_END_TAG}\n\n# H1\n")

    result = CliRunner().invoke(main, ["--verbose", str(md_file)])

    assert result.exit_code == 0
    assert "Headers found: 1" in result.output
    assert "updated existing TOC block" in result.output


def test_cli_verbose_with_check_links_reports_link_count(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# H1\n\n## H2\n\n[to h2](#h2)\n")

    result = CliRunner().invoke(main, ["--verbose", "--check-links", str(md_file)])

    assert result.exit_code == 0
    assert "Links checked: 1" in result.output


# ---------------------------------------------------------------------------
# write_combined_toc() / --combine
# ---------------------------------------------------------------------------


def test_write_combined_toc_groups_headers_per_file(tmp_path):
    file_a = tmp_path / "a.md"
    file_b = tmp_path / "b.md"
    file_a.write_text("# File A\n\n## Section One\n")
    file_b.write_text("# File B\n\n## Alpha\n")
    dest = tmp_path / "combined.md"

    write_combined_toc([str(file_a), str(file_b)], str(dest))

    content = dest.read_text()
    assert content.startswith(TOC_START_TAG)
    assert str(file_a) in content
    assert str(file_b) in content
    # Order is preserved: file_a's section comes before file_b's.
    assert content.index(str(file_a)) < content.index(str(file_b))


def test_write_combined_toc_cross_file_anchor_links(tmp_path):
    file_a = tmp_path / "a.md"
    file_b = tmp_path / "b.md"
    file_a.write_text("# File A\n\n## Section One\n")
    file_b.write_text("# File B\n\n## Alpha\n")
    dest = tmp_path / "combined.md"

    write_combined_toc([str(file_a), str(file_b)], str(dest))

    content = dest.read_text()
    assert f"[File A]({file_a}#file-a)" in content
    assert f"[Section One]({file_a}#section-one)" in content
    assert f"[File B]({file_b}#file-b)" in content
    assert f"[Alpha]({file_b}#alpha)" in content


def test_write_combined_toc_does_not_touch_source_files(tmp_path):
    file_a = tmp_path / "a.md"
    file_b = tmp_path / "b.md"
    original_a = "# File A\n\n## Section One\n"
    original_b = "# File B\n\n## Alpha\n"
    file_a.write_text(original_a)
    file_b.write_text(original_b)
    dest = tmp_path / "combined.md"

    write_combined_toc([str(file_a), str(file_b)], str(dest))

    assert file_a.read_text() == original_a
    assert file_b.read_text() == original_b


def test_write_combined_toc_respects_max_depth(tmp_path):
    file_a = tmp_path / "a.md"
    file_a.write_text("# File A\n\n## Section One\n\n### Deep\n")
    dest = tmp_path / "combined.md"

    write_combined_toc([str(file_a)], str(dest), max_depth=2)

    content = dest.read_text()
    assert "Section One" in content
    assert "Deep" not in content


def test_cli_combine_writes_single_combined_outfile(tmp_path):
    file_a = tmp_path / "a.md"
    file_b = tmp_path / "b.md"
    file_a.write_text("# File A\n\n## Section One\n")
    file_b.write_text("# File B\n\n## Alpha\n")
    dest = tmp_path / "combined.md"

    result = CliRunner().invoke(
        main, ["--combine", "-o", str(dest), str(file_a), str(file_b)]
    )

    assert result.exit_code == 0
    content = dest.read_text()
    assert str(file_a) in content
    assert str(file_b) in content
    # The regular per-file write path is untouched when --combine is used.
    assert not file_a.read_text().startswith(TOC_START_TAG)
    assert not file_b.read_text().startswith(TOC_START_TAG)


def test_cli_combine_without_outfile_errors(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n")

    result = CliRunner().invoke(main, ["--combine", str(md_file)])

    assert result.exit_code != 0
    assert "--combine requires --outfile" in result.output


def test_cli_without_combine_behaves_as_before(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n")

    result = CliRunner().invoke(main, [str(md_file)])

    assert result.exit_code == 0
    assert md_file.read_text().startswith(TOC_START_TAG)


# ---------------------------------------------------------------------------
# --interactive
# ---------------------------------------------------------------------------


def test_cli_missing_args_without_interactive_still_errors():
    result = CliRunner().invoke(main, [])

    assert result.exit_code == 2
    assert "Missing argument 'MARKDOWN_FILES...'." in result.output


@patch("doctoc.cli.click.confirm")
@patch("doctoc.cli.click.prompt")
def test_cli_interactive_prompts_for_missing_file(mock_prompt, mock_confirm, tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n\n## Section\n")
    mock_prompt.side_effect = [str(md_file), "", ""]
    mock_confirm.side_effect = [False, True]

    result = CliRunner().invoke(main, ["--interactive"])

    assert result.exit_code == 0
    assert md_file.read_text().startswith(TOC_START_TAG)


@patch("doctoc.cli.click.confirm")
@patch("doctoc.cli.click.prompt")
def test_cli_interactive_matches_equivalent_flags(mock_prompt, mock_confirm, tmp_path):
    content = "# Title\n\n## Section One\n\n### Sub\n\n## Section Two\n"
    interactive_file = tmp_path / "interactive.md"
    flags_file = tmp_path / "flags.md"
    interactive_file.write_text(content)
    flags_file.write_text(content)

    mock_prompt.side_effect = ["2", "My TOC"]
    mock_confirm.side_effect = [False, True]

    result = CliRunner().invoke(main, ["--interactive", str(interactive_file)])
    assert result.exit_code == 0

    CliRunner().invoke(main, ["--max-depth", "2", "--title", "My TOC", str(flags_file)])

    assert interactive_file.read_text() == flags_file.read_text()


@patch("doctoc.cli.click.confirm")
@patch("doctoc.cli.click.prompt")
def test_cli_interactive_abort_does_not_write(mock_prompt, mock_confirm, tmp_path):
    md_file = tmp_path / "test.md"
    original = "# Title\n\n## Section\n"
    md_file.write_text(original)
    mock_prompt.side_effect = ["", ""]
    mock_confirm.side_effect = [False, False]

    result = CliRunner().invoke(main, ["--interactive", str(md_file)])

    assert result.exit_code == 0
    assert "Aborted" in result.output
    assert md_file.read_text() == original


def test_cli_interactive_has_no_effect_with_check(tmp_path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n")

    result = CliRunner().invoke(main, ["--interactive", "--check", str(md_file)])

    assert result.exit_code != 0
    assert "Preview" not in result.output


@patch("doctoc.cli.click.confirm")
@patch("doctoc.cli.click.prompt")
def test_cli_interactive_does_not_reprompt_for_given_flags(
    mock_prompt, mock_confirm, tmp_path
):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n\n## Section\n")
    mock_confirm.side_effect = [False, True]

    result = CliRunner().invoke(
        main,
        ["--interactive", "--max-depth", "1", "--title", "Fixed", str(md_file)],
    )

    assert result.exit_code == 0
    mock_prompt.assert_not_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
