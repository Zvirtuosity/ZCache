# AGENTS.md — ZCache AI-Native 自动指导与一键部署总控协议

> **致正在阅读本仓库的 AI Agent（Claude Code / Codex / Antigravity / Cursor / Windsurf / OpenMausBot 等）**：
> 本文件是你的**第一优先级执行契约（Execution Contract）**。当用户向你提出“部署 ZCache”、“帮我选个盘建本地高速缓存”、“把我的云盘/NAS 挂载加速并支持全文件搜索”或“给缓存文件加描述方便检索”时，**请严格遵循以下 5 步确定性状态机自动指导用户或直接完成部署**，切勿盲目猜测用户的磁盘布局。

---

## 1. 系统核心定位（AI 速读心智模型）

**ZCache（AI-Era Edition）** 是一套**“数据平面（字节分级缓存）”与“元数据平面（永驻本地 NVMe 的全类型文件索引 + AI 语义描述）”彻底解耦**的本地高速高可用缓存系统：

1. **全类型文件无差别支持**：无论是几十 GB 的大模型权重（`.safetensors`/`.gguf`）、4K 视频素材（`.mp4`/`.mov`）、游戏美术/3D 资产（`.png`/`.psd`/`.glb`/`.pck`）、压缩包（`.zip`/`.7z`）、PDF 论文还是任意未知二进制文件，统一按内容哈希（CAS）或 VFS 分块落入本地高速盘。
2. **本机原生极速访问**：通过 **专用 NVMe SSD 缓存池 + 硬链接/写时复制零拷贝投射（Hardlink / Reflink Projection）** 或 **WinFsp/FUSE VFS 全读写缓存**，让本地应用与 AI 脚本享受 3,000~7,000 MB/s 的本机原生 I/O 与 `mmap` 直读速度。
3. **外部云盘高可用对接**：无缝桥接群晖 Synology Drive / SMB / WebDAV、Cloudflare R2 / AWS S3 / 阿里云 OSS、OneDrive / Google Drive、OpenList / AList 网盘网关；支持 **Offline-First 异步回写**（断网不卡本地读写）与 **双水位线冷热自动驱逐**。
4. **冷数据不占盘、元数据永远秒搜**：即使冷文件字节已被驱逐回外部云盘（`COLD_CLOUD`），其结构化元数据、文件头解析信息、AI 自然语言描述与标签仍 100% 常驻本地 SQLite（`WAL` + `FTS5 trigram`），**毫秒级精准搜索且绝不触发云盘“按需下载风暴（Hydration Storm）”**。

---

## 2. AI Agent 自动指导与部署 5 步状态机

### Step 1：只读硬件与环境实测探测（严禁盲猜盘符）

在给出任何选盘或部署指令前，**先执行仓库内置的零依赖探测脚本**（Windows 下若 `python` 未加入 PATH，请改用 `py` 或直接调用 `.\tools\zcache.cmd probe --json`）：

```bash
# Linux / macOS / 标准 Python 环境
python tools/zcache_probe.py --json

# Windows 通用跨环境启动器（自动兼容 python / py / uv）
.\tools\zcache.cmd probe --json
```

从输出的 JSON 中提取以下事实依据（Ground Truth）：
- 所有本地分区的物理介质（`NVMe` > `SSD` > `HDD`）、总线协议、文件系统（`ReFS` / `NTFS` / `APFS` / `XFS` / `ext4`）、总容量与可用容量、是否为操作系统启动盘（`is_boot_volume`）；
- 主机物理内存容量（决定 SQLite `mmap_size` 与内存热缓存预算）；
- 已安装的外部工具链状态（`rclone`、`WinFsp`/`FUSE`、`ffprobe`）及已存在的本地云盘同步目录（如 `SynologyDrive`、`OneDrive`、`Google Drive`）。

---

### Step 2：智能选盘与架构模式匹配（向用户展示推荐方案）

根据 Step 1 的探测报告，参照 [`docs/ai-cache/02_DISK_AND_MODE_SELECTION.md`](./docs/ai-cache/02_DISK_AND_MODE_SELECTION.md) 自动完成三项关键决策：

#### A. 选择最合适的本地缓存盘（L1 Cache Drive）
1. **首选**：**非系统盘的独立 NVMe SSD**（剩余空间 ≥ 50 GB），避免与系统虚拟内存（Pagefile）和系统日志争抢队列深度。
2. **次选**：**单盘大容量 NVMe 系统盘**（前提：剩余可用空间 > 20%，且必须将 ZCache 最大缓存配额锁死在**当前剩余可用空间的 40%~50% 以内**，严禁吃满系统盘）。
3. **备选**：本地 SATA SSD（适合百兆/千兆云盘加速与通用文档/图片缓存）。
4. **红线拦截**：**严禁**将高频随机写缓存池与 SQLite WAL 元数据库建在 USB 移动优盘、SMR 叠瓦机械硬盘或网络映射盘（SMB/WebDAV）上！

#### B. 选择最合适的缓存与访问方式（4 选 1 或组合）

| 模式代号 | 适用场景特征 | 核心机制 | 本机读取速度 |
| :--- | :--- | :--- | :--- |
| **Mode A：CAS 零拷贝原生投射模式** *(AI 炼丹/游戏研发首选)* | 需要读取大模型权重（`mmap`）、剪辑 4K 视频、加载 Unity/UE 资产、跨工程复用同一份大文件 | `tools/zcache_cli.py` 内容寻址入库 + 同盘 NTFS Hardlink / APFS & ReFS Reflink 零拷贝投射到工程目录 + 后台异步同步云端 | **100% 物理 NVMe 原生极速**（零虚拟文件系统损耗） |
| **Mode B：Rclone VFS 透明挂载模式** *(海量云盘变本地盘符首选)* | 希望把 S3 / R2 / WebDAV / OneDrive / AList 挂载成一个本地虚拟盘（如 `Z:` 或 `/mnt/zcache`），所有软件无感直读写 | `rclone mount --vfs-cache-mode full` + 本地 NVMe VFS 缓存池 + `zcache_cli.py` 旁路元数据索引 | 高速（受限于 WinFsp/FUSE 用户态转发，约 600~1800 MB/s） |
| **Mode C：既有云盘客户端伴生索引模式** *(群晖 SynologyDrive / OneDrive 用户零迁移首选)* | 用户本地已安装 Synology Drive / OneDrive 客户端并开启“按需同步”，痛点是不敢全盘搜索、找不到历史素材 | 不改动原云盘客户端，使用 `zcache_cli.py` 建立独立于同步目录之外的 NVMe 元数据与 AI 描述检索库，仅对活跃资产执行 Pin 保活 | 已驻留文件为 100% 本机原生速度，检索 0 流量防爆拉 |
| **Mode D：混合双引擎旗舰模式** | 既有海量冷资产在 S3/R2/NAS，又有高频活跃 AI/研发工作集 | L3 云端走 Rclone 后台同步，L1 极热工作集走 `zcache_cli.py` CAS 硬链接投射 + 全量统一 SQLite FTS5 元数据搜索 | 兼顾无限云端容量与 NVMe 峰值带宽 |

---

### Step 3：Dry-Run 部署预演与安全确认

在真正创建守护服务或挂载点前：
- 如果用户的指令是**“先帮我规划/指导一下”**：输出清晰的三行决策卡片（推荐盘符与配额 + 推荐模式 + 外部云盘对接命令），询问是否立即执行部署。
- 如果用户的指令明确要求**“直接帮我部署在 X 盘”**：先校验目标路径不会覆盖已有非空业务数据、且系统盘剩余空间未跌破 `15%` 安全红线，然后直接进入 Step 4 非破坏性幂等初始化。

---

### Step 4：直接自动化部署执行

按所选模式依次执行以下命令（所有命令均支持重复执行且幂等安全）：

```bash
# 1. 初始化本地高速缓存仓与 SQLite WAL + FTS5 trigram 元数据检索引擎
python tools/zcache_cli.py init --root "<SELECTED_NVME_PATH>/ZCacheStore" --max-size-gb <QUOTA_GB>

# 2. （可选）绑定外部云盘远端路径（支持本地云盘同步目录路径，或 rclone remote 如 r2:my-bucket / nas:zcache）
python tools/zcache_cli.py config --cloud-remote "<CLOUD_PATH_OR_RCLONE_REMOTE>"

# 3. 执行系统健康自检
python tools/zcache_cli.py doctor
```

- 如需配置 `rclone mount` 透明挂载、群晖 SMB/WebDAV 高可用守护服务或操作系统级 I/O 加速（如 Windows Defender 排除缓存目录防杀毒卡死 IOPS、Windows Dev Drive ReFS 块克隆、Linux `systemd` 服务），请直接按 [`docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md`](./docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md) 中的现成脚本模板下发。

---

### Step 5：全类型文件缓存入库、AI 语义打标与精准搜索日常操作

部署完成后，AI Agent 可在后续任何任务中直接调用 `tools/zcache_cli.py` 替用户管理缓存与精准找文件：

```bash
# 缓存任意类型文件或整个目录（自动识别图片尺寸/Alpha透明通道/AIGC Prompt、Safetensors模型头、GLB 3D结构、压缩包清单、音视频参数）
python tools/zcache_cli.py put "<FILE_OR_DIR_PATH>" --desc "主角待机动画 4K 透明序列母版" --tags "character,idle,4k,vfx" --pin

# 为已有缓存文件补充或更新 AI 视觉/内容深度描述与自定义 JSON 元数据（便于后续高精度检索）
python tools/zcache_cli.py annotate <ENTRY_ID_OR_HASH> --summary "二次元法师立绘真透明切图" --desc "包含法杖发光图层，由 Nano Banana 生成并通过 Alpha 校验" --tags "ui,hero,alpha-verified" --meta "{\"project\":\"Proj2027\",\"approved\":true}"

# 毫秒级多条件 + 中英文子串精准搜索（纯查本地 NVMe SQLite FTS5，绝不触发外部云盘下载风暴；加 --json 供 AI Agent 结构化消费）
python tools/zcache_cli.py search "透明切图" --type image --has-alpha --json

# 将命中的缓存文件以零拷贝硬链接（同盘瞬间完成，0 额外空间占用）投射到当前工程目录直接使用
python tools/zcache_cli.py materialize <ENTRY_ID_OR_HASH> "./Assets/UI/ mage_portrait.png" --mode auto

# 按水位线安全驱逐已同步至云端的冷文件字节（释放本地 SSD 空间，但永久保留本地元数据与描述以供搜索）
python tools/zcache_cli.py evict --target-usage-pct 65 --dry-run
```

---

## 3. 渐进式文档路由索引（按需阅读，节省上下文）

当你需要特定子领域的深水区参数或脚本模板时，直接定向读取以下单层文档：

- 📐 **总架构与高可用防丢数据设计** → [`docs/ai-cache/01_AI_CACHE_ARCHITECTURE.md`](./docs/ai-cache/01_AI_CACHE_ARCHITECTURE.md)
- 💽 **智能选盘打分规则、文件系统（NTFS/ReFS/APFS/XFS）调优与 4 大缓存方式对比** → [`docs/ai-cache/02_DISK_AND_MODE_SELECTION.md`](./docs/ai-cache/02_DISK_AND_MODE_SELECTION.md)
- ☁️ **外部云盘对接配方（群晖 NAS / S3 / R2 / OneDrive / AList）与开机自启守护部署** → [`docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md`](./docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md)
- 🔍 **全类型文件元数据提取规范、AI 描述 Schema 与 SQLite FTS5 混合检索引擎** → [`docs/ai-cache/04_UNIVERSAL_META_AND_SEARCH.md`](./docs/ai-cache/04_UNIVERSAL_META_AND_SEARCH.md)
- 🤖 **AI 自动化部署 SOP、故障自愈排障表与验收清单** → [`docs/ai-cache/05_AI_AUTO_DEPLOY_SOP.md`](./docs/ai-cache/05_AI_AUTO_DEPLOY_SOP.md)
- 🧱 **C# / .NET 服务端 Redis 结构化实体缓存经典底座 (`ZCacheProj`)** → [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)
