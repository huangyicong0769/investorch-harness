# InvestOrch Harness

[English](README.md)

InvestOrch Harness 0.1.0 是 InvestOrch Core 0.4.x 的实验性客户端，保留 Web、Textual TUI、普通控制台、Agent 运行时、Session 历史、审批和六个内置 Skill。Core 管理组合账本、业务配置和回测产物，两个包共用同一份本地实例。

**从 0.3.3 升级时，请先停止所有写入，在私有副本完成[升级演练](docs/Upgrade.zh-CN.md)。** 旧实例需要显式接管。原 `investorch` 命令现在显示 Core 帮助，客户端改用 `investorch-agent`。

## 试用候选包

支持 macOS、Linux 和 Python 3.12–3.14，环境由 [uv](https://docs.astral.sh/uv/) 管理。Shell 工具目前只支持 macOS。使用已构建的 wheel 无需安装 Node。

在空目录放入两个已审核的 wheel，对照构建记录核验 SHA-256。以下命令创建独立解释器和临时 HOME。

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python \
  ./investorch-0.4.0-py3-none-any.whl \
  ./investorch_harness-0.1.0-py3-none-any.whl
export HOME="$(mktemp -d)"
.venv/bin/investorch-agent web --port 1334
```

打开[本地设置向导](http://127.0.0.1:1334/setup)。Web 仅监听本机回环地址。可以配置兼容 Responses 的 API 连接或符合条件的 ChatGPT 授权，并为所需角色选择模型。可选的连接测试会发送真实请求。调用模型或 MCP 服务时，相关内容会发送给相应服务。

同一环境中，`investorch-agent` 启动 TUI，`investorch-agent --plain` 启动普通控制台。`investorch-agent doctor` 离线检查完整实例，`investorch doctor` 仅检查 Core。

## 选择 Core 实例

将 `DIR` 设为包含 `core.toml` 的实例根目录的**绝对路径**，客户端会沿用其中配置的工作区和状态目录。命令开头或相应子命令后可以指定一次 `--root`。请使用真实目录，避免符号链接。省略 `--root DIR` 时使用 `~/.investorch`。单独执行诊断不会绑定客户端。

```bash
investorch-agent doctor --root "$DIR" --json
investorch-agent web --root "$DIR" --port 1334
```

关闭 Web 后，可用 `investorch-agent --root "$DIR"` 启动 TUI，或用 `investorch-agent --plain --root "$DIR"` 启动普通控制台。更新内置项前请先关闭客户端，再运行 `investorch-agent --update --root "$DIR"`。完整离线升级检查使用 `investorch-agent upgrade check --root "$DIR" --json`。

## 正式发版后安装

待 Core 和 Harness 发布后，各自安装为独立工具。单独安装 Harness 时，其私有环境中的 Core 命令不会自动出现在当前 Shell 的搜索路径。

```bash
uv tool install --python 3.12 'investorch==0.4.0'
uv tool install --python 3.12 ./investorch_harness-0.1.0-py3-none-any.whl
investorch-agent web
```

Harness 首版按独立 GitHub Release 准备。通过 `uv tool uninstall investorch-harness` 卸载客户端后，单独安装的 Core 和用户实例继续保留。

## 本地实例

- 默认根目录为 `~/.investorch`。首次启动可初始化空目录，或绑定已正常运行的纯 Core 实例。已有实例缺库时必须先恢复。
- `core.toml` 管理共享路径、回测、账本条数上限及 CNEquity 配置路径。`investorch.toml` 管理模型、凭据、审批和宿主偏好。两类设置分别保存。需要重启时，当前进程继续使用原数据源。
- 已绑定实例可显式执行 `investorch-agent --update` 更新内置项。请先检查本地改动，再执行并重启。自定义 Skill、独立派生版本、启用状态、Memory 及历史 Session 提示均保留。
- Web 支持查看组合摘要和账本、围绕指定组合提问。业务写入和回测执行遵循原审批策略。回测会以当前用户权限执行 Python，运行前请审查策略。组合记账不会向券商下单。
- 操作前停止其他写入者。结果不明时先查账，转账保持双边配对，回测期间保持源文件不变。本次拆分沿用原业务行为。

## 开发和验证

锁文件从 `wheelhouse/` 读取 Core wheel。发布前使用经审核的本地文件和摘要，发布后可用 `scripts/prepare_core.py --pypi` 获取锁定版本。

```bash
uv run --no-project --python 3.12 python scripts/prepare_core.py \
  --wheel "$CORE_WHEEL" --sha256 "$CORE_SHA256"
uv sync --locked --dev --reinstall-package investorch
uv run --locked python scripts/bundle_skills.py --check
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked pytest
uv run --locked python scripts/qualify_management_storage.py
uv build --no-sources
uv run --no-project --python 3.12 python scripts/smoke_distributions.py
```

前端按 `frontend/.node-version` 指定版本运行。在 `frontend/` 中依次执行 `npm ci`、`npm run typecheck`、`npm run lint`、`npm run build` 和 `npm run licenses:check`。提交生成的 `src/investorch_harness/web/static/`。

## 文档

[配置](docs/Configuration.zh-CN.md) · [备份与恢复](docs/Backup_and_Recovery.zh-CN.md) · [架构](docs/InvestOrch_Agent_Architecture.zh-CN.md) · [会话运行模型](docs/Runtime_Session_Execution_Model.zh-CN.md) · [维护范围](docs/InvestOrch_Agent_Product_Roadmap.zh-CN.md) · [发布核对](docs/Publishing.md) · [代码来源](ORIGIN.md) · [第三方声明](THIRD_PARTY_NOTICES.md)

研究结果和模拟数据仅供查验，做投资决策前请独立核实行情及模型输出。
