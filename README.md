# crAPI 接口自动化框架

基于 Pytest + Requests + Allure + Jinja2 的 Excel 数据驱动接口测试框架。

被测系统:本地 OWASP crAPI(`http://localhost:8888`)。

## 目录结构

```
crapi-api-framework/
├── .github/
│   └── workflows/api-tests.yml # CI:起靶场→功能门禁→安全发现→报告
├── api/
│   └── client.py          # APIClient:Session、超时、日志、Allure 附件
├── config/
│   └── settings.py        # Base_URL、超时、账号、文件路径(支持环境变量)
├── utils/
│   ├── excel_utils.py     # 读取 Excel 用例
│   ├── case_parser.py     # 渲染变量、安全解析 JSON、组装请求参数
│   ├── assertions.py      # 状态码 + JSONPath + JSON Schema 断言
│   ├── extractor.py       # JSONPath 提取响应变量
│   └── mailhog.py         # 从 MailHog 邮件中读取 OTP(跨系统流程用)
├── tests/
│   ├── conftest.py        # api_client / auth_client / context / cleanup
│   └── test_case_runner.py # Excel 数据驱动执行器
├── data/
│   └── cases.xlsx         # 用例(Sheet1=cases,Sheet2=接口清单)
├── docs/
│   ├── framework-guide.md # 框架变更说明与使用指南
│   ├── ci-cd-guide.md     # CI/CD 运行指南
│   └── crAPI框架-项目讲解与面经.md # 项目讲解、简历表达与面经
├── reports/               # Allure 结果与报告
├── pytest.ini
└── requirements.txt
```

## 快速开始

```bash
# 1. 安装依赖(可以用公共基础环境)
.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 确认 crAPI 已启动(忘记密码用例还需要 MailHog: http://localhost:8025)
curl http://localhost:8888/

# 3. 执行
.venv\Scripts\python.exe -m pytest

# 4. 生成并查看 Allure 报告
allure generate reports/allure-results -o reports/allure-report --clean
allure open reports/allure-report
```

## Excel 用例字段

| 字段 | 说明 |
|---|---|
| id | 用例编号 |
| feature / story / title | Allure 报告分层 |
| method | GET / POST / PUT / DELETE |
| path | 接口路径,如 `/identity/api/auth/login` |
| need_token | 是否需要鉴权,填 1/TRUE 即使用登录后的客户端 |
| headers | 请求头,JSON 字符串,可写 `{"Authorization":"Bearer {{Token}}"}` |
| params | query 参数,JSON 字符串 |
| data | form 数据 |
| json | JSON 请求体 |
| files | 文件上传配置 |
| status_code | 期望状态码,不填默认 200 |
| check | JSONPath 断言表达式 |
| expected | 期望值 |
| assert_mode | equal(默认)/ contains / in |
| schema | JSON Schema 文件路径或内联 JSON 字符串 |
| jsonExData | 变量提取,如 `{"Token":"$..token"}`;也支持外部提取 `{"Otp":"mailhog://otp?to=test@example.com"}` |
| is_true | 是否启用 |
| cleanup | 会话结束时执行的清理请求,如 `{"method":"DELETE","path":".../{{OrderId}}","need_token":1}` |
| repeat | 同一请求重复次数,用于频率限制/暴力破解测试,断言只看最后一次响应 |
| marker | pytest 标记,逗号分隔;CI 用 `-m` 分组执行,如 `security` |

## 相比旧框架的改进

1. **去掉 `eval`**:用 `json.loads` + `ast.literal_eval`,只允许字面量,避免代码执行风险。
2. **去掉用例顺序依赖**:`auth_client` fixture 在会话开始统一登录,需要鉴权的用例不依赖登录用例先执行。
3. **断言增强**:支持状态码、JSONPath、`equal/contains/in` 三种比较方式、JSON Schema 校验。
4. **路径基于文件位置**:`config/settings.py` 用 `Path(__file__).parent`,不依赖当前工作目录。
5. **请求日志与 Allure**:统一记录请求方法、URL、请求体、响应状态码和响应体。
6. **变量提取失败明确报错**:JSONPath 取不到值时直接抛出带响应的断言错误,不再 IndexError。
7. **配置支持环境变量**:`CRAPI_BASE_URL`、`CRAPI_AUTH_EMAIL` 等可覆盖,便于切换环境。

## 已知待办

- 并发执行:pytest-xdist
- 失败重试:已安装 pytest-rerunfailures,可在命令行加 `--reruns 2`
- 数据库校验:pymysql 已就绪,可在断言层扩展
