"""The blocks of a Markdown text, numbered as in the editor (web/src/editor/blocks.ts).

A comment and a change in a proposal name a block by its number, so both sides must find the same
ones. Every document in samples/ is compared on both sides with samples/blocks.json.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from mdit_py_plugins.footnote import footnote_plugin

BOM = "\ufeff"

LINE_END = re.compile(r"\r\n|\n|\r")
FRONT_MATTER = re.compile(r"---[ \t]*(?:\n.*)*?\n---[ \t]*(?=\n|$)")

TABLE_DELIMITER_CELL = re.compile(r":?-+:?")

# The names of the parser on the editor's side.
KINDS = {
    "blockquote_open": "blockquote",
    "bullet_list_open": "list",
    "code_block": "code",
    "definition": "definition",
    "fence": "code",
    "footnote_reference_open": "footnoteDefinition",
    "heading_open": "heading",
    "hr": "thematicBreak",
    "html_block": "html",
    "ordered_list_open": "list",
    "paragraph_open": "paragraph",
    "table": "table",
}


@dataclass(frozen=True)
class Block:
    """A top-level element as whole lines: `text[start:end]`, without the last line end."""

    kind: str
    first_line: int  # counted from 1
    last_line: int
    start: int
    end: int


@dataclass(frozen=True)
class Parts:
    """The top-level elements of a text, and the units in which two edits are merged.

    A unit is an element, but of a list each item and of a table each row; the header of a table and
    the separator row under it are one unit (ARCHITECTURE.md §Accepting a proposal).
    """

    elements: tuple[Block, ...]
    units: tuple[Block, ...]


def _table(state: StateBlock, start: int, end: int, silent: bool) -> bool:
    """Find a table as the editor does.

    The rule of markdown-it wants a `|` in the first line, the editor accepts one in the second.
    """

    def line(number: int) -> str:
        return state.src[state.bMarks[number] + state.tShift[number] : state.eMarks[number]]

    def is_inside(number: int) -> bool:
        return state.sCount[number] >= state.blkIndent and not state.is_code_block(number)

    if start + 1 >= end or not is_inside(start) or not is_inside(start + 1):
        return False
    delimiter = line(start + 1).strip(" \t")
    cells = delimiter.removeprefix("|").removesuffix("|").split("|")
    if not all(TABLE_DELIMITER_CELL.fullmatch(cell.strip(" \t")) for cell in cells):
        return False
    if "|" not in delimiter and ":" not in delimiter:
        return False
    if _cells(line(start)) != _cells(delimiter):
        return False
    outer, state.parentType = state.parentType, "table"
    others = [rule for rule in state.md.block.ruler.getRules("paragraph") if rule is not _table]

    def is_row(number: int) -> bool:
        return not any(rule(state, number, end, True) for rule in others)

    is_table = is_row(start) and is_row(start + 1)
    row = start + 2
    while is_table and row < end and is_inside(row) and not state.isEmpty(row) and is_row(row):
        row += 1
    state.parentType = outer
    if silent or not is_table:
        return is_table
    state.push("table", "", 0).map = [start, row]
    state.line = row
    return True


def _cells(row: str) -> int:
    row = re.sub(r"\\[\\|]", "_", row).strip(" \t")
    return 0 if row == "|" else row.removeprefix("|").removesuffix("|").count("|") + 1


def _parser() -> MarkdownIt:
    options = {"inline_definitions": True, "maxNesting": 100}
    parser = MarkdownIt("commonmark", options)
    parser.block.ruler.before("reference", "table", _table, {"alt": ["paragraph", "reference"]})
    footnote_plugin(parser, inline=False, move_to_end=False)
    parser.core.ruler.enableOnly(["block"])
    # By default a definition with an address such as `javascript:` would become a paragraph.
    parser.validateLink = lambda url: True
    return parser


_PARSER = _parser()


def blocks_of(text: str) -> list[Block]:
    """The numbered blocks. Link definitions are left out: they have no number."""
    return [element for element in parts_of(text).elements if element.kind != "definition"]


@lru_cache(maxsize=64)
def parts_of(text: str) -> Parts:
    """The elements and units in their order. The same texts are asked for again and again."""
    offset = len(BOM) if text.startswith(BOM) else 0
    starts, ends = [offset], []
    for match in LINE_END.finditer(text, offset):
        ends.append(match.start())
        starts.append(match.end())
    ends.append(len(text))
    lines = [text[start:end] for start, end in zip(starts, ends, strict=True)]

    def block(kind: str, first: int, after: int) -> Block:
        while after - 1 > first and lines[after - 1].strip(" \t") == "":
            after -= 1
        return Block(kind, first + 1, after, starts[first], ends[after - 1])

    elements, units = [], []
    if matter := FRONT_MATTER.match("\n".join(lines)):
        count = matter.group().count("\n") + 1
        elements.append(block("yaml", 0, count))
        units.append(elements[0])
        lines[:count] = [""] * count
    for token in _PARSER.parse("\n".join(lines)):
        if token.level == 0 and token.map:
            element = block(KINDS[token.type], *token.map)
            elements.append(element)
            if element.kind == "table":
                units.append(block("header", token.map[0], token.map[0] + 2))
                units += [
                    block("row", row, row + 1) for row in range(token.map[0] + 2, token.map[1])
                ]
            elif element.kind != "list":
                units.append(element)
        elif token.level == 1 and token.type == "list_item_open" and elements[-1].kind == "list":
            units.append(block("item", *token.map))
    return Parts(tuple(elements), tuple(units))
