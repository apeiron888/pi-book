import pytest
from decimal import Decimal
from src.import_export.importer import CSVImporter, JSONImporter, ImportOrchestrator, ImportResult
from src.import_export.exporter import export_to_csv, export_to_json


class TestCSVImporter:
    def test_parse_csv(self):
        content = "reference,amount,currency\nINV-001,100.50,USD\nINV-002,200.00,EUR\n"
        schema = {"reference": str, "amount": lambda v: int(Decimal(str(v)) * 100), "currency": str.upper}
        importer = CSVImporter(schema)
        rows = importer.parse(content)
        assert len(rows) == 2
        assert rows[0]["reference"] == "INV-001"
        assert rows[0]["amount"] == 10050
        assert rows[0]["currency"] == "USD"

    def test_parse_single_column(self):
        importer = CSVImporter({"col": str})
        rows = importer.parse("col\nvalue\n")
        assert len(rows) == 1
        assert rows[0]["col"] == "value"

    def test_validate_row_missing_field(self):
        importer = CSVImporter({"a": str, "b": str}, required_fields=["a", "b"])
        result = ImportResult()
        assert importer.validate_row({"a": "x"}, 0, result) is False
        assert result.failed == 1


class TestJSONImporter:
    def test_parse_list(self):
        importer = JSONImporter()
        rows = importer.parse('[{"id": "1"}, {"id": "2"}]')
        assert len(rows) == 2
        assert rows[0]["id"] == "1"

    def test_parse_dict(self):
        importer = JSONImporter()
        rows = importer.parse('{"id": "1"}')
        assert len(rows) == 1

    def test_parse_dict_with_items(self):
        importer = JSONImporter()
        rows = importer.parse('{"items": [{"a": 1}, {"a": 2}]}')
        assert len(rows) == 2

    def test_parse_invalid_json(self):
        importer = JSONImporter()
        with pytest.raises(ValueError, match="Invalid JSON"):
            importer.parse("not json")


class TestImportOrchestrator:
    def test_import_csv_with_processor(self):
        calls = []
        def processor(row):
            calls.append(row)
        orch = ImportOrchestrator(processor)
        result = orch.import_csv("ref,amt\nINV-001,100\n", {"ref": str, "amt": int})
        assert result.total == 1
        assert result.imported == 1
        assert len(calls) == 1

    def test_import_csv_with_failure(self):
        def failing_processor(row):
            raise ValueError("bad row")
        orch = ImportOrchestrator(failing_processor)
        result = orch.import_csv("x,y\n1,2\n3,4\n", {"x": int, "y": int})
        assert result.total == 2
        assert result.failed == 2

    def test_import_without_processor(self):
        orch = ImportOrchestrator()
        result = orch.import_csv("a,b\n1,2\n", {"a": int, "b": int})
        assert result.imported == 1


class TestExportToCSV:
    def test_export_csv(self):
        rows = [{"name": "Alice", "age": 30}, {"name": "Bob", "age": 25}]
        csv = export_to_csv(rows)
        assert "Alice" in csv
        assert "Bob" in csv
        assert "name" in csv

    def test_export_csv_empty(self):
        assert export_to_csv([]) == ""

    def test_export_csv_with_fieldnames(self):
        rows = [{"a": 1, "b": 2}]
        csv = export_to_csv(rows, fieldnames=["b", "a"])
        assert csv.index("b") < csv.index("a")


class TestExportToJSON:
    def test_export_json(self):
        result = export_to_json({"key": "value"})
        assert '"key"' in result
        assert '"value"' in result

    def test_export_with_uuid(self):
        import uuid
        data = {"id": uuid.UUID("12345678-1234-5678-1234-567812345678")}
        result = export_to_json(data)
        assert "12345678" in result
