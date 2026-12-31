# 实例升级

[English](Upgrade.md)

## 从 Harness 0.1.x 和 Core 0.4.x 升级

1. 停止所有旧客户端、脚本和直接写库的进程。新锁无法约束它们。使用旧版工具创建并校验离线全量备份，在独立副本核对账本、会话和历史回测。
2. 在隔离环境中一起安装 Core 0.5.x 和 Harness 0.2.0。核对 `investorch-agent --version`，为已授权的独立 Worker 准备相同版本的 Core。先执行 `investorch-agent doctor --root "$ROOT" --json`，只按诊断需要离线迁移。
3. 保留本地修改，再为已绑定实例执行 `investorch-agent --update --root "$ROOT"`。用 `investorch service start --root "$ROOT"` 和 `investorch service status --root "$ROOT" --json` 核对服务版本和解释器。启动 Harness，核对组合、会话关联、旧报告及内置 Skill。
4. 后续升级先关闭客户端，核对队列并执行 `investorch service stop --wait --root "$ROOT"`。再次备份后才更换安装包。回退前保留最新状态，使用旧环境和对应副本隔离验证。若有新增流水或任务，先核对差异，禁止用旧副本直接覆盖。

## 从 0.3.3 演练升级

**保留旧环境和一份完全未修改的原始实例副本。** 先在另一个可丢弃的私有副本演练。Core 与 Harness 必须指向同一实例，旧程序不能再与它们同时访问该副本。

| 0.3.3 | 拆分后 |
| --- | --- |
| `investorch` | TUI 改用 `investorch-agent`，无参数 `investorch` 显示 Core 帮助 |
| `investorch web --port 1334` | `investorch-agent web --port 1334` |
| `investorch --plain` | `investorch-agent --plain` |
| `investorch --update` | 绑定客户端后执行 `investorch-agent --update` |
| `investorch migrate sessions` | `investorch-agent migrate sessions` |
| `investorch migrate portfolio`、`investorch data` | 继续使用原 Core 命令 |
| `investorch doctor`、`investorch upgrade check` | 检查完整实例时使用 `investorch-agent` 前缀 |
| `investorch backup create` | 默认备份业务数据，完整备份改用 `investorch-agent backup create` |

## 1. 停写和盘点

停止 Web、终端、其他写入者及后台任务。离线复制完整实例，包括数据库及其附属文件、敏感配置、迁移档案和自定义目录。另存外部依赖、行情和独立的回退副本。记录原安装包版本及摘要，核对组合 ID、最后流水序号、余额、成本、策略绑定、历史回测、Session 关联、Journal、禁用及自定义 Skill、Memory。

使用绝对路径表示可执行文件。`OLD` 对应旧版，`CORE` 和 `HOST` 来自[安装指南](../README.zh-CN.md)中的独立候选环境。`TRIAL` 为私有临时 HOME，副本位于它的 `.investorch` 下。`OUT` 为根目录以外已建好的空目录。演练使用模拟凭据并关闭真实外部连接。每条客户端命令都显式传入同一个 `--root "$COPY"`。拆分后的两个包也能直接指向临时 HOME 以外的私有副本。

```bash
COPY="$TRIAL/.investorch"
"$OLD" doctor --root "$COPY" --json
"$OLD" backup create --root "$COPY" --output "$OUT/before.zip"
"$OLD" backup verify "$OUT/before.zip"
"$CORE" backup verify "$OUT/before.zip"
```

逐项核对警告。诊断退出码 0 表示正常或已禁用，1 表示有警告或暂时无法确认，2 表示错误。WAL 检查结果未知时需停写，检查一致的离线快照。缺少数据库时请先查明原因，禁止新建空库替代。

## 2. 显式接管业务配置

```bash
"$CORE" migrate instance --root "$COPY" --dry-run --json
```

核对数据路径、版本、记录数、绑定和排除清单。遇到缺库、候选路径不唯一、旧版活跃部署或未知结构时先停止。旧 TOML 丢失时需同时指定已核实的 `--workspace` 和 `--state`。若已确认从未建库，且目录里只有 `investorch.toml`，可用 `investorch init --from-config-only --root "$COPY"`。

```bash
"$CORE" migrate instance --root "$COPY" --json
"$CORE" migrate portfolio --root "$COPY" --dry-run
"$CORE" doctor --root "$COPY" --json
"$HOST" doctor --root "$COPY" --json
```

业务设置由 `core.toml` 持有。旧 `investorch.toml` 留给 Harness，其中残留的业务字段不再生效。原路径和数据库保持原位。组合库 v6 无需改写经济记录。旧版本按预检结果决定是否显式执行 `investorch migrate portfolio`，将生成的迁移档案另存。

## 3. 绑定客户端

0.3.3 之前的旧会话先执行 `"$HOST" migrate sessions --root "$COPY" --dry-run`，检查预览后去掉 `--dry-run` 执行一次。已有新版 Session 格式无需重复迁移。若仍使用按角色定义连接的旧配置，请按照[配置说明](Configuration.zh-CN.md)改为具名连接和 Agent 角色配置。凭据只保存在私有位置。

```bash
"$CORE" portfolio list --include-archived --root "$COPY" --json
HOME="$TRIAL" "$HOST" web --port 1334 --root "$COPY"
```

在关闭外部连接的副本中检查会话 ID、关联组合、Journal、自定义路径、历史回测和 Skill 注册表。健康的纯 Core 实例会进入设置向导。存在宿主状态但缺少会话库时进入恢复流程。首次启动成功后，Harness 在配置的状态目录写入 `harness.json`。单独完成 Core 接管时不会生成这个标记。

更新内置 Skill 前先停机检查本地改动，将需要保留的内容另存为独立命名的派生版本。`--update` 现在要求已绑定且存在会话库，避免在接管前向错误的目录写入状态。新安装即使没有模型凭据也可通过 `--plain` 完成首次初始化。

```bash
"$CORE" service stop --wait --root "$COPY"
HOME="$TRIAL" "$HOST" --update --root "$COPY"
"$HOST" upgrade check --root "$COPY" --json
```

重启加载新目录，核对启用状态、自定义及派生 Skill、历史提示不变。完成[两种范围的备份与恢复](Backup_and_Recovery.zh-CN.md)。演练通过后重新停写，保存真实实例最新副本，在同一维护窗口重复已验证步骤。

## 回退

若切换后尚未发生业务写入，可停止所有客户端和 Core 服务，将保存的 0.3.3 环境和旧实例副本一起恢复到独立目录。保留失败现场。若已有新增流水，必须保留新旧两份实例，逐组合核对操作 ID 和新增事实，完成差异确认后再恢复写入。旧副本直接覆盖新实例会丢失切换后的记录。
