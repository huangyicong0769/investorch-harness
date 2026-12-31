# InvestOrch Harness

[English](README.md)

InvestOrch Harness 0.2.0 是 InvestOrch Core `>=0.5.0,<0.6` 的实验性客户端，保留 Web、Textual TUI、普通控制台、Agent 运行时、Session 历史、审批和六个内置 Skill。Core 管理组合账本、业务配置和回测产物，两个包共用同一份本地实例。

已绑定的客户端请先检查本地改动，再执行 `investorch-agent --update` 刷新内置 Skill 并重启。参见 [0.2.0 变更说明](docs/releases/0.2.0.zh-CN.md)。

**从 0.3.3 升级时，请先停止所有写入，在私有副本完成[升级演练](docs/Upgrade.zh-CN.md)。** 旧实例需要显式接管。原 `investorch` 命令现在显示 Core 帮助，客户端改用 `investorch-agent`。

## 试用候选包

支持 macOS、Linux 和 Python 3.12–3.14，环境由 [uv](https://docs.astral.sh/uv/) 管理。Shell 工具目前只支持 macOS。使用已构建的 wheel 无需安装 Node。

在空目录放入两个已审核的 wheel，对照构建记录核验 SHA-256。以下命令创建独立解释器和临时 HOME。

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python \
  ./investorch-*.whl \
  ./investorch_harness-0.2.0-py3-none-any.whl
export HOME="$(mktemp -d)"
.venv/bin/investorch-agent web --port 1334
```

打开[本地设置向导](http://127.0.0.1:1334/setup)。Web 仅监听本机回环地址。可以配置兼容 Responses 的 API 连接或符合条件的 ChatGPT 授权，并为所需角色选择模型。可选的连接测试会发送真实请求。调用模型或 MCP 服务时，相关内容会发送给相应服务。

同一环境中，`investorch-agent` 启动 TUI，`investorch-agent --plain` 启动普通控制台。`investorch-agent doctor` 离线检查完整实例，`investorch doctor` 仅检查 Core。

## 共享服务

同一实例的首次业务请求会启动本地常驻 Core 服务。切换 Shell、虚拟环境或 Session 后仍复用该服务。Core 版本不同时，须协调重启。用 `investorch service status --root "$DIR" --json` 查看解释器和队列，结合 `investorch doctor` 核对 Worker 配置与实测版本。卸载服务所在环境前须先停服。

长回测通过审批后可用 `run_backtest` 的 `detach=true` 提交。保存根目录和 `run_id`，用 `get_backtest` 列出任务、查询状态、等待或查看已有报告。断开连接、清空会话或等待超时都不会取消回测。显式取消需要通过 `cancel_backtest` 的审批。[离线备份](docs/Backup_and_Recovery.zh-CN.md)前，先关闭客户端并等待服务排空任务后停服。

## 选择 Core 实例

将 `DIR` 设为包含 `core.toml` 的实例根目录的**绝对路径**，客户端会沿用其中配置的工作区和状态目录。命令开头或相应子命令后可以指定一次 `--root`。省略 `--root DIR` 时使用 `~/.investorch`。两种方式都支持用符号链接指定实例。单独执行诊断不会绑定客户端。

```bash
investorch-agent doctor --root "$DIR" --json
investorch-agent web --root "$DIR" --port 1334
```

关闭 Web 后，可用 `investorch-agent --root "$DIR"` 启动 TUI，或用 `investorch-agent --plain --root "$DIR"` 启动普通控制台。更新内置项前请先关闭客户端，再运行 `investorch-agent --update --root "$DIR"`。完整离线升级检查使用 `investorch-agent upgrade check --root "$DIR" --json`。

## 正式发版后安装

待 Core 和 Harness 发布后，各自安装为独立工具。单独安装 Harness 时，其私有环境中的 Core 命令不会自动出现在当前 Shell 的搜索路径。

```bash
uv tool install --python 3.12 'investorch>=0.5.0,<0.6'
uv tool install --python 3.12 ./investorch_harness-0.2.0-py3-none-any.whl
investorch-agent web
```

Harness 首版按独立 GitHub Release 准备。通过 `uv tool uninstall investorch-harness` 卸载客户端后，单独安装的 Core 和用户实例继续保留。

## 本地实例

- 默认根目录为 `~/.investorch`。首次启动可初始化空目录，或绑定已正常运行的纯 Core 实例。已有实例缺库时必须先恢复。
- `core.toml` 管理共享路径、回测、账本条数上限及 CNEquity 配置路径。`investorch.toml` 管理模型、凭据、审批和宿主偏好。两类设置分别保存。需要重启时，当前进程继续使用原数据源。
- 已绑定实例可显式执行 `investorch-agent --update` 更新内置项。请先检查本地改动，再执行并重启。自定义 Skill、独立派生版本、启用状态、Memory 及历史 Session 提示均保留。
- Web 支持查看组合摘要和账本、围绕指定组合提问。业务写入和回测执行遵循原审批策略。回测会以当前用户权限执行 Python，运行前请审查策略。组合记账不会向券商下单。
- 写入结果不明时先查账，转仓时核对双边流水。提交回测时保存入口文件和 Core 参数，排队及执行期间请保持导入模块、行情和环境稳定。

## 开发和验证

`uv sync` 从项目声明的兼容范围安装依赖，并生成本地 `uv.lock`。使用未发布的 Core 时，可先将 `UV_FIND_LINKS` 设为已核验 wheel 所在目录的绝对路径。测试只需安装 Python 依赖和本仓库资源。

```bash
uv sync --dev
uv run --locked python scripts/bundle_skills.py --check
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked pytest
uv run --locked python scripts/qualify_management_storage.py
uv build --no-sources
uv run --no-project --with packaging --python 3.12 python scripts/smoke_distributions.py
```

前端按 `frontend/.node-version` 指定版本运行。在 `frontend/` 中依次执行 `npm ci`、`npm run typecheck`、`npm run lint`、`npm run build` 和 `npm run licenses:check`。提交生成的 `src/investorch_harness/web/static/`。

## 文档

[配置](docs/Configuration.zh-CN.md) · [备份与恢复](docs/Backup_and_Recovery.zh-CN.md) · [架构](docs/InvestOrch_Agent_Architecture.zh-CN.md) · [会话运行模型](docs/Runtime_Session_Execution_Model.zh-CN.md) · [维护范围](docs/InvestOrch_Agent_Product_Roadmap.zh-CN.md) · [发布核对](docs/Publishing.md) · [代码来源](ORIGIN.md) · [MITNC-1.1 许可证](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.md)

研究结果和模拟数据仅供查验，做投资决策前请独立核实行情及模型输出。
