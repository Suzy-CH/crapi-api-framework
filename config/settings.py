import os
from pathlib import Path
#当前文件__file__，.resolve()：的绝对路径，.parent是上一级目录，.parent上一级目录
ROOT = Path(__file__).resolve().parent.parent
#看基础环境里面有没有，没有BASE_URL的值就是http://localhost:8888
BASE_URL = os.getenv("CRAPI_BASE_URL", "http://localhost:8888")
TIMEOUT = int(os.getenv("CRAPI_TIMEOUT", "10"))
#path（...）是包装路径的对象，这个是用例文件的路径
CASE_FILE = Path(os.getenv("CRAPI_CASE_FILE", str(ROOT / "data" / "cases.xlsx")))
SHEET_NAME = os.getenv("CRAPI_SHEET", "cases")

AUTH_EMAIL = os.getenv("CRAPI_AUTH_EMAIL", "test@example.com")
AUTH_PASSWORD = os.getenv("CRAPI_AUTH_PASSWORD", "Test!123")

MAILHOG_URL = os.getenv("CRAPI_MAILHOG_URL", "http://localhost:8025")
#/是path独有的拼接符号
REPORT_DIR = ROOT / "reports"
ALLURE_DIR = REPORT_DIR / "allure-results"
