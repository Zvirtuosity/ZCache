# ZCache

<p align="center">
  <strong>AI-Era Universal High-Speed Tiered Local Cache, Cloud Drive Bridge & Metadata Search Engine</strong><br/>
  <sub>Plus ZCache Classic: C# / .NET Server Redis Entity-Caching Skeleton & Cryptographic Utility Foundation</sub>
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
  <a href="./README.md">简体中文</a> | <strong>English</strong>
</p>

---

## 🤖 AI-Agent Auto-Guidance & One-Click Deployment Entrypoint

ZCache is built from the ground up to be **AI-Readable and Agent-Executable**. It ships with **[`AGENTS.md`](./AGENTS.md)**, a standard **[`skills/zcache-ai-storage/SKILL.md`](./skills/zcache-ai-storage/SKILL.md)**, and zero-dependency cross-platform probing & caching tools under **[`tools/`](./tools/)**.

Point **Claude Code, Codex, Antigravity, or Cursor** to this repository and send:

> 💬 **Prompt for your AI Agent**:
> `Read AGENTS.md in this repo, run the hardware probe script to inspect my disks and cloud environments, recommend the best SSD and caching mode for my machine, and guide me through or directly deploy the ZCache high-speed cache and metadata search system.`

---

## 🌟 Core Capabilities

### 1. AI-Era Universal File High-Speed Tiered Cache & Instant Search (`ZCache v2 AI-Storage`)

Traditional cloud-drive sync clients and FUSE mounts struggle in AI/multi-modal workflows due to **On-Demand Hydration Storms** (accidentally downloading hundreds of GBs during global workspace scans), **user-space VFS bottlenecks** on `mmap` model weights and 4K video editing, and **content-blind filenames**. ZCache solves all three by decoupling the **Data Plane** from a **100% L1-NVMe-resident Metadata & Search Plane**:

- **💽 Deterministic Hardware Probing & Disk Scoring (`tools/zcache_probe.py`)**
  - Detects physical bus and media types (**PCIe NVMe SSD / SATA SSD / Mechanical HDD / USB / Network**), filesystems (`ReFS` / `NTFS` / `APFS` / `XFS` / `ext4`), boot-drive isolation, and safe free-space margins, scoring every volume (`0–100`) and recommending safe cache quotas.
- **⚡ Native NVMe Throughput via CAS Deduplication + Zero-Copy Hardlink/Reflink Projection**
  - Stores files once by `SHA-256` content address (`blobs/sha256/...`) and projects them into local workspaces via **NTFS Hardlinks / ReFS & APFS Block Clones**—delivering **100% native kernel I/O speed (3,500–14,000 MB/s)**, full `mmap` compatibility, and zero cross-project disk duplication.
- **☁️ External Cloud Ecosystem Connectors & Offline-First High Availability (HA)**
  - Battle-tested integration playbooks for **Synology Drive / NAS (SMB3 / WebDAV)**, **Cloudflare R2 / AWS S3 / Alibaba OSS**, **Google Drive / OneDrive**, and **OpenList / AList WebDAV gateways**.
  - **4 HA Guarantees**: Atomic `staging/*.part` + `fsync` writes, Offline-First asynchronous cloud write-back, dual-watermark (`80% → 65%`) LRU eviction with triple immunity (`Dirty` / `Pinned` / `Active Hardlinks`), and online SQLite hot-backup snapshots to cloud (`_zcache_meta_backup/`).
- **🗂️ Universal File Format Support + Header Extraction + AI Semantic Search (`tools/zcache_cli.py`)**
  - **Supports ANY file type** (including extensionless or proprietary binaries). Built-in zero-dependency binary header parsers extract:
    - **Images** (`.png`/`.webp`/`.jpg`/`.psd`): dimensions, bit depth, **true alpha transparency (`has_alpha`)**, and embedded Stable Diffusion / ComfyUI prompt chunks;
    - **AI Models** (`.safetensors`/`.gguf`): instant header-only JSON parsing (`< 2 ms`, zero weight loading) for tensor counts, precision (`BF16`/`FP8`), and LoRA trigger metadata;
    - **3D & Game Assets** (`.glb`/`.vrm`/`.unitypackage`): meshes, materials, node counts, and animation names;
    - **Archives** (`.zip`/`.tar.gz`): internal file tree indexing **without extraction**;
    - **Video / Audio / Docs / Code / Binaries**: `ffprobe` stream specs, Markdown headings, and 16-byte Magic Number MIME detection.
  - **Millisecond Hybrid Search**: Attach one-line summaries (`--summary`), rich AI descriptions (`--desc`), tags (`--tags`), and custom JSON (`--meta`). Powered by **SQLite `WAL` + `FTS5 (tokenize='trigram')`**, substring + attribute queries return in **< 5 ms with 0 bytes of cloud traffic**.

### 2. C# / .NET Server Entity-Caching Foundation (`ZCacheProj/` Classic)

- A `.NET Framework 4.6.1` server infrastructure library providing 3-generation versioned Redis entity storage schemas (`Default(0)` / `Hash(5)` / `HashMutilKeyMap(7)`), server node fingerprinting (`RedisInfo`), timezone-normalized JSON serialization (`JsonUtils` / `ParseJson<T>()`), and `MD5 / SHA-1 / DES / AES-128(Rijndael) / URL-safe Base64` helpers (`CryptoHelper`).

---

## ⚡ 3-Minute Quick Start (Zero `pip install` Required)

Requires only **Python 3.8+** standard library:

```bash
# 1. Auto-probe local disks, RAM, and cloud connectors (on Windows you can also use .\tools\zcache.cmd probe)
python3 tools/zcache_probe.py

# 2. Initialize high-speed cache store on your top-scored NVMe SSD (optionally bind external cloud path or rclone remote)
python3 tools/zcache_cli.py init --root "/mnt/nvme0/ZCacheStore" --max-size-gb 100 --cloud-remote "r2_zcache:my-vault"

# 3. Cache ANY file or folder with semantic description & tags
python3 tools/zcache_cli.py put "./assets/hero_dialog_bg.png" \
  --summary "Main UI transparent dialog frame" \
  --desc "Gold ornament border, verified true alpha channel for Unity UI atlas" \
  --tags "ui,dialog,alpha-verified" \
  --pin

# 4. Millisecond hybrid search (substring + file type + true alpha filter; add --json for AI Agents)
python3 tools/zcache_cli.py search "dialog frame" --type image --has-alpha

# 5. Materialize to your project via zero-copy Hardlink (auto-fetches from cloud if COLD_CLOUD)
python3 tools/zcache_cli.py materialize hero_dialog_bg.png "./GameProj/Assets/UI/dialog_bg.png" --mode auto

# 6. Sync dirty blobs + online metadata backup to cloud, run watermark eviction & health doctor
python3 tools/zcache_cli.py sync-cloud
python3 tools/zcache_cli.py evict --target-usage-pct 65 --dry-run
python3 tools/zcache_cli.py doctor --verify-hashes
```

---

## 📚 Documentation Map

### 🚀 AI-Era Universal High-Speed Cache & Search Suite

- **[`AGENTS.md`](./AGENTS.md)** / **[`CLAUDE.md`](./CLAUDE.md)** — AI Agent master execution contract (5-stage hardware probe, disk/mode selection & deployment state machine).
- **[`skills/zcache-ai-storage/SKILL.md`](./skills/zcache-ai-storage/SKILL.md)** — Portable Agent Skill package with workflow recipes and P0 anti-hydration-storm guardrails.
- **[`docs/ai-cache/01_AI_CACHE_ARCHITECTURE.md`](./docs/ai-cache/01_AI_CACHE_ARCHITECTURE.md)** — 4-tier storage pyramid, Data vs. Metadata Plane decoupling, and 4 High-Availability pillars.
- **[`docs/ai-cache/02_DISK_AND_MODE_SELECTION.md`](./docs/ai-cache/02_DISK_AND_MODE_SELECTION.md)** — Quantitative disk scoring formula, OS I/O tuning (Windows Dev Drive `ReFS`, Defender exclusions, APFS, XFS), and 4 caching modes compared.
- **[`docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md`](./docs/ai-cache/03_CLOUD_CONNECTORS_AND_HA_DEPLOY.md)** — External cloud playbooks (Synology NAS, Cloudflare R2/S3, OneDrive/GDrive, OpenList/AList) & cross-platform daemon scripts.
- **[`docs/ai-cache/04_UNIVERSAL_META_AND_SEARCH.md`](./docs/ai-cache/04_UNIVERSAL_META_AND_SEARCH.md)** — Universal file header parser matrix, AI annotation schema, and SQLite `WAL + FTS5 trigram` search engine design.
- **[`docs/ai-cache/05_AI_AUTO_DEPLOY_SOP.md`](./docs/ai-cache/05_AI_AUTO_DEPLOY_SOP.md)** — AI deployment SOP, complete CLI reference, and self-healing troubleshooting runbook.

### 🧱 C# / .NET Classic Redis Entity-Caching Suite (`ZCacheProj/`)

- **[`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md)** — Layered design, 3-generation Redis storage schemas (`Default`, `Hash`, `HashMutilKeyMap`), and node fingerprinting.
- **[`docs/API_REFERENCE.md`](./docs/API_REFERENCE.md)** — Full API reference for `ZCacheProj` and `ZCacheProj.Redis`.
- **[`docs/USAGE_GUIDE.md`](./docs/USAGE_GUIDE.md)** — Practical C# serialization, crypto, URL encoding, and `ServiceStack.Redis` integration recipes.
- **[`docs/CRYPTO_AND_ENCODING_NOTES.md`](./docs/CRYPTO_AND_ENCODING_NOTES.md)** — Character encoding subtleties, key size constraints, and security advisories.
- **[`docs/ROADMAP_AND_MODERNIZATION.md`](./docs/ROADMAP_AND_MODERNIZATION.md)** — Roadmap for connection pool completion, `Protobuf + ArrayPool<byte>`, and `.NET 8` migration.

---

## 🤝 Contributing & License

- Contributions are welcome! See **[CONTRIBUTING.md](./CONTRIBUTING.md)** and **[SECURITY.md](./SECURITY.md)**.
- Licensed under the **[MIT License](./LICENSE)**. Copyright © 2019-present [Zvirtuosity (vern.zhao)](https://github.com/Zvirtuosity).
