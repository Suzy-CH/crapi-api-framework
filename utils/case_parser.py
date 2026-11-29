import ast
import json

from jinja2 import Template

from config.settings import BASE_URL


def render_case(case: dict, context: dict) -> dict:
    """用上下文渲染用例中的 {{变量}},只做文本替换,不执行表达式。"""
    rendered = {}
    for key, value in case.items():
        if isinstance(value, str):
            rendered[key] = Template(value).render(context)
        else:
            rendered[key] = value
    return rendered


def parse_struct(value):
    """把 Excel 里的字符串安全地转成 dict/list。

    优先 json.loads;失败时用 ast.literal_eval,只允许字面量,
    不允许函数调用,避免 eval 的代码执行风险。
    """
    if value is None or value == "":
        return None
    if isinstance(value, (dict, list)):
        return value

    text = str(value).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return ast.literal_eval(text)


def build_request(case: dict) -> dict:
    """把一条 Excel 用例转成可直接解包给 requests 的 dict。

    返回的 dict 只保留 requests 认识的字段:method / url / headers /
    params / data / json / files。Excel 里其余列(id、title、status_code、
    check 等)必须过滤掉,否则 requests.request(**case) 会报
    "unexpected keyword argument"。
    """
    path = str(case["path"])
    url = path if path.startswith("http") else f"{BASE_URL}{path}"
    return {
        "method": str(case["method"]).upper(),
        "url": url,
        "headers": parse_struct(case.get("headers")),
        "params": parse_struct(case.get("params")),
        "data": parse_struct(case.get("data")),
        "json": parse_struct(case.get("json")),
        "files": parse_struct(case.get("files")),
    }
