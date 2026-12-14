"""Legal document comparison and line-level diff engine."""

import difflib


def compare_texts(
    text_a: str,
    text_b: str,
    label_a: str = "version_a",
    label_b: str = "version_b",
) -> dict:
    """Compare two legal texts and return similarity, change counts, and unified diff."""
    lines_a = (text_a or "").splitlines()
    lines_b = (text_b or "").splitlines()

    matcher = difflib.SequenceMatcher(None, lines_a, lines_b)
    similarity = round(matcher.ratio(), 4)

    added_lines: list[str] = []
    removed_lines: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "delete"):
            removed_lines.extend(lines_a[i1:i2])
        if tag in ("replace", "insert"):
            added_lines.extend(lines_b[j1:j2])

    diff_lines = list(
        difflib.unified_diff(lines_a, lines_b, fromfile=label_a, tofile=label_b, lineterm="")
    )
    return {
        "label_a": label_a,
        "label_b": label_b,
        "similarity": similarity,
        "identical": similarity == 1.0 and lines_a == lines_b,
        "stats": {
            "lines_a": len(lines_a),
            "lines_b": len(lines_b),
            "added": len(added_lines),
            "removed": len(removed_lines),
        },
        "added_lines": added_lines,
        "removed_lines": removed_lines,
        "unified_diff": "\n".join(diff_lines),
    }
