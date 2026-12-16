# ZCache 全量 API 参考手册

本手册完整记录 **ZCache**（程序集 `ZCacheProj`）中所有公开命名空间、类、枚举、属性及静态/扩展方法的精确签名、参数约束、返回值契约与边界行为。

---

## 目录

- [1. 命名空间总览](#1-命名空间总览)
- [2. `ZCacheProj` 命名空间](#2-zcacheproj-命名空间)
  - [2.1 `JsonUtils`（静态类）](#21-jsonutils静态类)
  - [2.2 `ObectExtend`（静态扩展类）](#22-obectextend静态扩展类)
  - [2.3 `MathUtils`（静态类）](#23-mathutils静态类)
  - [2.4 `CryptoHelper`（密码学与编码工具类）](#24-cryptohelper密码学与编码工具类)
- [3. `ZCacheProj.Redis` 命名空间](#3-zcacheprojredis-命名空间)
  - [3.1 `RedisStorageVersion`（枚举）](#31-redisstorageversion枚举)
  - [3.2 `RedisInfo`（节点元数据实体类）](#32-redisinfo节点元数据实体类)
  - [3.3 `RedisConnectionPool`（静态类 - 骨架）](#33-redisconnectionpool静态类---骨架)
  - [3.4 `RedisPoolSetting`（配置类 - 骨架）](#34-redispoolsetting配置类---骨架)

---

## 1. 命名空间总览

| 命名空间 | 核心类型 | 职责摘要 |
| :--- | :--- | :--- |
| `ZCacheProj` | `JsonUtils`, `ObectExtend`, `MathUtils`, `CryptoHelper` | JSON 序列化/反序列化、字符串扩展、运行时路径缓存、哈希摘要、对称加密与 URL 安全编码 |
| `ZCacheProj.Redis` | `RedisStorageVersion`, `RedisInfo`, `RedisConnectionPool`, `RedisPoolSetting` | Redis 存储协议版本定义、服务实例注册元数据模型及连接池管理骨架 |

---

## 2. `ZCacheProj` 命名空间

### 2.1 `JsonUtils`（静态类）

- **源码路径**：[`ZCacheProj/ZCacheProj/src/Extension/JsonUtils.cs`](../ZCacheProj/ZCacheProj/src/Extension/JsonUtils.cs)
- **底层依赖**：`Newtonsoft.Json`、`Newtonsoft.Json.Converters.IsoDateTimeConverter`
- **功能定位**：提供带统一日期格式化与空值容错保护的 JSON 序列化与反序列化封装。

#### 方法清单

| 方法签名 | 参数说明 | 返回值 | 异常与边界行为 |
| :--- | :--- | :--- | :--- |
| `string SerializeCustom(object entity)` | `entity`: 待序列化任意对象 | JSON 字符串 | 默认使用 `"yyyy'-'MM'-'dd' 'HH':'mm':'ss"`（如 `2026-12-16 15:45:00`）格式化 `DateTime`；`entity == null` 或内部抛异常时返回 `string.Empty`（不向上抛异常） |
| `string SerializeCustom(object entity, string formatDate)` | `entity`: 待序列化对象<br>`formatDate`: 自定义日期格式模板 | JSON 字符串 | 使用传入的 `formatDate` 构造 `IsoDateTimeConverter` 后调用 `Serialize` |
| `string Serialize(object entity, params JsonConverter[] converters)` | `entity`: 待序列化对象<br>`converters`: 可变长自定义转换器数组 | JSON 字符串 | `entity == null` 返回 `string.Empty`；序列化异常被内部 `try-catch` 捕获并返回 `string.Empty` |
| `T DeserializeCustom<T>(string entity, string formatDate = "yyyy'-'MM'-'dd' 'HH':'mm':'ss")` | `entity`: JSON 字符串<br>`formatDate`: 日期格式（可选） | 泛型实例 `T` | 当 `string.IsNullOrEmpty(entity)` 时返回 `default(T)`（引用类型为 `null`，值类型为默认值）；非法 JSON 字符串会抛出 `JsonReaderException` / `JsonSerializationException` |
| `T Deserialize<T>(string entity, params JsonConverter[] converters)` | `entity`: JSON 字符串<br>`converters`: 自定义转换器 | 泛型实例 `T` | `string.IsNullOrEmpty(entity)` 时返回 `default(T)` |
| `object DeserializeCustom(string entity, Type type, string formatDate = "yyyy'-'MM'-'dd' 'HH':'mm':'ss")` | `entity`: JSON 字符串<br>`type`: 目标运行时 `Type`<br>`formatDate`: 日期格式 | 反序列化后的 `object` | 适用于反射或非泛型动态类型还原场景 |
| `object Deserialize(string entity, Type type, params JsonConverter[] converters)` | `entity`: JSON 字符串<br>`type`: 目标 `Type`<br>`converters`: 自定义转换器 | 反序列化后的 `object` | 当 `type == null` 或 `string.IsNullOrEmpty(entity)` 时安全返回 `null` |

---

### 2.2 `ObectExtend`（静态扩展类）

- **源码路径**：[`ZCacheProj/ZCacheProj/src/Extension/ObectExtend.cs`](../ZCacheProj/ZCacheProj/src/Extension/ObectExtend.cs)
- **功能定位**：为 `System.String` 提供链式 JSON 反序列化扩展方法。
  *(注：类名保留历史拼写 `ObectExtend`，使用扩展方法时只需 `using ZCacheProj;` 即可直接在任意字符串上调用 `.ParseJson<T>()`，无需显式书写类名。)*

#### 方法清单

```csharp
public static T ParseJson<T>(this string jsonStr)
```

- **内部实现**：等价于 `JsonUtils.DeserializeCustom<T>(jsonStr)`。
- **空安全行为**：由于是扩展方法，即使 `string raw = null;`，调用 `raw.ParseJson<MyDto>()` **也不会抛出 `NullReferenceException`**，而是安全返回 `default(T)`（即 `null`）。

---

### 2.3 `MathUtils`（静态类）

- **源码路径**：[`ZCacheProj/ZCacheProj/src/Extension/MathUtils.cs`](../ZCacheProj/ZCacheProj/src/Extension/MathUtils.cs)
- **功能定位**：提供应用域运行时基目录缓存与标准十六进制 MD5 摘要快捷入口。

#### 属性与方法清单

| 成员签名 | 类型 | 说明 |
| :--- | :---: | :--- |
| `public static string RuntimePath { get; }` | 只读静态属性 | 懒加载获取并缓存 `AppDomain.CurrentDomain.SetupInformation.ApplicationBase`（通常以路径分隔符 `\` 结尾，例如 `E:\Server\Zone1\bin\Release\`） |
| `public static string ToHexMd5Hash(string str)` | 静态方法 | 内部委托调用 `CryptoHelper.ToMd5Hash(str)`，按 **UTF-8** 编码计算输入字符串的 32 位小写十六进制 MD5 值 |

---

### 2.4 `CryptoHelper`（密码学与编码工具类）

- **源码路径**：[`ZCacheProj/ZCacheProj/src/CryptoHelper.cs`](../ZCacheProj/ZCacheProj/src/CryptoHelper.cs)
- **功能定位**：集中封装 URL 参数转义、MD5/SHA1 消息摘要、文件哈希、加盐密码哈希、8 位密钥 DES 加解密、16 位密钥 Rijndael (AES-128) 加解密及 HTTP 安全 Base64 编解码。

#### 2.4.1 常量与属性

| 成员签名 | 值 | 说明 |
| :--- | :--- | :--- |
| `public static string Key { get; }` | `"!@#ASD12"` | 返回内置 8 字节默认密钥 `DefaultKey`，供无密钥重载的 `DES_Encrypt` / `DES_Decrypt` 使用 |

#### 2.4.2 消息摘要与哈希系列方法

| 方法签名 | 字符编码 | 输出格式 | 说明与注意事项 |
| :--- | :---: | :---: | :--- |
| `string MD5_Encrypt(string source)` | `Encoding.Default` | 32 位小写 Hex | 使用当前操作系统 ANSI 代码页编码计算 MD5（跨语言/跨系统建议优先用 `ToMd5Hash`） |
| `string MD5_Encrypt(string source, string encoding)` | `Encoding.GetEncoding(encoding)` | 32 位小写 Hex | 按指定字符集名称（如 `"utf-8"`、`"gb2312"`）计算 MD5 |
| `string MD5_Encrypt(string source, Encoding encoding)` | 指定 `Encoding` | 32 位小写 Hex | 按指定 `Encoding` 实例计算 MD5 |
| `string MD5_Encrypt(string source, string addKey, Encoding encoding)` | 指定 `Encoding` | 32 位小写 Hex | 若 `addKey.Length > 0`，先将盐值直接追加到末尾（`source + addKey`）再编码计算 MD5 |
| `string MD5_Encrypt(byte[] bytes)` | 原始字节流 | 32 位小写 Hex | 使用 `MD5CryptoServiceProvider` 对字节数组计算摘要，不足两位自动补前导 `0` |
| `string ToMd5Hash(string str)` | **`Encoding.UTF8`** | 32 位小写 Hex | **推荐跨平台使用**：固定 UTF-8 编码并使用 `StringBuilder` 高效拼接 `x2` 十六进制字符串 |
| `string ToMd5Hash(byte[] bytes)` | 原始字节流 | 32 位小写 Hex | 基于 `MD5.Create()` 计算字节流 MD5 并调用 `calculator.Clear()` 释放资源 |
| `string ToFileMd5Hash(string fileName)` | 文本读取后转 `UTF-8` | 32 位小写 Hex / `""` | 若文件存在，通过 `FileInfo.OpenText().ReadToEnd()` 读取文本内容后计算 `ToMd5Hash`；文件不存在则返回 `string.Empty`。**仅适用于文本类配置文件** |
| `string RegUser_MD5_Pwd(string strpwd)` | `Encoding.Default` | 32 位小写 Hex | 构造 `[密码字节] + [163, 172, 161, 163] + ["fdjf,jkgfkl" 字节]` 复合加盐字节流后计算 MD5 |
| `string SHA1_Encrypt(string source)` | **`Encoding.UTF8`** | 40 位小写 Hex | 使用 `SHA1CryptoServiceProvider` 计算输入字符串的 UTF-8 SHA-1 摘要 |

#### 2.4.3 对称加密与解密系列方法

| 方法签名 | 底层算法 | 密钥 / IV 约束 | 密文格式 | 关键行为说明 |
| :--- | :---: | :--- | :---: | :--- |
| `string DES_Encrypt(string source)` | `DES` (CBC) | 使用内置 `DefaultKey` (`"!@#ASD12"`) | **大写 Hex** | `source` 为 `null` 或 `""` 时返回 `null` |
| `string DES_Encrypt(string source, string key)` | `DES` (CBC) | `key` 必须为 **8 字节纯 ASCII 字符串**（同时作为 Key 与 IV） | **大写 Hex** | 明文与密钥均按 `Encoding.Default` 编码 |
| `string DES_Decrypt(string source)` | `DES` (CBC) | 使用内置 `DefaultKey` (`"!@#ASD12"`) | 输入 Hex | 解密 `DES_Encrypt(source)` 产出的十六进制密文 |
| `string DES_Decrypt(string source, string key, string iv = "")` | `DES` (CBC) | `key` 为空时回退 `DefaultKey`；`iv` 为空白时回退为 `key`；**均须为 8 字节 ASCII** | 输入 Hex | Key/IV 按 `UTF8` 取字节，解密结果按 `Encoding.Default` 还原字符串；`source` 为空返回 `null` |
| `string DES16_Encrypt(string toEncrypt, string privateKey, string privateIv)` | **`Rijndael` / AES-128** (CBC) | `privateKey` 与 `privateIv` **必须严格为 16 字节 UTF-8 字符串**（128-bit） | **Base64** | 全程使用 `Encoding.UTF8`，安全性与跨平台一致性显著优于传统 8 字节 DES |
| `string DES16_Decrypt(string toDecrypt, string privateKey, string privateIv)` | **`Rijndael` / AES-128** (CBC) | `privateKey` 与 `privateIv` **必须严格为 16 字节 UTF-8 字符串** | 输入 Base64 | 全程使用 `Encoding.UTF8`；**若密钥错误或密文损坏，内部捕获异常并静默返回 `null`** |

#### 2.4.4 URL 与 HTTP 安全传输编解码方法

| 方法签名 | 字符映射规则 | 空值处理 | 适用场景 |
| :--- | :--- | :--- | :--- |
| `string HttpBase64Encode(string source)` | 先 UTF-8 转标准 Base64，再替换：<br>`+` → `~`<br>`/` → `@`<br>`=` → `$` | `null` 或空串返回 `""` | 在 HTTP GET QueryString 或路由路径中安全传递任意文本/JSON，避免 `+` 被服务端误解析为空格 |
| `string HttpBase64Decode(string source)` | 逆向还原 `~` → `+`、`@` → `/`、`$` → `=`，再 Base64 解码为 UTF-8 字符串 | `null` 或空串返回 `""` | 还原 `HttpBase64Encode` 编码的参数 |
| `string UrlParamUrlEncodeRun(string UrlParam)` | 半角转全角：<br>`+` → `＋`、`=` → `＝`、`&` → `＆`、`?` → `？` | 调用前需确保 `UrlParam != null` | 保留明文可读性的前提下，转义单个 URL 参数值内部的保留分隔符 |
| `string UrlParamUrlDecodeRun(string UrlParam)` | 全角转半角：<br>`＋` → `+`、`＝` → `=`、`＆` → `&`、`？` → `?` | 调用前需确保 `UrlParam != null` | 还原 `UrlParamUrlEncodeRun` 转义的参数值 |

---

## 3. `ZCacheProj.Redis` 命名空间

### 3.1 `RedisStorageVersion`（枚举）

- **源码路径**：[`ZCacheProj/ZCacheProj/src/Redis/RedisConnectionPool.cs`](../ZCacheProj/ZCacheProj/src/Redis/RedisConnectionPool.cs)

| 枚举项 | 整数值 | 含义说明 |
| :--- | :---: | :--- |
| `Default` | `0` | 初代默认存储版本（基础单键 K-V 存储） |
| `Hash` | `5` | 实体采用 Redis `HASH` 结构存储（`RedisInfo` 默认协议版本） |
| `HashMutilKeyMap` | `7` | 实体采用 Redis `HASH` 结构存储，并配合多键映射表（Multi-Key Map）加速复合键检索 |

---

### 3.2 `RedisInfo`（节点元数据实体类）

- **源码路径**：[`ZCacheProj/ZCacheProj/src/Redis/RedisInfo.cs`](../ZCacheProj/ZCacheProj/src/Redis/RedisInfo.cs)
- **构造函数默认行为**：`new RedisInfo()` 会自动将 `ClientVersion` 初始化为 `RedisStorageVersion.Hash`（值为 `5`）。

#### 属性清单

| 属性名 | 类型 | 默认值 | 说明 |
| :--- | :--- | :---: | :--- |
| `HashCode` | `string` | `null` | 服务节点唯一指纹（通常由 `MD5(HostName + RuntimePath)` 计算得出） |
| `ClientVersion` | `RedisStorageVersion` | `RedisStorageVersion.Hash` (`5`) | 当前客户端使用的 Redis 实体存储协议版本 |
| `ServerHost` | `string` | `null` | 服务宿主主机名或绑定地址 |
| `ServerPath` | `string` | `null` | 服务进程本地应用程序基路径（`MathUtils.RuntimePath`） |
| `SerializerType` | `string` | `null` | 实体序列化格式标识（约定取值 `"Json"` 或 `"Protobuf"`） |
| `StarTime` | `DateTime` | `default(DateTime)` | 服务节点启动并接入缓存的时间戳 *(注：属性名保留源码拼写 `StarTime`)* |

**JSON 序列化输出示例**（通过 `JsonUtils.SerializeCustom`）：

```json
{
  "HashCode": "e4d909c290d0fb1ca068ffaddf22cbd0",
  "ClientVersion": 5,
  "ServerHost": "GAME-NODE-01",
  "ServerPath": "E:\\GameServers\\Zone01\\",
  "SerializerType": "Json",
  "StarTime": "2026-12-16 15:46:00"
}
```

---

### 3.3 `RedisConnectionPool`（静态类 - 骨架）

- **源码路径**：[`ZCacheProj/ZCacheProj/src/Redis/RedisConnectionPool.cs`](../ZCacheProj/ZCacheProj/src/Redis/RedisConnectionPool.cs)
- **当前状态**：包含私有静态原型方法 `InitRedis()`，演示了节点主机名提取（`Dns.GetHostName()`）、运行路径获取（`MathUtils.RuntimePath`）、节点指纹哈希（`MathUtils.ToHexMd5Hash`）以及 `RedisInfo` 属性填充逻辑。
- **二次开发提示**：当前原型第 36 行 `info = "".ParseJson<RedisInfo>();` 对空串反序列化会返回 `null`，正式启用 `InitRedis()` 时应添加空合并兜底 `info = cachedJson.ParseJson<RedisInfo>() ?? new RedisInfo();`。完整改造代码见 [`docs/ROADMAP_AND_MODERNIZATION.md`](./ROADMAP_AND_MODERNIZATION.md)。

---

### 3.4 `RedisPoolSetting`（配置类 - 骨架）

- **源码路径**：[`ZCacheProj/ZCacheProj/src/Redis/RedisPoolSetting.cs`](../ZCacheProj/ZCacheProj/src/Redis/RedisPoolSetting.cs)
- **当前状态**：空类占位符，预留用于承载 Redis 连接字符串、主从读写地址、最大读写连接池大小（`MaxWritePoolSize` / `MaxReadPoolSize`）、默认数据库索引（`DbIndex`）及连接超时时间（`ConnectTimeout`）。
