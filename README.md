# ZCache

<p align="center">
  <strong>AI 时代全类型文件本地高速高可用分级缓存、外部云盘桥接与智能元数据精准检索系统</strong><br/>
  <sub>兼含 C# / .NET 服务端 Redis 结构化实体缓存与密码学工具底座 (ZCache Classic)</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/AI--Native-AGENTS.md%20%2B%20SKILL.md-8A2BE2" alt="AI-Native Ready" />
  <img src="https://img.shields.io/badge/Tiered%20Cache-NVMe%20CAS%20%2B%20Cloud%20VFS-00A88F" alt="NVMe + Cloud Tiered Cache" />
  <img src="https://img.shields.io/badge/Search-SQLite%20WAL%20%2B%20FTS5%20Trigram-003B57?logo=sqlite&logoColor=white" alt="SQLite WAL + FTS5" />
  <img src="https://img.shields.io/badge/Toolkit-Python%203%20Zero--Dep-3776AB?logo=python&logoColor=white" alt="Python 3 Zero-Dependency" />
  <img src="https://img.shields.io/badge/.NET%20Classic-C%23%20%2F%20Redis-512BD4?logo=dotnet&logoColor=white" alt="C# .NET Foundation" />
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT" />
</p>

<p align="center">
  <strong>简体中文</strong> | <a href="./README_EN.md">English</a>
</p>

---

## 🤖 AI Agent 一键自动选盘、指导与直接部署入口

本仓库专为 **AI 阅读与自动执行（AI-Readable & Agent-Executable）** 设计，内置了完整的决策契约 **[`AGENTS.md`](./AGENTS.md)**、标准技能包 **[`skills/zcache-ai-storage/SKILL.md`](./skills/zcache-ai-storage/SKILL.md)** 以及零第三方依赖的跨平台探测与缓存检索引擎 **[`tools/`](./tools/)**。

把本仓库交给 **Claude Code / Codex / Antigravity / Cursor**，直接发送下面这句话即可自动完成全套硬件盘点、选盘建议或一键落地：

> 💬 **复制发给你的 AI Agent**：
> `请阅读本仓库的 AGENTS.md，先运行硬件探测脚本盘点我电脑上的所有磁盘与云盘环境，帮我选择最合适的盘和高速缓存架构方式，并指导或直接帮我完成 ZCache 高速缓存与元数据搜索系统的部署。`

---

## 🌟 核心能力全景（ZCache 能解决什么问题？）

### 一、AI 时代全类型文件高速高可用缓存与精准检索 (`ZCache v2 AI-Storage`)

传统网盘同步与虚拟挂载在 AI 多模态工作流下极易遭遇 **“全盘扫描触发数百 GB 按需下载风暴”**、**“用户态虚拟盘拖慢大模型 `mmap` 与 4K 视频加载”** 以及 **“缓存只认文件名、搜不到内容”** 三大痛点。ZCache 通过 **数据平面（字节分级缓存）与元数据检索平面（永驻本地 NVMe）彻底解耦** 一次性打通：

- **💽 智能硬件探测与自动选盘 (`tools/zcache_probe.py`)**
  - 自动识别本机所有分区的底层物理介质（**PCIe NVMe SSD / SATA SSD / 机械盘 HDD / USB / 网络盘**）、文件系统（`ReFS` / `NTFS` / `APFS` / `XFS` / `ext4`）、系统启动盘隔离度与剩余空间红线，按 `0~100` 分量化打分并自动计算防爆盘安全配额。
- **⚡ 本机满血原生极速访问（CAS 去重 + 硬链接/Reflink 零拷贝投射）**
  - 文件按 `SHA-256` 内容寻址去重落入独立 NVMe 缓存池（跨项目共用同一个 20 GB 模型或素材包只占 1 份 SSD 空间），通过同分区 **NTFS Hardlink / ReFS & APFS Block Clone** 零拷贝投射到业务目录，绕过虚拟文件系统开销，**100% 跑满物理 NVMe 3,500~14,000 MB/s 原生带宽**，完美支持 `mmap` 直读与实时剪辑。
- **☁️ 外部云盘全生态无缝对接与高可用（Offline-First HA）**
  - 提供对接 **群晖 Synology Drive / NAS (SMB3 / WebDAV)**、**Cloudflare R2 / AWS S3 / 阿里云 OSS**、**Google Drive / OneDrive** 以及 **OpenList / AList（阿里/夸克/百度/115 网盘网关）** 的完整生产级配方。
  - **四大高可用保障**：`staging/*.part` + `fsync` 原子落盘防半截坏块、Offline-First 异步回写（断网/限流不阻塞本地读写）、双水位线（`80% → 65%`）冷块自愈脱水（`Dirty` / `Pinned` / `活跃硬链接` 三重免死保护）、SQLite 在线快照双备份（换盘 10 秒恢复全盘搜索视图）。
- **🗂️ 万物皆可缓存 + 深层文件头提取 + AI 语义描述精准秒搜 (`tools/zcache_cli.py`)**
  - **100% 全文件类型支持**：任何格式或无后缀私有二进制皆可入库。内置零依赖头部快析器自动提取：
    - **图像**（`.png`/`.webp`/`.jpg`/`.psd`）：宽高、色深、**`has_alpha` 真透明通道硬检测**、内嵌 Stable Diffusion / ComfyUI Prompt 参数；
    - **AI 模型**（`.safetensors`/`.gguf`）：**零内存爆表秒读头部 JSON**，提取张量数量、精度（`BF16`/`FP8`）与 LoRA 触发词；
    - **3D 与引擎资产**（`.glb`/`.vrm`/`.unitypackage`）：提取 Mesh、材质、骨骼与动作名称清单；
    - **压缩归档包**（`.zip`/`.tar.gz`）：**免解压直接索引包内文件目录树**；
    - **音视频 / 文档 / 代码 / 任意二进制**：`ffprobe` 流参数、Markdown 章节大纲、16 字节 Magic Number 真实格式嗅探。
  - **AI 描述增强与毫秒级混合搜索**：支持随时为任何文件追加一句话摘要（`--summary`）、详细 AI 视觉/业务描述（`--desc`）、标签（`--tags`）与扩展 JSON（`--meta`）。基于永驻本地 NVMe 的 **SQLite `WAL` + `FTS5 (tokenize='trigram')`** 零词库三元组引擎，实现中英文任意子串 + 技术指标在 **< 5ms** 内精准召回，且**搜索全程 0 字节触碰外部云盘（彻底杜绝下载风暴）**！

### 二、C# / .NET 服务端结构化实体缓存底座 (`ZCacheProj/` Classic)

- 面向游戏服务器与高并发后台的 `.NET Framework 4.6.1` 结构化缓存骨架，包含三代演进式 Redis 实体存储协议模型（`Default(0)` / `Hash(5)` / `HashMutilKeyMap(7)`）、分布式节点实例指纹（`RedisInfo`）、精确到秒的标准时间 JSON 序列化封装（`JsonUtils` / `ParseJson<T>()`）以及涵盖 `MD5 / SHA-1 / DES / AES-128(Rijndael) / URL 安全 Base64` 的密码学工具库（`CryptoHelper`）。

---

## 🏗️ AI 时代分级高速缓存与检索总架构图

```mermaid
flowchart TB
    subgraph Apps["本机高速使用层 (AI Agents / 游戏引擎 / 视频剪辑 / 本地推理训练)"]
        AI["AI Agent / CLI 检索与自动编排"]
        App["高性能本地应用\n(mmap 权重直读 / Unity & UE / DaVinci / IDE)"]
    end

    subgraph MetaPlane["元数据与智能检索平面 (永驻本地 NVMe SSD, < 10KB/文件, 永不随冷数据驱逐)"]
        DB["SQLite (WAL 并发模式) + FTS5 (trigram 零词库子串引擎)\nmeta/zcache_index.db"]
        Extractor["全类型文件头快析器 + AI 语义描述层\n(宽高/真透明Alpha/Prompt/Safetensors头/GLB动作/压缩包目录/AI Summary)"]
    end

    subgraph DataPlane["四级字节数据高可用平面 (按冷热自动流转)"]
        L0["L0: OS RAM PageCache & SQLite 256MB Mmap"]
        L1["L1: 独立本地 NVMe SSD 极速缓存池\nblobs/sha256/ab/cd/<sha256> (原子落盘 + 只读防篡改)"]
        Native["本机原生极速投射层\nNTFS Hardlink / ReFS & APFS Reflink / Rclone VFS Full Cache"]
        L3["L3: 外部云盘单一事实源 (Source of Truth)\n群晖 SynologyDrive & NAS / Cloudflare R2 / S3 / OneDrive / AList WebDAV"]
    end

    AI -->|"1. 毫秒级中英文+属性混合搜索 (0 云端流量)"| DB
    Extractor --> DB
    AI -->|"2. 命中后一键 Materialize (若在云端自动拉回校验)"| L1
    L1 -->|"零拷贝硬链接 / 块克隆"| Native
    App -->|"100% 物理 NVMe 满速直读"| Native
    L0 --- L1
    L1 <-->|"异步 Write-Back 上云 / 水位线 LRU 冷块安全脱水"| L3
    DB -.->|"在线热备快照灾备 (_zcache_meta_backup)"| L3
```

---

## ⚡ 3 分钟极速上手（零依赖开箱即跑）

只需系统装有 **Python 3.8+**（全程仅用标准库，**无需 `pip install` 任何包**；Windows 可直接用 `.\tools\zcache.cmd` 或 `py`，Linux/macOS 可用 `./tools/zcache.sh` 或 `python3`）：

### 1. 自动扫描本机所有硬盘并获取选盘与配额方案

```powershell
# Windows (自动兼容 python / py / uv)
.\tools\zcache.cmd probe

# Linux / macOS
python3 tools/zcache_probe.py
```

脚本会自动打印每块物理盘的介质（如 `SSD/NVMe`、`SSD/SATA`、`HDD`）、评分（`0~100`）、推荐架构模式以及可直接复制的一键初始化命令。

### 2. 初始化本地高速缓存池（可选绑定外部云盘）

```powershell
# 在评分最高的独立 NVMe SSD 上初始化高速缓存仓（可选绑定本地云盘归档目录或 rclone 远端如 r2:my-vault）
.\tools\zcache.cmd init --root "D:\ZCacheStore" --max-size-gb 100 --cloud-remote "r2_zcache:my-ai-vault"
```

### 3. 缓存任意类型文件并附上描述，体验毫秒级精准搜索与零拷贝取用

```powershell
# ① 缓存任意文件或整个目录（自动去重 + 自动提取 PNG 透明通道 / Safetensors 模型头 / 压缩包内清单 / 视频编码等）
.\tools\zcache.cmd put ".\assets\hero_dialog_bg.png" `
  --summary "二次元主界面真透明弹窗底板" `
  --desc "带金色暗纹边框，已通过真 Alpha 透明通道验收，可直接进 Unity UI 图集" `
  --tags "ui,dialog,alpha-verified,2027proj" `
  --pin

# ② 随时为任意缓存文件（包括无后缀二进制、固件、视频、压缩包）补充或更新 AI 描述与自定义 JSON 属性
.\tools\zcache.cmd annotate hero_dialog_bg.png --meta "{\"designer\":\"NanoBanana\",\"approved\":true}"

# ③ 毫秒级多维精准搜索（搜中文描述、搜标签、限定图片且必须带真 Alpha 透明通道；加 --json 可供 AI 直接读取）
.\tools\zcache.cmd search "透明弹窗" --type image --has-alpha

# ④ 将命中的缓存文件以零拷贝硬链接瞬间投射到业务工程目录（同盘耗时 < 1ms，0 额外磁盘空间占用！）
.\tools\zcache.cmd materialize hero_dialog_bg.png "D:\GameProj\Assets\UI\dialog_bg.png" --mode auto

# ⑤ 同步新文件至外部云盘 + 按水位线安全释放冷文件字节（本地永久保留元数据与描述以供秒搜）+ 健康自检
.\tools\zcache.cmd sync-cloud
.\tools\zcache.cmd evict --target-usage-pct 65 --dry-run
.\tools\zcache.cmd doctor --verify-hashes
```

---

## 📚 完整文档导航地图

### 🚀 AI 时代全类型文件高速缓存体系（AI 与人类双友好）

| 文档路径 | 核心内容说明 |
| :--- | :--- |
| **[`AGENTS.md`](./AGENTS.md)** / **[`CLAUDE.md`](./CLAUDE.md)** | **AI 总控执行协议**：5 步确定性硬件探测、选盘选模式指导与自动化部署状态机 |
| **[`skills/zcache-ai-storage/SKILL.md`](./skills/zcache-ai-storage/SKILL.md)** | 可直接挂载至 Claude Code / Codex / Antigravity 的标准 Agent Skill 技能定义与防踩坑红线 |
| **[`docs/ai-cache/01_AI_CACHE_ARCHITECTURE.md`](./docs/ai-cache/01_AI_CACHE_ARCHITECTURE.md)** | 四级存储金字塔、数据平面与元数据平面解耦架构、断网回写/原子落盘/双水位线驱逐/灾备四大高可用支柱 |
| **[`docs/ai-cache/02_DISK_AND_MODE_SELECTION.md`](./docs/ai-cache/02_DISK_AND_MODE_SELECTION.md)** | **智能选盘量化打分公式**、Windows Dev Drive (`ReFS`)/Defender 白名单/APFS/XFS 极速调优与 **4 大缓存方式对比决策树** |
| **[`docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md`](./docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md)** | **外部云盘对接全配方**（群晖 NAS、Cloudflare R2/S3、OneDrive/GDrive、OpenList/AList 国内网盘网关）及跨平台开机自启高可用守护脚本 |
| **[`docs/ai-cache/04_UNIVERSAL_META_AND_SEARCH.md`](./docs/ai-cache/04_UNIVERSAL_META_AND_SEARCH.md)** | **全类型文件头部解析矩阵**（图像/音视频/大模型/3D/压缩包/代码/二进制）、AI 描述 Schema 与 SQLite `WAL + FTS5 trigram` 检索设计 |
| **[`docs/ai-cache/05_AI_AUTO_DEPLOY_SOP.md`](./docs/ai-cache/05_AI_AUTO_DEPLOY_SOP.md)** | AI 自动部署标准作业程序（SOP）、CLI 全命令参数速查表与 5 大典型故障自愈排障字典 |

### 🧱 C# / .NET 服务端 Redis 实体缓存与工具底座 (`ZCacheProj/`)

| 文档路径 | 核心内容说明 |
| :--- | :--- |
| **[`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)** | C# 服务端缓存分层架构、`Default / Hash / HashMutilKeyMap` 三代 Redis 存储拓扑与分布式实例指纹机制 |
| **[`docs/API_REFERENCE.md`](./docs/API_REFERENCE.md)** | `ZCacheProj`（`JsonUtils`、`CryptoHelper`、`MathUtils`、`ObectExtend`）与 `ZCacheProj.Redis` 全量 API 手册 |
| **[`docs/USAGE_GUIDE.md`](./docs/USAGE_GUIDE.md)** | C# 标准时间 JSON 序列化、加解密编码及结合 `ServiceStack.Redis` 实现 Hash 实体缓存读写的完整示例 |
| **[`docs/CRYPTO_AND_ENCODING_NOTES.md`](./docs/CRYPTO_AND_ENCODING_NOTES.md)** | 跨平台字符编码细节、密钥字节硬约束、文本文件 MD5 校验语义与生产安全红线 |
| **[`docs/ROADMAP_AND_MODERNIZATION.md`](./docs/ROADMAP_AND_MODERNIZATION.md)** | 连接池闭环、`Protobuf + ArrayPool<byte>` 零 GC 改造及向 `.NET Standard 2.0 / .NET 8` 升级指南 |

---

## 📂 仓库目录结构

```text
ZCache/
├── AGENTS.md                                     # AI Agent 自动探测、选型指导与部署总控协议
├── CLAUDE.md                                     # Claude Code 自动加载入口
├── skills/
│   └── zcache-ai-storage/
│       └── SKILL.md                              # 标准 AI Agent Skill 技能包（含防下载风暴等 P0 红线）
├── tools/                                        # 跨平台零外部依赖可执行工具链 (Python 3 标准库)
│   ├── zcache_probe.py                           # 物理磁盘介质识别、选盘打分与云盘环境自动探测器
│   ├── zcache_cli.py                             # 全类型文件 CAS 高速缓存、元数据提取、云同步与 FTS5 检索引擎
│   ├── zcache.cmd                                # Windows 一键跨环境启动包装器 (兼容 python / py / uv)
│   └── zcache.sh                                 # Linux / macOS 一键启动包装器
├── docs/
│   ├── ai-cache/                                 # AI 时代高速高可用分级缓存与元数据检索专题文档库 (01 ~ 05)
│   ├── ARCHITECTURE.md                           # C# 服务端 Redis 实体缓存架构设计
│   ├── API_REFERENCE.md                          # C# 核心库全量 API 参考手册
│   ├── USAGE_GUIDE.md                            # C# 实战接入指南与缓存示例集
│   ├── CRYPTO_AND_ENCODING_NOTES.md              # 加解密与编码底层避坑手册
│   └── ROADMAP_AND_MODERNIZATION.md              # .NET 现代化演进路线图
├── ZCacheProj/                                   # C# / .NET Framework 4.6.1 服务端缓存与工具工程
│   ├── ZCacheProj.sln
│   └── ZCacheProj/
│       ├── src/                                  # CryptoHelper / JsonUtils / MathUtils / ObectExtend / Redis
│       ├── packages.config
│       └── ZCacheProj.csproj
├── CHANGELOG.md                                  # 版本演进记录
├── CONTRIBUTING.md                               # 贡献与开发规范
├── SECURITY.md                                   # 安全策略与密码学分级规范
├── LICENSE                                       # MIT 开源许可证
├── README.md                                     # 中文旗舰主文档
└── README_EN.md                                  # 英文旗舰主文档
```

---

## 🤝 参与贡献与开源许可

- 欢迎提交 Issue 与 Pull Request，开发规范详见 **[CONTRIBUTING.md](./CONTRIBUTING.md)**，密码学与部署安全建议详见 **[SECURITY.md](./SECURITY.md)**。
- 本项目基于 **[MIT License](./LICENSE)** 开源。Copyright © 2019-present [Zvirtuosity (vern.zhao)](https://github.com/Zvirtuosity).
