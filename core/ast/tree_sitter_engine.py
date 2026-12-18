"""Collect source-level evidence with Tree-sitter, without importing target code."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser, Tree

from core.ingestion.repo_loader import iter_files, read_file

_EXTENSIONS = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".cjs": "javascript",
    ".mjs": "javascript",
    ".ts": "typescript",
    ".cts": "typescript",
    ".mts": "typescript",
    ".tsx": "tsx",
}
_GRAMMARS = {
    "python": tree_sitter_python.language,
    "javascript": tree_sitter_javascript.language,
    "typescript": tree_sitter_typescript.language_typescript,
    "tsx": tree_sitter_typescript.language_tsx,
}
_FUNCTIONS = {
    "function_definition",
    "lambda",
    "function_declaration",
    "function_expression",
    "arrow_function",
    "method_definition",
    "generator_function",
    "generator_function_declaration",
}


@dataclass(frozen=True)
class Import:
    module: str
    line: int
    alias: str = ""
    member: str = ""
    scope: int = 0


@dataclass(frozen=True)
class Binding:
    name: str
    line: int
    annotation: str
    references: tuple[str, ...]
    scope: int
    offset: int


@dataclass(frozen=True)
class Call:
    name: str
    line: int
    references: tuple[str, ...]
    scope: int
    offset: int
    services: tuple[str, ...] = ()
    single_variable: bool = False
    length_only: bool = False


@dataclass
class ParsedFile:
    path: Path
    language: str
    has_errors: bool
    imports: list[Import] = field(default_factory=list)
    bindings: list[Binding] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    licenses: list[tuple[int, str]] = field(default_factory=list)
    forwarders: dict[str, Call] = field(default_factory=dict)


@cache
def _language(grammar: str) -> Language:
    return Language(_GRAMMARS[grammar]())


def _text(node: Node | None) -> str:
    raw = node.text if node else None
    return raw.decode("utf-8", errors="replace") if raw else ""


def _name(node: Node | None) -> str:
    """Restrict names to dotted identifiers, excluding literal argument values."""
    parts = []
    while node and node.type in {"attribute", "member_expression"}:
        prop = node.child_by_field_name("attribute") or node.child_by_field_name("property")
        parts.append(_text(prop))
        node = node.child_by_field_name("object")
    if not node or node.type not in {
        "identifier",
        "this",
        "import",
        "shorthand_property_identifier_pattern",
    }:
        return ""
    parts.append(_text(node))
    return ".".join(reversed(parts))


def _references(node: Node | None) -> tuple[str, ...]:
    """Collect value references, excluding keyword labels, object keys and comments."""
    pending = [node] if node else []
    names: dict[str, None] = {}
    while pending:
        current = pending.pop()
        if current.type in {"identifier", "shorthand_property_identifier"}:
            names[_text(current)] = None
        elif current.type in {"attribute", "member_expression"} and (name := _name(current)):
            names[name] = None
        elif current.type in {"keyword_argument", "pair"}:
            if value := current.child_by_field_name("value"):
                pending.append(value)
        elif current.type not in _FUNCTIONS:
            pending.extend(reversed(current.named_children))
    return tuple(names)


def _targets(node: Node | None) -> Iterator[Node]:
    """Unpack assignment patterns but never bind object keys or default values."""
    if not node:
        return
    if node.type in {
        "identifier",
        "shorthand_property_identifier_pattern",
        "attribute",
        "member_expression",
    }:
        yield node
    elif node.type == "pair_pattern":
        yield from _targets(node.child_by_field_name("value"))
    elif node.type in {"assignment_pattern", "object_assignment_pattern"}:
        yield from _targets(node.child_by_field_name("left"))
    elif node.type in {
        "pattern_list",
        "tuple_pattern",
        "list_pattern",
        "object_pattern",
        "array_pattern",
        "rest_pattern",
        "list_splat_pattern",
        "dictionary_splat_pattern",
    }:
        for child in node.named_children:
            yield from _targets(child)


def _bindings(node: Node, scope: int) -> Iterator[Binding]:
    get = node.child_by_field_name
    if node.type in {"assignment", "assignment_expression", "augmented_assignment"}:
        target, value = get("left"), get("right")
    elif node.type in {"variable_declarator", "named_expression"}:
        target, value = get("name"), get("value")
    elif node.type in {"parameters", "formal_parameters", "lambda_parameters"}:
        for child in node.named_children:
            yield from _parameter(child, scope)
        return
    elif node.type == "arrow_function" and (param := get("parameter")):
        yield from _parameter(param, scope)
        return
    else:
        return

    annotation = _text(get("type")).removeprefix(":").strip()
    references = _references(value)
    for item in _targets(target):
        name = _name(item)
        if name:
            yield Binding(
                name, item.start_point.row + 1, annotation, references, scope, node.end_byte
            )


def _parameter(node: Node, scope: int) -> Iterator[Binding]:
    get = node.child_by_field_name
    target = get("pattern") or get("name") or node
    if node.type == "typed_parameter":
        target = node.named_children[0]
    annotation = _text(get("type")).removeprefix(":").strip()
    for item in _targets(target):
        yield Binding(_text(item), item.start_point.row + 1, annotation, (), scope, node.end_byte)


def _imports(node: Node, scope: int) -> Iterator[Import]:
    line = node.start_point.row + 1
    source = node.child_by_field_name("source")
    if source:  # ES modules
        module = _text(source)[1:-1]
        clause = next((n for n in node.named_children if n.type == "import_clause"), None)
        if not clause:
            yield Import(module, line, scope=scope)
            return
        for child in clause.named_children:
            if child.type == "named_imports":
                for item in child.named_children:
                    if item.type == "import_specifier":
                        name = _text(item.child_by_field_name("name"))
                        alias = _text(item.child_by_field_name("alias")) or name
                        yield Import(module, line, alias, name, scope)
            elif child.type == "namespace_import":
                yield Import(module, line, _text(child.named_children[-1]), scope=scope)
            elif child.type == "identifier":
                yield Import(module, line, _text(child), scope=scope)
        return

    module = _text(node.child_by_field_name("module_name"))
    for item in node.children_by_field_name("name"):
        name = _text(item.child_by_field_name("name") or item)
        alias = _text(item.child_by_field_name("alias"))
        if module:
            yield Import(module, line, alias or name, name, scope)
        else:
            yield Import(name, line, alias or name.split(".")[0], scope=scope)
    if module and any(c.type == "wildcard_import" for c in node.named_children):
        yield Import(module, line, member="*", scope=scope)


def _forwarder(node: Node, argument: Node) -> str:
    """Recognize a module-level function whose sole statement forwards its parameter."""
    statement = node.parent
    if not statement or statement.type != "expression_statement":
        return ""
    body = statement.parent
    if not body or body.named_child_count != 1:
        return ""
    fn = body.parent
    if not fn or fn.type not in {"function_definition", "function_declaration"}:
        return ""
    if not fn.parent or fn.parent.type not in {"module", "program"}:
        return ""
    params = fn.child_by_field_name("parameters")
    if not params or params.named_child_count != 1:
        return ""
    param = params.named_children[0]
    if _text(param.child_by_field_name("pattern") or param) != _text(argument):
        return ""
    return _name(fn.child_by_field_name("name"))


def _record_call(result: ParsedFile, node: Node, scope: int) -> None:
    name = _name(node.child_by_field_name("function"))
    args = node.child_by_field_name("arguments")
    line = node.start_point.row + 1
    if not name or not args:
        return
    services = set()
    # Keep only a known service label, never a URL, query parameter or key.
    pending = list(args.named_children)
    while pending:
        child = pending.pop()
        if child.type in {"string", "template_string"}:
            literal = _text(child)[1:-1]
            if literal.startswith(("https://", "http://")):
                try:
                    host = urlsplit(literal).hostname
                except ValueError:
                    continue
                if host in {"maps.googleapis.com", "maps.google.com", "places.googleapis.com"}:
                    services.add("Google Maps")
                elif host == "api.github.com":
                    services.add("GitHub")
                elif host == "api.openai.com":
                    services.add("OpenAI")
                elif host == "api.stripe.com":
                    services.add("Stripe")
        elif child.type not in _FUNCTIONS:
            pending.extend(child.named_children)
    only = args.named_children[0] if args.named_child_count == 1 else None
    direct = only is not None and only.type == "identifier"
    length = bool(
        only and only.type == "call" and _name(only.child_by_field_name("function")) == "len"
    )
    call = Call(
        name, line, _references(args), scope, node.end_byte, tuple(sorted(services)), direct, length
    )
    result.calls.append(call)
    if only and direct and (wrapper := _forwarder(node, only)):
        result.forwarders[wrapper] = call
    if name in {"require", "import"} and args.named_child_count == 1:
        argument = args.named_children[0]
        if argument.type == "string":
            parent = node.parent
            alias = ""
            if parent and parent.type == "variable_declarator":
                alias = _name(parent.child_by_field_name("name"))
            result.imports.append(Import(_text(argument)[1:-1], line, alias, scope=scope))


def _retry_jsx_text(parser: Parser, tree: Tree, raw: bytes) -> Tree:
    """Tree-sitter can treat plain JSX text like 'Drag & drop' as a broken entity."""
    pending = [tree.root_node]
    adjusted = bytearray(raw)
    while pending:
        node = pending.pop()
        pos = node.start_byte
        if (
            node.is_error and node.parent and node.parent.type == "jsx_element"
            and raw[pos:pos + 1] == b"&" and raw[pos + 1:pos + 2].isspace()
        ):
            # Preserve byte offsets and line numbers. Never change JS expressions.
            adjusted[pos] = ord(" ")
        else:
            pending.extend(child for child in node.children if child.has_error)
    if adjusted != raw:
        retry = parser.parse(bytes(adjusted))
        if not retry.root_node.has_error:
            return retry
    return tree


def parse_source(source: str | bytes, path: str | Path) -> ParsedFile:
    """Infer the grammar from the path. Lines are one-based, offsets are UTF-8 bytes."""
    path = Path(path)
    grammar = _EXTENSIONS.get(path.suffix.lower())
    if not grammar:
        raise ValueError(f"Unsupported source extension: {path.suffix}")
    raw = source.encode("utf-8") if isinstance(source, str) else source
    parser = Parser(_language(grammar))
    tree = parser.parse(raw)
    if tree.root_node.has_error and grammar in {"javascript", "tsx"} and b"&" in raw:
        tree = _retry_jsx_text(parser, tree, raw)
    result = ParsedFile(
        path, "typescript" if grammar == "tsx" else grammar, tree.root_node.has_error
    )
    pending = [(tree.root_node, 0)]
    while pending:
        node, scope = pending.pop()
        if node.type in _FUNCTIONS:
            scope = node.start_byte + 1  # Zero is reserved for module scope.
        if node.type == "comment":
            for offset, comment in enumerate(_text(node).splitlines()):
                tag = re.fullmatch(r"[\s/#*]*SPDX-License-Identifier:\s*(.+?)\s*(?:\*/)?", comment)
                if tag:
                    result.licenses.append((node.start_point.row + 1 + offset, tag[1]))
        elif node.type in {"import_statement", "import_from_statement"}:
            result.imports.extend(_imports(node, scope))
        elif node.type in {"call", "call_expression"}:
            _record_call(result, node, scope)
        result.bindings.extend(_bindings(node, scope))
        pending.extend((child, scope) for child in reversed(node.named_children))
    return result


def parse_file(path: str | Path) -> ParsedFile:
    return parse_source(read_file(Path(path)), path)


def supports(path: Path) -> bool:
    return path.suffix.lower() in _EXTENSIONS


def parse_sources(root: str | Path) -> Iterator[ParsedFile]:
    for path in iter_files(root):
        if supports(path):
            yield parse_file(path)
