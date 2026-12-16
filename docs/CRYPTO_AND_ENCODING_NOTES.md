# ZCache 加密、摘要与编码技术细节及避坑手册

`CryptoHelper` 是 ZCache 中代码体量最大的工具模块（400+ 行），涵盖了历史项目兼容与现代传输所需的多种哈希、加密与编码方法。由于部分重载方法在**默认字符编码**、**密钥长度**与**文件读取方式**上存在重要工程细节，上线前请务必核对本手册中的规范与避坑红线。

---

## 目录

- [1. 两个 MD5 入口的本质差异：`MD5_Encrypt` vs `ToMd5Hash`](#1-两个-md5-入口的本质差异md5_encrypt-vs-tomd5hash)
- [2. `ToFileMd5Hash` 的文本流语义与二进制大文件警告](#2-tofilemd5hash-的文本流语义与二进制大文件警告)
- [3. `DES_Encrypt` / `DES_Decrypt` 的跨字符集配对约束](#3-des_encrypt--des_decrypt-的跨字符集配对约束)
- [4. `DES16_*` 的真实算法身份：Rijndael / AES-128 CBC](#4-des16_-的真实算法身份rijndael--aes-128-cbc)
- [5. `RegUser_MD5_Pwd` 字节帧结构解析](#5-reguser_md5_pwd-字节帧结构解析)
- [6. URL 安全 Base64 变体对照表](#6-url-安全-base64-变体对照表)
- [7. 生产环境安全选型红线总结](#7-生产环境安全选型红线总结)

---

## 1. 两个 MD5 入口的本质差异：`MD5_Encrypt` vs `ToMd5Hash`

`CryptoHelper` 中同时存在 `MD5_Encrypt(string)` 与 `ToMd5Hash(string)` 两套方法，它们对纯英文 ASCII 输入输出完全一致，但对**中文或多语言字符**表现不同：

| 对比项 | `MD5_Encrypt(string source)` | `ToMd5Hash(string str)` / `MathUtils.ToHexMd5Hash` |
| :--- | :--- | :--- |
| **默认字符集** | `Encoding.Default`（依赖宿主 OS 代码页，如简体中文 Windows 为 `GBK/CP936`，英文服务器或 Linux 容器可能不同） | **固定 `Encoding.UTF8`**（跨平台、跨语言恒定一致） |
| **字符串构造方式** | 循环内 `string +=` 拼接 | `StringBuilder` 预拼接 `ToString("x2")`（更低 GC 分配） |
| **加盐支持** | 支持 `MD5_Encrypt(source, addKey, Encoding.UTF8)` | 需调用方自行拼接后再传入 |
| **选型建议** | 仅在与旧版 GBK/ANSI 历史系统对账验签时使用（并建议显式传入 `Encoding` 参数） | **所有新功能、缓存 Key 摘要、跨平台验签的首选入口** |

---

## 2. `ToFileMd5Hash` 的文本流语义与二进制大文件警告

查看 [`CryptoHelper.cs`](../ZCacheProj/ZCacheProj/src/CryptoHelper.cs) 第 121–135 行源码：

```csharp
FileInfo fi = new FileInfo(fileName);
using (var sr = fi.OpenText())
{
    str = sr.ReadToEnd();
}
hashMD5 = ToMd5Hash(str);
```

> **⚠️ 踩坑提醒**：
> 1. **仅限 UTF-8 文本文件**：`fi.OpenText()` 按 UTF-8 文本流解码文件（且会自动剥离 UTF-8 BOM 头），因此计算出的 MD5 是“剥离 BOM 后的文本内容 MD5”，可能与系统命令行 `certutil -hashfile file MD5`（对含 BOM 原始磁盘字节流计算）在带 BOM 文件上结果不同。
> 2. **切勿传入二进制文件或超大文件**：若传入 `.dll`、`.png`、`.zip` 等二进制文件，无效 UTF-8 字节会被替换为 `U+FFFD` 导致哈希失真；若传入数百 MB 日志文件，`ReadToEnd()` 会一次性在大对象堆（LOH）分配巨型字符串。二进制/大文件应使用 `using (var fs = File.OpenRead(path))` 直接传入 `MD5.ComputeHash(Stream)`。

---

## 3. `DES_Encrypt` / `DES_Decrypt` 的跨字符集配对约束

在 `DES_Encrypt(source, key)` 与 `DES_Decrypt(source, key, iv)` 中：
- **加密时**：`Key` 与 `IV` 均使用 `Encoding.Default.GetBytes(key)` 获取字节数组；
- **解密时**：`Key` 与 `IV` 使用 `Encoding.UTF8.GetBytes(key)` / `Encoding.UTF8.GetBytes(iv)` 获取字节数组，解密后的明文字节流按 `Encoding.Default.GetString(...)` 还原。

**工程铁律**：
1. 传入 `DES_Encrypt` / `DES_Decrypt` 的自定义 `key` 与 `iv` **必须严格由 8 个单字节纯 ASCII 字符组成**（例如 `"ZCache88"` 或默认的 `"!@#ASD12"`）。一旦包含中文字符，`Default (GBK 2字节)` 与 `UTF8 (3字节)` 字节长度不同，不仅会触发 `CryptographicException: 指定键的大小对于此算法无效`，还会导致加解密无法配对！
2. 加密与解密两端的服务器若包含中文明文，其操作系统 `Encoding.Default` 代码页必须一致；若需跨 Linux/Windows 或跨语言交互，请直接改用下方的 `DES16_*` 方法。

---

## 4. `DES16_*` 的真实算法身份：Rijndael / AES-128 CBC

尽管方法命名为 `DES16_Encrypt` 与 `DES16_Decrypt`，查看源码第 305 行与第 333 行可见：

```csharp
SymmetricAlgorithm des = Rijndael.Create();
```

其底层实际是标准的 **Rijndael（AES）对称加密算法**：

- **编码一致性**：明文、`privateKey`、`privateIv` 在加密与解密全链路**100% 统一使用 `Encoding.UTF8`**，无任何跨平台代码页隐患。
- **密钥与向量长度要求**：
  - `privateIv`：Rijndael 默认块大小（BlockSize）为 128 bit，因此 **`privateIv` 经过 UTF-8 编码后必须严格等于 16 字节**（例如 16 个英文/数字字符）。
  - `privateKey`：注释约定为 **16 字节**（对应 **AES-128**），实际上 Rijndael 也兼容 24 字节（AES-192）与 32 字节（AES-256）密钥。
- **解密异常静默吞没行为**：
  `DES16_Decrypt` 内部包含 `try { ... } catch { }`，当传入非法 Base64（注意：`Convert.FromBase64String` 在 `try` 块之外，非法 Base64 格式仍会抛 `FormatException`）以外的密码学错误（如密钥不匹配、Padding 校验失败、密文截断）时，**不会抛异常，而是直接返回 `null`**。业务代码调用后务必执行 `if (result == null)` 判空校验！

---

## 5. `RegUser_MD5_Pwd` 字节帧结构解析

`RegUser_MD5_Pwd(string strpwd)` 是为兼容特定账号系统的定制密码摘要函数，其待哈希字节数组布局如下：

```text
+------------------------+-------------------------------+-----------------------------+
|  用户原始密码字节流      |  固定 4 字节二进制分隔符        |  固定盐值 "fdjf,jkgfkl"     |
|  Encoding.Default(pwd) |  [163, 172, 161, 163]         |  Encoding.Default(11 bytes) |
|                        |  (0xA3 0xAC 0xA1 0xA3 = "，。")|                             |
+------------------------+-------------------------------+-----------------------------+
                                        │
                                        ▼
                             MD5 32 位小写十六进制摘要
```

*(注：`[163, 172, 161, 163]` 在 GB2312/GBK 编码中恰好对应全角中文标点 `，。` 的双字节编码。)*

---

## 6. URL 安全 Base64 变体对照表

注意 `CryptoHelper.HttpBase64Encode` 采用的是**自定义符号替换协议**，与行业常见的 RFC 4648 `base64url`（JWT 标准）映射表不同，对接第三方语言时请按此表转写：

| 标准 Base64 字符 | RFC 4648 (`base64url`) | **`CryptoHelper.HttpBase64Encode`** | 设计考量 |
| :---: | :---: | :---: | :--- |
| `+` | `-` | **`~`** | `~` 属于 RFC 3986 Unreserved 安全字符，不会被浏览器或网关转义 |
| `/` | `_` | **`@`** | 避免与 URL 路径层级分隔符 `/` 混淆 |
| `=` (Padding) | 省略或 `%3D` | **`$`** | 保留定长 4 倍数填充对齐，解码前无需动态补齐 `=` 长度 |

---

## 7. 生产环境安全选型红线总结

1. **禁止使用默认密钥上线**：`CryptoHelper.Key` (`"!@#ASD12"`) 与 `RegUser_MD5_Pwd` 中的硬编码盐值已在开源仓库公开，生产环境必须从环境变量或密钥管理服务（KMS / Vault）注入独立的 16/32 字节高熵密钥。
2. **现代密码存储升级**：若新建账号中心，用户密码落库请勿继续使用单轮加盐 MD5，应采用 `PBKDF2`（.NET 内置 `Rfc2898DeriveBytes`）、`BCrypt` 或 `Argon2id`。
3. **密文完整性保护**：CBC 模式的 AES/DES 仅提供机密性，不防选择密文篡改（Padding Oracle）。若密文暴露在公网客户端，建议在外层附加 `HMAC-SHA256` 签名（Encrypt-then-MAC）或升级至 `AES-GCM`。
