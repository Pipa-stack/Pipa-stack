from app.extractors.reports import parse_report_content


def test_parse_tsv_report() -> None:
    content = "order-id\ttracking\n1\tTRK1\n2\tTRK2\n"
    rows = parse_report_content(content)
    assert len(rows) == 2
    assert rows[0]["order-id"] == "1"


def test_parse_json_lines_report() -> None:
    content = '{"a":1}\n{"a":2}\n'
    rows = parse_report_content(content)
    assert rows == [{"a": 1}, {"a": 2}]
