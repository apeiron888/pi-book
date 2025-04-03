import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any


class JSONEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if isinstance(obj, (date, datetime)):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)
        if hasattr(obj, "to_dict"):
            return obj.to_dict()
        return super().default(obj)


def export_to_json(data: Any, indent: int = 2) -> str:
    return json.dumps(data, cls=JSONEncoder, indent=indent)


def export_report_to_json(report_data: dict) -> str:
    return export_to_json(report_data)
