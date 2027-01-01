"""Sound Lean 4 lexical masker for static hygiene and declaration scanning.

Preserves exact string length and all line breaks (LF/CR) so line numbers remain
identical to the original Lean 4 source file while masking non-code spans
(comments, char literals, normal strings, raw strings, and literal segments of
interpolated strings) with ASCII spaces. Code inside `{expr}` interpolations of
`s!"...{expr}..."` is preserved for downstream scanning.
"""

from __future__ import annotations

from typing import List, Optional

_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_INTERP_PREFIXES = frozenset(("s", "m", "f"))
_GUILLEMET_OPEN = "\u00ab"
_GUILLEMET_CLOSE = "\u00bb"


def _is_ident_prev(source: str, idx: int) -> bool:
    if idx <= 0:
        return False
    prev = source[idx - 1]
    return prev.isalnum() or prev in ("_", "'")


def _mask_span(source: str, start: int, end: int, out: List[str]) -> None:
    for pos in range(start, end):
        ch = source[pos]
        if ch in ("\n", "\r"):
            out.append(ch)
        else:
            out.append(" ")


def _match_char_literal(source: str, start: int) -> Optional[int]:
    """Return index immediately after closing single quote, or None."""
    n = len(source)
    if start >= n or source[start] != "'" or _is_ident_prev(source, start):
        return None
    if start + 2 >= n:
        return None

    nxt = source[start + 1]
    if nxt == "\\":
        esc_pos = start + 2
        if esc_pos >= n:
            return None
        esc = source[esc_pos]
        if esc == "x":
            if (
                esc_pos + 3 < n
                and source[esc_pos + 1] in _HEX_DIGITS
                and source[esc_pos + 2] in _HEX_DIGITS
                and source[esc_pos + 3] == "'"
            ):
                return esc_pos + 4
            return None
        if esc == "u":
            if esc_pos + 1 < n and source[esc_pos + 1] == "{":
                j = esc_pos + 2
                digits = 0
                while j < n and source[j] in _HEX_DIGITS:
                    j += 1
                    digits += 1
                if digits > 0 and j + 1 < n and source[j] == "}" and source[j + 1] == "'":
                    return j + 2
                return None
            if (
                esc_pos + 5 < n
                and all(source[esc_pos + k] in _HEX_DIGITS for k in range(1, 5))
                and source[esc_pos + 5] == "'"
            ):
                return esc_pos + 6
            return None
        if esc_pos + 1 < n and source[esc_pos + 1] == "'":
            return esc_pos + 2
        return None

    if nxt in ("'", "\n", "\r"):
        return None
    if source[start + 2] == "'":
        return start + 3
    return None


def _match_raw_string_prefix(source: str, start: int) -> Optional[int]:
    """If a Lean 4 raw string r#*" starts at `start`, return hash count."""
    n = len(source)
    if start >= n or source[start] != "r" or _is_ident_prev(source, start):
        return None
    j = start + 1
    while j < n and source[j] == "#":
        j += 1
    if j < n and source[j] == '"':
        return j - (start + 1)
    return None


def _scan_raw_string(source: str, start: int, hash_count: int, out: List[str]) -> int:
    n = len(source)
    # Mask opening r#*"
    open_end = start + 1 + hash_count + 1
    _mask_span(source, start, open_end, out)
    closing = '"' + ("#" * hash_count)
    close_len = len(closing)
    i = open_end
    while i < n:
        if source.startswith(closing, i):
            _mask_span(source, i, i + close_len, out)
            return i + close_len
        ch = source[i]
        out.append(ch if ch in ("\n", "\r") else " ")
        i += 1
    return n


def _scan_normal_string(source: str, start: int, out: List[str]) -> int:
    n = len(source)
    out.append(" ")
    i = start + 1
    while i < n:
        ch = source[i]
        if ch == "\\" and i + 1 < n:
            _mask_span(source, i, i + 2, out)
            i += 2
            continue
        if ch == '"':
            out.append(" ")
            return i + 1
        out.append(ch if ch in ("\n", "\r") else " ")
        i += 1
    return n


def _scan_block_comment(source: str, start: int, out: List[str]) -> int:
    n = len(source)
    out.append(" ")
    out.append(" ")
    depth = 1
    i = start + 2
    while i < n and depth > 0:
        if i + 1 < n and source[i] == "/" and source[i + 1] == "-":
            depth += 1
            out.append(" ")
            out.append(" ")
            i += 2
        elif i + 1 < n and source[i] == "-" and source[i + 1] == "/":
            depth -= 1
            out.append(" ")
            out.append(" ")
            i += 2
        else:
            ch = source[i]
            out.append(ch if ch in ("\n", "\r") else " ")
            i += 1
    return i


def _scan_interp_string(source: str, start: int, out: List[str]) -> int:
    """Scan interpolated string starting at the prefix letter (e.g., s!")."""
    n = len(source)
    # Mask prefix, '!', and opening '"'
    _mask_span(source, start, start + 3, out)
    i = start + 3
    while i < n:
        ch = source[i]
        if ch == "\\" and i + 1 < n:
            _mask_span(source, i, i + 2, out)
            i += 2
            continue
        if ch == '"':
            out.append(" ")
            return i + 1
        if ch == "{":
            out.append(" ")
            i = _scan_code(source, i + 1, out, stop_at_rbrace=True)
            continue
        out.append(ch if ch in ("\n", "\r") else " ")
        i += 1
    return n


def _scan_guillemet_ident(source: str, start: int, out: List[str]) -> int:
    """Preserve French-quote escaped identifier boundaries without entering comments/strings."""
    n = len(source)
    out.append(source[start])
    i = start + 1
    while i < n:
        ch = source[i]
        out.append(ch)
        i += 1
        if ch == _GUILLEMET_CLOSE:
            return i
    return n


def _scan_code(
    source: str,
    start: int,
    out: List[str],
    stop_at_rbrace: bool = False,
) -> int:
    n = len(source)
    i = start
    brace_depth = 0
    while i < n:
        ch = source[i]

        if stop_at_rbrace:
            if ch == "{":
                brace_depth += 1
                out.append(ch)
                i += 1
                continue
            if ch == "}":
                if brace_depth == 0:
                    out.append(" ")
                    return i + 1
                brace_depth -= 1
                out.append(ch)
                i += 1
                continue

        # Single-line comment: -- ...
        if ch == "-" and i + 1 < n and source[i + 1] == "-":
            j = i + 2
            while j < n and source[j] not in ("\n", "\r"):
                j += 1
            _mask_span(source, i, j, out)
            i = j
            continue

        # Nested block comment: /- ... -/
        if ch == "/" and i + 1 < n and source[i + 1] == "-":
            i = _scan_block_comment(source, i, out)
            continue

        # Escaped identifier: guillemets
        if ch == _GUILLEMET_OPEN:
            i = _scan_guillemet_ident(source, i, out)
            continue

        # Interpolated string: s!"...", m!"...", f!"..."
        if (
            ch in _INTERP_PREFIXES
            and i + 2 < n
            and source[i + 1] == "!"
            and source[i + 2] == '"'
            and not _is_ident_prev(source, i)
        ):
            i = _scan_interp_string(source, i, out)
            continue

        # Raw string: r#"..."#
        raw_hashes = _match_raw_string_prefix(source, i)
        if raw_hashes is not None:
            i = _scan_raw_string(source, i, raw_hashes, out)
            continue

        # Character literal: 'a', '"', '\'', '\x41', '\u{...}'
        if ch == "'":
            char_end = _match_char_literal(source, i)
            if char_end is not None:
                _mask_span(source, i, char_end, out)
                i = char_end
                continue

        # Normal string literal: "..."
        if ch == '"':
            i = _scan_normal_string(source, i, out)
            continue

        out.append(ch)
        i += 1
    return i


def mask_lean_source(source: str) -> str:
    """Return a length- and line-preserving masked view of Lean 4 source code."""
    out: List[str] = []
    _scan_code(source, 0, out, stop_at_rbrace=False)
    return "".join(out)
