import pytest
from loguru import logger

from api.client import APIClient
from config.settings import AUTH_EMAIL, AUTH_PASSWORD, CASE_FILE, SHEET_NAME
from utils.case_parser import build_request, render_case
from utils.excel_utils import read_cases


@pytest.fixture(scope="session")
def context():
    """跨用例变量池,由 jsonExData 提取,例如 Token、UserId。"""
    return {}


@pytest.fixture(scope="session")
def api_client():
    """不带 token 的客户端,用于登录、注册等公开接口。"""
    return APIClient()


@pytest.fixture(scope="session")
def auth_client(api_client):
    """会话级登录,只登录一次;需要鉴权的用例直接用它,不依赖用例顺序。"""
    resp = api_client.request(
        "POST",
        "/identity/api/auth/login",
        json={"email": AUTH_EMAIL, "password": AUTH_PASSWORD},
    )
    assert resp.status_code == 200, f"登录失败: {resp.status_code} {resp.text}"
    token = resp.json().get("token")
    assert token, f"登录响应没有 token: {resp.text}"
    return APIClient(token=token)


def run_cleanups(actions: list) -> None:
    """倒序执行清理请求;单条失败只记 warning,不影响整轮结果。

    actions 的元素是 (spec, context 快照, client)。
    """
    for spec, ctx, client in reversed(actions):
        try:
            resp = client.request(**build_request(render_case(spec, ctx)))
            logger.info(
                "cleanup: {} {} -> {}",
                spec.get("method"),
                spec.get("path"),
                resp.status_code,
            )
        except Exception as exc:
            logger.warning("cleanup 失败: {} -> {}", spec.get("path"), exc)


@pytest.fixture(scope="session")
def cleanup_actions():
    """用例登记清理动作,会话结束时统一执行。

    Excel 的 cleanup 列写:
    {"method":"DELETE","path":"/workshop/api/shop/orders/{{OrderId}}","need_token":1}
    """
    actions = []
    yield actions
    run_cleanups(actions)


def pytest_generate_tests(metafunc):
    """收集阶段读取 Excel,避免模块导入时就执行 IO。

    marker 列支持逗号分隔的 pytest 标记,用于 CI 分组执行,
    例如 security 组单独跑、不阻断功能用例门禁。
    """
    if "case" in metafunc.fixturenames:
        cases = read_cases(CASE_FILE, SHEET_NAME)
        params = []
        for case in cases:
            marks = [
                getattr(pytest.mark, name.strip())
                for name in str(case.get("marker") or "").split(",")
                if name.strip()
            ]
            params.append(
                pytest.param(
                    case,
                    marks=marks,
                    id=f'{case.get("id")}-{case.get("title")}',
                )
            )
        metafunc.parametrize("case", params)
