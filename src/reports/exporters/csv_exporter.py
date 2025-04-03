import csv
import io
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
        clean_row = {}
        for key in fieldnames:
            value = row.get(key, "")
            if isinstance(value, (int, float)):
                clean_row[key] = value
            else:
                clean_row[key] = str(value) if value is not None else ""
        writer.writerow(clean_row)

    return output.getvalue()


def export_report_to_csv(report_data: dict, rows_key: str = "rows") -> str:
    rows = report_data.get(rows_key, [])
    if not rows:
        return ""
    metadata_rows = []
    for key, value in report_data.items():
        if key != rows_key:
            metadata_rows.append({key: value})
    csv_content = export_to_csv(rows)
    return csv_content
