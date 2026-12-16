# 04. 全类型文件元数据建模、AI 描述增强与多路精准检索规范

> **AI 阅读导航**：本文档定义 ZCache 如何实现对**任意格式文件（100% 无盲区）**的自适应元数据提取、AI 语义描述挂载以及基于 **SQLite `WAL` + `FTS5 trigram` + JSON 结构化过滤** 的毫秒级精准检索引擎。对应可执行实现见 [`tools/zcache_cli.py`](../../tools/zcache_cli.py)。

---

## 1. 核心理念：既然是缓存，任何文件都支持，且冷热皆可秒搜

通用高速缓存不能挑食——不能只支持文本或图片，遇到 `.safetensors`、`.glb`、`.unitypackage`、`.pcb`、加密二进制包或无后缀临时资产就变成不可检索的黑盒。

ZCache 采用 **“三层渐进式元数据提取架构（3-Tier Progressive Metadata Pipeline）”**：

```mermaid
flowchart LR
    File["任意输入文件\n(Any File / Any Binary)"] --> T1["第 1 层：100% 通用物理指纹层\n(零格式假设，微秒~毫秒级)\nSHA-256 | 大小 | 后缀 | Magic MIME |\n缓存状态 | 来源路径/云端 URI"]
    T1 --> T2["第 2 层：格式感知无损头部快析层\n(只读文件头前几 KB，不加载全量负载)\n图片宽高/Alpha/Prompt | 音视频时长/编码 |\nSafetensors/GGUF 模型头 | GLB 3D 节点 |\nZIP/TAR 内部文件清单 | 文本摘要"]
    T2 --> T3["第 3 层：AI / 人工语义描述增强层\n(同步传入或后台 VLM/LLM 异步回填)\nsummary 一句话用途 | ai_description 详细语义 |\ntags 业务标签 | custom_meta 任意扩展键值"]
    T3 --> DB["SQLite WAL + FTS5 (trigram)\n永驻本地 NVMe 毫秒级混合检索"]
```

---

## 2. 全类型文件自适应解析器支持矩阵

无论投喂什么类型的文件，`zcache_cli.py` 都会自动分派对应的轻量级头部解析器，并将提取出的结构化特征同时写入 JSON 扩展列与全文检索语料列：

| 资产大类 (`category`) | 典型扩展名示例 | 自动提取的结构化技术特征 (`tech_meta` JSON) | 检索增益效果示例 |
| :--- | :--- | :--- | :--- |
| **图像与 UI 美术** (`image`) | `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.bmp`, `.svg`, `.psd`, `.exr` | `width`, `height`, `color_type`, **`has_alpha`（真透明通道硬检测）**, PNG `tEXt/iTXt` 内嵌 AIGC 生成参数（SD / ComfyUI Prompt & Seed） | 支持直接搜：`--type image --has-alpha "魔法阵"` 或按生成 Prompt 关键词反查原图 |
| **视频与动态影像** (`video`) | `.mp4`, `.mov`, `.mkv`, `.webm`, `.avi`, `.flv` | `duration_sec`, `width`, `height`, `video_codec` (`h264`/`hevc`/`av1`), `fps`, `audio_codec`, `has_audio`（自动调用 `ffprobe`，未安装时优雅降级） | 支持找特定编码/帧率素材，配合 AI 补充的画面分镜描述或 ASR 字幕秒定位片段 |
| **音频与语音素材** (`audio`) | `.wav`, `.mp3`, `.flac`, `.ogg`, `.m4a`, `.aac` | `duration_sec`, `sample_rate`, `channels`, `codec`, `bitrate` | 支持配合语音转写文本或音效情绪标签（如 `"金属碰撞 暴击音效"`）秒搜 |
| **AI 大模型与权重** (`model`) | `.safetensors`, `.gguf`, `.onnx`, `.pt`, `.bin` | **零内存爆表秒读头部**：`.safetensors` 直接解析头部 JSON 提取 `tensor_count`、`dtypes` (`BF16`/`FP8`/`F16`) 及内置 `__metadata__`（训练基础模型、LoRA 触发词）；`.gguf` 提取版本号与张量计数 | 几十 GB 的模型无需加载进显存，1 毫秒查出哪个文件是某个特定 LoRA 或 `BF16` 权重 |
| **3D 与游戏引擎资产** (`3d`) | `.glb`, `.gltf`, `.vrm`, `.fbx`, `.obj`, `.pck`, `.unitypackage` | `.glb` 直接解析二进制 Chunk 0 JSON 头，提取所有 `meshes`、`materials`、`animations` 动作名、`nodes` 骨骼节点数量；`.unitypackage` 按 tar.gz 提取内部资产清单 | 直接搜动作名 `"Idle_Battle"` 或材质名 `"Mat_Hair"` 即可精准定位对应的 `.glb` 角色文件 |
| **压缩包与归档库** (`archive`) | `.zip`, `.tar`, `.tar.gz`, `.tgz`, `.7z`, `.rar` | **免解压目录树透视**：自动读取归档包中央目录表，索引前 200 个内部文件路径与包内文件总数 `entry_count` | 忘了某个 `.dll`、字体或策划表藏在哪个历史备份 `.zip` 里？直接搜包内文件名一秒揪出 |
| **文档、知识库与表格** (`doc`) | `.md`, `.txt`, `.pdf`, `.docx`, `.csv`, `.tsv`, `.html`, `.epub` | Markdown 一二级标题大纲（`headings`）、前 2,000 字符正文摘要切片、行数统计 | 全文关键词与章节标题直接命中 |
| **源代码与配置脚本** (`code`) | `.cs`, `.py`, `.ts`, `.js`, `.cpp`, `.h`, `.shader`, `.hlsl`, `.json`, `.yaml`, `.toml`, `.xml` | 行数、语言标识、头部注释/类与函数定义前 2,000 字符快照 | 按类名、配置键名、Shader Uniform 名称跨项目秒查 |
| **通用二进制与专有工程** (`binary`) | `.exe`, `.dll`, `.so`, `.sqlite`, `.db`, `.epro` (EasyEDA), 固件或无后缀文件 | **文件头 16 字节 Magic Number 嗅探**（自动识别真实格式如 `SQLite format 3`、`PE32 executable`、`ELF`、`PDF` 等，防止后缀伪装）+ SHA-256 + 外部注入的 AI/人工描述 | 即使完全私有的二进制格式，加上一句 `--desc` 和 `--tags` 后同样享受一等公民检索体验 |

---

## 3. SQLite `WAL` + `FTS5 Trigram` 数据库物理架构

元数据数据库固定存放在 `<ZCacheRoot>/meta/zcache_index.db`，连接初始化时强制启用高并发低延迟参数：

```sql
PRAGMA journal_mode = WAL;          -- 读写并发不互斥，崩溃自愈
PRAGMA synchronous = NORMAL;        -- 兼顾安全性与 NVMe 极速写入
PRAGMA temp_store = MEMORY;         -- 临时排序表全部走内存
PRAGMA mmap_size = 268435456;       -- 256MB 内存映射加速热索引读取
PRAGMA foreign_keys = ON;
```

### 3.1 主元数据表 (`cache_entries`)

| 字段名 | 类型 | 索引 / 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | 本地自增短 ID（方便命令行快速引用，如 `zcache materialize 42 ...`） |
| `content_hash` | `TEXT` | `UNIQUE NOT NULL` | 文件内容 `SHA-256` 64 位小写十六进制指纹（CAS 去重唯一键；纯云端未拉取元数据占位条目为 `meta:<uri_hash>`） |
| `file_name` | `TEXT` | `INDEX` | 原始文件名（如 `hero_idle_4k.png`） |
| `ext` | `TEXT` | `INDEX` | 归一化小写扩展名（不含点，如 `png`、`safetensors`） |
| `category` | `TEXT` | `INDEX` | 资产大类：`image` / `video` / `audio` / `model` / `3d` / `archive` / `doc` / `code` / `binary` |
| `mime_type` | `TEXT` | - | 基于 Magic Number + 扩展名联合判定的 MIME 类型 |
| `size_bytes` | `INTEGER` | `INDEX` | 精确字节大小 |
| `cache_state` | `TEXT` | `INDEX` | `HOT_PINNED`（常驻免驱逐）/ `HOT_CACHED`（本地高速已缓存）/ `DIRTY_PENDING`（本地已缓存待同步上云）/ `COLD_CLOUD`（字节在云端，仅元数据在本地） |
| `pinned` | `INTEGER` | `INDEX` | `1` = 钉住禁止自动驱逐，`0` = 允许按 LRU 水位线自动脱水 |
| `blob_rel_path` | `TEXT` | - | 在本地 `blobs/` 下的相对物理路径（`COLD_CLOUD` 状态时为空或保留预期路径） |
| `origin_path` | `TEXT` | - | 首次入库时的本地来源绝对路径 |
| `cloud_uri` | `TEXT` | - | 对应的外部云盘完整定位 URI（如 `r2_zcache:bucket/blobs/ab/cd/...`） |
| `summary` | `TEXT` | - | **一句话核心摘要**（人工或 AI 提炼，展示在搜索结果首行） |
| `ai_description` | `TEXT` | - | **详细语义描述**（画面细节、音视频内容、代码模块职责、资产规范说明等） |
| `tags` | `TEXT` | - | 逗号分隔的归一化标签（如 `,ui,alpha,character,2027proj,`） |
| `extracted_text` | `TEXT` | - | 自动提取的可检索文本（文档正文切片、压缩包内文件名清单、AIGC Prompt、3D 节点动作名等） |
| `tech_meta_json` | `TEXT` | JSON 格式 | 格式专属结构化技术指标（`{"width":2048,"height":2048,"has_alpha":true,...}`） |
| `custom_meta_json`| `TEXT` | JSON 格式 | 用户或业务系统附加的任意扩展键值（如所属项目、版本号、审批状态、关联单号） |
| `access_count` | `INTEGER` | - | 命中/Materialize 取用次数统计（用于 LFU 热度辅助评分） |
| `created_at` | `TEXT` | - | 首次入库 UTC/本地 ISO 时间 |
| `last_accessed_at`| `TEXT` | `INDEX` | 最近一次访问时间（用于 LRU 冷块驱逐排序） |

### 3.2 为什么全文搜索选型 `FTS5 (tokenize='trigram')`？

在中文、日文、代码标识符（如 `HashMutilKeyMap`、`sqlcipher_v4`）与文件名（如 `UI_Icon_Sword_03_Alpha.png`）混合的场景下：
- 传统英文空格分词器（`unicode61`）无法切分无空格的中文长句（搜 `"透明切图"` 会因为整句连在一起而漏检 `"二次元法师真透明切图"`），也无法匹配驼峰代码名中间的子串；
- 外挂结巴分词或外部 Elasticsearch/Meilisearch 又会引入沉重的第三方依赖与常驻内存开销；
- **SQLite 原生 `FTS5 tokenize='trigram'`（三元组滑动窗口索引）**：
  - **零外部词库依赖**（Python 标准库 `sqlite3` 开箱即用）；
  - **100% 精准命中任意 ≥3 字符的中英文/数字/代码子串**，对于 1~2 个汉字的超短词（如 `"立绘"`、`"UI"`）查询器自动无缝走索引加速的子串精确匹配，确保**长词极速、短词零漏检**！

---

## 4. AI 描述增强标准工作流（AI-in-the-Loop Annotation）

当 AI Agent 协助用户整理散乱文件夹、下载新模型或产出新炼丹视频/美术资产时，推荐按以下标准模式为缓存文件注入高价值描述：

```bash
# 第一步：文件高速入库（毫秒级自动完成 SHA-256 去重 + 物理头部特征提取）
python tools/zcache_cli.py put "./raw_downloads/3be41558750b.mp4" \
  --summary "Lumine2 纯视觉游戏代练 Agent 实机战斗演示视频" \
  --desc "展示 Qwen3.5-9B 混合注意力模型在 3D 动作游戏中实时识屏操作、闪避 Boss 技能的实机录屏，1080p 60fps" \
  --tags "agent,lumine2,gameplay,video-demo" \
  --meta '{"source":"bilibili","project":"炼丹笔记2026"}'

# 第二步：后续任何时候发现新信息，随时无损追加/修正描述（不重新拷贝大文件字节！）
python tools/zcache_cli.py annotate 3be41558 \
  --tags "agent,lumine2,gameplay,video-demo,featured" \
  --meta '{"keyframe_checked":true,"highlight_timestamp":"01:24"}'
```

从此以后，无论是半年后搜 `"闪避 Boss"`、搜 `"Lumine2"`、还是限定 `--type video` 搜 `"实机录屏"`，都能在 **< 5 毫秒** 内精准定位到原本文件名毫无可读性的 `3be41558750b.mp4`！
