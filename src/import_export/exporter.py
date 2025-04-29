import csv
import io
import json
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any


def export_to_csv(rows: list[dict], fieldnames: list[str] | None = None) -> str:
    if not rows:
        return ""
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        cleaned = {}
        for key in fieldnames:
            val = row.get(key, "")
            if isinstance(val, (date, datetime)):
                cleaned[key] = val.isoformat()
            elif isinstance(val, Decimal):
                cleaned[key] = float(val)
            elif isinstance(val, (int, float)):
                cleaned[key] = val
            else:
                cleaned[key] = str(val) if val is not None else ""
        writer.writerow(cleaned)
    return output.getvalue()


def export_to_json(data: Any, indent: int = 2) -> str:
    return json.dumps(data, cls=EnhancedJSONEncoder, indent=indent)


class EnhancedJSONEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if isinstance(obj, (date, datetime)):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, uuid.UUID):
            return str(obj)
        if hasattr(obj, "to_dict"):
            return obj.to_dict()
        return super().default(obj)
