---
name: zcache-ai-storage
description: Guides hardware disk selection, architecture mode selection, external cloud drive integration (SynologyDrive, SMB, WebDAV, S3/R2, OneDrive, AList), high-availability local NVMe cache deployment, universal file metadata annotation, and millisecond FTS5 search using ZCache. Use when deploying a local high-speed file cache, accelerating cloud drives, indexing multi-modal assets (models, videos, 3D, images, docs, archives), or searching cached files by metadata/description. Not for in-memory application key-value Redis coding alone (see docs/ARCHITECTURE.md).
---

# ZCache AI-Era High-Speed Cache & Universal Search Skill

本技能使 AI Agent 能够自动完成**本机磁盘硬件探测选型 → 高速高可用分级缓存部署 → 外部云盘桥接 → 全类型文件元数据增强与毫秒级精准搜索**全闭环。

## 1. 标准工作流（Workflow）

### 场景 A：用户要求规划或直接部署高速缓存系统
1. **探测真实硬件（必做第一步）**：
   运行仓库根目录下的 `python tools/zcache_probe.py --json`，获取所有磁盘的介质类型（NVMe / SSD / HDD）、总线类型、文件系统、剩余容量、内存大小以及 `rclone` / `ffprobe` / 云盘目录状态。
2. **选盘与选模式**：
   - 优先选择**非系统启动盘的本地 NVMe SSD**；若只有单块 NVMe 系统盘，缓存上限设为当前剩余空间的 `40%~50%`（确保系统盘始终保留 `>15%` 剩余空间）。
   - 对照 `docs/ai-cache/02_DISK_AND_MODE_SELECTION.md` 选择架构：
     - 追求本机满速 `mmap` / 视频剪辑 / 游戏引擎直读 → **Mode A（CAS 内容寻址 + Hardlink/Reflink 零拷贝投射）**；
     - 追求把 S3/R2/WebDAV/AList 映射成系统盘符 → **Mode B（`rclone mount --vfs-cache-mode full` + ZCache 旁路索引）**；
     - 已有群晖 SynologyDrive / OneDrive 按需同步目录 → **Mode C（原同步盘不动 + ZCache 独立 NVMe 元数据检索防下载风暴）**。
3. **执行初始化与验收**：
   ```bash
   python tools/zcache_cli.py init --root "<FAST_NVME_DIR>/ZCacheStore" --max-size-gb <QUOTA>
   python tools/zcache_cli.py doctor
   ```
   若需对接外部云盘守护进程（Windows 计划任务/WinSW、Linux `systemd`、macOS `launchd`），读取 `docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md` 生成对应脚本。

### 场景 B：缓存任意文件、补充 AI 描述与精准搜索
1. **入库与自动提取元数据**：
   ```bash
   python tools/zcache_cli.py put "<PATH>" --desc "<自然语言用途/内容描述>" --tags "<逗号分隔标签>" [--pin]
   ```
2. **异步增强 AI 语义描述**（当你用视觉能力看了一张图/视频接触表，或读完一篇 PDF 后，把摘要写回缓存索引）：
   ```bash
   python tools/zcache_cli.py annotate <ID_OR_HASH> --summary "<一句话摘要>" --desc "<详细内容/视觉特征/适用场景>" --tags "<标签>" --meta '<JSON扩展字段>'
   ```
3. **精准检索与零拷贝取用**：
   ```bash
   python tools/zcache_cli.py search "<关键词>" [--type image|video|audio|model|3d|archive|doc|code|binary] [--ext <后缀>] [--has-alpha] --json
   python tools/zcache_cli.py materialize <ID_OR_HASH> "<目标业务路径>" --mode auto
   ```

## 2. Gotchas（P0 级踩坑红线）

- **严禁触发云盘“按需下载风暴（Hydration Storm）”**：对开启了 Windows `Files On-Demand`（OneDrive / SynologyDrive / iCloud）或 `rclone mount` 的挂载目录，**严禁**无脑对全盘文件执行全文 `sha256` 读取！检索阶段一律只查本地 `zcache_index.db`；首次盘点远端冷目录时使用 `--metadata-only`（仅索引路径、大小、修改时间与按需头部字节）或只对本地已驻留热文件计算全文哈希。
- **严禁将 SQLite `WAL` 库放到 SMB / NFS / 云同步目录内**：`zcache_index.db` 必须 100% 放在**本地物理 SSD** 上（防止多机文件锁损坏数据库）；向云端备份索引只能通过 `python tools/zcache_cli.py backup-meta` 导出一致性快照或增量 `.jsonl` 到云盘。
- **硬链接（Hardlink）写污染防护**：当使用 `--mode hardlink` 将缓存池中的只读 CAS Blob 投射到业务目录时，适合**只读消费场景**（加载模型权重、引用贴图/音视频母版、依赖包）；如果业务软件会**原地修改（In-place Modify）**该文件，必须使用 `--mode copy`（或 ReFS/APFS/Btrfs 的 `reflink` 写时复制），否则会污染 CAS 原始哈希块！
- **杀毒软件 IOPS 截胡**：Windows Defender 对高频小文件缓存目录的实时扫描会吃掉 50%~80% 的随机读性能，部署完成后务必提示用户将 `<ZCacheStore>` 加入杀毒白名单或启用 Windows 11 `Dev Drive (ReFS)`。

## 3. 参考文档（单层直达）

- 总架构与高可用机制：`docs/ai-cache/01_AI_CACHE_ARCHITECTURE.md`
- 选盘打分公式与模式对比：`docs/ai-cache/02_DISK_AND_MODE_SELECTION.md`
- 外部云盘（群晖/S3/R2/AList/OneDrive）配置与守护服务：`docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md`
- 全文件格式元数据 Schema 与 FTS5 搜索语法：`docs/ai-cache/04_UNIVERSAL_META_AND_SEARCH.md`
- AI 自动部署 SOP 与故障恢复：`docs/ai-cache/05_AI_AUTO_DEPLOY_SOP.md`
