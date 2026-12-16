# ZCache 演进路线图与现代化改造指南

本文档面向准备在 **ZCache** 现有架构骨架之上继续完善缓存引擎、或将其迁移至现代跨平台 `.NET`（如 `.NET 8` / Unity `.NET Standard 2.1`）的开发者，梳理清晰的四阶段演进路线与可直接复用的改造参考方案。

---

## 目录

- [1. 演进路线总览](#1-演进路线总览)
- [2. Phase 1：补齐连接池配置与线程安全初始化](#2-phase-1补齐连接池配置与线程安全初始化)
- [3. Phase 2：落地三代 `RedisStorageVersion` 统一存储引擎](#3-phase-2落地三代-redisstorageversion-统一存储引擎)
- [4. Phase 3：接入 Protobuf 双序列化器与 `ArrayPool<byte>` 零 GC 管道](#4-phase-3接入-protobuf-双序列化器与-arraypoolbyte-零-gc-管道)
- [5. Phase 4：跨平台 SDK-Style 工程升级与 Redis 驱动选型注意事项](#5-phase-4跨平台-sdk-style-工程升级与-redis-驱动选型注意事项)

---

## 1. 演进路线总览

```mermaid
flowchart LR
    P0["当前基线 (v0.1)\n工具链完备 + Redis 元数据骨架"] --> P1["Phase 1 (v0.2)\nRedisPoolSetting & 连接池闭环"]
    P1 --> P2["Phase 2 (v0.5)\nDefault / Hash / HashMutilKeyMap\n三代实体 CRUD 引擎"]
    P2 --> P3["Phase 3 (v0.8)\nProtobuf + ArrayPool 零 GC 序列化\n+ 本地 L1/Redis L2 二级缓存"]
    P3 --> P4["Phase 4 (v1.0)\nMulti-Target (net461/netstandard2.0/net8.0)\n+ 无配额限制驱动抽象"]
```

---

## 2. Phase 1：补齐连接池配置与线程安全初始化

### 2.1 修复 `RedisConnectionPool.InitRedis()` 原型空引用隐患
在当前 [`RedisConnectionPool.cs`](../ZCacheProj/ZCacheProj/src/Redis/RedisConnectionPool.cs) 第 36 行中：
```csharp
info = "".ParseJson<RedisInfo>(); // 空字符串反序列化返回 default(RedisInfo)，即 null
info.HashCode = hashCode;         // 直接赋值会触发 NullReferenceException
```
**标准修复方式**：从 Redis `__ServerInfo` Hash 中读取历史注册记录，若不存在则 `?? new RedisInfo()` 实例化新对象，并取消 `info.ServerHost = host;` 的注释。

### 2.2 充实 `RedisPoolSetting` 配置模型
建议在 [`RedisPoolSetting.cs`](../ZCacheProj/ZCacheProj/src/Redis/RedisPoolSetting.cs) 中补齐以下标准生产配置项：

```csharp
namespace ZCacheProj.Redis
{
    public class RedisPoolSetting
    {
        /// <summary>主库读写连接地址（支持 password@ip:port 格式）</summary>
        public string Host { get; set; } = "127.0.0.1:6379";

        /// <summary>从库只读连接地址（为空时默认复用主库 Host）</summary>
        public string ReadOnlyHost { get; set; }

        /// <summary>最大写连接池容量</summary>
        public int MaxWritePoolSize { get; set; } = 50;

        /// <summary>最大读连接池容量</summary>
        public int MaxReadPoolSize { get; set; } = 100;

        /// <summary>连接超时时间（毫秒）</summary>
        public int ConnectTimeout { get; set; } = 3000;

        /// <summary>连接池获取客户端等待超时（毫秒）</summary>
        public int PoolTimeOut { get; set; } = 2000;

        /// <summary>默认 Redis 数据库索引 (0-15)</summary>
        public long DbIndex { get; set; } = 0;

        /// <summary>指定客户端存储协议版本</summary>
        public RedisStorageVersion ClientVersion { get; set; } = RedisStorageVersion.Hash;
    }
}
```

---

## 3. Phase 2：落地三代 `RedisStorageVersion` 统一存储引擎

建议新增 `ICacheStorageAdapter` 接口，按 `RedisInfo.ClientVersion` 使用策略模式（Strategy Pattern）路由不同的存储实现：

| 策略实现类 | 对应枚举值 | Redis Key 命名规范建议 | 核心指令组合 |
| :--- | :---: | :--- | :--- |
| `DefaultKvStorageAdapter` | `Default (0)` | `$"${entityName}_{primaryKey}"` | `GET` / `SET` / `DEL` / `MGET` |
| `EntityHashStorageAdapter` | `Hash (5)` | HashId: `$"${entityName}"`<br>Field: `primaryKey` | `HGET` / `HSET` / `HDEL` / `HMGET` |
| `MultiKeyHashStorageAdapter` | `HashMutilKeyMap (7)` | 主数据 HashId: `$"${entityName}"` (`Field = "{parentId}_{subId}"`)<br>索引 SetKey: `$"%{entityName}:{parentId}"` | 写入时使用 **Lua 脚本或 Pipeline** 原子执行 `HSET` + `SADD`；按父键查询时 `SMEMBERS` + `HMGET` |

> **工程红线**：在 `HashMutilKeyMap (7)` 模式下，“更新主数据 Hash”与“维护父键二级索引 Set”必须放在同一个 **Redis Lua 脚本** 或事务 Pipeline 中执行，防止进程崩溃导致产生悬空脏索引（Phantom Index）。

---

## 4. Phase 3：接入 Protobuf 双序列化器与 `ArrayPool<byte>` 零 GC 管道

当前 `RedisInfo.SerializerType` 已明确预留了 `"Json Or Protobuf, Default is Protobuf"` 的演进方向，且工程已引用 `System.Buffers` 与 `System.Memory`。

推荐引入一套统一的 `ISerializer` 抽象：

```csharp
using System;
using System.Buffers;

public interface ICacheSerializer
{
    string Name { get; } // "Json" or "Protobuf"
    byte[] Serialize<T>(T value);
    int SerializeToBuffer<T>(T value, IBufferWriter<byte> writer);
    T Deserialize<T>(ReadOnlySpan<byte> payload);
}
```

- **JSON 模式**：包装现有的 `JsonUtils.SerializeCustom` / `JsonUtils.DeserializeCustom<T>`，适合调试服、GM 后台联动与低频配置表缓存；
- **Protobuf 模式**：集成 `protobuf-net`，结合 `ArrayPool<byte>.Shared.Rent(initialCapacity)` 将实体直接序列化进租借数组并写入底层 Redis `IRedisNativeClient`（`byte[]` 原生接口，跳过 UTF-8 `string` 中转），可将高频存档场景下的托管堆内存分配降低 **80% 以上**。

---

## 5. Phase 4：跨平台 SDK-Style 工程升级与 Redis 驱动选型注意事项

### 5.1 `ServiceStack.Redis v5.4.0` 商业配额特别提醒

> **⚠️ 重要合规与稳定性提示**：
> 当前 `ZCacheProj.csproj` 引用的 `ServiceStack.Redis 5.4.0` 属于 ServiceStack v4+ 商业授权版本。在未配置商业 License Key 的情况下，其内置免费配额限制为 **每小时最多 6,000 次 Redis 请求**，超出后会抛出 `LicenseException`！

在将 ZCache 推向高并发生产环境时，建议采取以下三种方案之一：
1. **推荐方案（现代全异步 & MIT 免费开源）**：通过抽象 `IRedisClientProvider` 接口，将底层驱动切换至 **[`StackExchange.Redis`](https://github.com/StackExchange/StackExchange.Redis)** 或 **[`FreeRedis`](https://github.com/2881099/FreeRedis)**（均采用 MIT 协议，无任何请求次数限制，原生支持 Redis Cluster 集群、Sentinel 哨兵与 `async/await` 异步管线）。
2. **轻量兼容方案**：若已有 ServiceStack 商业授权密钥，在进程启动处调用 `Licensing.RegisterLicense(...)` 注册。

### 5.2 升级为现代 SDK-Style 多目标框架 `.csproj`
将传统 `.NET Framework 4.6.1` 的 `ZCacheProj.csproj` 迁移至 SDK-Style 格式后，同一套源码可同时编译产出多平台包：

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFrameworks>net461;netstandard2.0;net8.0</TargetFrameworks>
    <RootNamespace>ZCacheProj</RootNamespace>
    <GenerateDocumentationFile>true</GenerateDocumentationFile>
    <LangVersion>latest</LangVersion>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="Newtonsoft.Json" Version="13.0.3" />
    <PackageReference Include="System.Memory" Version="4.5.5" Condition="'$(TargetFramework)' != 'net8.0'" />
  </ItemGroup>
</Project>
```

这样可以同时无缝支持：
- 传统 Windows `.NET Framework 4.6.1+` 游戏服务端；
- **Unity 2021+ / 6**（`.NET Standard 2.1`）客户端或 Dedicated Server；
- Linux Docker 容器化部署的高性能 **`.NET 8 / .NET 9`** 云原生后台服务。
