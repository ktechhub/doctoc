import re
import collections

TOC_PAT = re.compile(r"[ \t]*<!---toc start-->(.*?)<!---toc end-->\s*", flags=re.DOTALL)

MD_LINK_PAT = re.compile(r"\[([^\[\]]+)\]\((([^\s)(]|\([^\s)(]*\))*)\)", re.M)

HEADER_PAT = re.compile(r"^\s{,3}(#{1,6})\s+(.*)")

STRIP_CANDIDATE_PAT = re.compile(r"(?<!\\)[ \t#]+$|^[ \t#]+")

ITAL_PAT = re.compile(r"(?<!\\)_[^(?<!\\)_]+(?<!\\)_")
BOLD_PAT = re.compile(r"(?<!\\)\*[^(?<!\\)\*]+(?<!\\)\*")

FENCE_PAT = re.compile(r"^[ \t]*(```|~~~)")


class MarkdownError(Exception):
    """Markdown formatted incorrectly & unparseable."""


def _strip(x):
    return STRIP_CANDIDATE_PAT.sub("", x)


def _replace_ital_bold(s):
    to_repl = "_*"
    for pat in (ITAL_PAT, BOLD_PAT):
        for match in pat.finditer(s):
            found = match.group(0)
            s = s.replace(found, found.strip(to_repl))
    return s


def as_link(x):
    res = re.sub(
        r"[^-\w\s.]",
        "",
        _strip(x.lower()),
        flags=re.U,
    )
    # Whitespace and periods both become hyphens; a run of the two together
    # (e.g. the ". " in "1. My header") collapses to a single hyphen instead
    # of producing "1--my-header".
    res = re.sub(r"[\s.]+", "-", res)
    res = _replace_ital_bold(res)

    if res.endswith("--"):
        res = res.strip("-") + "-"
    return res


def escape(x):
    return x.replace("[", "\\[").replace("]", "\\]")


def get_links(md_string):
    lines = md_string.split("\n")
    line_number = 0
    for line in lines:
        line_number += 1
        for match in re.finditer(MD_LINK_PAT, line):
            link_text = match.group(1)
            link_url = match.group(2)
            col_start = match.start(2)
            yield link_text, link_url, line_number, col_start


def _sort_siblings_alpha(entries):
    """Reorder a flat (level, header) list so that siblings under the same
    parent are sorted alphabetically (case-insensitive), while preserving
    the parent/child nesting implied by heading levels.
    """
    root = []
    # Stack of (level, children_list) frames; a header becomes a child of
    # the nearest enclosing frame with a strictly smaller level.
    stack = [(-1, root)]
    for level, header in entries:
        while stack[-1][0] >= level:
            stack.pop()
        node = (level, header, [])
        stack[-1][1].append(node)
        stack.append((level, node[2]))

    def flatten(children):
        result = []
        for level, header, grandchildren in sorted(
            children, key=lambda node: node[1].lower()
        ):
            result.append((level, header))
            result.extend(flatten(grandchildren))
        return result

    return flatten(root)


def toc(
    md_string,
    max_depth=None,
    exclude=None,
    numbered=False,
    link_prefix="",
    sort=None,
    path=None,
):
    entries = []
    n_seen = collections.defaultdict(int)
    min_level = None
    counters = collections.defaultdict(int)
    last_indent = -1

    filtered = []
    for level, header in headers(md_string, path=path):
        if max_depth is not None and level > max_depth:
            continue
        if exclude and any(pattern in header for pattern in exclude):
            continue
        filtered.append((level, header))

    if sort == "alpha":
        filtered = _sort_siblings_alpha(filtered)

    for level, header in filtered:
        if min_level is None:
            min_level = level

        link = as_link(header)
        n = n_seen[link]
        if n > 0:
            n_seen[link] += 1
            link += "-" + str(n)
        else:
            n_seen[link] += 1

        indent = max(0, level - min_level)

        if numbered:
            # Numbering restarts for any depth deeper than the one we're
            # returning to, so each nested list counts from 1 again.
            for deeper in range(indent + 1, last_indent + 1):
                counters[deeper] = 0
            counters[indent] += 1
            last_indent = indent
            marker = f"{counters[indent]}."
        else:
            marker = "*"

        entries.append(
            "{spaces}{marker} [{header}]({prefix}#{link})".format(
                spaces="  " * indent,
                marker=marker,
                header=escape(_strip(header)),
                prefix=link_prefix,
                link=link,
            )
        )
    return "\n".join(entries)


def headers(md_string, path=None):
    in_fence = False
    fence_marker = None
    fence_start_line = None

    for line_number, line in enumerate(md_string.split("\n"), start=1):
        fence_match = FENCE_PAT.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
                fence_start_line = line_number
            elif marker == fence_marker:
                in_fence = False
                fence_marker = None
                fence_start_line = None
            continue

        if in_fence:
            continue

        header = HEADER_PAT.match(line)
        if header:
            level = len(header.group(1))
            yield level, header.group(2)

    if in_fence:
        where = f"{path}: " if path else ""
        raise MarkdownError(
            f"{where}unterminated code fence (opened with '{fence_marker}' "
            f"at line {fence_start_line})"
        )
