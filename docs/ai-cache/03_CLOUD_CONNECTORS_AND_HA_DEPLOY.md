# 03. 外部云盘全生态对接与高可用自动化部署手册

> **AI 阅读导航**：本文档提供 ZCache 对接主流外部云盘与 NAS 的**生产级参数配方**，以及在 Windows、Linux、macOS 上部署后台高可用常驻服务的**可直接执行脚本模板**。

---

## 1. 外部云盘连接器选型总表

ZCache 采用 **“本地高速引擎（`zcache_cli.py`）+ 标准传输协议层（原生路径 / SMB3 / `rclone` 70+ 云存储后端）”** 的开放式连接架构：

| 外部云盘 / 远端存储类型 | 推荐对接协议 | 典型代表 | 核心调优要点 |
| :--- | :--- | :--- | :--- |
| **自建 / 团队 NAS** | 局域网：`SMB 3.1.1` / `NFSv4`<br>异地组网：Tailscale + `WebDAV` / `SFTP` | **群晖 Synology NAS**、威联通 QNAP、TrueNAS、飞牛 fnOS | 局域网开启 SMB 多通道跑满 2.5G/10G；异地开启本地 NVMe 写回缓存屏蔽公网高延迟 |
| **S3 兼容对象存储** *(AI 资产冷底座首选)* | `S3 API` (`rclone s3`) | **Cloudflare R2（零下行流量费！）**、AWS S3、阿里云 OSS、腾讯云 COS、MinIO / RustFS | 调大 `--s3-chunk-size 64M` 与 `--s3-upload-concurrency 8`，大文件分片并发拉满带宽 |
| **国际主流公有网盘** | 官方 OAuth API (`rclone drive` / `onedrive`) | Google Drive、Microsoft OneDrive / SharePoint、Dropbox | **必须配置个人专属 `client_id`**，规避公共配额 `403 Rate Limit` 限流 |
| **国内网盘全家桶** | **OpenList / AList 本地网关** → `WebDAV` | 阿里云盘、夸克网盘、百度网盘、115 网盘、天翼云盘 | **严控并发**（`--transfers 2 --tpslimit 4`）防网盘风控封禁，靠本地 NVMe 缓存吸收 99% 重复读 |

---

## 2. 主流外部云盘高可用对接实战配方

### 配方 A：群晖 Synology Drive / 群晖 NAS 双场景对接

#### 场景 A1：你本机已安装 `Synology Drive Client`（开启了按需同步）
- **痛点**：`SynologyDrive` 目录下的冷文件带有 Windows `FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS` 离线属性，一旦 AI Agent 或搜索工具打开文件读取内容，群晖客户端会立刻阻塞进程从 NAS 下载整文件。
- **高可用接入方案（Mode C / Mode A 联动）**：
  1. **缓存库必须建在 `SynologyDrive` 目录之外的本地 NVMe 路径**（如 `D:\ZCacheStore`，严禁把 `zcache_index.db` 放进 `SynologyDrive` 实时同步文件夹内导致 SQLite `WAL` 锁冲突！）。
  2. 将 `cloud_remote` 指向群晖备份子目录（如 `E:\SynologyDrive\ZCacheVault`）或群晖 WebDAV/SMB，仅把打包好的冷 Blob 与 `_zcache_meta_backup` 快照单向归档进去。
  3. 对已有 `SynologyDrive` 工作目录建立索引时，只对**本地已驻留文件**提取全文哈希与文件头，对离线占位文件仅登记路径、大小与人工/AI 描述。

#### 场景 A2：局域网 2.5G/10G 或异地直接加速群晖共享文件夹
```powershell
# 使用 rclone 配置群晖 WebDAV 或 SMB 后端后，绑定至 ZCache：
python tools/zcache_cli.py init --root "D:\ZCacheStore" --cloud-remote "synology_nas:StudioVault/ZCache" --max-size-gb 300
```

---

### 配方 B：Cloudflare R2 / AWS S3 / 阿里云 OSS（无限容量 + 零出口流量费黄金组合）

对于动辄数百 GB 的 AI 模型切片、训练数据集、视频母版与游戏构建产物，**本地 NVMe SSD (L1) + Cloudflare R2 (L3)** 是性价比与高可用性的天花板组合（R2 免收公网下行流量费，多机拉取缓存零额外账单）：

1. 在 `~/.config/rclone/rclone.conf`（Windows 为 `%APPDATA%\rclone\rclone.conf`）中添加配置（凭据仅存本机，切勿提交 Git）：
   ```ini
   [r2_zcache]
   type = s3
   provider = Cloudflare
   access_key_id = <YOUR_R2_ACCESS_KEY_ID>
   secret_access_key = <YOUR_R2_SECRET_ACCESS_KEY>
   endpoint = https://<ACCOUNT_ID>.r2.cloudflarestorage.com
   acl = private
   no_check_bucket = true
   chunk_size = 64Mi
   upload_concurrency = 8
   ```
2. 绑定 ZCache 云端底座并验证连通性：
   ```bash
   python tools/zcache_cli.py config --cloud-remote "r2_zcache:my-ai-cache-bucket"
   python tools/zcache_cli.py sync-cloud --dry-run
   ```

---

### 配方 C：通过 OpenList / AList 统一对接阿里云盘 / 夸克 / 百度 / 115 网盘

1. 在本机或局域网软路由/NAS 部署 OpenList（或 AList），挂载你的各类公有网盘，启用内置 WebDAV（例如 `http://127.0.0.1:5244/dav`）。
2. 配置 `rclone` WebDAV 远端 `alist_dav:`。
3. **防风控高可用参数铁律**：国内网盘对高频并发请求极其敏感，挂载或同步时必须加上限速保护，把高频随机 I/O 100% 留在本地 NVMe SSD 吸收：
   ```bash
   --transfers 2 --checkers 4 --tpslimit 4 --tpslimit-burst 4 --vfs-read-chunk-size 32M --vfs-read-chunk-size-limit 256M
   ```

---

## 3. Mode B 透明虚拟高速盘（`rclone mount`）生产级黄金参数模板

当你希望将上述任意外部云盘直接映射为一个**带本地 NVMe 读写全缓存、断网不崩、大文件分段预读的高速本地盘符**（如 Windows `Z:` 或 Linux/macOS `/mnt/zcache`）时，请使用以下经过实战调优的参数模板：

```bash
rclone mount <REMOTE_NAME>:<REMOTE_PATH> <MOUNT_POINT> \
  --cache-dir "<FAST_NVME_PATH>/ZCacheVFS" \
  --vfs-cache-mode full \
  --vfs-cache-max-size 200G \
  --vfs-cache-max-age 720h \
  --vfs-cache-min-free-space 30G \
  --vfs-write-back 10s \
  --vfs-read-ahead 128M \
  --vfs-read-chunk-size 32M \
  --vfs-read-chunk-size-limit 512M \
  --vfs-fast-fingerprint \
  --dir-cache-time 24h \
  --attr-timeout 1h \
  --buffer-size 32M \
  --transfers 6 \
  --retries 10 \
  --low-level-retries 20
```

### 关键高可用参数逐项解读（AI 调参依据）

- `--vfs-cache-mode full`：开启**完整读写稀疏文件缓存**。读文件时只下载被请求的数据块并持久化在本地 NVMe（下次再读同一区域直接走本地 NVMe 零延迟返回）；写文件时先瞬间写入本地 NVMe，应用立即返回。
- `--vfs-cache-min-free-space 30G`：**防爆盘生命线**！无论 `--vfs-cache-max-size` 设多大，一旦物理 SSD 剩余空间跌破 `30 GB`，立即强制驱逐最冷的已同步缓存块。
- `--vfs-write-back 10s`：本地文件关闭 `10 秒` 后再异步合并上传云端。对于编译、渲染导出或 AI 脚本频繁创建又立刻重命名/追加临时文件的场景，避免无意义的半成品反复上传。
- `--vfs-fast-fingerprint`：使用大小与修改时间快速校验缓存有效性，避免每次打开几十 GB 大文件都重新全量计算远端慢哈希。

---

## 4. 跨平台开机自启与崩溃自愈守护部署

### 4.1 Windows 无黑框高可用后台守护（WinFsp + 计划任务一键注册）

1. 前置安装 WinFsp 虚拟文件系统驱动：`winget install WinFsp.WinFsp` 与 `winget install Rclone.Rclone`。
2. 使用 PowerShell 注册系统级开机自动挂载与失败自动重启任务（无需保持终端窗口）：

```powershell
$Action = New-ScheduledTaskAction -Execute "rclone.exe" -Argument 'mount r2_zcache:my-bucket Z: --cache-dir "D:\ZCacheVFS" --vfs-cache-mode full --vfs-cache-max-size 200G --vfs-cache-min-free-space 30G --vfs-write-back 10s --vfs-fast-fingerprint --dir-cache-time 24h --network-mode --volname "ZCache_HighSpeed"'
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "ZCache_VFS_Mount_Daemon" -Action $Action -Trigger $Trigger -Settings $Settings -Description "ZCache High-Speed NVMe Tiered Cloud Mount"
Start-ScheduledTask -TaskName "ZCache_VFS_Mount_Daemon"
```

### 4.2 Linux (`systemd` 用户态/系统态自愈服务)

创建 `/etc/systemd/system/zcache-mount.service`：

```ini
[Unit]
Description=ZCache High-Speed NVMe VFS Tiered Cache Mount
After=network-online.target
Wants=network-online.target

[Service]
Type=notify
ExecStartPre=/bin/mkdir -p /mnt/zcache /mnt/nvme0/ZCacheVFS
ExecStartPre=-/usr/bin/fusermount3 -uz /mnt/zcache
ExecStart=/usr/bin/rclone mount r2_zcache:my-bucket /mnt/zcache \
  --allow-other \
  --cache-dir /mnt/nvme0/ZCacheVFS \
  --vfs-cache-mode full \
  --vfs-cache-max-size 250G \
  --vfs-cache-min-free-space 40G \
  --vfs-write-back 10s \
  --vfs-fast-fingerprint \
  --dir-cache-time 24h
ExecStop=/usr/bin/fusermount3 -uz /mnt/zcache
Restart=on-failure
RestartSec=5
LimitNOFILE=1048576

[Install]
WantedBy=multi-user.target
```

启用命令：`sudo systemctl daemon-reload && sudo systemctl enable --now zcache-mount.service`

### 4.3 macOS (`launchd` 免内核扩展高可用挂载)

- macOS Apple Silicon (M1~M4) 推荐使用无需关闭 SIP 的 **`rclone nfsmount`**（macOS 内置 NFSv3 loopback 驱动）或安装 `FUSE-T`（`brew install macos-fuse-t/homebrew-cask/fuse-t`），将上述启动参数写入 `~/Library/LaunchAgents/com.zcache.vfs.plist` 并配置 `<key>KeepAlive</key><true/>` 即可实现睡眠唤醒与断网自动重连。
