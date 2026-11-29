import base64
import re
import time

import requests

from config.settings import MAILHOG_URL

_OTP_RE = re.compile(r"otp is:\s*(\d{4,8})", re.IGNORECASE)


def get_latest_otp(email: str, timeout: float = 10.0, interval: float = 0.5) -> str:
    """轮询 MailHog,返回最新一封发给 email 的 OTP。

    crAPI 的 OTP 在邮件原文里(Raw.Data 是 base64),不在接口响应里,
    所以需要绕过被测系统直接读 MailHog。
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = requests.get(f"{MAILHOG_URL}/api/v2/messages", timeout=5)
        resp.raise_for_status()

        items = resp.json().get("items", [])
        items.sort(key=lambda m: m.get("Created", ""), reverse=True)  # 最新的在前

        for msg in items:
            headers = msg.get("Content", {}).get("Headers", {})
            if email not in headers.get("To", []):
                continue

            raw_data = msg.get("Raw", {}).get("Data", "") or ""

            # MailHog 不同版本 Raw.Data 可能是明文,也可能是 base64,两种都试
            decoded = ""
            try:
                padded = raw_data + "=" * (-len(raw_data) % 4)
                decoded = base64.b64decode(padded, validate=False).decode(
                    "utf-8", "replace"
                )
            except Exception:
                pass

            candidates = [msg.get("Content", {}).get("Body", ""), raw_data, decoded]
            for text in candidates:
                match = _OTP_RE.search(text)
                if match:
                    return match.group(1)

        time.sleep(interval)

    raise TimeoutError(f"{timeout}s 内没有收到发给 {email} 的 OTP 邮件")
