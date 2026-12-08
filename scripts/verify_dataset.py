import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from backend.app.analytics import aggregate, quality_summary
from backend.app.dataset import load_dataset
from backend.app.settings import Settings


def main():
    parser = argparse.ArgumentParser(description="Audit the Service Operations dataset")
    parser.add_argument("--source", type=Path, default=Settings.from_env().dataset)
    args = parser.parse_args()
    dataset = load_dataset(args.source)
    observed_types = {}
    for serialized in dataset.raw:
        row = json.loads(serialized)
        if isinstance(row, dict):
            for field, value in row.items():
                observed_types.setdefault(field, set()).add(type(value).__name__)
    days = (dataset.end - dataset.start).days + 1
    print(
        json.dumps(
            {
                "sha256": sha256(args.source.read_bytes()).hexdigest(),
                "root": "array",
                "raw_records": len(dataset.raw),
                "normalized_records": len(dataset.normalized),
                "analytical_records": len(dataset.records),
                "field_types": {field: sorted(types) for field, types in sorted(observed_types.items())},
                "reporting_start": dataset.start.isoformat(),
                "reporting_end": dataset.end.isoformat(),
                "services": dataset.services,
                "regions": dataset.regions,
                "source_counts_by_service": dict(
                    sorted(Counter(item.service for item in dataset.normalized).items())
                ),
                "summary": quality_summary(list(dataset.findings)).model_dump(),
                "findings": [item.model_dump(mode="json") for item in dataset.findings],
                "metrics": aggregate(list(dataset.records), days).model_dump(mode="json"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
