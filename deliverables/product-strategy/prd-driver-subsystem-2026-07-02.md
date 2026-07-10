# HighwayView 高速公路设备驱动子系统 — 功能规格书 (PRD)

**日期**：2026-07-02
**类型**：PRD
**参与成员**：方向明（主理人）、析客（需求分析师）、瑞思（用户研究员）、竞析（竞品分析师）、数析（数据分析师）

---

## 📌 TL;DR（执行摘要）

- **核心目标**：为 HighwayView 构建统一的高速公路设备驱动子系统，覆盖 CMS/CSLS/VD/CER0/ET 五类常用设备，基于三层驱动抽象架构（能力接口→协议适配→传输层），首期覆盖 6 个厂商、~55-70% 市场份额。
- **关键决策**：驱动命名规范 `{Protocol}_{DeviceType}_{Vendor}`（如 `TCP_CMS_DIANMING`）正式确立；VD 三层存储策略（实时快照+短期聚合+持久化聚合）应对 99.9% 数据写入压力；ET 音频流永久旁路设计。
- **首期工作量**：通用驱动框架 22.5 人天 + 首期 6 个厂商驱动 16-32 人天，含缓冲总计约 45-60 人天。
- **下一步**：确认 10 个待确认问题（技术栈选型、TSDB 选型、Wavetronix 协议文档等），进入 v0.2.0 开发。

---

## 🎯 核心结论卡片

| 项目 | 内容 |
|------|------|
| 推荐方案 | 三层驱动抽象架构：Capability Interface(Layer 3) → Protocol Adapter(Layer 2) → Transport(Layer 1) |
| 优先级 | P0: 电明CMS/CSLS + 三思CMS/CSLS + Vaisala CER0 + Wavetronix VD；P1: 洛普CMS/海康VD/华云CER0/贝克ET；P2: 长尾厂商 |
| 预期影响 | 新厂商驱动从 500-1000 行降至 100-300 行；Modbus 一次驱动覆盖 10+ 厂商；新厂商接入 ≤ 2 天 |
| 资源需求 | 1 名全栈开发（Go/Rust，视技术栈确认），约 45-60 人天首期；需提前获取 Wavetronix/Vaisala 协议文档 |
| 风险等级 | 中 — Wavetronix 私有协议无公开文档是最大风险点；VD 高频数据存储方案需压力测试验证 |

---

## 1. 产品目标（3 个清晰、正交的目标）

| # | 目标 | 描述 | 衡量标准 |
|---|------|------|------|
| **G1** | 统一接入框架 — 一套框架接所有设备 | 基于三层驱动抽象，新厂商驱动代码量从 500-1000 行降至 100-300 行 | 首期 5 类通用驱动全部可用；新增厂商驱动平均开发 ≤ 2 天 |
| **G2** | 数据可靠 — 不丢一条数据，不错一个指令 | VD 三层存储、CMS/CSLS 完整指令审计链、ET 独立心跳 | VD 数据完整率 ≥ 99.5%；CMS/CSLS 指令确认率 ≥ 99.9%；ET 在线率 ≥ 99% |
| **G3** | 可观测 — 每一台设备都有心跳 | 五类设备统一指标埋点，SRE 仪表盘基座 | P0 指标全量采集就绪；设备离线检测 ≤ 3 心跳周期 |

## 2. 用户故事（5 个场景）

- **US-1 (VD)**：交通分析师以 1min 周期查阅 VD 数据，通过 24h 数据完整性仪表盘快速发现传感器故障
- **US-2 (CMS)**：操作员接警后 3 次点击内完成多 CMS 情报预览+批量下发，黄金救援窗口内（≤3 分钟）发布诱导信息
- **US-3 (CSLS)**：CER0 能见度 < 200m 时自动降限速至 60km/h，≥ 500m 时自动恢复，全程无需人工干预但推送通知
- **US-4 (CER0)**：养护调度员实时监控路面温度/风速/能见度，超阈值自动推送告警
- **US-5 (ET)**：司乘摘机后 10 秒内系统自动弹窗+语音通道+地图定位桩号

## 3. 用户研究洞察（来自瑞思）

### 设备操作模式三分类

| 分类 | 设备 | 通信模式 | 核心特征 |
|------|------|----------|------|
| **写控型** | CMS、CSLS | 系统→设备 | 指令确认+回读校验。编辑→预览→下发→确认回显 |
| **读采型** | VD、CER0 | 设备→系统 | VD 1Hz 高频推送；CER0 30-60s 轮询。核心关注数据完整率 |
| **事件型** | ET | SIP+音频流旁路 | 摘机事件触发、语音直连不经过 HighwayView、仅心跳+CDR |

### 接入优先级排序

VD (P0 — 流量数据基础, ROI 最高) → CMS+CSLS (P1 — 共享架构, 安全直接) → CER0 (P2 — 气象决策依据) → ET (P3 — SIP 改动大, 频率极低)

### 命名规范反馈

命名格式 `{Protocol}_{DeviceType}_{Vendor}` 可行但需加约束：协议是运行时配置而非设备身份；需厂商代码注册表标准化；建议中期分离设备 ID 与驱动 ID。

## 4. 竞品对比（来自竞析，5 个产品）

| 功能维度 | HighwayView (规划) | ThingsBoard GW | Node-RED | FUXA | IoTGateway |
|------|:---:|:---:|:---:|:---:|:---:|
| 驱动模型 | PluginManager + DriverRegistry | Connector + Converter | Flow节点 | Device Connector | IDriver + DLL |
| 协议-设备解耦 | ✅ 三层抽象 | ✅ 双层分离 | ❌ 无解耦 | ❌ 无解耦 | ✅ 接口分离 |
| 热加载 | 规划中 | ❌ 需重启 | ❌ 需重启 | ❌ 需重启 | ✅ 目录扫描 |
| 行业语义模型 | ✅ 五类设备原生建模(IDisplayable等) | ⚠️ 通用Device Profile | ❌ 无 | ✅ Tag模型 | ⚠️ 弱 |
| 版本管理 | 规划中 | ❌ 无 | ❌ 无 | ❌ 无 | ❌ 无 |

### 推荐三层驱动架构

```
Layer 3: 设备能力接口 — IDisplayable / ISpeedLimited / IDetectable / ICallable / IWeatherable
Layer 2: 协议适配层     — TCPProtocol / ModbusProtocol / SIPProtocol (连接/心跳/重连/编解码)
Layer 1: 传输层         — TCP / UDP / Serial(RS485) / HTTP
```

关键收益：新厂商驱动 500-1000 行 → 100-300 行；Modbus 驱动一次写完覆盖 10+ 厂商。

### 行业标准

GB/T 34428-2017 系列覆盖 CMS(Part 3)、VD(Part 2)、CER0(Part 4)；CSLS 和 ET 无统一国标通信规程。

### 首期厂商覆盖（6 个厂商，~55-70% 市场）

| 设备 | 厂商 | 协议 | 驱动命名 | 覆盖 |
|------|------|------|------|:---:|
| CMS | 电明 | TCP | `TCP_CMS_DIANMING` | ~25% |
| CMS | 三思 | TCP | `TCP_CMS_SANSI` | ~30% |
| CSLS | 电明 | TCP | `TCP_CSLS_DIANMING` | ~20% |
| CSLS | 三思 | TCP | `TCP_CSLS_SANSI` | ~25% |
| CER0 | Vaisala | Modbus+ASCII | `MODBUS_CER0_VAISALA` | ~50% |
| VD | Wavetronix | RS485私有 | `RS485_VD_WAVETRONIX` | ~25% |

## 5. 数据依据（来自数析）

### 数据量评估（50km 典型路段）

| 设备 | 数量 | 速率 | 日数据点 | 方向 |
|------|:---:|------|:---:|------|
| CMS | 10 | 30s轮询 | ~28,800 | 写为主 |
| CSLS | 20 | 30s轮询 | ~57,600 | 写为主 |
| ET | 50 | 5-10s心跳 | ~432,000 | 事件 |
| **VD** | **200** | **1Hz推送** | **~34,560,000** | **读为主** |
| CER0 | 5 | 30-60s | ~28,800 | 读为主 |
| **合计** | **285** | — | **~35,107,200** | — |

> **VD 贡献 99.9% 数据写入量**；SQLite 瓶颈从原估 500 设备提前至 ~150 台 VD。

### 三层存储策略（VD 专用）

| 层级 | 存储 | 粒度 | 保留 | 用途 |
|------|------|------|------|------|
| L1 实时快照 | DataPoint upsert | 原始 | 最新值 | 实时仪表盘 |
| L2 短期聚合 | 内存 KV | 15min@5s + 2h@1min | 2小时 | 趋势查询+故障排查 |
| L3 持久化聚合 | SQLite/TSDB | 1min/5min/1h | 30d/180d/2y | 历史分析+报表 |

### 驱动开发工作量

| 类别 | 内容 | 人天 |
|------|------|:---:|
| 架构核心 | 三层抽象 + DriverRegistry + 统一连接管理 | 16 |
| 通用驱动 | TCP_CMS/CSLS + Modbus_VD/CER0 + TCP_ET + Modbus基础 | 11.5 |
| 数据策略 | VD 三层存储 + CMS/CSLS 审计链 | 8 |
| 指标埋点 | 统一指标总线 + 5 类设备 P0 指标 | 6.5 |
| 命名规范 | 注册表 + 校验 | 1 |
| 30% 缓冲 | 协议差异 + 文档缺失 | ~13 |
| **通用合计** | | **~29 人天** |
| 首期厂商 6 个 | 每驱动 2-4 天 | 16-32 人天 |
| **首期总计** | | **~45-60 人天** |

## 6. 需求池（P0/P1/P2 优先级）

### 架构层

| 编号 | 需求 | 优先级 | 验收标准 | 估算 |
|:---:|------|:---:|------|:---:|
| REQ-ARCH-01 | **三层驱动抽象框架** — Capability Interface + Protocol Adapter + Transport 三层 | P0 | 新厂商驱动 ≤ 300 行代码，框架自动处理连接/心跳/重连/编解码 | 8d |
| REQ-ARCH-02 | **DriverRegistry 元数据系统** — 字段：DriverID/Protocol/DeviceType/Vendor/Variant/Version | P0 | 启动自动扫描加载，不兼容标记 deprecated，缺失依赖告警 | 2d |
| REQ-ARCH-03 | **设备实例生命周期** — 注册/激活/暂停/注销/删除 + 状态变更事件 | P0 | 提交配置即创建实例并进入激活态，Dashboard 可见 | 3d |
| REQ-ARCH-04 | **统一连接管理** — 连接池、指数退避重连、心跳保活 | P0 | 断线 3×周期后重连（1s→2s→4s→...→30s上限） | 3d |

### 驱动开发

| 编号 | 需求 | 优先级 | 估算 |
|:---:|------|:---:|:---:|
| REQ-DRV-01 | **TCP_CMS 通用驱动** — IDisplayable，编辑→预览→下发→确认回显 | P0 | 3d |
| REQ-DRV-02 | **TCP_CSLS 通用驱动** — ISpeedLimited，设限速→确认→恢复默认（复用 CMS 85%） | P0 | 2d |
| REQ-DRV-03 | **Modbus_VD 通用驱动** — IDetectable，1Hz 采集 + 三层存储 | P0 | 2.5d |
| REQ-DRV-04 | **Modbus_CER0 通用驱动** — IWeatherable，多参数轮询 + 阈值告警 | P0 | 3d |
| REQ-DRV-05 | **TCP_ET_Monitor 通用驱动** — ICallable，SIP 事件监听 + 心跳 + CDR | P1 | 2d |
| REQ-DRV-06 | **Modbus 通用基础驱动** — 抽象 RTU/ASCII/TCP 编解码，配置驱动 | P0 | 2d |

### 首期厂商驱动（共 6 个）

| 编号 | 驱动命名 | 厂商 | 协议 | 优先级 | 估算 |
|:---:|------|------|------|:---:|:---:|
| REQ-VDR-01 | `TCP_CMS_DIANMING` | 电明 | TCP | P0 | 2d |
| REQ-VDR-02 | `TCP_CMS_SANSI` | 三思 | TCP | P0 | 2d |
| REQ-VDR-03 | `TCP_CSLS_DIANMING` | 电明 | TCP | P0 | 1d |
| REQ-VDR-04 | `TCP_CSLS_SANSI` | 三思 | TCP | P0 | 1d |
| REQ-VDR-05 | `MODBUS_CER0_VAISALA` | Vaisala | Modbus+ASCII | P0 | 3d |
| REQ-VDR-06 | `RS485_VD_WAVETRONIX` | Wavetronix | RS485私有 | P0 | 4d |

### 数据策略

| 编号 | 需求 | 优先级 | 估算 |
|:---:|------|:---:|:---:|
| REQ-DAT-01 | **VD 三层存储** — L1 upsert + L2 内存KV聚合 + L3 持久化聚合 | P0 | 5d |
| REQ-DAT-02 | **ET 独立心跳** — SIP 周期心跳 5-10s，3 周期丢失去触发告警 | P1 | 1d |
| REQ-DAT-03 | **CMS/CSLS 指令审计链** — 时间/操作人/设备/指令/预期/回读/确认 七元组 | P0 | 3d |

### 指标埋点

| 编号 | 需求 | 优先级 | 估算 |
|:---:|------|:---:|:---:|
| REQ-MET-01 | **CMS 指标** — 下发成功率、指令确认率、响应时间、在线率 | P0 | 1.5d |
| REQ-MET-03 | **VD 指标** — 数据完整率、在线率、延迟、频率偏差 | P0 | 1.5d |
| REQ-MET-04 | **CER0 指标** — 数据完整率、在线率、阈值告警频次 | P0 | 1d |
| REQ-MET-05 | **ET 指标** — 在线率、电池、信号强度、摘机频次 | P1 | 1d |
| REQ-MET-06 | **统一指标总线** — Prometheus 兼容端点，Grafana 面板 | P0 | 2d |

## 7. 关键流程图 / UI 设计稿

### 三层驱动抽象架构

```
┌────────────── LAYER 3: 设备能力接口 ──────────────┐
│ IDisplayable   ISpeedLimited   IDetectable        │
│ ├display()     ├setLimit()     ├getFlowData()     │
│ ├preview()     ├confirmLimit() ├getSpeedData()    │
│ ├confirm()     ├resetDefault() └getOccupancy()    │
│ └getStatus()   └getStatus()                       │
│ ICallable      IWeatherable                       │
│ ├onHookOff()   ├getTemperature()                  │
│ ├onHookOn()    ├getHumidity()                     │
│ ├getBattery()  ├getWindSpeed()                    │
│ └getSignal()   ├getVisibility()                   │
│                └getRoadSurface()                   │
├────────────── LAYER 2: 协议适配层 ─────────────────┤
│ TCPProtocol    ModbusProtocol    SIPProtocol       │
│ 连接/心跳/重连/超时/编解码                           │
├────────────── LAYER 1: 传输层 ──────────────────────┤
│ TCP Transport  UDP Transport  Serial(RS485)        │
└────────────────────────────────────────────────────┘
```

### CMS 指令流程

```
操作员→编辑情报→预览(渲染像素模拟)→确认→
一键下发→设备ACK→回读校验→比对成功→审计日志写入
```

### CSLS 自动联动

```
CER0能见度<200m → 查询关联CSLS → setLimit(60km/h)→ACK+回读→通知→
能见度≥500m → resetDefault()→ACK+回读→恢复日志
```

### VD 三层存储数据流

```
VD 200台×1Hz → Modbus_VD驱动(解析) → DataRouter →
  ├─ L1: upsert实时快照(仪表盘)
  ├─ L2: 内存KV 5s粒度聚合(趋势查询)
  └─ L3: SQLite/TSDB 1min/5min/1h持久化(历史分析)
```

### ET 应急响应

```
摘机 → SIP INVITE → 弹窗+响铃 → 语音直连(旁路) →
心跳+CDR → 地图定位桩号 → 挂机 → BYE → CDR写入
```

## 8. Non-goals（明确不做什么）

| # | 不在范围内 | 原因 |
|:---:|------|------|
| NG-01 | 设备固件 OTA 升级 | 安全评估未完成 |
| NG-02 | 音频流转发/混音 | ET 语音旁路是架构设计决策，永久不做 |
| NG-03 | 视频监控设备 (CCTV/RTSP/GB28181) | 独立子系统规划 |
| NG-04 | 第三方驱动市场/插件商店 | v1.5+ 评估 |
| NG-05 | 设备自动发现 (mDNS/DHCP) | 高速设备多为静态 IP |
| NG-06 | 水平扩展(多实例负载均衡) | v2.0 评估 |
| NG-07 | AI 辅助协议逆向 | 实验室阶段 |
| NG-08 | GB/T 标准化协议(CSLS/ET) | 等标准发布 |

## 9. 时间线 & 里程碑

| 里程碑 | 周次 | 交付物 | 验收标准 |
|------|:---:|------|------|
| **M1** v0.1.0-alpha | Week 4 | 三层框架 + 6 通用驱动 + DriverRegistry | 通用驱动通过模拟设备单元测试 |
| **M2** v0.2.0-beta | Week 8 | 首期 6 厂商驱动 + VD 三层存储 + P0 指标 | 50km/285 设备模拟 72h 无崩溃 |
| **M3** v0.3.0-rc | Week 12 | 第二阶段 5 厂商 + ET 全功能 + 性能调优 | VD 完整率 ≥ 99.5%，离线检测 ≤ 30s |

---

## ✅ 行动清单

| # | 行动 | 负责方 | 时间窗 |
|---|------|--------|--------|
| 1 | 确认 HighwayView 技术栈选型（Go/Rust/其他），驱动框架语言对齐 | 技术负责人 | 立即 |
| 2 | 获取 Wavetronix 私有 RS485 协议文档 / Vaisala Modbus 寄存器映射表 | 采购/商务 | Week 1 前 |
| 3 | 设计并冻结五类 Capability Interface 接口签名 | 架构师 | Week 1 |
| 4 | 实现 Layer 2 协议适配层（TCP + Modbus + SIP）核心框架 | 工程 | Week 1-2 |
| 5 | 并行开发 TCP_CMS 和 Modbus_VD 两个通用驱动 | 工程 | Week 3-4 |
| 6 | 实现 VD 三层存储策略（先 L1+L2 验证性能，再 L3） | 工程 | Week 5-6 |
| 7 | 首期 6 个厂商驱动集成测试（电明×2 + 三思×2 + Vaisala + Wavetronix） | 工程 | Week 7-8 |
| 8 | P0 指标埋点 + Prometheus 端点 + Grafana Dashboard 模板 | 工程 | Week 6-7 |
| 9 | 10 个待确认问题逐一评审并形成决议 | 产品/架构/法务 | 下次评审会 |
| 10 | 后续阶段厂商在路线图中同步锁定（纳入 v0.3.0） | 主理人 | M2 前 |

---

## ⚠️ 待确认 / 假设 / Non-goals

### 待确认（10 项）

| # | 问题 | 提议 |
|:---:|------|------|
| Q-01 | HighwayView 主项目技术栈？ | Go→goroutine+channel；Rust→tokio |
| Q-02 | Layer 3 持久化选型：SQLite 分区表 vs TSDB？ | 建议 SQLite 分区表优先 + 可选 TSDB 插件 |
| Q-03 | Wavetronix 私有协议文档可获得性？ | 提前联系厂商，无文档则降为 P1 |
| Q-04 | Device ID 与 Location ID 分离时机？ | v1.0 预留字段，v1.5 正式分离 |
| Q-05 | ET SIP 栈：自建 vs 集成 Kamailio？ | 建议自建轻量 SIP 栈（仅 INVITE/BYE/NOTIFY/REGISTER） |
| Q-06 | CSLS 自动联动是否需要人工确认？ | 自动执行+后置通知+一键回滚，关键路段可选确认模式 |
| Q-07 | 首期部署确定 50km/285 设备为基准？ | 按此设计，预留 2x 扩展 |
| Q-08 | 厂商 License 合规？ | 优先公开协议文档，逆向需法务审核 |
| Q-09 | CMS 预设模板由谁维护？ | 运营提供首批 20 个模板 |
| Q-10 | 首期是否需多路段隔离？ | v1.0 单路段，v2.0 namespace 隔离 |

### 假设

- 电明/三思设备的 TCP 协议帧格式基于 GB/T 34428.3 且文档可获取
- Vaisala Modbus 寄存器映射表由厂商提供
- Wavetronix 协议文档可获取（最大风险点，若不成立则工作量翻倍）
- 50km/285 设备是首期部署的确定规模
- SQLite + 内存 KV 的三层存储方案能支撑 200 台 VD × 1Hz 数据流

---

## 📚 数据来源 & 成员产出索引

- **瑞思（用户研究员）**：设备操作模式三分类（写控/读采/事件）、接入优先级排序、5 则用户故事、命名规范反馈
- **竞析（竞品分析师）**：GB/T 34428 标准映射、厂商×协议矩阵（6 类 26-37 厂商）、三层抽象架构设计、竞品驱动架构对比（ThingsBoard/Node-RED/FUXA/IoTGateway）
- **数析（数据分析师）**：数据量评估（VD 占 99.9%）、SQLite 瓶颈提前预警（~150 台 VD）、三层存储策略、P0 指标矩阵、29 人天工作量估算
- **析客（需求分析师）**：完整 PRD 撰写 — 33 项需求（架构 5 + 驱动 6 + 厂商 8 + 数据 5 + 命名 3 + 指标 6）、12 周里程碑、10 项待确认问题

---

> 本报告由产品战略团队 AI 协作生成，重要决策请由产品负责人审定。
