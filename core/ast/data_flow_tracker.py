"""Conservative, function-local source and sink hints for later policy review."""

import re
from dataclasses import dataclass, field
from typing import Literal

from core.taxonomy import CREDENTIAL_CATEGORIES, PII_CATEGORIES

from .tree_sitter_engine import Binding, Call, ParsedFile

_LABELS = {name: name for name in PII_CATEGORIES + CREDENTIAL_CATEGORIES}
_LABELS.update(
    {
        "email_address": "email",
        "email_str": "email",
        "phone_number": "phone",
        "mobile_number": "phone",
        "social_security_number": "ssn",
        "aadhaar_number": "aadhaar",
        "access_token": "auth_token",
        "authentication_token": "auth_token",
    }
)
_HTTP_CLIENTS = {"requests", "httpx", "axios", "http", "https", "aiohttp", "superagent"}
_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "request", "head", "options"}
_LOGGERS = {"log", "logging", "logger", "console"}
_LOG_METHODS = {"log", "debug", "info", "warn", "warning", "error", "exception", "critical"}


@dataclass(frozen=True)
class Source:
    name: str
    category: str
    line: int


@dataclass(frozen=True)
class Sink:
    name: str
    kind: Literal["http", "log"]
    line: int


@dataclass(frozen=True)
class Flow:
    source: Source
    sink: Sink


@dataclass
class DataFlow:
    sources: list[Source] = field(default_factory=list)
    sinks: list[Sink] = field(default_factory=list)
    flows: list[Flow] = field(default_factory=list)


def _category(binding: Binding) -> str | None:
    # Match complete words, including camelCase and wrapped types like Optional[Email].
    for token in [binding.name.split(".")[-1], *re.findall(r"\w+", binding.annotation)]:
        snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", token).lower()
        for label, category in _LABELS.items():
            if snake == label or snake.endswith("_" + label):
                return category
    return None


def _sink(call: Call, aliases: dict[tuple[int, str], str]) -> Sink | None:
    head, dot, tail = call.name.partition(".")
    target = aliases.get((call.scope, head), aliases.get((0, head), head)) + dot + tail
    client, _, method = target.rpartition(".")
    if target in {
        "fetch",
        "window.fetch",
        "globalThis.fetch",
        "node-fetch",
        "axios",
        "urllib.request.urlopen",
    } or (client in _HTTP_CLIENTS and method in _HTTP_METHODS):
        return Sink(call.name, "http", call.line)
    if target == "print" or (client in _LOGGERS and method in _LOG_METHODS):
        return Sink(call.name, "log", call.line)
    return None


def track_data_flow(parsed: ParsedFile) -> DataFlow:
    """Link sources to later uses in the same function. Never store argument values."""
    result = DataFlow()
    aliases = {}
    for item in parsed.imports:
        if not item.alias:
            continue
        target = ".".join(filter(None, (item.module, item.member)))
        # "import urllib.request" binds urllib. An explicit alias binds the full path.
        if not item.member and item.module.startswith(item.alias + "."):
            continue
        aliases[item.scope, item.alias] = target
    values: dict[tuple[int, str], tuple[Source, ...]] = {}
    # A call on the right of an assignment reads the previous binding first.
    events: list[Call | Binding] = [*parsed.calls, *parsed.bindings]
    for event in sorted(events, key=lambda e: e.offset):
        origins: dict[Source, None] = {}
        for name in event.references:
            refs = values.get((event.scope, name), ())
            if not refs and "." in name:
                refs = values.get((event.scope, name.split(".")[0]), ())
            origins.update(dict.fromkeys(refs))
        if isinstance(event, Binding):
            if category := _category(event):
                source = Source(event.name, category, event.line)
                result.sources.append(source)
                origins[source] = None
            # A clean reassignment clears the previous value's provenance.
            values[event.scope, event.name] = tuple(origins)
        elif sink := _sink(event, aliases):
            result.sinks.append(sink)
            result.flows.extend(Flow(source, sink) for source in origins)
        elif event.single_variable and event.name in parsed.forwarders:
            forwarded = parsed.forwarders[event.name]
            if sink := _sink(forwarded, aliases):
                result.flows.extend(Flow(source, sink) for source in origins)
    return result
