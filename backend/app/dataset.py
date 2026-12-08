import json
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, TypeAdapter, ValidationError

from .contracts import Category, Finding, Severity

Identity = tuple[date, str, str]
METRICS = ("requests", "errors", "p95_ms", "cost_usd")
IDENTIFIERS = ("date", "service", "region")
DAY = timedelta(days=1)
MAX_DAILY_SLOTS = 25_000


def calendar(start: date, end: date) -> Iterator[date]:
    for offset in range((end - start).days + 1):
        yield start + offset * DAY


def iso_date(value: object) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value)


def identifier(value: object) -> str:
    canonical = value.strip().lower() if isinstance(value, str) else ""
    if not canonical or len(canonical) > 80 or not canonical.isprintable():
        raise ValueError("Expected a printable identifier up to 80 characters")
    return canonical


def decimal_number(value: object) -> Decimal:
    if type(value) not in (int, Decimal, float):
        raise ValueError("Expected a JSON number")
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0 or amount > Decimal("1e100"):
        raise ValueError("Expected a finite non-negative number within the supported range")
    if amount.is_zero():
        return Decimal(0)
    if amount.as_tuple().exponent < -100:
        raise ValueError("Expected at most 100 decimal places")
    return amount


class Fields(BaseModel):
    date: Annotated[date, BeforeValidator(iso_date)]
    service: Annotated[str, BeforeValidator(identifier)]
    region: Annotated[str, BeforeValidator(identifier)]
    requests: Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]
    errors: Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]
    p95_ms: Annotated[Decimal, BeforeValidator(decimal_number)] | None
    cost_usd: Annotated[Decimal, BeforeValidator(decimal_number)]


VALIDATORS = {name: TypeAdapter(field.rebuild_annotation()) for name, field in Fields.model_fields.items()}


class Record(BaseModel):
    model_config = ConfigDict(frozen=True)
    date: date
    service: str
    region: str
    requests: int | None
    errors: int | None
    p95_ms: Decimal | None
    cost_usd: Decimal | None
    source_row: int
    quality_flags: tuple[Category, ...]


@dataclass(frozen=True)
class Dataset:
    raw: tuple[str, ...]
    normalized: tuple[Record, ...]
    records: tuple[Record, ...]
    by_date: Mapping[date, tuple[Record, ...]]
    findings: tuple[Finding, ...]
    identities: frozenset[tuple[str, str]]
    services: tuple[str, ...]
    regions: tuple[str, ...]
    start: date
    end: date


def signature(record: dict) -> tuple:
    def fingerprint(field: str, value: object) -> tuple:
        if isinstance(value, bool):
            return ("bool", value)
        if field in ("requests", "errors") and isinstance(value, Decimal):
            return ("invalid_count", str(value))
        if isinstance(value, (int, Decimal)):
            return ("number", str(value) if isinstance(value, Decimal) and not value.is_finite() else value)
        return (type(value).__name__, repr(value))

    return tuple(fingerprint(field, record[field]) if field in record else ("absent",) for field in METRICS)


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Source JSON contains a repeated object key")
    return result


def load_dataset(path: Path) -> Dataset:
    if path.stat().st_size > 10_000_000:
        raise ValueError("Source JSON exceeds the configured input limit")
    try:
        path_text = path.read_text(encoding="utf-8-sig")
        source = json.loads(
            path_text, parse_float=Decimal, parse_constant=Decimal, object_pairs_hook=unique_object
        )
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Source must contain valid UTF-8 JSON") from exc
    if not isinstance(source, list) or not source:
        raise ValueError("Source must contain a non-empty JSON array")

    # Pair each decoded row with its source text so inspection preserves original JSON types.
    decoder = json.JSONDecoder(parse_float=Decimal, parse_constant=Decimal)
    text = path_text.lstrip()
    offset = 1
    raw_rows = []
    for _ in source:
        while text[offset] in " \t\r\n,":
            offset += 1
        _, next_offset = decoder.raw_decode(text, offset)
        raw_rows.append(text[offset:next_offset])
        offset = next_offset
    raw = tuple(raw_rows)
    groups: dict[Identity, list[Record]] = defaultdict(list)
    findings: list[Finding] = []

    def report(
        category: Category,
        severity: Severity,
        rows: tuple[int, ...],
        identity: tuple[date | None, str | None, str | None],
        field: str | None,
        description: str,
        impact: str,
        resolution: str,
    ) -> None:
        day, service, region = identity
        key = "-".join(map(str, rows)) or json.dumps([str(day), service, region], separators=(",", ":"))
        findings.append(
            Finding(
                finding_id=f"{category}:{key}:{field or 'record'}",
                date=day,
                service=service,
                region=region,
                severity=severity,
                category=category,
                affected_field=field,
                description=description,
                analytical_impact=impact,
                resolution_applied=resolution,
                source_rows=rows,
            )
        )

    for index, original in enumerate(source, start=1):
        if not isinstance(original, dict):
            report(
                "invalid_value",
                "critical",
                (index,),
                (None, None, None),
                None,
                "Source row is not an object.",
                "All metrics unavailable.",
                "Row excluded.",
            )
            continue
        values = {}
        problems = {}
        for field, validator in VALIDATORS.items():
            try:
                values[field] = validator.validate_python(original[field])
            except KeyError:
                values[field] = None
                problems[field] = "missing_value"
            except ValidationError:
                values[field] = None
                problems[field] = "invalid_value"
        identity = tuple(values[field] for field in IDENTIFIERS)
        valid_identity = all(value is not None for value in identity)
        if values["p95_ms"] is None:
            problems.setdefault("p95_ms", "missing_value")
        requests, errors = values["requests"], values["errors"]
        if requests is not None and errors is not None and errors > requests:
            values["errors"] = None
            problems["errors"] = "invalid_value"
        for field, category in problems.items():
            missing = category == "missing_value"
            impact = (
                "All metrics unavailable." if not valid_identity else f"{field} unavailable for aggregation."
            )
            description = f"{field} is {'missing or null' if missing else 'invalid'}."
            if field == "errors" and errors is not None and requests is not None and errors > requests:
                description = "Errors exceed requests."
            report(
                category,
                "warning" if valid_identity else "critical",
                (index,),
                identity,
                field,
                description,
                impact,
                "Measurement excluded." if valid_identity else "Row excluded.",
            )
        flags = list(dict.fromkeys(problems.values()))
        for field in ("service", "region"):
            if values[field] is not None and original[field] != values[field]:
                report(
                    "normalized_identity",
                    "informational",
                    (index,),
                    identity,
                    field,
                    f"{original[field]!r} normalized to {values[field]!r}.",
                    "Canonical identity used for grouping.",
                    "Trimmed and lowercased.",
                )
                if "normalized_identity" not in flags:
                    flags.append("normalized_identity")
        if valid_identity:
            record = Record(**values, source_row=index, quality_flags=tuple(flags))
            groups[(record.date, record.service, record.region)].append(record)

    if not groups:
        raise ValueError("Source contains no valid identities")
    start = min(identity[0] for identity in groups)
    end = max(identity[0] for identity in groups)
    if (end - start).days >= 366:
        raise ValueError("The source reporting window exceeds 366 days")

    available: dict[date, set[tuple[str, str]]] = defaultdict(set)
    by_date: dict[date, list[Record]] = defaultdict(list)
    identities = frozenset((service, region) for _, service, region in groups)
    if ((end - start).days + 1) * len(identities) > MAX_DAILY_SLOTS:
        raise ValueError("Source calendar exceeds 25,000 service-region days")
    services = tuple(sorted({service for service, _ in identities}))
    regions = tuple(sorted({region for _, region in identities}))
    for identity, group in groups.items():
        day, service, region = identity
        available[day].add((service, region))
        record = group[0]
        if len(group) > 1:
            rows = tuple(item.source_row for item in group)
            if len({signature(source[row - 1]) for row in rows}) > 1:
                report(
                    "conflicting_duplicate",
                    "critical",
                    rows,
                    identity,
                    None,
                    "Rows share an identity and contain conflicting measurements.",
                    "Every measurement for this identity is unavailable.",
                    "All copies quarantined.",
                )
                continue
            report(
                "exact_duplicate",
                "informational",
                rows,
                identity,
                None,
                "Rows share an identity and identical measurements.",
                f"{len(rows) - 1} redundant row(s) excluded.",
                "First copy counted once.",
            )
            flags = tuple(dict.fromkeys(flag for item in group for flag in item.quality_flags))
            record = record.model_copy(update={"quality_flags": (*flags, "exact_duplicate")})
        by_date[day].append(record)

    for day in calendar(start, end):
        for service, region in sorted(identities - available[day]):
            report(
                "missing_observation",
                "warning",
                (),
                (day, service, region),
                None,
                "No source observation for this date and service-region pair.",
                "All measurements are unavailable for this service-region day.",
                "Gap retained.",
            )

    return Dataset(
        raw,
        tuple(item for group in groups.values() for item in group),
        tuple(item for day in sorted(by_date) for item in by_date[day]),
        MappingProxyType({day: tuple(items) for day, items in by_date.items()}),
        tuple(findings),
        identities,
        services,
        regions,
        start,
        end,
    )
