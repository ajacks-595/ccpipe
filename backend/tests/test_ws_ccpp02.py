import json
from ccpipe.ws import _safe_json_loads


def test_ccpp02_pasted_code_with_many_brackets_accepted():
    pasted = ("function f() { return [{a: 1}, {b: [2, 3]}]; }\n" * 30)
    assert pasted.count("{") + pasted.count("[") > 100
    frame = json.dumps({"type": "input", "data": pasted})
    parsed = _safe_json_loads(frame)
    assert parsed["type"] == "input"
    assert parsed["data"] == pasted


def test_ccpp02_deeply_nested_json_rejected():
    payload = "[" * 2000 + "0" + "]" * 2000
    try:
        _safe_json_loads(payload)
        assert False, "expected ValueError for deeply nested JSON"
    except ValueError as exc:
        assert "nested" in str(exc).lower() or "not a json object" in str(exc).lower()
