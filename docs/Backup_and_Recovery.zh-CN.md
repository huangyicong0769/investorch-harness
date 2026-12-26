# 离线备份与恢复

[English](Backup_and_Recovery.md)

先停止 Web、TUI、普通控制台、Core 写入者和后台任务。升级前另做私有完整副本，包含实例根目录、SQLite 附属文件、历史迁移档案及外部数据。

| 内容 | `investorch backup create` | `investorch-agent backup create` |
| --- | --- | --- |
| 新版清单范围 | `core` | `full` |
| `core.toml`、组合库及业务工作文件 | 包含 | 包含 |
| 回测产物 | 默认包含，可选 `--exclude-artifacts` | 同左 |
| Session 库、Journal、Skill 注册表和安装目录、Memory、已有宿主标记 | 排除 | 包含 |
| `investorch.toml` | 排除 | 默认脱敏，显式指定 `--include-sensitive-config` 时保留原件 |
| `mcp.toml` | 排除 | 仅显式包含敏感配置时保存 |
| 行情、外部数据源凭据、符号链接、后台任务输出、日志和历史迁移档案 | 另存 | 另存 |

工作区、状态目录或回测目录使用符号链接时，备份会在归档内的 `core.toml` 副本中记录解析后的相对路径，保留原实例配置。恢复时会创建普通目录。备份会跳过工作区中的普通链接。如果数据库等必需文件本身是链接，请在停写后的独立副本中将它们替换为实际文件，再从副本创建备份。

ZIP 没有加密。默认脱敏针对已知配置凭据，工作文件、Journal、内嵌图片和自定义 Skill 仍可能含有敏感信息。敏感备份只留在私有存储中，不随软件发布。

## 创建和校验

关闭客户端后，用 `investorch service status --root "$ROOT" --json` 查询队列。若服务在运行，协调停服并执行 `investorch service stop --wait --root "$ROOT"`，等待已有任务完成。已停服时直接备份，避免业务查询自动拉起服务。强制停止会取消任务，须有明确授权。Core 运行期间会拒绝完整备份。归档不含服务端点、令牌或服务日志。

`ROOT` 为实例绝对路径。`OUT` 需在实例以外、预先建好并限制访问。每次选择新的输出文件名。旧实例需先完成[显式接管](Upgrade.zh-CN.md)。

```bash
investorch-agent doctor --root "$ROOT" --json
investorch-agent backup create --root "$ROOT" --output "$OUT/full.zip"
investorch-agent backup verify "$OUT/full.zip"
investorch backup create --root "$ROOT" --output "$OUT/business.zip"
investorch backup verify "$OUT/business.zip"
```

核对 `scope`、`layout`、`files`、数据库版本、排除清单和警告。Harness 提供脱敏配置，Core 在同一离线窗口生成全量归档。校验器支持旧版 v1 和新版 v2 两种范围，检查文件清单、路径、摘要及数据库结构。归档来源须另行核实。

## 恢复到新位置

目标必须不存在或为空目录，禁止直接覆盖运行中的实例。

```bash
investorch-agent backup restore "$OUT/full.zip" --destination "$OUT/recovered"
investorch-agent doctor --root "$OUT/recovered" --json
investorch portfolio list --include-archived --root "$OUT/recovered" --json
```

仅恢复业务数据时使用 `investorch backup restore` 和 `investorch doctor`。v1 恢复后可能仍需执行 `migrate instance`。另行恢复排除的行情和私有配置。脱敏版本可能重新进入设置向导。核对自定义路径、余额、流水序号、绑定策略及历史回测。完整恢复还需比对会话关联、Journal、禁用和自定义 Skill、Memory。新副本验收前请保留原件。

开发环境可运行 `uv run --locked python scripts/qualify_management_storage.py`，用模拟数据验证两种范围、敏感与脱敏恢复、自定义后台目录排除以及原实例文件摘要。全过程不调用外部模型。
