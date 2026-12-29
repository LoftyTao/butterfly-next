"""OpenFOAM dictionary AST, formatter, and parser.

Supports OpenFOAM Foundation v13 and ESI (v2406/v2412) ASCII dictionary files,
including FoamFile headers, nested dictionaries, lists, vectors, dimensions,
uniform/nonuniform fields, and #include / #includeEtc directives.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, Mapping, Sequence, Union


FOUNDATION_V13_BANNER = """\
/*--------------------------------*- C++ -*----------------------------------*\\
  =========                 |
  \\\\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\\\    /   O peration     | Website:  https://openfoam.org
    \\\\  /    A nd           | Version:  13
     \\\\/     M anipulation  |
\\*---------------------------------------------------------------------------*/"""

ESI_BANNER_TEMPLATE = """\
/*--------------------------------*- C++ -*----------------------------------*\\
| =========                 |                                                 |
| \\\\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox           |
|  \\\\    /   O peration     | Version:  {version:<38}|
|   \\\\  /    A nd           | Website:  www.openfoam.com                      |
|    \\\\/     M anipulation  |                                                 |
\\*---------------------------------------------------------------------------*/"""

SECTION_DIVIDER = (
    "// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //"
)
FOOTER_DIVIDER = (
    "// ************************************************************************* //"
)

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_./:-]*$")


def _format_number(value: Union[int, float]) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if value == 0.0:
        return "0"
    # Clean float representation without trailing noise
    text = f"{value:.12g}"
    return text


def _needs_quotes(key: str) -> bool:
    if not key:
        return True
    if key.startswith('"') and key.endswith('"'):
        return False
    if any(ch in key for ch in " \t|()*?[]{}$\"'"):
        return True
    return False


def format_key(key: str) -> str:
    """Format an OpenFOAM dictionary key, quoting regex/special keys."""
    if _needs_quotes(key):
        escaped = key.replace('"', '\\"')
        return f'"{escaped}"'
    return key


@dataclass(frozen=True)
class FoamRaw:
    """Verbatim OpenFOAM snippet inserted without extra quoting."""

    text: str

    def format(self, indent: int = 0) -> str:
        prefix = " " * indent
        lines = self.text.splitlines()
        if not lines:
            return ""
        return "\n".join(f"{prefix}{line}" if line else "" for line in lines)


@dataclass(frozen=True)
class FoamInclude:
    """OpenFOAM `#include` or `#includeEtc` directive."""

    path: str
    etc: bool = False

    def format(self, indent: int = 0) -> str:
        prefix = " " * indent
        directive = "#includeEtc" if self.etc else "#include"
        cleaned = self.path.strip('"')
        return f'{prefix}{directive} "{cleaned}"'


@dataclass(frozen=True)
class FoamDimension:
    """OpenFOAM 7-component SI dimension set `[kg m s K mol A cd]`."""

    mass: Union[int, float] = 0
    length: Union[int, float] = 0
    time: Union[int, float] = 0
    temperature: Union[int, float] = 0
    moles: Union[int, float] = 0
    current: Union[int, float] = 0
    luminous: Union[int, float] = 0

    def as_tuple(self) -> tuple[Union[int, float], ...]:
        """Return the 7 SI base exponents as a tuple."""
        return (
            self.mass,
            self.length,
            self.time,
            self.temperature,
            self.moles,
            self.current,
            self.luminous,
        )

    def format(self) -> str:
        vals = " ".join(_format_number(v) for v in self.as_tuple())
        return f"[{vals}]"

    @classmethod
    def from_sequence(cls, seq: Sequence[Union[int, float]]) -> "FoamDimension":
        """Construct a FoamDimension from a 7-element numeric sequence."""
        if len(seq) != 7:
            raise ValueError(f"OpenFOAM dimensions require 7 values, got {len(seq)}")
        return cls(*seq)

    @classmethod
    def parse(cls, text: str) -> "FoamDimension":
        """Parse an OpenFOAM bracketed dimension string such as '[0 1 -1 0 0 0 0]'."""
        inner = text.strip()
        if inner.startswith("[") and inner.endswith("]"):
            inner = inner[1:-1].strip()
        parts = inner.split()
        if len(parts) != 7:
            raise ValueError(f"Invalid OpenFOAM dimensions: {text!r}")
        nums: list[Union[int, float]] = []
        for p in parts:
            f = float(p)
            nums.append(int(f) if f.is_integer() else f)
        return cls(*nums)


# Common physical dimensions
DIM_DIMENSIONLESS = FoamDimension(0, 0, 0, 0, 0, 0, 0)
DIM_VELOCITY = FoamDimension(0, 1, -1, 0, 0, 0, 0)
DIM_KINEMATIC_PRESSURE = FoamDimension(0, 2, -2, 0, 0, 0, 0)
DIM_PRESSURE = FoamDimension(1, -1, -2, 0, 0, 0, 0)
DIM_TEMPERATURE = FoamDimension(0, 0, 0, 1, 0, 0, 0)
DIM_KINEMATIC_VISCOSITY = FoamDimension(0, 2, -1, 0, 0, 0, 0)
DIM_DYNAMIC_VISCOSITY = FoamDimension(1, -1, -1, 0, 0, 0, 0)
DIM_THERMAL_DIFFUSIVITY_COMP = FoamDimension(1, -1, -1, 0, 0, 0, 0)
DIM_TURBULENCE_K = FoamDimension(0, 2, -2, 0, 0, 0, 0)
DIM_TURBULENCE_EPSILON = FoamDimension(0, 2, -3, 0, 0, 0, 0)
DIM_TURBULENCE_OMEGA = FoamDimension(0, 0, -1, 0, 0, 0, 0)
DIM_GRAVITY = FoamDimension(0, 1, -2, 0, 0, 0, 0)
DIM_DENSITY = FoamDimension(1, -3, 0, 0, 0, 0, 0)
DIM_THERMAL_EXPANSION = FoamDimension(0, 0, 0, -1, 0, 0, 0)
DIM_LENGTH = FoamDimension(0, 1, 0, 0, 0, 0, 0)


@dataclass(frozen=True)
class FoamUniform:
    """OpenFOAM `uniform <scalar | vector>` value."""

    value: Union[int, float, Sequence[Union[int, float]]]

    def format(self) -> str:
        if isinstance(self.value, (int, float)):
            return f"uniform {_format_number(self.value)}"
        vec = " ".join(_format_number(v) for v in self.value)
        return f"uniform ({vec})"


@dataclass(frozen=True)
class FoamNonUniform:
    """OpenFOAM `nonuniform List<type> N ( ... )` value."""

    field_type: str  # "scalar" or "vector"
    values: Sequence[Any]

    def format(self, indent: int = 0) -> str:
        prefix = " " * indent
        inner = " " * (indent + 4)
        lines = [f"nonuniform List<{self.field_type}>", f"{prefix}{len(self.values)}", f"{prefix}("]
        for item in self.values:
            if isinstance(item, (int, float)):
                lines.append(f"{inner}{_format_number(item)}")
            else:
                vec = " ".join(_format_number(v) for v in item)
                lines.append(f"{inner}({vec})")
        lines.append(f"{prefix})")
        return "\n".join(lines)


@dataclass(frozen=True)
class FoamDimensionedValue:
    """OpenFOAM dimensioned entry, e.g. `nu [0 2 -1 0 0 0 0] 1.5e-05`."""

    name: str
    dimensions: FoamDimension
    value: Union[int, float, Sequence[Union[int, float]]]

    def format(self) -> str:
        if isinstance(self.value, (int, float)):
            val_str = _format_number(self.value)
        else:
            val_str = "(" + " ".join(_format_number(v) for v in self.value) + ")"
        return f"{self.name} {self.dimensions.format()} {val_str}"


@dataclass(frozen=True)
class FoamList:
    """Explicit OpenFOAM parenthesized list with optional multiline formatting."""

    items: Sequence[Any]
    multiline: bool = False
    prefix: str | None = None

    def format(self, indent: int = 0) -> str:
        head = f"{self.prefix} " if self.prefix else ""
        if not self.items:
            return f"{head}()"
        if not self.multiline:
            rendered = " ".join(format_foam_value(item, indent=0) for item in self.items)
            return f"{head}({rendered})"
        pad = " " * indent
        inner = " " * (indent + 4)
        lines = [f"{head}\n{pad}(" if head else f"\n{pad}("]
        for item in self.items:
            if isinstance(item, Mapping):
                lines.append(_format_dict_body(item, indent + 4, wrap_braces=True))
            else:
                lines.append(f"{inner}{format_foam_value(item, indent=indent + 4)}")
        lines.append(f"{pad})")
        return "\n".join(lines)


@dataclass(frozen=True)
class FoamQuoted:
    """Explicitly double-quoted OpenFOAM string literal."""

    text: str

    def format(self) -> str:
        escaped = self.text.replace('"', '\\"')
        return f'"{escaped}"'


@dataclass
class FoamHeader:
    """OpenFOAM `FoamFile { ... }` metadata block."""

    foam_class: str = "dictionary"
    foam_object: str = ""
    location: str | None = None
    version: str = "2.0"
    format: str = "ascii"
    include_version: bool = False  # OF v13 omits `version 2.0;` by default; ESI includes it

    def to_string(self) -> str:
        """Render the OpenFOAM FoamFile header block as text."""
        lines = ["FoamFile", "{"]
        if self.include_version:
            lines.append(f"    version     {self.version};")
        lines.append(f"    format      {self.format};")
        lines.append(f"    class       {self.foam_class};")
        if self.location is not None:
            loc = self.location.strip('"')
            lines.append(f'    location    "{loc}";')
        lines.append(f"    object      {self.foam_object};")
        lines.append("}")
        return "\n".join(lines)


def format_foam_value(value: Any, indent: int = 0) -> str:
    """Format a Python/AST value into OpenFOAM dictionary syntax."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return _format_number(value)
    if isinstance(value, FoamRaw):
        return value.text
    if isinstance(value, FoamInclude):
        return value.format(indent=0)
    if isinstance(value, FoamDimension):
        return value.format()
    if isinstance(value, FoamUniform):
        return value.format()
    if isinstance(value, FoamNonUniform):
        return value.format(indent=indent)
    if isinstance(value, FoamDimensionedValue):
        return value.format()
    if isinstance(value, FoamList):
        return value.format(indent=indent)
    if isinstance(value, FoamQuoted):
        return value.format()
    if isinstance(value, str):
        return value
    if isinstance(value, (tuple, list)):
        if not value:
            return "()"
        # Check if list of dicts or long list of tuples -> multiline
        if any(isinstance(v, Mapping) for v in value):
            return FoamList(value, multiline=True).format(indent=indent)
        if len(value) > 4 and all(isinstance(v, (tuple, list, str, FoamQuoted)) for v in value):
            return FoamList(value, multiline=True).format(indent=indent)
        rendered = " ".join(format_foam_value(v, indent=0) for v in value)
        return f"({rendered})"
    return str(value)


def _format_dict_body(
    data: Mapping[str, Any], indent: int = 0, wrap_braces: bool = False
) -> str:
    pad = " " * indent
    lines: list[str] = []
    if wrap_braces:
        lines.append(f"{pad}{{")
        body_indent = indent + 4
    else:
        body_indent = indent
    bpad = " " * body_indent

    for key, val in data.items():
        if val is None:
            continue
        if isinstance(val, FoamInclude):
            lines.append(val.format(indent=body_indent))
            continue
        if isinstance(val, FoamRaw) and key.startswith("__raw"):
            lines.append(val.format(indent=body_indent))
            continue
        fkey = format_key(str(key))
        if isinstance(val, Mapping):
            lines.append(f"{bpad}{fkey}")
            lines.append(f"{bpad}{{")
            inner = _format_dict_body(val, indent=body_indent + 4, wrap_braces=False)
            if inner:
                lines.append(inner)
            lines.append(f"{bpad}}}")
        elif isinstance(val, FoamDimensionedValue):
            # DimensionedValue already embeds its own name token (e.g., `nu [0 2 -1 0 0 0 0] 1e-5`)
            lines.append(f"{bpad}{fkey:<16} {val.format()};")
        else:
            formatted = format_foam_value(val, indent=body_indent)
            if "\n" in formatted:
                lines.append(f"{bpad}{fkey}{formatted};" if formatted.startswith("\n") else f"{bpad}{fkey} {formatted};")
            else:
                lines.append(f"{bpad}{fkey:<16} {formatted};")

    if wrap_braces:
        lines.append(f"{pad}}}")
    return "\n".join(lines)


@dataclass
class FoamFile:
    """Complete OpenFOAM ASCII file with banner, header, directives, and data."""

    header: FoamHeader
    data: dict[str, Any] = field(default_factory=dict)
    includes: list[FoamInclude] = field(default_factory=list)
    preamble: list[str] = field(default_factory=list)
    dialect_family: str = "foundation"  # "foundation" or "esi"
    dialect_version: str = "13"

    def banner(self) -> str:
        """Return the standard OpenFOAM ASCII header banner."""
        if self.dialect_family == "esi":
            return ESI_BANNER_TEMPLATE.format(version=self.dialect_version)
        return FOUNDATION_V13_BANNER

    def to_string(self) -> str:
        """Render the complete OpenFOAM dictionary file as text."""
        parts: list[str] = [self.banner(), self.header.to_string(), SECTION_DIVIDER, ""]
        for line in self.preamble:
            parts.append(line)
        for inc in self.includes:
            parts.append(inc.format())
        if self.includes or self.preamble:
            parts.append("")
        body = _format_dict_body(self.data, indent=0, wrap_braces=False)
        if body:
            parts.append(body)
            parts.append("")
        parts.append(FOOTER_DIVIDER)
        parts.append("")
        return "\n".join(parts)

    def write(self, path: Union[str, Path]) -> Path:
        """Write this FoamFile to disk as UTF-8 text and return the Path."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Always write LF line endings for Linux/WSL2 OpenFOAM compatibility
        target.write_text(self.to_string(), encoding="utf-8", newline="\n")
        return target

    @classmethod
    def from_file(cls, path: Union[str, Path]) -> "FoamFile":
        """Read and parse an OpenFOAM dictionary file from disk."""
        return cls.from_string(Path(path).read_text(encoding="utf-8", errors="replace"))

    @classmethod
    def from_string(cls, text: str) -> "FoamFile":
        """Parse an OpenFOAM dictionary string into a FoamFile object."""
        return parse_foam_file(text)


# ---------------------------------------------------------------------------
# Recursive-descent parser for OpenFOAM ASCII dictionaries
# ---------------------------------------------------------------------------

def _strip_comments(text: str) -> str:
    """Strip C (/* ... */) and C++ (// ...) comments while preserving strings."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_string = False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                i += 1
                out.append(text[i])
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


_TOKEN_RE = re.compile(
    r"""
    (?P<DIRECTIVE>\#(?:includeEtc|includeIfPresent|include)\b) |
    (?P<STRING>"(?:\\.|[^"\\])*") |
    (?P<DIM>\[[^\]]*\]) |
    (?P<LBRACE>\{) |
    (?P<RBRACE>\}) |
    (?P<LPAREN>\() |
    (?P<RPAREN>\)) |
    (?P<SEMI>;) |
    (?P<WORD>[^\s{}\(\);\[\]"]+) |
    (?P<WS>\s+)
    """,
    re.VERBOSE,
)


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    for m in _TOKEN_RE.finditer(text):
        kind = m.lastgroup
        if kind == "WS" or kind is None:
            continue
        tokens.append((kind, m.group()))
    return tokens


def _coerce_atom(kind: str, raw: str) -> Any:
    if kind == "STRING":
        return raw[1:-1]
    if kind == "DIM":
        try:
            return FoamDimension.parse(raw)
        except ValueError:
            return raw
    if raw in ("true", "yes", "on"):
        return True
    if raw in ("false", "no", "off"):
        return False
    # Try int/float
    try:
        if "." not in raw and "e" not in raw.lower():
            return int(raw)
        return float(raw)
    except ValueError:
        return raw


class _FoamParser:
    """Recursive-descent parser for OpenFOAM dictionary token streams."""
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.includes: list[FoamInclude] = []

    def peek(self, offset: int = 0) -> tuple[str, str] | None:
        """Inspect a token at the given lookahead offset without consuming it."""
        idx = self.pos + offset
        if idx < len(self.tokens):
            return self.tokens[idx]
        return None

    def pop(self) -> tuple[str, str]:
        """Consume and return the next token from the stream."""
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse_list(self) -> list[Any]:
        """Parse a parenthesized OpenFOAM list literal."""
        self.pop()  # consume '('
        items: list[Any] = []
        while self.peek() is not None:
            kind, raw = self.peek()  # type: ignore[misc]
            if kind == "RPAREN":
                self.pop()
                return items
            if kind == "LPAREN":
                items.append(self.parse_list())
            elif kind == "LBRACE":
                items.append(self.parse_dict())
            elif kind == "SEMI":
                self.pop()
            else:
                self.pop()
                items.append(_coerce_atom(kind, raw))
        return items

    def parse_dict(self) -> dict[str, Any]:
        """Parse a brace-delimited OpenFOAM sub-dictionary."""
        self.pop()  # consume '{'
        result: dict[str, Any] = {}
        while self.peek() is not None:
            kind, raw = self.peek()  # type: ignore[misc]
            if kind == "RBRACE":
                self.pop()
                # Optional trailing semicolon after closing brace
                if self.peek() is not None and self.peek()[0] == "SEMI":  # type: ignore[index]
                    self.pop()
                return result
            if kind == "DIRECTIVE":
                self._parse_directive(result)
                continue
            if kind == "SEMI":
                self.pop()
                continue
            key_kind, key_raw = self.pop()
            key = key_raw[1:-1] if key_kind == "STRING" else key_raw
            nxt = self.peek()
            if nxt is None:
                break
            if nxt[0] == "LBRACE":
                result[key] = self.parse_dict()
            else:
                result[key] = self.parse_value_until_semi()
        return result

    def _parse_directive(self, target_dict: dict[str, Any] | None = None) -> FoamInclude:
        _, directive = self.pop()
        path_tok = self.pop() if self.peek() is not None else ("STRING", '""')
        path = path_tok[1].strip('"')
        inc = FoamInclude(path=path, etc=(directive == "#includeEtc"))
        self.includes.append(inc)
        if target_dict is not None:
            idx = sum(1 for k in target_dict if k.startswith("__include_"))
            target_dict[f"__include_{idx}"] = inc
        return inc

    def parse_value_until_semi(self) -> Any:
        """Parse a dictionary entry value up to its terminating semicolon."""
        parts: list[Any] = []
        while self.peek() is not None:
            kind, raw = self.peek()  # type: ignore[misc]
            if kind == "SEMI":
                self.pop()
                break
            if kind == "RBRACE":
                break
            if kind == "LPAREN":
                parts.append(self.parse_list())
            elif kind == "LBRACE":
                parts.append(self.parse_dict())
            else:
                self.pop()
                parts.append(_coerce_atom(kind, raw))

        if not parts:
            return ""
        if len(parts) == 1:
            return parts[0]
        if parts[0] == "uniform" and len(parts) == 2:
            return FoamUniform(parts[1])
        if (
            len(parts) == 3
            and isinstance(parts[0], str)
            and isinstance(parts[1], FoamDimension)
        ):
            return FoamDimensionedValue(parts[0], parts[1], parts[2])
        # Preserve multi-token expressions as space-joined string if all scalar/word
        if all(not isinstance(p, (list, dict)) for p in parts):
            return " ".join(
                p.format() if hasattr(p, "format") else str(p) for p in parts
            )
        return parts

    def parse_top_level(self) -> dict[str, Any]:
        """Parse all top-level entries in the OpenFOAM dictionary stream."""
        result: dict[str, Any] = {}
        while self.peek() is not None:
            kind, raw = self.peek()  # type: ignore[misc]
            if kind == "DIRECTIVE":
                self._parse_directive(None)
                continue
            if kind == "SEMI":
                self.pop()
                continue
            key_kind, key_raw = self.pop()
            key = key_raw[1:-1] if key_kind == "STRING" else key_raw
            nxt = self.peek()
            if nxt is None:
                break
            if nxt[0] == "LBRACE":
                result[key] = self.parse_dict()
            else:
                result[key] = self.parse_value_until_semi()
        return result


def parse_foam_file(text: str) -> FoamFile:
    """Parse an OpenFOAM ASCII dictionary string into a :class:`FoamFile`."""
    dialect_family = "esi" if "openfoam.com" in text else "foundation"
    stripped = _strip_comments(text)
    tokens = _tokenize(stripped)
    parser = _FoamParser(tokens)
    top = parser.parse_top_level()

    raw_header = top.pop("FoamFile", {})
    if isinstance(raw_header, dict):
        header = FoamHeader(
            foam_class=str(raw_header.get("class", "dictionary")),
            foam_object=str(raw_header.get("object", "")),
            location=raw_header.get("location"),
            version=str(raw_header.get("version", "2.0")),
            format=str(raw_header.get("format", "ascii")),
            include_version="version" in raw_header,
        )
    else:
        header = FoamHeader()

    return FoamFile(
        header=header,
        data=top,
        includes=parser.includes,
        dialect_family=dialect_family,
    )
