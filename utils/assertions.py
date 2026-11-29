import jsonpath
from jsonschema import validate


def assert_response(resp, case: dict) -> None:
    expected_status = case.get("status_code")
    expected_status = int(expected_status) if expected_status not in (None, "") else 200
    assert resp.status_code == expected_status, (
        f"状态码不符: 期望 {expected_status}, 实际 {resp.status_code}, "
        f"响应 {resp.text[:300]}"
    )

    check = case.get("check")
    if check:
        values = jsonpath.jsonpath(resp.json(), check)
        assert values, f"JSONPath 未匹配到值: {check}, 响应 {resp.text[:300]}"

        expected = case.get("expected")
        if expected not in (None, ""):
            mode = str(case.get("assert_mode") or "equal").lower()
            actual = values[0]
            if mode == "contains":
                assert str(expected) in str(actual), f"期望包含 {expected}, 实际 {actual}"
            elif mode == "in":
                allowed = expected if isinstance(expected, (list, tuple)) else [expected]
                assert actual in allowed, f"期望 {actual} 在 {allowed} 中"
            else:
                assert actual == expected, f"期望 {expected}, 实际 {actual}"

    schema = case.get("schema")
    if schema not in (None, ""):
        if isinstance(schema, str) and schema.strip().startswith("{"):
            import json
            schema_obj = json.loads(schema)
        else:
            import json
            with open(schema, "r", encoding="utf-8") as f:
                schema_obj = json.load(f)
        validate(instance=resp.json(), schema=schema_obj)
