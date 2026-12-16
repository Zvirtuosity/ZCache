# 01. AI 时代全类型文件高速高可用缓存系统总架构

> **AI 阅读导航**：本文档定义 ZCache AI 时代高速缓存底座的核心架构原则、四级存储分层、数据平面与元数据检索平面解耦模型以及四大高可用（HA）容灾机制。如需选盘打分请跳转 [`02_DISK_AND_MODE_SELECTION.md`](./02_DISK_AND_MODE_SELECTION.md)，如需部署命令请跳转 [`05_AI_AUTO_DEPLOY_SOP.md`](./05_AI_AUTO_DEPLOY_SOP.md)。

---

## 1. 为什么 AI 时代传统“云盘同步 / 普通缓存”全面失效？

在 AI 研发、多模态内容生产（视频/音频/2D UI/3D 资产）、大模型本地推理与多 Agent 协同工作流中，传统文件存储与云盘客户端暴露出四大结构性瓶颈：

| 核心痛点 | 传统云盘客户端 / 裸网络挂载的表现 | ZCache AI 高速缓存架构的解法 |
| :--- | :--- | :--- |
| **1. 按需同步“下载风暴”（Hydration Storm）** | 当 AI Agent 执行全局 `grep`、代码扫描或媒体库盘点时，意外读取了云盘“仅在线占位文件”，瞬间触发数百 GB 后台全量拉取，打爆带宽并撑爆 C 盘 | **数据平面与元数据平面物理隔离**：所有搜索、属性过滤、缩略图预览与 AI 描述查询 100% 走本地 NVMe SQLite 索引库，**0 字节触碰云端冷文件** |
| **2. 虚拟文件系统（FUSE/WinFsp）性能折损** | 通过用户态虚拟盘读取几十 GB 的 `.safetensors` 权重或拖拽剪辑 4K 多轨视频时，频繁的内核↔用户态切换导致吞吐暴跌且 `mmap` 兼容性差 | **CAS 内容寻址 + 硬链接/Reflink 原生投射**：热文件经同盘 Hardlink / Block Clone 直接暴露在原生 NTFS/ReFS/APFS/XFS 路径下，**100% 跑满物理 NVMe 7,000+ MB/s 峰值带宽** |
| **3. 跨项目巨型资产重复占盘** | 3 个工程引用同一个 12 GB 基础模型或同一套 8 GB 通用贴图/音效包，本地 SSD 被重复吃掉 36 GB | **全局 SHA-256 内容寻址去重（CAS Blob Pool）**：相同字节全机只存 1 份物理块，向 N 个业务目录投射 N 个零空间硬链接 |
| **4. “只存字节、不懂内容”的盲盒缓存** | 传统缓存只认识文件名和修改时间，文件名叫 `3be41558.mp4` 或 `final_v3_new.png` 就彻底无法检索 | **全类型文件头深度解析 + AI 语义描述挂载 + FTS5 Trigram 精准搜索**：任何文件皆可提取结构化技术参数并附加自然语言描述，支持中英文子串与技术指标联合秒搜 |

---

## 2. 核心设计灵魂：数据平面与元数据检索平面彻底解耦

```mermaid
flowchart TB
    subgraph Caller["本机消费层 (AI Agents / 游戏引擎 / 剪辑软件 / 训练推理脚本)"]
        Agent["AI Agent / CLI 检索与调度"]
        NativeApp["高性能本地应用\n(PyTorch mmap / Unity / Premiere / IDE)"]
    end

    subgraph MetaPlane["元数据与智能检索平面 (100% 永驻本地 L1 NVMe SSD, < 10KB/文件)"]
        SQLite["SQLite (WAL 高并发模式)\nmeta/zcache_index.db"]
        FTS["FTS5 全文与子串引擎\n(tokenize='trigram' 零词库精准匹配)"]
        ExtMeta["多模态提取器 & AI 描述层\n(尺寸/Alpha/Prompt/模型头/包内目录/AI Summary)"]
        Thumb["微缩略图与接触表池\nmeta/previews/ (可选)"]
    end

    subgraph DataPlane["四级字节数据缓存平面 (按热度动态升降级)"]
        L0["L0: OS PageCache / SQLite Mmap\n(微秒级热点索引与极热缓冲)"]
        L1["L1: 专用本地 NVMe SSD 极速缓存池\nblobs/sha256/ab/cd/<hash> (只读锁定防篡改)"]
        Proj["零拷贝原生投射层\nNTFS Hardlink / ReFS & APFS Reflink / VFS Mount"]
        L2["L2: 本地大容量温数据盘 / 局域网万兆 NAS\n(可选二级缓冲池)"]
        L3["L3: 外部云盘单一事实源 (Source of Truth)\nSynologyDrive / S3 / Cloudflare R2 / OneDrive / AList WebDAV"]
    end

    Agent -->|"1. 毫秒级多条件+语义搜索\n(绝不触发云端下载)"| SQLite
    SQLite <--> FTS
    SQLite <--> ExtMeta
    SQLite -.-> Thumb

    Agent -->|"2. 命中后按需 Materialize / Pin"| L1
    L1 -->|"Hardlink / Reflink 零拷贝"| Proj
    NativeApp -->|"原生内核路径满速直读 / mmap"| Proj
    L0 --- L1
    L1 <-->|"异步 Write-Back 回写 /\n双水位线 LRU 冷块脱水"| L2
    L2 <-->|"Rclone / SMB3 / WebDAV / S3 API"| L3
    SQLite -.->|"增量 JSONL + 快照灾备"| L3
```

### 四级存储金字塔职责边界

| 层级 | 推荐硬件介质 | 典型延迟 / 吞吐 | 驻留内容 | 生命周期策略 |
| :---: | :--- | :--- | :--- | :--- |
| **L0** | 系统空闲物理内存（RAM PageCache + SQLite `mmap`） | `< 10 μs` / `40+ GB/s` | `zcache_index.db` B-Tree 与 FTS5 索引页、正在读写的活跃文件页 | OS 内核自动管理 + SQLite `PRAGMA mmap_size = 268435456` (256MB+) |
| **L1** | **独立本地 PCIe 4.0/5.0 NVMe SSD** | `50~150 μs` / `3,500~14,000 MB/s` | **100% 全量元数据索引库** + `HOT_PINNED` 钉住资产 + `HOT_CACHED` 近期活跃大文件 + `DIRTY_PENDING` 待上传新文件 | 双水位线自动管理（超 `80%` 驱逐未钉住冷块至 `65%`，**元数据永不驱逐**） |
| **L2** *(可选)* | 本地大容量 SATA SSD / 企业级 CMR HDD / 局域网 2.5G~10G NAS | `0.5~8 ms` / `300~1,100 MB/s` | 近 30~90 天温数据副本、团队多机共享模型与美术资产缓存 | 容量充裕，减少公网云盘重复拉取与流量开销 |
| **L3** | 外部云盘（R2 / S3 / 群晖云 / OneDrive / Google Drive / AList） | `30~500 ms` / 受限于公网宽带 | 全量冷热资产的最终持久化事实源 + `_zcache_meta_backup/` 索引灾备快照 | 永久保留（配合对象存储版本控制防误删） |

---

## 3. 高可用（High Availability）四大工程支柱

一套真正敢在主力生产机上长期运行的缓存系统，必须做到**“断网不停工、掉电不坏库、满盘不崩机、换盘秒恢复”**：

### 支柱一：Offline-First 本地优先与异步回写队列（Write-Back Outbox）
- 新写入缓存的文件**先以本地 NVMe 全速落入 L1**，标记状态为 `DIRTY_PENDING`，业务进程在几毫秒内即可拿到成功返回并继续工作。
- 后台同步协程/任务负责将 `DIRTY_PENDING` 队列异步推送至 L3 外部云盘；遇到家庭宽带断网、云盘维护或 HTTP `429 Too Many Requests` 限流时，自动进入**指数退避重试（Exponential Backoff）**，本地业务读写全程零感知、零阻塞。
- 只有当远端云盘返回完整校验成功确认后，本地状态才跃迁为 `HOT_CACHED`（允许未来在空间不足时安全脱水释放字节）。

### 支柱二：原子落盘与全链路内容完整性校验（Zero Half-File Corruption）
- **Staging 临时区原子替换**：任何本地入库或云端下载的文件，一律先写入 `staging/<uuid>.part` 临时文件 → 刷盘（`fsync`）→ 校验 SHA-256 与预期字节数完全一致 → 执行同分区原子重命名（`os.replace`）移入 `blobs/sha256/xx/yy/<hash>`。哪怕中途拔电源或进程被强杀，`blobs/` 主库中也绝不会出现半截损坏文件。
- **CAS 只读防篡改锁**：进入 `blobs/` 的物理块自动去除写权限（Read-Only），防止外部软件通过硬链接意外原地改写污染缓存母版。

### 支柱三：双水位线自愈驱逐与三重“免死金牌”保护
当 L1 缓存占用触及高水位线（默认配额的 `80%`）或所在物理分区剩余空间低于安全阈值（默认 `15%`）时，驱逐器按 `最后访问时间 (LRU) × 文件体积权重` 淘汰冷文件字节，直至回落到低水位线（`65%`）。**但拥有以下任一标记的文件享有绝对豁免权（绝不驱逐）**：
1. **`DIRTY_PENDING`（未上云脏数据）**：尚未确认备份到外部云盘的数据绝不删除本地唯一副本；
2. **`HOT_PINNED`（显式钉住）**：核心常驻基础模型、当前项目高频资产；
3. **`IN_USE`（活跃句柄/硬链接计数 > 1）**：当前正被本地工程目录硬链接引用或被进程打开的文件。

### 支柱四：元数据双活与换盘秒级灾备恢复
- 本地 SQLite 强制开启 `PRAGMA journal_mode = WAL;` 与 `PRAGMA synchronous = NORMAL;`，读写互不阻塞且具备崩溃事务自愈能力。
- 每次执行 `zcache_cli.py backup-meta`（或定时任务触发）时，利用 SQLite 在线热备 API（`sqlite3.Connection.backup`）生成零锁一致性快照，同步至外部云盘 `_zcache_meta_backup/` 目录。
- **灾难恢复效果**：即使本机缓存 NVMe SSD 发生物理损毁，更换新盘后仅需 10 秒从云盘拉回几十 MB 的 `zcache_index.db` 快照，全量数万个文件的目录、技术参数与 AI 语义描述即刻 100% 恢复可搜，具体文件字节在点选使用时自动从云端懒加载回填！
