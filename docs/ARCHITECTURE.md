# ZCache 系统架构与设计原理深度解析

本文档深入拆解 **ZCache** 的整体分层架构、三代演进式 Redis 实体存储模型（`RedisStorageVersion`）、分布式服务节点指纹机制（`RedisInfo`）、双轨序列化设计以及底层内存缓冲预留体系。

---

## 目录

- [1. 架构设计目标](#1-架构设计目标)
- [2. 分层架构详解](#2-分层架构详解)
- [3. Redis 三代实体存储模型演进 (`RedisStorageVersion`)](#3-redis-三代实体存储模型演进-redisstorageversion)
  - [3.1 第一代：`Default = 0`（单 Key-Value 整包模式）](#31-第一代default--0单-key-value-整包模式)
  - [3.2 第二代：`Hash = 5`（实体 Hash 存储模式）](#32-第二代hash--5实体-hash-存储模式)
  - [3.3 第三代：`HashMutilKeyMap = 7`（Hash 存储 + 复合主键二级索引映射）](#33-第三代hashmutilkeymap--7hash-存储--复合主键二级索引映射)
  - [3.4 三代存储方案横向对比矩阵](#34-三代存储方案横向对比矩阵)
- [4. 服务节点指纹识别与拓扑元数据 (`RedisInfo`)](#4-服务节点指纹识别与拓扑元数据-redisinfo)
- [5. 双轨序列化与低 GC 内存基座设计](#5-双轨序列化与低-gc-内存基座设计)
- [6. 连接池调度状态机蓝图](#6-连接池调度状态机蓝图)

---

## 1. 架构设计目标

在游戏服务端（如分区分服逻辑服、大厅服、中心数据服）与高并发业务后台中，应用层直接裸写 Redis 字符串命令往往面临三大典型痛点：

1. **存储结构演进断层**：早期使用单一 `STRING` 存放整表/整实体 JSON，后期数据膨胀后想拆分为 `HASH` 按主键或复合键检索时，缺乏客户端协议版本号隔离与平滑迁移标识。
2. **同机多实例冲突与溯源困难**：同一台物理机或容器宿主机上部署多个不同区服（不同运行目录）的服务进程连接同一个 Redis 集群时，缺乏能同时区分“机器 + 部署目录”的确定性实例指纹。
3. **时间格式与传输编码碎片化**：不同服务节点操作系统区域设置（Locale）不同导致 `DateTime` JSON 序列化格式不一致；URL 回调传参时标准 Base64 的 `+`、`/`、`=` 引发转义错误或 `%XX` 编码膨胀。

**ZCache** 正是围绕上述工程痛点构建的轻量级缓存基础设施底座。

---

## 2. 分层架构详解

ZCache 内部划分为两个核心命名空间、四个职责正交的逻辑层次：

```mermaid
flowchart TB
    subgraph L4["第 4 层：缓存会话与节点调度层 (ZCacheProj.Redis)"]
        Pool["RedisConnectionPool\n实例指纹初始化 & 客户端连接池入口"]
        Setting["RedisPoolSetting\n连接池端点、容量与超时配置载体"]
    end

    subgraph L3["第 3 层：协议元数据与存储拓扑层 (ZCacheProj.Redis)"]
        Info["RedisInfo\n节点 HashCode / 启动时间 / 序列化策略 / 主从拓扑"]
        Version["RedisStorageVersion\nDefault(0) | Hash(5) | HashMutilKeyMap(7)"]
    end

    subgraph L2["第 2 层：序列化与语言扩展层 (ZCacheProj)"]
        Json["JsonUtils\n自定义 IsoDateTimeConverter & Converter 链"]
        Ext["ObectExtend\nstring.ParseJson<T>() 流畅扩展"]
    end

    subgraph L1["第 1 层：密码学、编码与运行时原语层 (ZCacheProj)"]
        Crypto["CryptoHelper\nMD5 / SHA1 / DES / AES-128(Rijndael) / URL Base64"]
        MathU["MathUtils\nAppDomain RuntimePath 缓存 & Hex MD5"]
    end

    Pool --> Info
    Pool -.-> Setting
    Info --> Version
    Pool --> Ext
    Pool --> MathU
    Ext --> Json
    MathU --> Crypto
```

| 层次 | 命名空间 | 核心职责 | 包含文件 |
| :--- | :--- | :--- | :--- |
| **L1 原语层** | `ZCacheProj` | 提供零外部业务耦合的哈希摘要、对称加密、URL 安全编码与进程运行时路径缓存 | `src/CryptoHelper.cs`<br>`src/Extension/MathUtils.cs` |
| **L2 序列化层** | `ZCacheProj` | 封装 `Newtonsoft.Json`，统一跨服务器标准时间格式（精确到秒）并提供 `string` 反序列化扩展语法糖 | `src/Extension/JsonUtils.cs`<br>`src/Extension/ObectExtend.cs` |
| **L3 协议元数据层** | `ZCacheProj.Redis` | 定义 Redis 实体存储协议版本枚举、服务实例自描述元数据模型及主从节点预留拓扑 | `src/Redis/RedisInfo.cs`<br>`src/Redis/RedisConnectionPool.cs` |
| **L4 连接池调度层** | `ZCacheProj.Redis` | 负责节点连接初始化指纹计算，承载 `ServiceStack.Redis` 读写分离连接池生命周期管理 | `src/Redis/RedisConnectionPool.cs`<br>`src/Redis/RedisPoolSetting.cs` |

---

## 3. Redis 三代实体存储模型演进 (`RedisStorageVersion`)

在 [`RedisConnectionPool.cs`](../ZCacheProj/ZCacheProj/src/Redis/RedisConnectionPool.cs) 中，`RedisStorageVersion` 枚举明确定义了三代存储协议版本号（`0`、`5`、`7`，沿用了经典游戏服务端缓存引擎的版本代际演进设计）：

```csharp
public enum RedisStorageVersion
{
    Default = 0,          // 第一代：基础单键存储版本
    Hash = 5,             // 第二代：实体采用 Redis Hash 结构存储（RedisInfo 默认版本）
    HashMutilKeyMap = 7   // 第三代：实体采用 Redis Hash 存储 + 复合多键映射索引查找
}
```

下面通过数据结构示意图详细对比三代存储模型在 Redis 内部的物理布局差异。

### 3.1 第一代：`Default = 0`（单 Key-Value 整包模式）

每个实体或整张聚合集合直接作为单个 Redis `STRING` 键存放序列化后的字节流/JSON：

```text
Redis Key (STRING)                         Redis Value
─────────────────────────────────────────  ───────────────────────────────────────────────────
"$PlayerProfile_10086"                  => "{\"UserId\":10086,\"Nick\":\"Vern\",\"Lv\":60}"
```

- **优点**：实现最简单，`GET` / `SET` 一次往返即可完成单键读写。
- **局限**：
  - 当按表/集合聚合存储时，修改单条子记录必须整包反序列化再全量回写（严重读写放大）；
  - 当拆分为海量顶层 Key 时，Redis 全局 Key 字典（`dictEntry`）元数据内存开销陡增，且难以批量扫描同类实体。

### 3.2 第二代：`Hash = 5`（实体 Hash 存储模式）

**`RedisInfo` 构造函数默认启用的标准版本（`ClientVersion = RedisStorageVersion.Hash`）**。同类实体收敛到以**实体类型名**命名的 Redis `HASH` 容器中，Hash 的 `Field` 为主键 ID，`Value` 为序列化后的单条实体数据（JSON 或 Protobuf）：

```text
Redis Key (HASH)        Hash Field (PK)    Hash Value (Serialized Entity)
──────────────────────  ─────────────────  ───────────────────────────────────────────────────
"$PlayerProfile"        "10086"         => <Json / Protobuf Bytes of Player 10086>
                        "10087"         => <Json / Protobuf Bytes of Player 10087>
```

- **核心收益**：
  - **显著压缩全局 Key 数量**：数万条同表实体只占用 1 个顶层 Redis Key，极大降低 Redis 键空间内存开销；
  - **O(1) 单实体定点读写**：通过 `HGET $PlayerProfile 10086` 与 `HSET $PlayerProfile 10086 <payload>` 即可原子更新单条记录，消除整包读写放大；
  - **天然支持按表全量预热/巡检**：支持 `HLEN` 统计在线缓存条数、`HSCAN` 渐进式遍历冷数据落库。

### 3.3 第三代：`HashMutilKeyMap = 7`（Hash 存储 + 复合主键二级索引映射）

在游戏背包、邮件、好友、装备等典型一对多子表场景中，业务查询既需要**“按玩家 ID 查名下所有道具”**（父键聚合查询），又需要**“按 `(UserId, ItemUid)` 定点更新某一件装备”**（复合主键更新）。

`HashMutilKeyMap (v7)` 引入了 **“二级索引映射表 + 实体主 Hash 表”** 的双层拓扑：

```mermaid
flowchart LR
    Query["业务查询:\nUserId = 10086 的所有背包物品"] --> IdxHash["二级索引 Hash / Set\nKey: %PlayerItem_Index:10086\nFields: [item_9001, item_9002]"]
    IdxHash -->|"HMGET 批量定位复合键"| DataHash["实体主数据 Hash\nKey: $PlayerItem\nField '10086_9001' => <Item 9001 Payload>\nField '10086_9002' => <Item 9002 Payload>"]
```

- **核心收益**：
  - 彻底避免了在百万级 Hash 中执行全表 `HSCAN` 过滤某个玩家数据的慢查询灾难；
  - 单件装备发生强化/消耗时，仅需 `HSET $PlayerItem 10086_9001 <new_payload>`，无需重写该玩家背包里的其余几百件道具。

### 3.4 三代存储方案横向对比矩阵

| 评估维度 | `Default (0)` | `Hash (5)` *(默认)* | `HashMutilKeyMap (7)` |
| :--- | :--- | :--- | :--- |
| **底层 Redis 结构** | `STRING` | `HASH` | `HASH`（主数据）+ `HASH/SET`（多键索引） |
| **顶层 Key 膨胀度** | 高（与实体总数成正比）或单键超大包 | 极低（与实体类型数成正比） | 低（按主表 + 父键分组索引） |
| **单主键查询复杂度** | `O(1)` (`GET`) | `O(1)` (`HGET`) | `O(1)` (`HGET`) |
| **父键关联子集查询** | 需 `KEYS/SCAN` 或整包读取 | 需 `HSCAN` 遍历过滤 | **`O(K)` 索引直达 + `HMGET` 批量拉取** |
| **单条更新写放大** | 若整包存储则写放大极高 | 无写放大（仅写单 Field） | 无写放大（仅更新单 Field，增删时同步维护索引） |
| **典型适用业务** | 全局配置、独立会话 Token | 玩家主档、公会主表、全局排行榜实体 | 玩家背包、装备槽、邮件列表、任务进度子表 |

---

## 4. 服务节点指纹识别与拓扑元数据 (`RedisInfo`)

在分布式或多区服部署环境中，多个应用进程往往共用同一个 Redis 实例或集群。[`RedisConnectionPool.InitRedis()`](../ZCacheProj/ZCacheProj/src/Redis/RedisConnectionPool.cs) 与 [`RedisInfo.cs`](../ZCacheProj/ZCacheProj/src/Redis/RedisInfo.cs) 设计了一套轻量级**节点自标识协议**：

```mermaid
sequenceDiagram
    participant Boot as 服务进程启动
    participant DNS as System.Net.Dns
    participant Math as MathUtils
    participant Crypto as CryptoHelper
    participant Info as RedisInfo

    Boot->>DNS: Dns.GetHostName() 获取机器主机名 (host)
    Boot->>Math: MathUtils.RuntimePath 获取当前进程基目录 (serverPath)
    Note over Math: 首次读取 AppDomain.CurrentDomain.SetupInformation.ApplicationBase 并静态缓存
    Boot->>Math: ToHexMd5Hash(host + serverPath)
    Math->>Crypto: ToMd5Hash(UTF8 Bytes)
    Crypto-->>Boot: 返回 32 位小写十六进制节点唯一指纹 (hashCode)
    Boot->>Info: 写入 HashCode / ServerPath / ServerHost / StarTime / ClientVersion
```

### 为什么用 `HostName + RuntimePath` 计算节点指纹？

- 若只用 `HostName` 或内网 IP：同一台服务器上部署 `GameServer_Zone1`（`D:\Servers\Zone1\`）与 `GameServer_Zone2`（`D:\Servers\Zone2\`）时会发生身份覆盖。
- 若使用随机 `Guid.NewGuid()`：进程重启后指纹变化，无法在 Redis 注册中心识别出“这是原 `Zone1` 节点重启恢复”。
- **`MD5(HostName + RuntimePath)`** 兼具**空间唯一性**（同机不同目录指纹不同、不同机器同目录指纹不同）与**重启幂等性**（同一节点重启后指纹恒定不变），非常适合作为 Redis `__ServerInfo` 注册表的 Field 键。

此外，`RedisInfo` 中还预留了：
- `SerializerType`：标记当前节点产出的缓存载荷格式（`"Json"` 或 `"Protobuf"`，注释约定默认向 `"Protobuf"` 演进），防止异构节点反序列化错位；
- `SlaveSet`（源码中已预留结构注释 `Dictionary<string, RedisInfo>`）：用于主从缓存节点（Master-Slave）拓扑注册与状态追踪。

---

## 5. 双轨序列化与低 GC 内存基座设计

从 [`ZCacheProj.csproj`](../ZCacheProj/ZCacheProj/ZCacheProj.csproj) 的程序集引用与 `RedisInfo.SerializerType` 的设计中，可以清晰看到 ZCache 的**双轨序列化架构**：

1. **开发期 / 运维可读轨（`JsonUtils` + `Newtonsoft.Json 12.0.1`）**
   - 已完整实现。通过内置 `IsoDateTimeConverter { DateTimeFormat = "yyyy'-'MM'-'dd' 'HH':'mm':'ss" }`，强制所有 `DateTime` 字段输出统一的 `2026-12-16 15:30:00` 格式，彻底规避 ISO-8601 带时区尾巴或美式/中式斜杠日期在不同机器上反序列化失败的问题，且在 Redis GUI 工具（如 Another Redis Desktop Manager）中可直接肉眼排查线上数据。
2. **生产期 / 高吞吐二进制轨（`Protobuf` + `System.Memory` / `System.Buffers`）**
   - 工程已预先引入 `System.Buffers (4.4.0)`、`System.Memory (4.5.1)`、`System.Numerics.Vectors (4.4.0)` 与 `System.Runtime.CompilerServices.Unsafe (4.5.0)`。
   - 在高频帧循环或万人同服高频存档写回场景下，可配合 `ArrayPool<byte>.Shared` 租借可复用字节缓冲区承载 Protobuf 二进制流，避免每次 `HSET` 产生大量短生命周期 `byte[]` 与 `string` 分配，从而显著降低 Gen0/Gen2 GC 停顿（STW）。

---

## 6. 连接池调度状态机蓝图

围绕工程已引入的 `ServiceStack.Redis 5.4.0` 驱动，`RedisConnectionPool` 与 `RedisPoolSetting` 规划的标准连接池生命周期如下：

```mermaid
stateDiagram-v2
    [*] --> Uninitialized
    Uninitialized --> Initializing: 加载 RedisPoolSetting 配置
    Initializing --> Fingerprinting: 计算 MD5(HostName + RuntimePath)
    Fingerprinting --> PoolReady: 创建 PooledRedisClientManager\n并校验/写入 RedisInfo 节点元数据
    PoolReady --> AcquiringReadWrite: GetClient() (主库写/强一致读)
    PoolReady --> AcquiringReadOnly: GetReadOnlyClient() (从库读分离)
    AcquiringReadWrite --> PoolReady: using 块结束 Dispose() 自动归还连接
    AcquiringReadOnly --> PoolReady: using 块结束 Dispose() 自动归还连接
    PoolReady --> Degraded: 连接超时 / Socket 异常重连
    Degraded --> PoolReady: 自动重连恢复
    PoolReady --> [*]: 进程优雅停机 Dispose 连接池
```

> 有关如何基于当前骨架在业务项目中补齐完整的 `PooledRedisClientManager` 读写代码，请继续阅读 **[实战接入指南 (`docs/USAGE_GUIDE.md`)](./USAGE_GUIDE.md)** 与 **[演进路线图 (`docs/ROADMAP_AND_MODERNIZATION.md`)](./ROADMAP_AND_MODERNIZATION.md)**。
