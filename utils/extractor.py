from urllib.parse import parse_qs, urlparse

import jsonpath

from utils.case_parser import parse_struct
from utils.mailhog import get_latest_otp


def _extract_mailhog_otp(uri: str) -> str:
    """解析 mailhog://otp?to=xxx,从 MailHog 取最新 OTP。"""
    email = (parse_qs(urlparse(uri).query).get("to") or [""])[0]
    if not email:
        raise AssertionError(f"mailhog 提取缺少 to 参数: {uri}")
    return get_latest_otp(email)


def extract_vars(case: dict, resp, context: dict) -> None:
    """按 jsonExData 配置提取变量,写入上下文,供后续用例使用。

    例:{"Token": "$..token", "UserId": "$..id"}
    外部依赖:{"Otp": "mailhog://otp?to=test@example.com"}
    """
    expr = case.get("jsonExData")
    if not expr:
        return

    mapping = parse_struct(expr)
    if not isinstance(mapping, dict):
        return

    body = None
    for key, path in mapping.items():
        if str(path).startswith("mailhog://"):
            context[key] = _extract_mailhog_otp(path)
            continue

        if body is None:
            body = resp.json()
        values = jsonpath.jsonpath(body, path)
        if not values:
            raise AssertionError(f"变量提取失败: {key} -> {path}, 响应 {resp.text[:300]}")
        context[key] = values[0]
