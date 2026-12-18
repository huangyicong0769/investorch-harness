# 维护范围

[English](InvestOrch_Agent_Product_Roadmap.md)

Harness 0.1.x 作为独立 Core 的实验性客户端维护，覆盖现有 Session 工作流、HTTP 和终端客户端、模型接入、审批、工作区工具、内置 Skill、恢复及与 Core 0.4.x 的兼容性。

| 仓库 | 审核范围 |
| --- | --- |
| InvestOrch Core | 组合操作与存储、业务设置、回测、CLI 和备份组件 |
| InvestOrch Skills | 可移植工作流、示例、策略资产和兼容清单 |
| InvestOrch Harness | SDK 工具声明、审批、客户端界面、宿主操作、连接及会话状态 |

拆分期间保持原行为。已有业务缺陷留作 Core 独立变更，分别审核和验证。本版不展开其他宿主适配、独立投资 Web 客户端及新服务协议。

详见[架构](InvestOrch_Agent_Architecture.zh-CN.md)、[运行契约](Runtime_Session_Execution_Model.zh-CN.md)、[来源说明](../ORIGIN.md)及[发行说明](releases/0.1.0.zh-CN.md)。
