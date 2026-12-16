# ZCache 实战接入指南与代码示例集

本文档提供 **ZCache** 在实际 C# / .NET 服务端与游戏后台项目中的完整接入步骤与多场景实战代码示例。

---

## 目录

- [1. 接入方式与工程构建](#1-接入方式与工程构建)
- [2. 场景一：JSON 序列化与标准时间格式化](#2-场景一json-序列化与标准时间格式化)
- [3. 场景二：缓存键摘要、配置热更校验与加盐哈希](#3-场景二缓存键摘要配置热更校验与加盐哈希)
- [4. 场景三：对称加解密实战（DES 与 AES-128/Rijndael）](#4-场景三对称加解密实战des-与-aes-128rijndael)
- [5. 场景四：HTTP 回调与 URL 安全编码](#5-场景四http-回调与-url-安全编码)
- [6. 场景五：结合 `ServiceStack.Redis` 实现 Hash 实体缓存完整闭环](#6-场景五结合-servicestackredis-实现-hash-实体缓存完整闭环)

---

## 1. 接入方式与工程构建

你可以根据宿主项目的架构选择以下两种接入方式之一：

### 方式 A：作为类库（DLL）编译引用
1. 在 Visual Studio 中打开 [`ZCacheProj/ZCacheProj.sln`](../ZCacheProj/ZCacheProj.sln)。
2. 若希望编译为类库供其他工程引用，右键 `ZCacheProj` 项目 → **属性（Properties）** → **应用程序（Application）** → 将 **输出类型（Output type）** 从 `控制台应用程序` 切换为 `类库（Class Library）`。
3. 执行 NuGet 包还原（Restore NuGet Packages）并生成 `Release` 版本，在业务工程中引用输出的 `ZCacheProj.dll` 及 `Newtonsoft.Json.dll`、`ServiceStack.Redis.dll`。

### 方式 B：直接嵌入源码（适合 Unity 服务端 / 轻量独立工具）
- 若仅需复用 **JSON 序列化与加密编码工具链**，直接拷贝 `src/CryptoHelper.cs` 与 `src/Extension/*.cs` 到目标项目（仅依赖 `Newtonsoft.Json`），开箱即用。

---

## 2. 场景一：JSON 序列化与标准时间格式化

在跨区服或前后端交互中，`JsonUtils` 默认将 `DateTime` 精确格式化为 `yyyy-MM-dd HH:mm:ss`：

```csharp
using System;
using System.Collections.Generic;
using Newtonsoft.Json.Converters;
using ZCacheProj;

public class PlayerCacheEntity
{
    public long PlayerId { get; set; }
    public string NickName { get; set; }
    public int VipLevel { get; set; }
    public DateTime LastLoginTime { get; set; }
}

public static class JsonDemo
{
    public static void Run()
    {
        var player = new PlayerCacheEntity
        {
            PlayerId = 10001,
            NickName = "Zvirtuosity",
            VipLevel = 5,
            LastLoginTime = new DateTime(2026, 12, 16, 20, 30, 45)
        };

        // 1. 标准序列化（输出时间格式固定为 "2026-12-16 20:30:45"）
        string json = JsonUtils.SerializeCustom(player);
        Console.WriteLine(json);

        // 2. 使用扩展方法一键反序列化
        PlayerCacheEntity loaded = json.ParseJson<PlayerCacheEntity>();

        // 3. 自定义时间格式（例如仅保留日期）
        string dateOnlyJson = JsonUtils.SerializeCustom(player, "yyyy-MM-dd");
        var loadedDateOnly = JsonUtils.DeserializeCustom<PlayerCacheEntity>(dateOnlyJson, "yyyy-MM-dd");

        // 4. 注入额外 JsonConverter（例如将枚举序列化为字符串名称而非数字）
        string enumAsStringJson = JsonUtils.Serialize(
            new { Mode = StringComparison.OrdinalIgnoreCase },
            new StringEnumConverter()
        );

        // 5. 空值安全保护（不会抛 NullReferenceException）
        string nullStr = null;
        PlayerCacheEntity safeNull = nullStr.ParseJson<PlayerCacheEntity>(); // 返回 null
    }
}
```

---

## 3. 场景二：缓存键摘要、配置热更校验与加盐哈希

```csharp
using System;
using System.Text;
using ZCacheProj;

public static class HashDemo
{
    public static void Run()
    {
        // 1. 生成固定长度的 UTF-8 MD5 缓存签名（32 位小写十六进制）
        string queryCondition = "zone=101&guild=8899&filter=active_top100";
        string cacheKey = "rank:query:" + MathUtils.ToHexMd5Hash(queryCondition);

        // 2. 带业务盐值的接口请求签名（防参数篡改）
        string apiPayload = "uid=10001&gold=500&ts=1797494400";
        string appSecret  = "ServerInternalSalt_2026";
        string sign = CryptoHelper.MD5_Encrypt(apiPayload, appSecret, Encoding.UTF8);

        // 3. 监测 JSON / CSV / XML 策划配置表文件是否发生热更新变更
        // 注意：ToFileMd5Hash 按 UTF-8 文本流读取并计算摘要，适合文本配置文件
        string configHash = CryptoHelper.ToFileMd5Hash(@"Configs\ItemTable.json");
        if (!string.IsNullOrEmpty(configHash))
        {
            Console.WriteLine($"ItemTable.json 当前版本摘要: {configHash}");
        }

        // 4. SHA-1 摘要计算（40 位小写十六进制，常用于 Webhook / 第三方 SDK 验签）
        string sha1 = CryptoHelper.SHA1_Encrypt("webhook_payload_body");
    }
}
```

---

## 4. 场景三：对称加解密实战（DES 与 AES-128/Rijndael）

`CryptoHelper` 提供两套对称加密方案：**新项目强烈推荐优先选用 `DES16_Encrypt / DES16_Decrypt`（底层为 128 位 Rijndael/AES，全程 UTF-8 编码）**。

```csharp
using System;
using ZCacheProj;

public static class SymmetricCryptoDemo
{
    public static void Run()
    {
        // =====================================================================
        // 推荐方案：16 字节密钥 Rijndael / AES-128 加解密（输出 Base64，支持中文与跨平台）
        // =====================================================================
        const string AesKey16 = "K9mP2xQ7vL4nR8wZ"; // 必须严格 16 字节 UTF-8
        const string AesIv16  = "A1b2C3d4E5f6G7h8"; // 必须严格 16 字节 UTF-8

        string secretJson = "{\"uid\":10001,\"role\":\"admin\",\"note\":\"跨服通行证\"}";
        string encryptedBase64 = CryptoHelper.DES16_Encrypt(secretJson, AesKey16, AesIv16);
        string decryptedJson   = CryptoHelper.DES16_Decrypt(encryptedBase64, AesKey16, AesIv16);

        if (decryptedJson == null)
        {
            Console.WriteLine("解密失败：密文已被篡改或密钥不匹配！");
        }

        // =====================================================================
        // 兼容方案：8 字节密钥传统 DES 加解密（输出大写 Hex 十六进制串）
        // 注意：自定义 key 必须为 8 个纯 ASCII 字符！
        // =====================================================================
        const string DesKey8 = "Abcd1234"; // 必须严格 8 个纯 ASCII 字符
        string hexCipher = CryptoHelper.DES_Encrypt("SessionTicket_10001", DesKey8);
        string rawTicket = CryptoHelper.DES_Decrypt(hexCipher, DesKey8);
    }
}
```

---

## 5. 场景四：HTTP 回调与 URL 安全编码

当加密后的 Base64 Token 或复杂查询参数需要拼入 HTTP GET URL（如充值回调、跨服跳转链接）时，标准 Base64 中的 `+`、`/`、`=` 极易在网关路由或表单解析时损坏：

```csharp
using System;
using ZCacheProj;

public static class UrlSafeEncodingDemo
{
    public static void Run()
    {
        // 1. HttpBase64Encode：将 UTF-8 字符串编码为无 + / = 的紧凑串（~ @ $）
        string callbackContext = "{\"orderId\":\"ORD_20261216_01\",\"ext\":\"a+b=c&d/e\"}";
        string safeToken = CryptoHelper.HttpBase64Encode(callbackContext);
        string url = $"https://pay.example.com/notify?ctx={safeToken}";

        // 接收端直接无损解码还原 JSON
        string decodedContext = CryptoHelper.HttpBase64Decode(safeToken);

        // 2. UrlParamUrlEncodeRun：不转 Base64，仅将参数值内的 + = & ? 替换为全角符号
        string rawFilter = "tag=SSR+UR&source=event?id=9";
        string escapedFilter = CryptoHelper.UrlParamUrlEncodeRun(rawFilter);
        // 结果: "tag＝SSR＋UR＆source＝event？id＝9"
        string restoredFilter = CryptoHelper.UrlParamUrlDecodeRun(escapedFilter);
    }
}
```

---

## 6. 场景五：结合 `ServiceStack.Redis` 实现 Hash 实体缓存完整闭环

工程已内置 `ServiceStack.Redis 5.4.0` 引用与 `RedisInfo` / `RedisStorageVersion` 模型。以下示例展示如何将 ZCache 现有组件与 `PooledRedisClientManager` 组合，快速落地一套完整的 **`Hash (v5)` 实体缓存读写服务**：

```csharp
using System;
using System.Net;
using ServiceStack.Redis;
using ZCacheProj;
using ZCacheProj.Redis;

public class GameEntityCacheService : IDisposable
{
    private const string ServerRegistryHashKey = "__ZCache:ServerNodes";
    private readonly PooledRedisClientManager _poolManager;
    public RedisInfo CurrentNode { get; }

    public GameEntityCacheService(string[] readWriteHosts, string[] readOnlyHosts = null)
    {
        _poolManager = new PooledRedisClientManager(
            readWriteHosts,
            readOnlyHosts ?? readWriteHosts,
            new RedisClientManagerConfig
            {
                MaxWritePoolSize = 32,
                MaxReadPoolSize = 64,
                AutoStart = true
            });

        // 使用 ZCache 内置指纹算法注册当前服务节点元数据
        string host = Dns.GetHostName();
        string runtimePath = MathUtils.RuntimePath;
        CurrentNode = new RedisInfo
        {
            HashCode = MathUtils.ToHexMd5Hash(host + runtimePath),
            ClientVersion = RedisStorageVersion.Hash,
            ServerHost = host,
            ServerPath = runtimePath,
            SerializerType = "Json",
            StarTime = DateTime.Now
        };

        RegisterNode();
    }

    private void RegisterNode()
    {
        using (IRedisClient client = _poolManager.GetClient())
        {
            client.SetEntryInHash(
                ServerRegistryHashKey,
                CurrentNode.HashCode,
                JsonUtils.SerializeCustom(CurrentNode));
        }
    }

    /// <summary>
    /// 按 RedisStorageVersion.Hash (v5) 规范写入单个实体：
    /// HashId = "$" + typeof(T).Name, Field = entityId
    /// </summary>
    public void SetEntity<T>(string entityId, T entity) where T : class
    {
        if (string.IsNullOrEmpty(entityId) || entity == null) return;

        string hashId = "$" + typeof(T).Name;
        string payload = JsonUtils.SerializeCustom(entity);

        using (IRedisClient client = _poolManager.GetClient())
        {
            client.SetEntryInHash(hashId, entityId, payload);
        }
    }

    /// <summary>
    /// 从从库只读连接池按主键 O(1) 读取实体并反序列化
    /// </summary>
    public T GetEntity<T>(string entityId) where T : class
    {
        if (string.IsNullOrEmpty(entityId)) return null;

        string hashId = "$" + typeof(T).Name;
        using (IRedisClient readClient = _poolManager.GetReadOnlyClient())
        {
            string payload = readClient.GetValueFromHash(hashId, entityId);
            return payload.ParseJson<T>();
        }
    }

    public bool RemoveEntity<T>(string entityId)
    {
        if (string.IsNullOrEmpty(entityId)) return false;

        string hashId = "$" + typeof(T).Name;
        using (IRedisClient client = _poolManager.GetClient())
        {
            return client.RemoveEntryFromHash(hashId, entityId);
        }
    }

    public void Dispose()
    {
        _poolManager?.Dispose();
    }
}
```
