# CI/CD 运行指南(GitHub Actions)

> 目标:每次 push / PR 自动完成「起 crAPI → 跑功能用例 → 跑安全用例 → 生成 Allure 报告 → 上传产物」。
> 工作流文件:`.github/workflows/api-tests.yml`
> 本地已验证:功能组 `8 passed`;安全组 `8 failed, 2 passed`;合并报告 `10 passed, 8 failed`。

## 1. 先理解 CI 里和本机有什么不同

| | 本机 | CI(GitHub Actions) |
|---|---|---|
| 运行环境 | Windows + WSL2 + Docker | Ubuntu 虚拟机,原生 Docker |
| 靶场来源 | `D:\AIcoding\crapi` | 在 job 里 clone `OWASP/crAPI` |
| 保活 | `keepalive-wsl.ps1` | 不需要,Linux 不会空闲回收 |
| 报告 | 本地 `allure open` | 生成后上传 artifact,或发布到 Pages |
| 数据 | 跑完留在本地 | job 结束 `docker compose down -v` 重置 |

**关键原则:CI 不依赖你本机的任何路径、WSL 或已启动的容器。**

## 2. 一次性准备

### 2.1 把项目变成 git 仓库并推到 GitHub

当前目录还不是 git 仓库。执行前先确认 `.gitignore` 已存在(本仓库已提供),避免把 `.venv/`、`reports/`、Excel 锁文件提交上去。

```bash
git init
git add .
git commit -m "初始化接口自动化框架"
git branch -M main
git remote add origin git@github.com:<你的账号>/crapi-api-framework.git
git push -u origin main
```

> 按你的规则,`git commit` / `git push` 需要你确认后手动执行,本文档不代跑。

### 2.2 确认 workflow 文件在仓库里

```
.github/workflows/api-tests.yml
```

推到 GitHub 后,仓库的 **Actions** 页会出现 `API Tests`。

## 3. 工作流做了什么

### 3.1 触发方式

```yaml
on:
  push:
  pull_request:
  workflow_dispatch:
  schedule:
    - cron: "0 18 * * *"
```

- push / PR:每次提交都跑
- workflow_dispatch:手动点按钮
- schedule:每天定时跑,防止环境或依赖悄悄变化

### 3.2 启动靶场

```yaml
- name: Checkout crAPI (pinned)
  uses: actions/checkout@v7
  with:
    repository: OWASP/crAPI
    ref: b5fc307f3e5f875809b095b771108ef342a33724
    path: crAPI

- name: Start crAPI + MailHog
  run: |
    cd crAPI/deploy/docker
    LISTEN_IP=0.0.0.0 TLS_ENABLED=false \
      docker compose -f docker-compose.yml --compatibility up -d
```

要点:

- **锁定完整提交 SHA**:`b5fc307f3e5f875809b095b771108ef342a33724`。靶场升级时用例可能需要跟着改,固定版本才能复现。
- `LISTEN_IP=0.0.0.0`:容器端口映射到宿主机,CI 里的 pytest 才能访问 `localhost:8888` 和 `localhost:8025`。
- `TLS_ENABLED=false`:本地 HTTP,不配证书。

### 3.3 等待靶场就绪

```yaml
- name: Wait for crAPI
  run: |
    for i in $(seq 1 60); do
      code=$(curl -s -o /dev/null -w '%{http_code}' \
        -X POST "$CRAPI_BASE_URL/identity/api/auth/login" \
        -H 'Content-Type: application/json' \
        -d "{\"email\":\"$CRAPI_AUTH_EMAIL\",\"password\":\"$CRAPI_AUTH_PASSWORD\"}")
      if [ "$code" = "200" ]; then exit 0; fi
      sleep 5
    done
    docker compose -f crAPI/deploy/docker/docker-compose.yml logs --tail=100
    exit 1
```

**为什么不用 `sleep 30`:** 容器健康检查通过不代表数据库和种子账号已就绪。直接打登录接口,返回 200 才说明可以跑用例。最多等 5 分钟,失败时自动打印容器日志。

### 3.4 分两组执行:功能门禁 + 安全发现

这是 CI 设计里最重要的一点。

```yaml
- name: Functional tests (gate)
  run: pytest -m "not security" -o addopts="--alluredir=reports/allure-functional --clean-alluredir"

- name: Security tests (findings allowed)
  continue-on-error: true
  run: pytest -m security -o addopts="--alluredir=reports/allure-security --clean-alluredir"
```

**为什么要分组:**

- 当前套件有 8 条安全用例是**故意断言失败**的,因为它们验证的是 crAPI 预置漏洞。
- 如果全量跑,流水线永远红,团队会习惯红色,真正的回归就看不出来。
- 所以功能组必须全绿(环境可信、基础用例通过),安全组允许失败,报告照常生成。

**分组怎么实现:**

1. `data/cases.xlsx` 增加 `marker` 列,安全用例填 `security`(id 9–18)。
2. `tests/conftest.py` 的 `pytest_generate_tests` 把 marker 列转成 `pytest.param(..., marks=[pytest.mark.security], ...)`。
3. `pytest.ini` 注册 `security` marker。
4. CI 用 `-m "not security"` 和 `-m security` 分别执行。

**为什么用 `-o addopts=...` 覆盖配置:**

`pytest.ini` 里的 `addopts` 带 `--clean-alluredir`,第二次 pytest 会把第一次的 Allure 结果清空。CI 里两次执行分别写到 `reports/allure-functional` 和 `reports/allure-security`,最后用 Allure CLI 合并。

### 3.5 合并并上传报告

```yaml
- name: Generate Allure report (merge both groups)
  run: |
    mkdir -p reports/allure-functional reports/allure-security
    allure generate reports/allure-functional reports/allure-security \
      -o reports/allure-report --clean

- name: Upload Allure report
  uses: actions/upload-artifact@v7
  with:
    name: allure-report
    path: |
      reports/allure-report
      reports/allure-functional
      reports/allure-security
```

- `allure generate` 支持传多个结果目录,合并成一份报告。
- `if: always()` 保证即使测试失败,报告和日志也会上传。
- artifact 默认保留 14 天,可在 Actions 页面直接下载。

### 3.6 清理

```yaml
- name: Stop crAPI
  if: always()
  run: docker compose -f crAPI/deploy/docker/docker-compose.yml down -v || true
```

`down -v` 会删除数据卷,下一次 job 从干净的种子数据开始。对 crAPI 这种靶场是正确行为;如果换成真实测试环境,不要随意删卷。

## 4. 本地预演(强烈建议先跑一遍)

在提交 CI 前,用和 CI 一样的命令在本地验证:

```bash
# 功能组
.venv\Scripts\python.exe -m pytest -m "not security" \
  -o addopts="--alluredir=reports/allure-functional --clean-alluredir"

# 安全组(失败是预期,用 || true 继续)
.venv\Scripts\python.exe -m pytest -m security \
  -o addopts="--alluredir=reports/allure-security --clean-alluredir" || true

# 合并报告
allure generate reports/allure-functional reports/allure-security \
  -o reports/ci-report --clean
```

当前实测结果:

```
功能组:8 passed, 10 deselected
安全组:8 failed, 2 passed, 8 deselected
合并报告:10 passed, 8 failed, total 18
```

## 5. 环境变量与密钥

工作流里用了四个环境变量:

```yaml
env:
  CRAPI_BASE_URL: http://localhost:8888
  CRAPI_MAILHOG_URL: http://localhost:8025
  CRAPI_AUTH_EMAIL: test@example.com
  CRAPI_AUTH_PASSWORD: Test!123
```

- crAPI 的种子账号是公开的,不是真实密钥,直接写在 workflow 里可以接受。
- 如果以后测的是公司环境,**账号密码必须放 GitHub Secrets**,用 `${{ secrets.XXX }}` 引用,不要写进仓库。
- `config/settings.py` 已经支持环境变量覆盖,所以 CI 不需要改代码。

## 6. CD:把测试报告发布到 GitHub Pages

先明确这个项目的 CD 指什么:

| 说法 | 是否适用 |
|---|---|
| 每次 main 分支测试通过后,自动发布最新 Allure 报告,随时在线可看 | ✅ 已实现 |
| 自动合并代码、自动上线 crAPI | ❌ 不属于测试项目的 CD |
| 把测试框架打成镜像推到镜像仓库 | ⏳ 可选,见 6.3 |

工作流里已经加了 `pages` job:

```yaml
  pages:
    needs: test
    if: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'
    runs-on: ubuntu-latest
    permissions:
      pages: write
      id-token: write
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/download-artifact@v8
        with:
          name: allure-report
          path: report
      - uses: actions/configure-pages@v6
      - uses: actions/upload-pages-artifact@v5
        with:
          path: report/allure-report
      - id: deployment
        uses: actions/deploy-pages@v5
```

### 6.1 行为说明

- `needs: test`:功能组失败时直接跳过,不发布过期报告
- `if: github.ref == 'refs/heads/main'`:PR 只跑测试,不部署
- 安全组失败**不会**阻止发布:因为 `continue-on-error`,test job 仍是成功;报告里会包含 8 条漏洞
- 发布地址:`https://<用户名>.github.io/<仓库名>/`

### 6.2 一次性配置

1. 仓库 **Settings → Pages**
2. **Source** 选 **GitHub Actions**
3. 推一次 main 分支,等 `pages` job 变绿

注意:私有仓库使用 GitHub Pages 需要 GitHub Pro/Team/Enterprise;公开仓库免费。

### 6.3 更进一步的 CD(可选)

如果想把测试框架本身交付出去,可以增加一个 `package` job:

```yaml
- name: Login to GHCR
  uses: docker/login-action@v3
  with:
    registry: ghcr.io
    username: ${{ github.actor }}
    password: ${{ secrets.GITHUB_TOKEN }}
```

再用 `docker/build-push-action` 构建并推送测试镜像。镜像里只包含框架和依赖,运行时仍然需要目标环境(crAPI),所以它是"测试执行器交付",不是"被测系统部署"。

## 7. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 启动后 502 | identity 还没就绪 | 用登录接口轮询,不要只等 web 端口 |
| 登录 401 / 404 | 数据库没初始化完或种子账号不对 | 看 identity 日志,确认等待逻辑 |
| 拉镜像很慢 | Docker Hub 网络或限流 | 用自建 runner、镜像加速,或登录 Docker Hub 提高限额 |
| 报告是空的 | 第二次 pytest 清空了结果目录 | 用 `-o addopts` 分开目录,最后合并 |
| 安全组一直红 | 靶场漏洞本来就存在 | `continue-on-error`;修复漏洞后同步改用例期望 |
| CI 里 Excel 读不到 | 文件没提交或路径不对 | 确认 `data/cases.xlsx` 在仓库里,配置用相对根目录 |
| 忘记密码用例失败 | MailHog 未启动或邮件延迟 | identity 依赖 mailhog,先确认容器 healthy;提取器有 10 秒轮询 |
| Security 步骤显示红色 `exit code 1`,但 job 是绿色 | 安全组是预期失败,`continue-on-error: true` | 正常现象;去 Allure 报告里看 8 条失败,不是流水线坏了 |
| Annotations 提示 `Node.js 20 is deprecated` | action 主版本过旧,被强制跑在 Node 24 | 升级到 `checkout@v7`、`setup-python@v7`、`upload-artifact@v7`、`setup-java@v6` |
| `setup-java@v4 is deprecated` | 旧主版本 | 改为 `actions/setup-java@v6` |

## 8. 其他 CI 平台怎么迁移

| 平台 | 做法 |
|---|---|
| GitLab CI | 用 `docker:dind` 或 shell runner;stages 里起 compose、跑 pytest、`artifacts: paths: [reports/allure-report]` |
| Jenkins | Docker Pipeline 起 crAPI;sh 步骤跑 pytest;Allure Jenkins Plugin 发布 `reports/allure-results` |
| 自建 runner | 最适合 crAPI 这种重依赖靶场:镜像和容器可以复用,启动从几分钟降到几十秒 |

核心步骤在任何平台都一样:**起环境 → 等就绪 → 分组执行 → 合并报告 → 上传产物 → 清理**。

## 9. 进阶优化

1. **自建 runner**:缓存 Docker 镜像,避免每次拉全量。
2. **测试分片**:用例多了用 `pytest-xdist -n auto`;注意共享账号和数据竞争。
3. **失败通知**:加企业微信/钉钉/Slack webhook,只对功能组失败告警。
4. **保留现场**:失败时 `docker compose logs > crAPI.log` 一并上传 artifact。
5. **质量门禁**:功能组失败阻断合并;安全组生成趋势报告,不阻断。

## 10. 检查清单

- [ ] `.gitignore` 排除了 `.venv/`、`reports/`、`data/~$*`
- [ ] `.github/workflows/api-tests.yml` 已提交
- [ ] `data/cases.xlsx` 有 `marker` 列,安全用例标记为 `security`
- [ ] `pytest.ini` 注册了 `security` marker
- [ ] 本地 `pytest -m "not security"` 全绿
- [ ] 本地 `pytest -m security` 失败但能生成报告
- [ ] 推送后 Actions 首次运行成功(安全组显示黄色警告是预期)
- [ ] artifact 里能下载到 `allure-report`
