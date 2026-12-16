# 05. AI Agent 端到端自动指导与一键部署标准作业程序（SOP）

> **AI 阅读导航**：本文档是供 AI Agent 直接按步骤执行的部署操作手册（Runbook）与故障自愈排障字典。

---

## 1. 标准自动部署全流程（Decision & Execution Checklist）

```mermaid
sequenceDiagram
    participant U as 用户 (User)
    participant AI as AI Agent
    participant Probe as tools/zcache_probe.py
    participant CLI as tools/zcache_cli.py
    participant OS as 本地 NVMe & 外部云盘

    U->>AI: "帮我选合适的盘和方式部署高速缓存，对接我的云盘并支持文件搜索"
    AI->>Probe: 1. 执行 python tools/zcache_probe.py --json
    Probe-->>AI: 返回全部磁盘介质/剩余空间/RAM/已装云工具评分报告
    AI->>U: 2. 给出最优选盘 + 缓存模式建议 + 配额上限（或按用户授权直接部署）
    AI->>CLI: 3. 执行 python tools/zcache_cli.py init --root <NVME_DIR> --max-size-gb <N>
    CLI->>OS: 创建 CAS 目录树 + SQLite WAL & FTS5 trigram 索引库
    opt 用户指定了外部云盘路径或 Rclone Remote
        AI->>CLI: 4. 执行 python tools/zcache_cli.py config --cloud-remote <REMOTE>
    end
    AI->>CLI: 5. 执行 python tools/zcache_cli.py doctor 闭环验收
    CLI-->>AI: 返回 PASS 健康报告
    AI->>U: 6. 交付部署摘要、杀毒白名单优化命令及日常存/搜/取速查指令
```

---

## 2. AI 向用户汇报选型建议的标准话术模板（30 秒看懂）

当完成 `zcache_probe.py` 扫描后，AI 应使用高信噪比结构向用户呈现方案（严禁堆砌几千字废话）：

```markdown
### 🔍 本机存储与环境自动盘点结果
- **最优缓存盘（L1 推荐）**：`<盘符/挂载点>`（`<介质类型，如 NVMe SSD>`，文件系统 `<NTFS/ReFS/APFS>`，当前可用 `<Free> GB` / 总计 `<Total> GB`，评分 `<Score>/100`）
- **建议缓存配额上限**：`<Quota> GB`（自动预留安全水位，防止挤占系统空间）
- **已检测到的云盘/工具环境**：`<如 SynologyDrive 已存在 / rclone 已安装 / ffprobe 已就绪>`

### 🏗️ 推荐架构方案：`<Mode A / B / C / D 名称>`
- **为什么适合你**：`<一句话结合用户机器实况解释，例如：你拥有独立非系统 NVMe 盘 E: 且存在 SynologyDrive，采用本地 CAS 硬链接投射 + 云端异步归档可跑满 NVMe 原生读写速度，且搜索时绝不触发群晖按需下载风暴>`
- **缓存目录位置**：`<如 D:\ZCacheStore>`
- **外部云盘对接目标**：`<如 E:\SynologyDrive\ZCacheVault 或 r2:my-bucket>`
```

---

## 3. CLI 全指令速查手册（AI 调用字典）

所有命令均位于 `tools/zcache_cli.py`，支持 `--store <自定义缓存根目录>`（或设置环境变量 `ZCACHE_ROOT`，未设置时自动读取 `~/.zcache_pointer.json` 中最近一次 `init` 注册的默认高速缓存仓，**无需每次手敲 `--store` 路径！**）：

| 子命令 | 标准调用示例 | 用途说明 |
| :--- | :--- | :--- |
| **`init`** | `python tools/zcache_cli.py init --root "D:/ZCacheStore" --max-size-gb 200 --cloud-remote "r2:vault"` | 幂等初始化缓存目录树、SQLite `WAL + FTS5` 索引库，并将其设为本机默认激活缓存仓 |
| **`config`** | `python tools/zcache_cli.py config --max-size-gb 300 --high-watermark 0.80 --low-watermark 0.65` | 动态修改最大配额、高低驱逐水位线或绑定/更换 `--cloud-remote` |
| **`put`** | `python tools/zcache_cli.py put "./model.safetensors" --summary "SDXL 基础大模型" --tags "sdxl,fp16" --pin` | 将单个文件或**整个文件夹递归**送入高速缓存，自动去重、提取格式专属头部元数据并建好全文索引 |
| **`annotate`** | `python tools/zcache_cli.py annotate 12 --desc "经实机验证无黑边的真透明 UI 弹窗底板" --tags "ui,verified"` | 按条目 `id`、哈希前缀或文件名补充/更新 AI 描述、摘要、标签及 `--meta '{...}'` JSON 扩展属性 |
| **`search`** | `python tools/zcache_cli.py search "透明 UI" --type image --has-alpha --json` | 毫秒级混合检索（支持关键词、文件类别 `--type`、后缀 `--ext`、标签 `--tag`、缓存状态 `--state`、透明通道 `--has-alpha`、体积区间过滤） |
| **`info`** | `python tools/zcache_cli.py info <ID_OR_HASH>` | 查看单条缓存资产的完整物理指纹、缓存层级状态、提取出的深层技术参数及 AI 描述详情 |
| **`materialize`**| `python tools/zcache_cli.py materialize <ID_OR_HASH> "./Proj/Assets/bg.png" --mode auto` | 将缓存文件快速投射到业务目录：`auto` 优先尝试同盘零拷贝硬链接（只读安全），跨盘自动回退极速本地复制；若处于 `COLD_CLOUD` 则自动从云端拉回 L1 后投射 |
| **`sync-cloud`** | `python tools/zcache_cli.py sync-cloud [--dry-run]` | 将所有 `DIRTY_PENDING` 新缓存块及最新元数据备份快照推送到外部云盘（支持本地挂载云盘目录或 `rclone` 远端） |
| **`evict`** | `python tools/zcache_cli.py evict [--target-usage-pct 65] [--dry-run]` | 按 LRU 水位线自动淘汰未钉住（`pinned=0`）且已上云安全的冷文件字节，**100% 保留本地元数据索引** |
| **`backup-meta`**| `python tools/zcache_cli.py backup-meta` | 使用 SQLite 在线一致性热备将 `zcache_index.db` 快照备份至 `meta/backups/` 及外部云盘 `_zcache_meta_backup/` |
| **`doctor`** | `python tools/zcache_cli.py doctor [--verify-hashes]` | 全面健康巡检：检查目录完整性、SQLite `integrity_check`、FTS5 引擎状态、磁盘剩余空间预警、云端连通性与物理块哈希一致性 |

---

## 4. 常见故障自愈排障字典（Troubleshooting Runbook）

| 故障现象 / 报错信息 | 根因定位 | AI 自动自愈处置步骤 |
| :--- | :--- | :--- |
| `Hardlink failed (WinError 17 / EXDEV)` | 缓存仓（如 `D:\ZCacheStore`）与目标业务工程（如 `E:\MyProj`）不在同一个磁盘分区，跨分区无法建立文件系统硬链接 | 使用 `--mode auto`（已内置自动降级为高速本地流拷贝），或在目标主力工程所在的高速 NVMe 分区初始化缓存仓 |
| `rclone mount` 报错 `Cannot create WinFsp-FUSE file system` | Windows 主机尚未安装 `WinFsp` 内核驱动，或目标挂载盘符（如 `Z:`）已被占用 | 1. 执行 `winget install WinFsp.WinFsp`；<br>2. 更换空闲盘符（如 `Y:`），或改用零驱动依赖的 **Mode A（CAS 原生投射模式）** |
| 本地 SSD 剩余空间告警（`< 15%`） | 大量资产被设为 `--pin` 无法自动驱逐，或尚未配置 `--cloud-remote` 导致 `DIRTY_PENDING` 块受保护不予删除 | 1. 运行 `python tools/zcache_cli.py doctor` 查看 `DIRTY_PENDING` 与 `HOT_PINNED` 占比；<br>2. 执行 `sync-cloud` 完成上云后运行 `evict --target-usage-pct 60` |
| 视频文件未提取出 `duration_sec` / `video_codec` | 本机未安装 `ffprobe`（FFmpeg 组件），解析器自动走了纯二进制安全兜底 | 不影响文件缓存与文本描述搜索；如需音视频深层流信息，安装 FFmpeg（`winget install Gyan.FFmpeg` 或 `apt install ffmpeg`）即可自动激活 |
| SQLite 提示 `database is locked` | 用户误将 `--root` 建在了 SMB 网络共享盘或正在被多台电脑双向同步的网盘目录内 | 立即将缓存 `--root` 迁移至本地物理 NVMe SSD，仅把 `--cloud-remote` 指向网盘/云端目录 |
