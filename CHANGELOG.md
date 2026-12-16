# Changelog

本项目的所有重要版本演进与文档变更均记录在此文件中。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

---

## [Unreleased] - 2026-12-16

### Added
- **AI 时代全类型文件高速高可用缓存与精准检索体系 (`ZCache v2 AI-Storage`)**：
  - **AI 自动指导与部署入口**：新增 [`AGENTS.md`](./AGENTS.md)、[`CLAUDE.md`](./CLAUDE.md) 及标准技能包 [`skills/zcache-ai-storage/SKILL.md`](./skills/zcache-ai-storage/SKILL.md)，支持 AI Agent 自动探测硬件、推荐选盘与选模式并一键完成部署。
  - **零外部依赖跨平台可执行工具链 (`tools/`)**：新增硬件介质与云环境自动探测评分器 [`tools/zcache_probe.py`](./tools/zcache_probe.py)、全类型文件 CAS 高速缓存 + 格式头部快析 + AI 描述挂载 + SQLite `WAL & FTS5 trigram` 毫秒级检索引擎 [`tools/zcache_cli.py`](./tools/zcache_cli.py) 及跨平台包装器 `zcache.cmd` / `zcache.sh`。
  - **AI 高速缓存深度架构文档库 (`docs/ai-cache/`)**：新增总架构与高可用四支柱（`01`）、智能选盘打分公式与四大模式决策树（`02`）、外部云盘（群晖 NAS / Cloudflare R2 / S3 / OneDrive / OpenList & AList）全生态对接与后台自愈守护部署（`03`）、全类型文件元数据建模与 FTS5 混合检索规范（`04`）及 AI 自动部署 SOP（`05`）。
- **双语旗舰主文档**：新增完整中文版 [`README.md`](./README.md) 与英文版 [`README_EN.md`](./README_EN.md)，包含系统架构全景图、AI 一键部署提示词、快速上手与完整文档导航。
- **深度技术专题文档库 (`docs/`)**：
  - [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)：详解四层架构、`RedisStorageVersion` 三代存储拓扑（`Default` / `Hash` / `HashMutilKeyMap`）、分布式节点指纹算法与双轨序列化设计。
  - [`docs/API_REFERENCE.md`](./docs/API_REFERENCE.md)：补齐 `ZCacheProj` 与 `ZCacheProj.Redis` 全量公开类型与方法的签名、参数约束和边界契约。
  - [`docs/USAGE_GUIDE.md`](./docs/USAGE_GUIDE.md)：提供 JSON 序列化、摘要验签、对称加解密、URL 安全编码以及基于 `ServiceStack.Redis` 的 Hash 实体缓存端到端示例。
  - [`docs/CRYPTO_AND_ENCODING_NOTES.md`](./docs/CRYPTO_AND_ENCODING_NOTES.md)：梳理跨平台字符编码（`Encoding.Default` vs `UTF-8`）、密钥长度硬约束、文本文件 MD5 校验语义及生产安全避坑指南。
  - [`docs/ROADMAP_AND_MODERNIZATION.md`](./docs/ROADMAP_AND_MODERNIZATION.md)：规划连接池闭环、Protobuf + `ArrayPool<byte>` 零 GC 管道及 `.NET Standard 2.0 / .NET 8` 升级方案。
- **开源治理与工程配套文件**：新增 `LICENSE` (MIT)、`CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`。
- **NuGet 依赖清单补齐**：补充与 `ZCacheProj.csproj` 引用严格对齐的 [`ZCacheProj/ZCacheProj/packages.config`](./ZCacheProj/ZCacheProj/packages.config)，修复 Visual Studio 工程项缺失并支持 `nuget restore` 一键还原。
- **源码级 XML 智能提示注释**：在不改变任何运行时逻辑的前提下，补齐 `CryptoHelper`、`JsonUtils`、`MathUtils`、`ObectExtend`、`RedisConnectionPool`、`RedisInfo`、`RedisPoolSetting` 及 `AssemblyInfo.cs` 的 XML 文档注释。

---

## [0.1.0] - 2019-02-18

### Added
- **密码学与编码工具 (`CryptoHelper`)**：实现多字符集与加盐 `MD5`、UTF-8 `ToMd5Hash`、文本文件 `ToFileMd5Hash`、用户密码加盐摘要 `RegUser_MD5_Pwd`、`SHA-1`、8 字节 `DES` 加解密、16 字节 `Rijndael / AES-128` (`DES16_*`) 加解密、URL 参数转义及 HTTP 安全 Base64 编解码 (`f39b12e`)。
- **JSON 序列化与扩展 (`JsonUtils`, `ObectExtend`, `MathUtils`)**：集成 `Newtonsoft.Json 12.0.1`，封装精确到秒的统一日期时间序列化器、`string.ParseJson<T>()` 扩展方法及运行时目录缓存 (`f39b12e`)。
- **Redis 实体缓存元数据与连接池骨架 (`ZCacheProj.Redis`)**：新增 `RedisStorageVersion` 三代存储版本枚举、`RedisInfo` 节点元数据模型、`RedisConnectionPool` 节点指纹初始化原型与 `RedisPoolSetting` 配置骨架 (`f39b12e`)。
- **第三方依赖集成**：在 `ZCacheProj.csproj` 中引入 `ServiceStack.Redis 5.4.0` 套件及 `System.Memory` / `System.Buffers` / `System.Numerics.Vectors` 现代内存组件 (`08cc644`)。

---

## [0.0.1] - 2019-01-29

### Added
- 初始化仓库 `README.md`、Visual Studio `.gitignore` / `.gitattributes` 以及 `.NET Framework 4.6.1` 解决方案 `ZCacheProj.sln` (`0b310f7`, `dd40e8e`)。
