import csv
import json
import io
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Callable


@dataclass
class ImportResult:
    total: int = 0
    imported: int = 0
    skipped: int = 0
    failed: int = 0
    errors: list[dict] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)

    def add_success(self, row: dict) -> None:
        self.imported += 1
        self.rows.append(row)

    def add_skip(self, row_index: int, reason: str) -> None:
        self.skipped += 1
        self.errors.append({"row": row_index, "reason": reason})

    def add_failure(self, row_index: int, reason: str) -> None:
        self.failed += 1
        self.errors.append({"row": row_index, "reason": reason})


class CSVImporter:
    def __init__(self, schema: dict[str, Callable], required_fields: list[str] | None = None):
        self._schema = schema
        self._required = required_fields or list(schema.keys())

    def parse(self, content: str) -> list[dict]:
        reader = csv.DictReader(io.StringIO(content))
        rows = []
        for row in reader:
            cleaned = {}
            for key, value in row.items():
                if key and key in self._schema:
                    try:
                        cleaned[key] = self._schema[key](value)
                    except (ValueError, TypeError):
                        cleaned[key] = None
                elif key:
                    cleaned[key] = value
            rows.append(cleaned)
        return rows

    def validate_row(self, row: dict, row_index: int, result: ImportResult) -> bool:
        for field_name in self._required:
            if field_name not in row or row[field_name] is None:
                result.add_failure(row_index, f"Missing required field: {field_name}")
                return False
            if isinstance(row[field_name], str) and not row[field_name].strip():
                result.add_failure(row_index, f"Empty required field: {field_name}")
                return False
        return True


class JSONImporter:
    def __init__(self):
        pass

    def parse(self, content: str) -> list[dict]:
        try:
            data = json.loads(content)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and "items" in data:
                return data["items"]
            return [data]
        except json.JSONDecodeError:
            raise ValueError("Invalid JSON content")


class ImportOrchestrator:
    def __init__(self, processor: Callable[[dict], Any] | None = None):
        self._processor = processor

    def import_csv(self, content: str, schema: dict[str, Callable], required_fields: list[str] | None = None) -> ImportResult:
        importer = CSVImporter(schema, required_fields)
        rows = importer.parse(content)
        return self._process_rows(rows)

    def import_json(self, content: str) -> ImportResult:
        importer = JSONImporter()
        rows = importer.parse(content)
        return self._process_rows(rows)

    def _process_rows(self, rows: list[dict]) -> ImportResult:
        result = ImportResult(total=len(rows))
        for i, row in enumerate(rows):
            if self._processor:
                try:
                    self._processor(row)
                    result.add_success(row)
                except Exception as exc:
                    result.add_failure(i, str(exc))
            else:
                result.add_success(row)
        return result


def default_schema() -> dict[str, Callable]:
    return {
        "id": str,
        "reference": str,
        "description": str,
        "amount": lambda v: int(Decimal(str(v)) * 100),
        "currency": str.upper,
        "entry_type": str.lower,
        "account_code": str,
        "date": lambda v: datetime.fromisoformat(v) if isinstance(v, str) else v,
    }
