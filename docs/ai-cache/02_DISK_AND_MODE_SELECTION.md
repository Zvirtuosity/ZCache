# 02. 智能选盘、选文件系统、选缓存方式决策矩阵

> **AI 阅读导航**：本文档提供可量化的**磁盘硬件评分标准**、**操作系统级 I/O 加速调优配方**以及**四大缓存与访问模式的精确选型决策树**。AI Agent 在运行 `python tools/zcache_probe.py --json` 后，应严格依据本文档规则为用户生成推荐方案。

---

## 1. 第一步：如何选择最合适的物理盘？（Disk Selection Matrix）

缓存系统的上限由物理介质的 **4K 随机读写 IOPS**（决定元数据检索、小文件并发吞吐）与 **持续顺序读写带宽**（决定大模型加载、4K 视频拖拽）共同决定。

### 1.1 物理存储介质分级与准入红线

| 等级 | 硬件介质类型 | 4K 随机读 IOPS | 顺序吞吐 | ZCache 角色定位 | 选型判定结论 |
| :---: | :--- | :---: | :---: | :--- | :---: |
| **S 级** | **独立非系统盘 PCIe 4.0 / 5.0 NVMe SSD**（有独立 DRAM 缓存或优质 HMB TLC） | `600K ~ 1,500K` | `5,000 ~ 14,000 MB/s` | **L1 黄金主力缓存盘 + 元数据索引盘** | 🏆 **最优选** |
| **A 级** | **独立非系统盘 PCIe 3.0 NVMe SSD** | `250K ~ 500K` | `2,000 ~ 3,500 MB/s` | **L1 主力缓存盘 + 元数据索引盘** | ✅ **强烈推荐** |
| **B 级** | **与操作系统共用的单块大容量 NVMe 系统盘**（如 `C:` 或 `/`） | `300K ~ 1,000K` | `3,500 ~ 7,000 MB/s` | 单盘笔记本/迷你主机 L1 缓存盘 | ⚠️ **有条件可用**（剩余空间须 `>20%`，配额锁死在可用空间的 `40%` 内） |
| **C 级** | **本地 SATA 3.0 SSD**（AHCI 协议） | `50K ~ 95K` | `450 ~ 550 MB/s` | L1 轻量缓存盘或 **L2 温数据扩展池** | ✅ **可用**（千兆宽带云盘加速完全够用） |
| **D 级** | **本地企业级/NAS 级 CMR 垂直机械硬盘**（7200 RPM / RAID 阵列） | `150 ~ 300` | `180 ~ 260 MB/s` | **仅限 L2 大容量冷温归档池**（存放数 GB 单体大视频/压缩包） | 🚫 **禁止放 `zcache_index.db` 与零碎小文件缓存** |
| **F 级（黑名单）** | **SMR 叠瓦机械盘 / 普通 USB 优盘 / TF 卡 / 网络映射盘 (SMB/WebDAV)** | `< 100`（写满缓存后掉至个位数 KB/s） | 剧烈掉速 | **严禁作为缓存盘** | ❌ **一票否决拦截** |

### 1.2 AI 自动选盘量化打分公式（0 ~ 100 分）

`tools/zcache_probe.py` 内置了完全一致的评分器，计算逻辑如下：

$$\text{Score} = \text{MediaScore} + \text{SpaceScore} + \text{IsolationBonus} + \text{FsBonus} - \text{RiskPenalty}$$

- **介质基础分（`MediaScore`，最高 55 分）**：`NVMe SSD = 55`、`SATA/SAS SSD = 38`、`未知总线 SSD = 35`、`HDD = 10`、`USB/可移动磁盘 = 0`。
- **可用空间分（`SpaceScore`，最高 25 分）**：可用空间 `< 15 GB` 直接判 `0` 分（不可作为大文件缓存池）；`15~50 GB = 10` 分；`50~200 GB = 18` 分；`>= 200 GB = 25` 分。
- **非系统盘隔离加分（`IsolationBonus`，最高 12 分）**：独立于系统启动分区（非 `C:`、非 `/`）加 `+12` 分，彻底避开 Windows `pagefile.sys` / 系统更新 / 浏览器临时文件争抢 I/O 队列。
- **高性能文件系统加分（`FsBonus`，最高 8 分）**：Windows `ReFS (Dev Drive)` / Linux `XFS`、`Btrfs` / macOS `APFS` 加 `+8` 分；标准本地 `NTFS` / `ext4` 加 `+5` 分；`exFAT` / `FAT32` **扣 `-30` 分**（不支持硬链接、不支持细粒度权限、断电易丢表！）。

---

## 2. 第二步：文件系统与操作系统级极速 I/O 调优

选定物理盘后，正确的系统配置能让同一块 NVMe SSD 的实际小文件吞吐与响应速度再提升 **30% ~ 200%**：

### 2.1 Windows 平台极速配方（重点推荐！）
1. **必做第 1 项：将缓存根目录加入 Windows Defender 排除列表**
   Windows 实时防病毒过滤驱动（`WdFilter.sys`）会对缓存池中每一次文件落地与 AI 读取进行同步拦截扫描，在高频读取数千张贴图或代码/切片时会导致高达 **60% 的额外延迟**。
   ```powershell
   # 以管理员权限运行 PowerShell，将 ZCache 缓存池目录加入实时扫描白名单
   Add-MpPreference -ExclusionPath "D:\ZCacheStore"
   ```
2. **进阶杀手锏：Windows 11 `Dev Drive（开发驱动器 - ReFS）`**
   如果选中的 NVMe SSD 有未分配空间或允许新建一个专用 VHDX/分区格式化为 **Dev Drive (`ReFS`)**：
   - 原生支持 **`Block Cloning`（写时复制块克隆）**：即使业务软件需要“可修改的独立副本”，也能在 **1 毫秒内零额外空间克隆一个 20 GB 大文件**！
   - 自动启用 Microsoft Defender **异步性能模式**，兼顾安全与满血 IOPS。
3. **NTFS 元数据减负优化**：
   ```powershell
   # 禁用古老的 DOS 8.3 短文件名生成，减少目录下海量文件创建时的元数据写放大
   fsutil 8dot3name set D: 1
   ```

### 2.2 Linux 平台极速配方
- 挂载选项启用 `noatime,nodiratime`，避免每次缓存命中读取都触发一次无谓的磁盘 inode 时间戳回写：
  ```text
  # /etc/fstab 示例
  UUID=<NVME_UUID>  /mnt/zcache_nvme  xfs  defaults,noatime,nodiratime  0  2
  ```
- 若使用 `Btrfs` 或 `XFS (reflink=1)`，`cp --reflink=auto` 可直接实现零拷贝写时复制投射。

### 2.3 macOS 平台极速配方
- 在缓存根目录下创建空文件 `.metadata_never_index`，阻止 macOS `Spotlight (mds_stores)` 对缓存底层哈希块目录进行重复后台扫描抢占 CPU 与 SSD 带宽：
  ```bash
  touch /Volumes/FastNVMe/ZCacheStore/blobs/.metadata_never_index
  ```
- macOS 原生 `APFS` 支持 `cp -c`（`clonefile` 系统调用），支持瞬时写时复制克隆。

---

## 3. 第三步：如何选择最合适的缓存与访问方式？（Mode Selection Decision Tree）

```mermaid
flowchart TD
    Start["用户核心诉求是什么？"] --> Q1{"本地是否已安装云盘官方客户端\n(如 SynologyDrive / OneDrive)\n且不想改变现有目录路径？"}
    Q1 -->|"是"| ModeC["选择 Mode C：\n既有云盘伴生索引模式\n(本地 NVMe 独立建 SQLite FTS5 元数据库\n+ 热点资产 Pin 保活 + 0 下载风暴搜索)"]
    Q1 -->|"否"| Q2{"消费端是否对 I/O 延迟极度敏感？\n(如大模型 mmap 加载 / 4K 视频剪辑 /\nUnity & UE 工程资产 / 高频训练读取)"}
    Q2 -->|"是，追求 100% 物理盘原生速度"| ModeA["选择 Mode A：\nCAS 内容寻址 + 硬链接/Reflink 原生投射\n(物理 NVMe 原生路径访问 + 跨项目去重\n+ 后台 Rclone/云盘异步同步)"]
    Q2 -->|"否，更看重像普通本地盘符一样\n浏览云端海量 TB 目录树"| ModeB["选择 Mode B：\nRclone VFS 透明挂载模式\n(rclone mount --vfs-cache-mode full\n映射为本地盘符 Z: + ZCache 旁路元数据搜索)"]
    ModeA -.->|"两者兼得"| ModeD["选择 Mode D：混合双栈旗舰模式\n活跃工程资产走 Mode A 原生硬链接极速直读，\n海量冷归档走 Mode B 虚拟盘按需浏览，共用同一套 ZCache 元数据搜索引擎"]
    ModeB -.->|"两者兼得"| ModeD
```

### 四大模式全方位对比表

| 维度 | Mode A：CAS + 原生硬链接/Reflink 投射 | Mode B：Rclone VFS 透明虚拟盘挂载 | Mode C：既有云盘客户端伴生索引 | Mode D：混合双栈旗舰模式 |
| :--- | :--- | :--- | :--- | :--- |
| **本机读取吞吐** | **3,500 ~ 14,000 MB/s（满血内核态）** | `600 ~ 1,800 MB/s`（经 WinFsp/FUSE 转发） | 已同步文件为满血内核态 | 热工作集满血内核态 + 冷库透明访问 |
| **`mmap` 内存映射兼容性** | **完美原生支持**（`llama.cpp` / `safetensors` 秒开） | 部分场景受虚拟文件系统页缓存双份占用影响 | 已下载文件完美支持 | **完美支持** |
| **跨项目相同大文件去重** | **原生全局去重（只占 1 份 SSD 空间）** | 按路径缓存，同文件不同路径会占 2 份 | 无去重 | 热工作集全局去重 |
| **外部依赖组件** | **零第三方驱动依赖**（纯内置 `zcache_cli.py` 即可跑通本地，加 `rclone` 即可上云） | 需安装 `rclone` + `WinFsp` (Win) / `FUSE3` (Linux) / `FUSE-T` (macOS) | 依赖群晖 Drive / OneDrive 等原有客户端 | `zcache_cli.py` + `rclone` |
| **离线断网可用性** | 本地已缓存资产 **100% 离线满速读写** | 缓存期内已缓存块可读，目录列表取决于 `--dir-cache-time` | 已固定（Always keep on device）文件离线可用 | 热工作集 100% 离线无忧 |
| **AI 元数据与描述搜索** | ✅ 原生内置 | ✅ 配合 `zcache_cli.py` 旁路索引库 | ✅ 彻底治愈云盘搜索下载风暴 | ✅ 全域统一毫秒搜索 |
