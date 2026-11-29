import allure

from utils.assertions import assert_response
from utils.case_parser import build_request, parse_struct, render_case
from utils.extractor import extract_vars


def test_case(case, api_client, auth_client, context, cleanup_actions):
    """执行 Excel 中的一条用例。

    need_token 为真时使用会话级 auth_client,否则使用 api_client。
    """
    allure.dynamic.feature(case["feature"])
    allure.dynamic.story(case["story"])
    allure.dynamic.title(case["title"])
    case = render_case(case, context)

    need_token = str(case.get("need_token") or "").strip().lower() in {"1", "true", "yes", "y"}
    client = auth_client if need_token else api_client

    request = build_request(case)
    repeat = int(case.get("repeat") or 1)
    resp = None
    for _ in range(repeat):
        resp = client.request(**request)

    try:
        assert_response(resp, case)
        extract_vars(case, resp, context)
    finally:
        # 断言失败也要登记清理,避免造出来的数据泄漏
        spec = parse_struct(case.get("cleanup"))
        if spec:
            cleanup_actions.append((spec, dict(context), client))
