# 框架改造说明与使用指南

> 记录 2026-11-28 ~ 11-29 这轮改造:为什么改、改成什么、达到什么效果。
> 涉及文件:`api/client.py`、`utils/case_parser.py`、`tests/conftest.py`、`tests/test_case_runner.py`、`data/cases.xlsx`。

## 0. 一句话总结

**让用例数据、环境夹具、请求执行三层各归其位:Excel 只描述"测什么",fixture 负责"怎么连上环境",APIClient 负责"怎么发、怎么记、怎么清"。**

判断标准只有一个:**新增一条普通接口用例,只需要在 Excel 加一行,不改 Python 代码。**

---

## 1. 改造前的问题

这轮改造前,框架能跑,但有三个具体问题:

1. **Client 里有四个没人用的动词方法**。`get/post/put/delete` 只是 `request()` 的语法糖,而数据驱动场景里 method 来自 Excel,不需要在代码里再写一遍。
2. **鉴权数据放错了层**。Excel 的 `headers` 列手动写 `{"Authonrization":"Bearer {{Token}}"}`(还真拼错了),token 靠用例 1 提取到 context、后续用例按执行顺序读取。
3. **写操作没有清理**。注册、下单每跑一次就多一条数据,跑多次会因同名邮箱冲突失败。

---

## 2. 变更总览

| # | 变更 | 之前 | 之后 | 目的 |
|---|---|---|---|---|
| 1 | 精简 APIClient | `request()` + `get/post/put/delete` | 只有 `request(method, url, **kwargs)` | 去掉没有调用方的死代码,入口唯一 |
| 2 | 请求参数统一为 dict | `build_request_args()` 返回 `(method, path, kwargs)` | `build_request()` 返回一个 dict,`client.request(**dict)` | 和教学版框架的 `requests.request(**data_list)` 形状一致,runner 只剩一行 |
| 3 | 鉴权回归 fixture | Excel 每行手写 token 头 | `need_token=1` + `auth_client` 会话级登录 | 环境配置不复制进用例数据,消除顺序依赖 |
| 4 | Allure 分层 | 只有请求 step | Excel 的 feature/story/title → `allure.dynamic` | 报告按业务模块分类 |
| 5 | 数据清理 | 无 | Excel `cleanup` 列 + 会话结束倒序执行 | 写操作的测试数据可回收 |

---

## 3. 逐项说明

### 3.1 为什么删掉 `get/post/put/delete`

**问题:** 在数据驱动框架里,method 是 Excel 的一列,是**数据**;`client.get(...)` 这种写法是给代码驱动的用例用的语法糖。项目里唯一一次调用(`conftest.py` 登录)也可以直接写 `request("POST", ...)`。留着只会出现两种风格并存。

**决策:** 只保留 `request(method, url, **kwargs)`,删掉四个包装。

**为什么不是直接 `requests.request`,而是保留 `client.request`:**

| 能力 | 直接 `requests.request` | `client.request` |
|---|---|---|
| 连接复用 / cookie | 每次新建连接 | `requests.Session` 复用 |
| token | 每条用例自己拼 header | 登录后写进 session,自动带 |
| base_url | 每条用例自己拼 | 自动补全 |
| timeout | 漏写就挂死 | 统一默认值 |
| 日志 + Allure 附件 | 每条用例重复写 | 收口在一处 |

这层不是"多余的封装",它是**横切关注点的收口**;被删掉的是它上面的语法糖。

**效果:** `api/client.py` 从 51 行降到 43 行,请求入口只剩一个。

### 3.2 为什么把请求参数统一成一个 dict

**问题:** 旧版 `build_request_args()` 返回 `(method, path, kwargs)`,runner 要拆开再传:

```python
method, path, kwargs = build_request_args(case)
resp = client.request(method, path, **kwargs)
```

**为什么不能直接 `client.request(**case)`:** Excel 一行有 20 列(`id`、`title`、`status_code`、`check`、`expected`、`jsonExData`、`is_true`、`cleanup`...),而 requests 只认识 7 个:

```
method / url / headers / params / data / json / files
```

直接解包会报 `TypeError: request() got an unexpected keyword argument 'id'`。所以**"过滤成白名单"这一步是省不掉的**,教学版框架里的 `analyse_case()` 干的就是这件事。

**决策:** `build_request(case)` 返回一个只含 7 个键的 dict,调用端变成:

```python
# tests/test_case_runner.py:22
resp = client.request(**build_request(case))
```

**效果:** 和教学版 `requests.request(**data_list)` 的写法对齐;以后加请求字段,只改 `build_request` 一处。

### 3.3 为什么鉴权从 Excel 回到 fixture

**问题案例(真实发生过):**

用例 3/4 的 `headers` 列写的是:

```json
{"Authonrization":"Bearer {{Token}}"}
```

1. `Authorization` 拼错了,这个头服务器根本不认;
2. 测试仍然 200,因为 `auth_client` 在 session 层注入了正确的头 —— **Excel 那列是摆设,测试通过是兜底兜住的**;
3. `{{Token}}` 来自用例 1 的 `jsonExData`,单跑用例 3 时 context 为空,渲染成 `Bearer `,一旦拼写改对就会 401。

**根因:** 把"环境夹具数据"复制进了"用例数据"。两者的边界应该是:

| 属于用例数据 → Excel | 属于环境夹具 → fixture |
|---|---|
| method、path | base_url |
| 请求参数、请求体 | 登录账号、密码 |
| 期望状态码、断言值 | token 的获取与刷新 |
| `need_token`(要不要鉴权) | 怎么鉴权(Bearer / Cookie / API Key) |

**决策:**

- Excel 的 `headers` 列不再写 token;
- `need_token=1` 仍然由数据控制(数据决定行为);
- token 由 `auth_client` 在会话开始登录一次,写进 session headers。

**效果:**

- 单跑用例 3 可以通过,顺序依赖消除;
- 拼写错误不再被兜底掩盖;
- 换账号只改 `config/settings.py` 或环境变量,不动 Excel。

### 3.4 为什么加 Allure 分层

**问题:** 报告里 4 条用例平铺,看不出业务归属。

**决策:** `test_case_runner.py:14-16` 把 Excel 的三列映射成 Allure 动态标签:

```python
allure.dynamic.feature(case["feature"])
allure.dynamic.story(case["story"])
allure.dynamic.title(case["title"])
```

**效果:** 报告的 Behaviors 页按 `feature → story → 用例` 展示:

```
登录管理
├── 登录成功
└── 登录失败
用户功能
└── 用户信息
    ├── 获取当前用户信息
    └── 获取当前用户车辆
```

**踩过的坑:** Allure 的报告是"结果文件 → 聚合生成 HTML"两步。标签代码加得晚于上一次 `allure generate`,就会出现**结果文件里有 feature 标签、HTML 报告里没有**。改完标签后必须重新生成,或者直接用 `allure serve reports/allure-results`(先聚合再启动)。

### 3.5 为什么加 teardown

**问题:** 写接口(注册、下单、评论)每跑一次就留下数据;没有清理会导致环境膨胀、同名数据冲突。

**决策:** Excel 增加 `cleanup` 列,值是"一条清理请求"的 JSON:

```json
{"method":"DELETE","path":"/workshop/api/shop/orders/{{OrderId}}","need_token":1}
```

执行流程:

```
runner 在 try/finally 里登记 (spec, context 快照, client)
        ↓ 会话结束
run_cleanups 倒序执行
        ↓
渲染 {{OrderId}} → build_request → client.request(自动带 token)
        ↓
成功记 INFO;失败只记 WARNING,不阻断其他清理
```

**四个设计选择及原因:**

| 选择 | 原因 |
|---|---|
| 会话结束时执行,不是每条用例后 | 链式用例(下单 → 查订单)需要数据在会话内存在 |
| 倒序执行 | 后创建的资源先删除,符合依赖关系 |
| `try/finally` 里登记 | 断言失败时资源可能已经创建,同样要清理 |
| 清理失败只 warning | teardown 不应该把整轮测试结果搞红 |

**效果:** 单独模拟验证过清理调用:

```
cleanup: GET / -> 200
```

4 条现有用例没有写操作,`cleanup` 列留空,全量仍然 `4 passed`。

**边界:**

1. 只在 pytest 会话正常结束时执行;进程被强杀不触发。
2. 只支持"调接口清理";被测系统没有删除接口时,只能数据库处理或重置环境。

**crAPI 上真正可用的清理场景:** 忘记密码流程会把种子账号 `test@example.com` 的密码改掉,会话结束时由 Excel 里那条用例的 `cleanup` 列调用 `POST /identity/api/auth/reset-test-users` 恢复初始密码。这是目前这个靶场上唯一能真正触发 teardown 的场景。

### 3.6 跨系统流程怎么进 Excel(方案 A:`mailhog://` 提取器)

**流程:**

```
POST /identity/api/auth/forget-password   {"email"}                 → OTP 发到邮箱
从 MailHog 读邮件取 OTP                    (不是被测系统的接口)
POST /identity/api/auth/v2/check-otp       {"email","otp","password"} → 校验并改密
POST /identity/api/auth/login              {"email","password"}       → 新密码登录验证
```

**默认卡点:** OTP 在邮件正文里,不在接口响应里;`jsonExData` 原本只读被测系统的 HTTP 响应,读不到 MailHog,而且 OTP 每次随机,Excel 里写不死。

**决策:** 给 `jsonExData` 增加一种外部提取协议,遇到 `mailhog://` 前缀就调用 MailHog 辅助函数,其余写法和 JSONPath 完全一致。

```
{"Otp": "mailhog://otp?to=test@example.com"}
```

**实现:**

- `utils/mailhog.py:get_latest_otp(email)` — 轮询 `http://localhost:8025/api/v2/messages`,按收件人过滤、按时间倒序,从邮件原文里正则提取 `otp is: (\d{4,8})`。兼容 MailHog 把 `Raw.Data` 存成明文或 base64 两种情况。
- `utils/extractor.py` — 遍历 `jsonExData` 时,`mailhog://` 走 `get_latest_otp`,其他仍走 `jsonpath.jsonpath`;响应不是 JSON 的用例也能正常使用外部提取。
- Excel 增加 4 行:发送验证码(提取 `Otp`)→ 校验 OTP 并改密(引用 `{{Otp}}`,cleanup 恢复密码)→ 新密码登录成功 → 旧密码登录 401。

**效果:** 全量 `8 passed`,清理日志:

```
cleanup: POST /identity/api/auth/reset-test-users -> 200
```

**代价与约束:**

1. **必须按顺序执行**。第 2 行依赖第 1 行提取的 `{{Otp}}`,单跑第 2 行会因为 `Otp` 为空失败。
2. **密码恢复在会话结束**。如果改密之后还有用例第一次创建 `auth_client`,会用已失效的旧密码登录失败;所以这 4 行放在 Excel 最后。
3. **框架硬依赖 MailHog**。换环境时 `mailhog://` 不可用,需要用其他提取器或退回代码用例。

**安全用例的设计原则:** 断言"应该怎样",而不是"现在怎样"。例如未授权读订单,期望是 `401`,不是把当前的 `200` 写成期望值——否则漏洞永远测不出来。这类用例在 crAPI 上会保持红色,红色就代表漏洞清单。

### 3.7 为什么加 `repeat` 列(频率限制测试)

**问题:** 暴力破解、频率限制类漏洞需要**连续发 N 次请求**才能验证,而一条 Excel 用例默认只发一次。

**决策:** Excel 增加 `repeat` 列,N 次重复同一个请求,断言只用**最后一次**响应。

```python
request = build_request(case)
for _ in range(int(case.get("repeat") or 1)):
    resp = client.request(**request)
```

`repeat` 不在 `build_request` 的白名单里,不会被传给 requests。

**效果:** 用例 18 连续 11 次向旧版 `v2/check-otp` 提交错误 OTP,最后一次仍是 `500`,期望 `429`,用例失败。源码里 `v3/check-otp` 有 10 次锁定逻辑,说明修复只加在新版本,旧接口仍可无限尝试(improper assets management)。

**边界:** `repeat` 只适合无副作用的探测;N 越大套件越慢,建议控制在 20 次以内。

### 3.8 为什么加 `marker` 列(CI 分组)

**问题:** 8 条安全用例是故意失败的(断言安全要求),全量跑 CI 永远是红色,团队会习惯红色,真正的回归反而看不出来。

**决策:** Excel 增加 `marker` 列,`pytest_generate_tests` 把它转成 `pytest.param(..., marks=[...])`;CI 分两组执行:

- 功能组:`pytest -m "not security"` → 8 passed,必须全绿,作为门禁
- 安全组:`pytest -m security` → 2 passed / 8 failed,`continue-on-error`,报告照常生成

**效果:** 功能门禁和漏洞发现分开,流水线不会因为已知漏洞长期变红;合并后的 Allure 报告仍是 18 条,`10 passed / 8 failed`。

**边界:** marker 名必须在 `pytest.ini` 注册;安全组不阻断流水线,不等于忽略漏洞,失败清单要有人跟进。

---

## 4. 现在一条用例的执行链

```
Excel 一行
  → pytest_generate_tests 收集、参数化成 case
  → test_case(case)
  → render_case(case, context)           # 替换 {{变量}}
  → need_token 判断 → 选 api_client / auth_client
  → build_request(case)                  # 20 列 → requests 的 7 个字段
  → client.request(**dict)               # session / token / 超时 / 日志 / Allure 附件
  → assert_response(resp, case)          # 状态码 + JSONPath + schema
  → extract_vars(case, resp, context)    # jsonExData → context
  → finally: 登记 cleanup(如果有)
  → 会话结束:run_cleanups 倒序执行
```

## 5. 效果汇总(可验证)

| 效果 | 验证方式 | 结果 |
|---|---|---|
| 用例全部通过 | `pytest` | `8 passed in 8.11s` |
| 鉴权不依赖用例顺序 | `pytest -k "3-"` 单跑用例 3 | `1 passed, 7 deselected` |
| 跨系统流程可自动化 | `pytest -k "忘记密码"` | `4 passed`,OTP 从 MailHog 自动获取 |
| 密码被改后可恢复 | 会话结束的 `cleanup` 列 | `cleanup: POST ... -> 200`,旧密码重新可登录 |
| 安全漏洞可被用例暴露 | `pytest` | `10 passed, 8 failed`(8 条失败即 8 个漏洞) |
| 报告按业务分层 | Behaviors 页 | `登录管理` / `用户功能` 两级 |
| 清理动作可执行 | 模拟 `run_cleanups` | `cleanup: GET / -> 200` |
| 新增用例不改代码 | 在 Excel 加一行、`is_true=1` | 自动被收集执行 |

## 6. 已知边界

| 场景 | 现状 | 需要做什么 |
|---|---|---|
| 文件上传 | `files` 列只能传字符串,requests 会把它当文件内容 | 改 `build_request`,字符串按路径 `open(..., "rb")` |
| 动态唯一数据 | Jinja 只能替换 context 变量,不能生成随机值/时间戳 | 加生成函数,或手工换数据 |
| 一条用例多个业务断言 | 只有一对 `check`/`expected` | 拆多行,或用 `schema` 校验结构 |
| 用例间依赖 | `jsonExData` + `{{变量}}` 隐式依赖执行顺序 | 显式依赖标记,或用例自带造数 |
| 数据清理 | 仅支持接口清理,进程强杀不触发 | 无删除接口时回数据库或重置环境 |
| 依赖邮件验证码的流程 | 已支持 `mailhog://` 提取器(见 3.6) | 短信、其他第三方渠道仍需扩展提取器 |

## 7. 写用例速查

**必填列:** `id`、`feature`、`story`、`title`、`method`、`path`、`is_true`

**按需列:** `need_token`、`headers`、`params`、`data`、`json`、`files`、`status_code`(默认 200)、`check`、`expected`、`assert_mode`(equal/contains/in)、`schema`、`jsonExData`、`cleanup`、`repeat`、`marker`

**约定:**

- 鉴权用例:`need_token=1`,**`headers` 留空**,token 由 `auth_client` 负责。
- 写操作用例:在 `cleanup` 列写清理请求,变量用 `{{jsonExData 提取的键}}`。
- 需要从邮件取验证码:`jsonExData` 写 `{"Otp":"mailhog://otp?to=test@example.com"}`(见 3.6)。
- `feature`/`story`/`title` 不要空,runner 直接取值,空着会影响报告。

**命令:**

```bash
.venv\Scripts\python.exe -m pytest
allure generate reports/allure-results -o reports/allure-report --clean
allure open reports/allure-report
```

## 8. 与教学版框架的对应关系

| 教学版(`learn/learn_test`) | 当前框架 | 差异 |
|---|---|---|
| `read_excel()` | `utils/excel_utils.read_cases()` | 增加 `is_true` 容错 |
| `eval(Template(str(case)).render(all))` | `render_case()` | 去掉 `eval`,只做文本替换 |
| `analyse_case()` → `data_list` | `build_request()` → dict | 用 `json.loads`/`ast.literal_eval` 替代 `eval` |
| `requests.request(**data_list)` | `client.request(**dict)` | 增加 Session、token、日志、Allure 附件 |
| `http_assert()` | `assert_response()` | 增加 schema、3 种断言模式 |
| `json_read()` | `extract_vars()` | 提取失败给出明确报错 |
| 无 | `cleanup_actions` + `run_cleanups()` | 新增数据清理 |
| 无 | `allure.dynamic.feature/story/title` | 新增报告分层 |

教学版的目标是讲清「Excel → dict → requests.request」这条链;当前框架保留这条链,并把 `eval`、鉴权、报告、清理这些工程问题补上。

## 9. 备份与变更留痕

- 清空 headers 前:`%TEMP%\crapi-cases-backup-20261128.xlsx`
- 加 cleanup 列前:`%TEMP%\crapi-cases-before-cleanup-col.xlsx`
- 加忘记密码用例前:`%TEMP%\crapi-cases-before-forgot-rows.xlsx`
- 加安全用例前:`%TEMP%\crapi-cases-before-security-rows.xlsx`、`%TEMP%\crapi-cases-before-security-rows-2.xlsx`

## 10. 安全用例清单(2026-11-29)

设计原则:**断言「应该怎样」,不是「现在怎样」**。失败即漏洞,报告里红色就是漏洞清单。

| id | 用例 | 类型 | 期望 | 实际 | 影响 |
|---|---|---|---|---|---|
| 9 | 未授权访问订单列表 | 对照组 | 401 | 401 ✅ | 鉴权正常 |
| 10 | 未授权读取他人订单 | BOLA | 401 | 200 | 泄露 `adam007@example.com` 邮箱、手机号 |
| 11 | 越权读取他人维修报告 | BOLA | 403 | 200 | 泄露管理员邮箱、手机号、VIN、问题描述 |
| 12 | 普通用户调用管理员删除接口 | BFLA | 403 | 404 | 源码 `deleteAdminProfileVideo` 无管理员校验,失败只是因为视频不存在 |
| 13 | 未授权访问 dashboard | 认证缺陷 | 401 | 404 | 返回 `Given Email is not registered!`,状态码和错误语义都不对 |
| 14 | 忘记密码对未注册邮箱返回 404 | 用户枚举 | 200 | 404 | 可判断邮箱是否注册 |
| 15 | 登录对未注册邮箱返回不同文案 | 用户枚举 | 401 + `Invalid Credentials` | 401 + `Given Email is not registered!` | 可判断邮箱是否注册 |
| 16 | 普通用户让服务器访问内网 | SSRF | 403 | 200 | `contact_mechanic` 可访问内网 MailHog,读取全部邮件(含 OTP) |
| 18 | 旧版 OTP 校验无尝试次数限制 | 认证缺陷 | 429 | 500 | `v2/check-otp` 连续 11 次错误不锁定;`v3` 有锁定,但旧接口仍可绕过 |

**尚未覆盖:**

| 漏洞方向 | 原因 |
|---|---|
| 车辆位置 BOLA | 需要另一个用户的车辆 UUID,接口不直接暴露 |
| 注册/下单类 mass assignment | 会创建数据,crAPI 没有删除接口,需重置环境 |
| 视频参数命令注入 | 需要先上传文件,当前框架不支持文件上传 |
