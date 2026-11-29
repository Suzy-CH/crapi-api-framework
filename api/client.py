import allure
import requests
from loguru import logger

from config.settings import BASE_URL, TIMEOUT


class APIClient:
    """统一的 HTTP 客户端:Session 复用、超时、日志、Allure 附件。"""
    #不用所有接口都写一遍上面哪些东西
    """造一个请求小管家，记住基础地址，维持长连接（session），统一放token，请求自动补全地址
    打日志，在allure报告中显示这一步请求"""
    def __init__(self, base_url: str = BASE_URL, token: str | None = None, timeout: int = TIMEOUT):
        self.base_url = base_url.rstrip("/")#删掉尾巴多余的/
        self.timeout = timeout
        self.session = requests.Session()
        self.token = None
        if token:
            self.set_token(token)

    def set_token(self, token: str) -> None:
        self.token = token
        self.session.headers["Authorization"] = f"Bearer {token}"

    def request(self, method: str, url: str, **kwargs):
        if not url.startswith("http"):
            url = f"{self.base_url}{url}"
        kwargs.setdefault("timeout", self.timeout)

        with allure.step(f"{method.upper()} {url}"):
            logger.info("request: {} {} headers={}", method.upper(), url, kwargs.get("headers"))
            logger.info("request body: json={} params={} data={}", kwargs.get("json"), kwargs.get("params"), kwargs.get("data"))

            resp = self.session.request(method, url, **kwargs)

            logger.info("response: {} {} body={}", resp.status_code, url, resp.text[:500])
            allure.attach(
                resp.text,
                name="response body",
                attachment_type=allure.attachment_type.TEXT,
            )
            return resp
