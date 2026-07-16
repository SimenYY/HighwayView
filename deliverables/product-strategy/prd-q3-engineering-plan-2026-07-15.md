# HighwayView Q3 实施计划（工程师可开发 PRD）

**日期**：2026-07-15
**类型**：PRD / 功能规格书
**参与成员**：方向明（主理人/编排）、析客（需求分析师，总体规格）、数析（数据分析师，度量分册）、瑞思（用户研究员，洞察输入）、竞析（竞品分析师，差异化输入）、路径（路线图规划师，里程碑输入）

> ⚠️ **架构校正**：本计划所有文件/接口均基于实际读码。后端为 **FastAPI + SQLAlchemy**（非 Django）。设备 `series/sn` 存于 `device.config` JSON 字段（非独立列）。全仓当前**无告警/通知/审计模型与基础设施**（grep 确认）。

---

## 📌 TL;DR（执行摘要）

- **核心目标**：把路线图 Q3 的「补生存级硬缺口·消配置摩擦」翻成工程师可直接拆 task 的规格——覆盖告警引擎、去映射深链、配置引导、映射质量校验、最小埋点 5 块。
- **关键决策**：7 条需求（R1–R7），其中 P0 四项（R1 告警阈值规则、R3 通知渠道、R4 去映射深链、R5 配置引导），合计估算 **≈24 人日**；全部为新增表/接口/前端模块，不改动既有采集/转发引擎语义。
- **下一步**：W1 起由后端立 `AlertRule/AlertEvent/NotificationLog` 模型 + 评估循环，前端同步做去映射深链按钮与配置校验拦截。

---

## 🎯 核心结论卡片

| 项目 | 内容 |
|------|------|
| 推荐方案 | Q3 工程化 7 需求：R1 告警阈值规则(P0)、R2 责任链(P0)、R3 通知渠道(P0)、R4 去映射深链(P0)、R5 配置引导(P0)、R6 映射质量校验(P1)、R7 最小埋点(P1) |
| 优先级 | P0：R1/R2/R3/R4/R5；P1：R6/R7 |
| 预期影响 | 告警闭环替代凌晨扫屏；深链消除观察↔配置摩擦；series/sn 校验消除 70% 流转失败；埋点点亮采用率/留存 |
| 资源需求 | 后端 1–1.5 人、前端 1–1.5 人，Q3 W1–W10；合计 ≈24 人日 |
| 风险等级 | 中（SPA 无 URL 状态致深链靠模块变量传递；评估循环性能；责任链与审计耦合留 Q4） |

---

## 1. 产品目标（3 个清晰、正交）

- **G1 主动可观测**：规则驱动告警 + 责任链，异常 5 分钟内触达责任人（替代凌晨肉眼扫日志）。
- **G2 观察↔配置桥接**：设备详情 → 映射工作台一键深链（方案 C），消除跨页跳转摩擦。
- **G3 配置零失败**：series/sn 必填校验 + 模板，消除物联智控流转 70% 失败源。

## 2. 用户故事（5 个场景）

- **US1 运维王工**：设备离线/值越界时系统按责任链通知我，而非刷日志才发现。
- **US2 实施李工**：设备详情看实时数据后点「去映射」直达该设备点位并定位，就地配别名。
- **US3 实施李工**：建物联智控流转前系统提示缺 series/sn 并给模板，不再运行才报错。
- **US4 治理赵工**：工作台标红「占位别名」，一眼看出哪些映射凑数。
- **US5 主理人**：埋点验证深链/映射功能是否真被用，证明 Q3 价值。

## 3. 用户研究洞察（来自瑞思）

- 映射繁重、告警缺失、跨页跳转难为 P0 三大高频痛点；「观察与配置一体两面」「告警缺席=监控降级」「可读性即安全（强制中文）」是设计约束。
- 洞察直接映射到 R4（去映射）、R1（告警）、R6（占位识别）。

## 4. 竞品对比与差异化输入（来自竞析）

- 通用平台（TB/Grafana）映射易用性弱、告警缺责任链；**告警责任链 + 审计是 2026 政企招标硬性要求** → 本计划 R2 责任链须先于 Q4 审计落地以满足招标诉求。
- 差异点「高速语义映射模型」留 Q1，不在本计划范围。

## 5. 数据依据（来自数析）

- 流转成功率仅 **35%**，70% 失败因设备 `series/sn` 未配置（配置摩擦，非引擎缺陷；配置齐全设备≈100% 成功）→ 直接驱动 R5。
- 映射覆盖率 **19%**（3/16），有效业务映射≈0–6%，单位设置 0% → 驱动 R6 占位识别。
- 设备日志错误率 **7.8%**；协议实证仅 1/6；**零用户行为埋点** → 驱动 R7。
- 代码实证：后端 FastAPI，无既有告警/通知/审计设施。

## 6. 需求池（P0/P1，逐条可开发）

| 编号 | 需求 | 优先级 | 验收标准（Given/When/Then 可测试） | 涉及模块/接口/文件 | 人日 |
|---|---|---|---|---|---|
| R1 | 告警阈值规则与触发 | P0 | Given 已建规则(设备X·亮度>90)，When 写入值=95，Then 生成 AlertEvent 且 dashboard `#stat-alerts` +1 | 新增 AlertRule 表；评估循环（lifespan.py/tkq）；`db/models/iot.py` | 5 |
| R2 | 告警责任链（升级/指派） | P0 | Given 告警指派 A 且 30min 未确认，When 到点，Then 自动升级通知 B 并写链路记录 | 新增 AlertAssignment；告警页（复用 `utils.toast/confirmAction`） | 4 |
| R3 | 通知渠道（站内 + Webhook） | P0 | Given 渠道=Webhook(url)，When 告警触发，Then POST 该 url 且 NotificationLog 记成功/失败 | 新增 NotificationLog；`web/api/iot/views.py` /alerts | 3 |
| R4 | 去映射深链（方案 C） | P0 | Given 设备详情页，When 点「去映射」，Then 跳数据点位页按该设备过滤 + 展开并高亮其组 | `points.js`（复用 `jumpToDevice:961`）；`devices.js` 加按钮 | 2 |
| R5 | 配置引导（series/sn + 模板） | P0 | Given CMS 设备缺 series/sn，When 保存/建物联智控流转，Then 拦截报错并展示模板向导 | `devices.js:419-446`；`pipeline_engine.py:267` 钩子；`views.py` 校验 | 4 |
| R6 | 映射质量校验（占位识别） | P1 | Given 别名==点位名或含「占位/TODO/待定」，When 渲染行，Then 显示「疑似占位」警示标 | `points.js renderPointRow:431` | 3 |
| R7 | 最小埋点接入点 | P1 | Given 用户完成深链/映射保存/告警确认，When 操作发生，Then AnalyticsEvent 入库且不影响主流程 | 新增 AnalyticsEvent；`utils.track()` | 3 |

> 合计 ≈ 24 人日（后端约 15、前端约 9）。

## 7. 技术方案要点

### 7.1 数据模型（新增表，grep 确认无既有设施）
- `AlertRule(rule_type, target_type, target_id, metric, op, threshold, enabled, created_by)`
- `AlertEvent(rule_id, device_id, value, status, created_at)`
- `AlertAssignment(alert_id, assignee, level, escalated_at, acked_at)` — 满足责任链
- `NotificationLog(channel, status, payload_json, created_at)` — 站内/Webhook 投递记录
- `AnalyticsEvent(event, payload_json, ts, session_id, user_id nullable)` — R7
- `AuditLog` 仅**预留接口**（Q4 落地）
- 均走 Alembic 迁移（文件名不含 `-`，参考 `a1b2c3d4e5f6_add_datapoint_mapping.py` 风格）

### 7.2 API 变更（IoT 路由 `web/api/iot/`）
- 新增：`GET/POST/PUT/DELETE /api/iot/alert-rules`
- 新增：`GET /api/iot/alerts?active=`、`POST /api/iot/alerts/{id}/ack`、`POST /api/iot/alerts/{id}/assign`
- 新增：`GET /api/iot/pipelines/{id}/preflight` → 返回缺失 series/sn（供前端建流转前预检）
- 新增：`POST /api/iot/events` → 落 AnalyticsEvent（复用 `get_db_session` 依赖）

### 7.3 触发机制（假设，待确认）
- 阈值评估用后台周期任务（复用 `tkq.py`）每 30s 扫最新值；1000+ 设备需 latest value 索引（假设复用现有轮询通道）。
- 失败告警：订阅 `pipeline_engine` 抛错 → 写 `PipelineLog` 失败 → 生成 `AlertEvent`（不改现有 `raise` 语义）。

### 7.4 前端改动
- **R4**：`points.js` 增 `navigateToPointsForDevice(id)`：置 `#points-device-filter`=id、设 `_deepLinkDeviceId`、调 `loadDataPoints()` 后复用 `jumpToDevice` 展开 + 滚动 + flash；设备详情（`renderDpCard` 区）加按钮。⚠️ SPA 无 URL 状态，深链靠模块级 `_deepLinkDeviceId` 传递，须确保 `loadDataPoints` 过滤初始化后生效（`points.js:66` 过滤器仅初始化一次）。
- **R6**：`renderPointRow` 加占位判定与警示标。
- **R3**：站内通知复用 `utils.addNotificationItem` 通知中心；Webhook 由后端 POST。
- **R7**：`utils.js` 新增 `track(event, payload)`——`navigator.sendBeacon('/api/iot/events', blob)`，降级 `fetch`；`session_id` 取 localStorage，缺失生成 uuid 持久化。在 `devices.js`/`points.js`/`pipelines.js`/`dashboard.js` 回调处调用。

## 8. 度量分册：埋点 & KPI（来自数析）

### 8.1 最小行为埋点事件清单（克制）
| 事件名 | 触发时机 | 载荷字段 |
|---|---|---|
| `page_view` | 各模块渲染/init（假设在 `navigation.js` 与各页面 init） | `page`, `source` |
| `device_created` | `POST /api/iot/devices` 返回 201 | `device_id`, `protocol_type` |
| `mapping_set` | `PATCH /api/iot/data-points/{id}` 且 body 含 mapping | `point_id`, `device_id`, `has_alias` |
| `flow_created` | `POST /api/iot/pipelines` 成功 | `pipeline_id`, `source_device_id`, `action_type` |
| `flow_enabled` | `POST /api/iot/pipelines/{id}/start` 或 `PUT enabled=true` | `pipeline_id` |
| `alert_rule_created` | 暂不纳入（无模型，留告警功能落地后补） | — |

### 8.2 KPI 仪表盘口径（复用现有字段）
- **流转成功率** = `SUM(status='success') / SUM(status IN ('success','failed'))`（排除 skipped），可按 pipeline/时间窗切分。SQLAlchemy：`select(func.count().filter(PipelineLog.status=="success")*1.0 / func.count().filter(PipelineLog.status.in_(["success","failed"]))).select_from(PipelineLog)`
- **映射覆盖率** = `SUM(json_extract(mapping,'$.alias')<>'') / COUNT(*)`（与 `iot.py:147` 口径一致）。SQL：`SELECT SUM(json_extract(mapping,'$.alias')<>'')*1.0/COUNT(*) FROM data_point`
- **刷新**：仪表盘打开拉取 + 每 60s 轮询；趋势按日聚合保留 90 天。
- **呈现**：`dashboard.js` 新增「流转成功率」「映射覆盖率」KPI 卡片 + 周趋势；`logs.js` 加汇总条。

### 8.3 成功基准与验收（路线图目标，非当前值）
- 埋点验收：连续 2 周事件入库（`page_view` 每日>0；配置类事件周累计>0）；**周活跃配置操作数 WAO** = 完成≥1 次配置事件的去重 session 数。
- KPI 验收：流转成功率 >85%（当前 35%）、映射覆盖率有效业务映射 >30%（当前 19%）、设备错误率 <3%（当前 7.8%）。
- 留存信号：WAO 连续 4 周不下滑；新建映射数周环比正增长。

### 8.4 数据缺口
- 演示实例仅 2 设备/16 点位/2 流转，样本极小；生产多租户环境验证；埋点上线前 staging 跑 ≥2 周。
- `db.sqlite3` 已约 90MB，注意 `EventLog` 写入量，建议 sendBeacon 批量或采样。

## 9. 关键流程

- **告警与责任链**：值写入 → 周期评估命中 → 建 AlertEvent → 按渠道发通知（站内/Webhook + NotificationLog）→ 未确认超时 → 升级下一级 → 确认闭环。
- **去映射跳转**：设备详情点「去映射」→ `navigateToPointsForDevice` → 切点位页 + 设备过滤 + 展开该组 + 滚动高亮 → 就地 `commitInlineEdit` 编辑别名。
- **配置引导校验**：保存设备/建流转 → 后端校验 `device.config.series/sn`（CMS 或 supaiot 模板）→ 缺失则 400 返模板向导；`preflight` 供前端建流转前预检。

## 10. Non-goals（明确不做什么）

- 不含 RBAC / 完整审计（留 Q4）；不含数字孪生、自研大模型、移动端原生、非 CMS 协议扩展、邮件渠道（Webhook 优先）。
- 不改动既有采集/转发引擎语义与 `raise` 行为。
- 告警指标暂仅覆盖阈值类，不含可达性/离线/日志 error 率（待确认）。

## 11. 时间线 & 里程碑（来自路径，Q3 W1–W10）

| 里程碑 | 窗口 | 交付 |
|---|---|---|
| M1 告警引擎内核 | W1–W4 | R1 阈值规则 + R3 后台与站内通知 |
| M2 配置引导 | W2–W6 | R5 series/sn 校验 + 模板 + preflight |
| M3 去映射深链 | W3–W8 | R4 设备详情→映射工作台深链 |
| M4 治理与度量 | W4–W10 | R2 责任链 UI + R6 占位识别 + R7 埋点 |

## 12. 待确认问题

1. 告警业务口径：阈值指标除亮度外，是否含可达性/离线/日志 error 率？
2. 责任链升级策略：层级数、超时阈值（默认 30min？）、是否需短信闭环？
3. 去映射深链交互：过滤后是否默认折叠其他设备组、是否记忆上次设备？
4. 埋点范围：仅功能使用率，还是含性能/转化漏斗？
5. 评估循环性能边界：1000+ 设备 latest value 索引方案是否需独立通道？

---

## ✅ 行动清单

| # | 行动 | 负责方 | 时间窗 |
|---|------|--------|--------|
| 1 | 建 AlertRule/AlertEvent/NotificationLog 模型 + Alembic 迁移 | 后端 | W1 |
| 2 | 告警评估循环（复用 tkq，30s 扫值） | 后端 | W1–W4 |
| 3 | 站内通知中心 + Webhook 投递 + NotificationLog | 后端/前端 | W1–W4 |
| 4 | 去映射深链按钮与 navigateToPointsForDevice | 前端 | W3–W8 |
| 5 | series/sn 必填校验 + 模板向导 + preflight 接口 | 后端/前端 | W2–W6 |
| 6 | 映射质量校验（占位识别警示标） | 前端 | W4–W10 |
| 7 | utils.track() + AnalyticsEvent 模型 + /api/iot/events | 前端/后端 | W4–W10 |
| 8 | dashboard KPI 卡片（流转成功率/映射覆盖率）+ 周趋势 | 前端 | W4–W10 |
| 9 | 确认待确认问题 1–5（产品+运维+安全评审） | 产品/运维 | W1 |

---

## ⚠️ 待确认 / 假设 / Non-goals

- **假设**：阈值评估复用现有轮询通道而非新连接；`user_id` 可空（当前无鉴权）；责任链默认 30min 超时。
- **假设**：批量映射暂无独立接口，暂记单点 `mapping_set` 累计。
- **Non-goals**：见第 10 节。
- **数据缺口**：演示实例样本极小，KPI/埋点须生产环境验证。

---

## 📚 数据来源 & 成员产出索引

- **析客（需求分析师）**：Q3 总体 PRD——产品目标、用户故事、需求池 R1–R7（含验收标准/文件/人日）、技术方案、关键流程、里程碑、待确认问题。
- **数析（数据分析师）**：度量分册——最小埋点事件清单、KPI 口径（流转成功率/映射覆盖率 SQL）、成功基准、数据缺口；并实测校正后端为 FastAPI。
- **瑞思（用户研究员）**：用户洞察（P0 痛点、可读性即安全约束）。
- **竞析（竞品分析师）**：差异化输入（告警责任链为 2026 招标要求）。
- **路径（路线图规划师）**：Q3 里程碑窗口（W1–W10）。
- **方向明（主理人）**：团队编排、架构校正（FastAPI 非 Django）、最终汇编。

---

> 本报告由产品战略团队 AI 协作生成，重要决策请由产品负责人审定。
