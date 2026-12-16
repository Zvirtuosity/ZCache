# 安全策略与密码学使用规范 (Security Policy)

## 1. 安全问题反馈

如果你在 **ZCache** 中发现了潜在的安全隐患（例如加密填充漏洞、连接凭据泄露风险或反序列化注入风险），请通过 GitHub Issue（脱敏后）或直接联系仓库维护者邮箱（参见 Git 提交历史中的作者邮箱）进行报告，请勿在公开讨论中附带针对线上业务系统的利用载荷。

---

## 2. 内置密码学组件 (`CryptoHelper`) 安全等级分级

`ZCacheProj.CryptoHelper` 同时包含了面向**高性能非敏感摘要/历史系统兼容**的传统算法，以及面向**数据传输保护**的对称加密方法。在生产环境集成时，请严格遵守以下分级规范：

| 方法 / 属性 | 安全分级 | 允许的使用场景 | 严禁用于的场景 |
| :--- | :---: | :--- | :--- |
| `ToMd5Hash` / `MD5_Encrypt` / `ToFileMd5Hash` | 🟡 非密码学校验级 | 缓存 Key 定长哈希、节点指纹计算（`HostName + Path`）、文本配置文件变更检测 | 无盐或单轮存储高敏用户密码、防碰撞数字签名 |
| `SHA1_Encrypt` | 🟡 兼容验签级 | 对接要求 SHA-1 的旧版第三方 Webhook 或历史 SDK 签名校验 | 新建高安全等级防篡改签名（新系统请改用 `HMAC-SHA256`） |
| `RegUser_MD5_Pwd` | 🟠 历史兼容专用 | **仅限**迁移或兼容采用该固定盐结构的旧版账号库对账 | 新建账号系统的密码落库（新系统请使用 `BCrypt` / `Argon2id` / `PBKDF2`） |
| `CryptoHelper.Key` (`"!@#ASD12"`) | 🔴 仅限本地调试 | 本地单元测试、离线功能冒烟验证 | **严禁在任何公网或生产环境直接使用仓库公开的默认密钥** |
| `DES_Encrypt` / `DES_Decrypt` | 🟠 传统兼容级 | 内网非敏感短字段混淆、旧版 8 字节 DES 协议互通（密钥须为 8 位随机 ASCII） | 高价值商业机密、个人隐私数据（PII）或支付令牌加密 |
| `DES16_Encrypt` / `DES16_Decrypt` | 🟢 推荐对称加密（需妥善管钥） | 基于 16 字节高熵密钥与随机 IV 的业务载荷加密（底层为 Rijndael / AES-128 CBC） | 固定硬编码密钥、或在未附加 HMAC 校验时直接信任公网客户端回传密文 |

---

## 3. JSON 反序列化安全建议 (`JsonUtils`)

- `JsonUtils` 基于 `Newtonsoft.Json` 默认配置构建，**默认未开启 `TypeNameHandling.All / Auto`**，因此天然免疫经典的 `.NET` 多态类型注入远程代码执行（RCE）漏洞。
- 在通过 `JsonUtils.Serialize(entity, converters)` 或二次扩展 `JsonSerializerSettings` 时，**切勿对不可信外部输入开启非受限的 `TypeNameHandling`**；若确需多态反序列化，必须搭配自定义白名单 `ISerializationBinder`。

---

## 4. Redis 生产部署安全基线

1. **禁止裸奔暴露公网**：切勿将无密码或弱口令的 Redis 端口（默认 `6379`）直接暴露在公网网卡上。
2. **凭据外部化**：在实现 `RedisPoolSetting` 配置加载时，应通过环境变量或受控的加密配置中心注入 Redis `requirepass` 密码，并确保连接配置不会被误提交至 Git 仓库。
