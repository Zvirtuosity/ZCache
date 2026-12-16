# 参与贡献指南 (Contributing to ZCache)

感谢你关注并参与建设 **ZCache**！无论是修复潜在边界缺陷、补齐 Redis 连接池与存储适配器实现，还是补充单元测试与文档，我们都非常欢迎你的贡献。

---

## 1. 开发环境准备

1. 安装 **Visual Studio 2019 / 2022**（勾选 `.NET 桌面开发` 工作负载及 `.NET Framework 4.6.1 目标包`）或 **JetBrains Rider**。
2. Fork 并克隆仓库到本地：
   ```powershell
   git clone https://github.com/Zvirtuosity/ZCache.git
   cd ZCache
   ```
3. 还原依赖并验证构建：
   ```powershell
   nuget restore .\ZCacheProj\ZCacheProj.sln
   msbuild .\ZCacheProj\ZCacheProj.sln /p:Configuration=Debug
   ```

---

## 2. 编码与架构规范

- **命名规范**：
  - 公开类型、属性、方法采用 `PascalCase`；
  - 私有静态/实例字段采用 `_camelCase`（例如 `_runtimePath`）；
  - 方法参数与局部变量采用 `camelCase`。
- **字符编码底线**：
  - 所有新增哈希、序列化或网络传输逻辑**必须显式指定 `Encoding.UTF8`**，禁止新增依赖操作系统区域设置的 `Encoding.Default` 调用，确保 Windows 与 Linux 容器跨平台行为一致。
  - 源码文件统一保存为 `UTF-8` 编码，并补齐公开 API 的 C# XML 文档注释（`/// <summary>`）。
- **向后兼容性**：
  - 对已有公开工具类（如 `JsonUtils`、`CryptoHelper`、`ObectExtend`）的方法签名保持向后兼容；如需引入更安全的现代替代 API（如 `AES-GCM` 或流式文件哈希），请以新增方法重载的方式提供，并将旧方法标记 `[Obsolete]` 说明迁移路径。
- **低 GC 与资源释放意识**：
  - 涉及 `IDisposable` 资源（如 `IRedisClient`、`MemoryStream`、`CryptoStream`、`HashAlgorithm`）必须使用 `using` 语句块包裹，确保异常路径下连接及时归还连接池。

---

## 3. 当前优先贡献方向

如果你想寻找切入点，可参考 [`docs/ROADMAP_AND_MODERNIZATION.md`](./docs/ROADMAP_AND_MODERNIZATION.md) 中的高优先级任务：

1. **连接池完善**：充实 `RedisPoolSetting` 属性并完成 `RedisConnectionPool` 线程安全的读写连接获取封装。
2. **存储引擎落地**：围绕 `RedisStorageVersion` 实现 `Default`、`Hash`、`HashMutilKeyMap` 三套策略适配器。
3. **单元测试工程**：新建 `ZCacheProj.Tests`（xUnit / NUnit），覆盖 `JsonUtils`、`CryptoHelper` 与 Redis Mock 读写用例。
4. **多目标框架升级**：支持 `netstandard2.0` 与 `net8.0` 编译目标。

---

## 4. Pull Request 提交流程

1. 从 `master` 分支切出特性分支：`git checkout -b feat/redis-pool-manager` 或 `fix/des-stream-dispose`。
2. 保持提交粒度清晰，Commit Message 建议遵循语义化前缀：
   - `feat:` 新增功能或模块
   - `fix:` 修复 Bug 或资源泄漏
   - `docs:` 文档与注释改进
   - `refactor:` 不改变外部行为的重构
   - `test:` 新增或修正测试
3. 确保本地 `Debug` 与 `Release` 配置均零错误编译通过后提交 Pull Request，并在描述中说明改动背景与验证方式。
