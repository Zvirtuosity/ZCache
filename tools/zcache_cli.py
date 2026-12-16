#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZCache Universal High-Speed Local Cache & Metadata Search Engine (Zero-Dependency CLI)
--------------------------------------------------------------------------------------
Supports ANY file type (models, videos, audio, 2D/3D game assets, archives, docs, code, binaries)
with decoupled Data Plane (CAS deduplicated blobs + zero-copy Hardlink projection + Cloud sync/eviction)
and Metadata Plane (100% local NVMe SQLite WAL + FTS5 trigram instant substring & semantic metadata search).

Commands:
    init         Initialize local high-speed cache store and SQLite WAL + FTS5 index
    config       View or update store quota, watermarks, and external cloud remote
    put          Cache a file or directory, extract deep headers, attach AI description/tags
    annotate     Add or update summary, AI description, tags, pin state, or custom JSON metadata
    search       Millisecond hybrid search (FTS5 trigram + category/alpha/tag/state/size filters)
    info         Show complete metadata, extracted header specs, and cache tier details for an entry
    materialize  Project a cached file to a local target path via zero-copy Hardlink or fast copy
    sync-cloud   Push DIRTY_PENDING blobs and metadata snapshot to external cloud drive / rclone remote
    evict        Dehydrate cold unpinned blobs by LRU watermark while keeping metadata searchable forever
    backup-meta  Create a zero-lock online SQLite snapshot backup (local + cloud)
    doctor       Run full health, integrity, disk space, and FTS5 diagnostics
"""

import argparse
import ctypes
import datetime
import hashlib
import json
import os
import platform
import shutil
import sqlite3
import stat
import struct
import subprocess
import sys
import tarfile
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

POINTER_FILE = Path.home() / ".zcache_pointer.json"

# Windows Cloud Placeholder File Attributes (Prevent Hydration Storms!)
FILE_ATTRIBUTE_OFFLINE = 0x00001000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
CLOUD_PLACEHOLDER_MASK = (
    FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)

CATEGORY_MAP = {
    "image": {"png", "jpg", "jpeg", "webp", "gif", "bmp", "svg", "psd", "tga", "exr", "tif", "tiff", "ico", "dds"},
    "video": {"mp4", "mov", "mkv", "webm", "avi", "flv", "m4v", "ts"},
    "audio": {"wav", "mp3", "flac", "ogg", "m4a", "aac", "opus", "wma"},
    "model": {"safetensors", "gguf", "onnx", "pt", "pth", "ckpt", "tflite", "engine"},
    "3d": {"glb", "gltf", "vrm", "fbx", "obj", "stl", "usd", "usda", "usdc", "usdz", "blend", "pck", "unitypackage"},
    "archive": {"zip", "tar", "gz", "tgz", "bz2", "xz", "7z", "rar", "zst"},
    "doc": {"md", "txt", "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "csv", "tsv", "html", "htm", "epub", "rtf"},
    "code": {
        "cs", "py", "js", "ts", "tsx", "jsx", "cpp", "c", "h", "hpp", "rs", "go", "java", "kt",
        "shader", "hlsl", "glsl", "cginc", "json", "yaml", "yml", "toml", "xml", "ini", "cfg", "sql", "sh", "ps1",
    },
}

MAGIC_SIGNATURES: List[Tuple[bytes, str]] = [
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"8BPS", "image/vnd.adobe.photoshop"),
    (b"%PDF-", "application/pdf"),
    (b"SQLite format 3\x00", "application/vnd.sqlite3"),
    (b"PK\x03\x04", "application/zip"),
    (b"7z\xbc\xaf\x27\x1c", "application/x-7z-compressed"),
    (b"Rar!\x1a\x07", "application/vnd.rar"),
    (b"\x1f\x8b\x08", "application/gzip"),
    (b"\x28\xb5\x2f\xfd", "application/zstd"),
    (b"glTF", "model/gltf-binary"),
    (b"GGUF", "application/x-gguf"),
    (b"fLaC", "audio/flac"),
    (b"OggS", "audio/ogg"),
    (b"ID3", "audio/mpeg"),
    (b"MZ", "application/vnd.microsoft.portable-executable"),
    (b"\x7fELF", "application/x-elf"),
]


def now_iso() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def human_bytes(num: int) -> str:
    val = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(val) < 1024.0 or unit == "TB":
            return f"{val:.2f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.2f} TB"


def normalize_tags(tags_str: str, existing: str = "") -> str:
    combined = []
    seen = set()
    for raw in (existing.split(",") + tags_str.split(",")):
        t = raw.strip().lower()
        if t and t not in seen:
            seen.add(t)
            combined.append(t)
    return ("," + ",".join(combined) + ",") if combined else ""


def format_tags_display(tags_col: str) -> List[str]:
    if not tags_col:
        return []
    return [t for t in tags_col.strip(",").split(",") if t]


def is_cloud_placeholder(path: Path) -> bool:
    """Detects Windows Files On-Demand offline placeholders so we NEVER trigger Hydration Storms."""
    if platform.system() != "Windows":
        return False
    try:
        attrs = ctypes.windll.kernel32.GetFileAttributesW(ctypes.c_wchar_p(str(path)))
        if attrs != -1 and (attrs & CLOUD_PLACEHOLDER_MASK):
            return True
    except Exception:
        pass
    return False


def make_writable(path: Path) -> None:
    try:
        if path.exists():
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except Exception:
        pass


def make_readonly(path: Path) -> None:
    try:
        if path.exists():
            os.chmod(path, stat.S_IREAD)
    except Exception:
        pass


# =====================================================================
# Store Resolution & SQLite WAL + FTS5 Engine
# =====================================================================

def resolve_store_root(explicit_store: Optional[str]) -> Path:
    if explicit_store:
        return Path(explicit_store).expanduser().resolve()
    env_root = os.environ.get("ZCACHE_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    if POINTER_FILE.exists():
        try:
            data = json.loads(POINTER_FILE.read_text(encoding="utf-8"))
            if data.get("default_store"):
                return Path(data["default_store"]).resolve()
        except Exception:
            pass
    raise RuntimeError(
        "No active ZCache store specified. Run `python tools/zcache_cli.py init --root <FAST_DISK_DIR>` first, "
        "or pass `--store <DIR>` / set `ZCACHE_ROOT`."
    )


def load_store_config(root: Path) -> Dict[str, Any]:
    cfg_path = root / "config.json"
    if not cfg_path.exists():
        raise RuntimeError(f"Store not initialized at {root} (missing config.json).")
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def save_store_config(root: Path, cfg: Dict[str, Any]) -> None:
    cfg_path = root / "config.json"
    tmp = root / "config.json.tmp"
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, cfg_path)


def connect_db(root: Path) -> sqlite3.Connection:
    db_path = root / "meta" / "zcache_index.db"
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA mmap_size = 268435456;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_schema(conn: sqlite3.Connection) -> str:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS cache_entries (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            content_hash     TEXT UNIQUE NOT NULL,
            file_name        TEXT NOT NULL,
            ext              TEXT NOT NULL DEFAULT '',
            category         TEXT NOT NULL DEFAULT 'binary',
            mime_type        TEXT NOT NULL DEFAULT 'application/octet-stream',
            size_bytes       INTEGER NOT NULL DEFAULT 0,
            cache_state      TEXT NOT NULL DEFAULT 'HOT_CACHED',
            pinned           INTEGER NOT NULL DEFAULT 0,
            blob_rel_path    TEXT NOT NULL DEFAULT '',
            origin_path      TEXT NOT NULL DEFAULT '',
            cloud_uri        TEXT NOT NULL DEFAULT '',
            summary          TEXT NOT NULL DEFAULT '',
            ai_description   TEXT NOT NULL DEFAULT '',
            tags             TEXT NOT NULL DEFAULT '',
            extracted_text   TEXT NOT NULL DEFAULT '',
            tech_meta_json   TEXT NOT NULL DEFAULT '{}',
            custom_meta_json TEXT NOT NULL DEFAULT '{}',
            access_count     INTEGER NOT NULL DEFAULT 1,
            created_at       TEXT NOT NULL,
            last_accessed_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_entries_name     ON cache_entries(file_name);
        CREATE INDEX IF NOT EXISTS idx_entries_ext      ON cache_entries(ext);
        CREATE INDEX IF NOT EXISTS idx_entries_category ON cache_entries(category);
        CREATE INDEX IF NOT EXISTS idx_entries_state    ON cache_entries(cache_state);
        CREATE INDEX IF NOT EXISTS idx_entries_pinned   ON cache_entries(pinned);
        CREATE INDEX IF NOT EXISTS idx_entries_lru      ON cache_entries(last_accessed_at);

        CREATE TABLE IF NOT EXISTS store_meta (
            k TEXT PRIMARY KEY,
            v TEXT NOT NULL
        );
        """
    )

    # Create FTS5 virtual table preferring 'trigram' for zero-dictionary CJK + code substring accuracy
    row = conn.execute("SELECT v FROM store_meta WHERE k = 'fts_tokenizer'").fetchone()
    tokenizer = row["v"] if row else ""

    if not tokenizer:
        try:
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS cache_fts USING fts5(
                    file_name,
                    summary,
                    ai_description,
                    tags,
                    extracted_text,
                    origin_path,
                    content='cache_entries',
                    content_rowid='id',
                    tokenize='trigram'
                );
                """
            )
            tokenizer = "trigram"
        except sqlite3.OperationalError:
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS cache_fts USING fts5(
                    file_name,
                    summary,
                    ai_description,
                    tags,
                    extracted_text,
                    origin_path,
                    content='cache_entries',
                    content_rowid='id',
                    tokenize='unicode61'
                );
                """
            )
            tokenizer = "unicode61"

        conn.execute("INSERT OR REPLACE INTO store_meta(k, v) VALUES ('fts_tokenizer', ?)", (tokenizer,))

    # Sync triggers keep FTS5 100% consistent with cache_entries automatically
    conn.executescript(
        """
        CREATE TRIGGER IF NOT EXISTS trg_entries_ai AFTER INSERT ON cache_entries BEGIN
            INSERT INTO cache_fts(rowid, file_name, summary, ai_description, tags, extracted_text, origin_path)
            VALUES (new.id, new.file_name, new.summary, new.ai_description, new.tags, new.extracted_text, new.origin_path);
        END;

        CREATE TRIGGER IF NOT EXISTS trg_entries_ad AFTER DELETE ON cache_entries BEGIN
            INSERT INTO cache_fts(cache_fts, rowid, file_name, summary, ai_description, tags, extracted_text, origin_path)
            VALUES ('delete', old.id, old.file_name, old.summary, old.ai_description, old.tags, old.extracted_text, old.origin_path);
        END;

        CREATE TRIGGER IF NOT EXISTS trg_entries_au AFTER UPDATE ON cache_entries BEGIN
            INSERT INTO cache_fts(cache_fts, rowid, file_name, summary, ai_description, tags, extracted_text, origin_path)
            VALUES ('delete', old.id, old.file_name, old.summary, old.ai_description, old.tags, old.extracted_text, old.origin_path);
            INSERT INTO cache_fts(rowid, file_name, summary, ai_description, tags, extracted_text, origin_path)
            VALUES (new.id, new.file_name, new.summary, new.ai_description, new.tags, new.extracted_text, new.origin_path);
        END;
        """
    )
    conn.commit()
    return tokenizer


# =====================================================================
# Universal Multi-Format Header & Metadata Extractors (Zero External Libs)
# =====================================================================

def classify_extension(file_name: str) -> Tuple[str, str]:
    lower = file_name.lower()
    if lower.endswith(".tar.gz"):
        return "tar.gz", "archive"
    ext = Path(lower).suffix.lstrip(".")
    for cat, exts in CATEGORY_MAP.items():
        if ext in exts:
            return ext, cat
    return ext, "binary"


def sniff_magic_mime(header: bytes, ext: str, category: str) -> str:
    for sig, mime in MAGIC_SIGNATURES:
        if header.startswith(sig):
            return mime
    if len(header) >= 12 and header[:4] == b"RIFF":
        sub = header[8:12]
        if sub == b"WEBP":
            return "image/webp"
        if sub == b"WAVE":
            return "audio/wav"
        if sub == b"AVI ":
            return "video/x-msvideo"
    if len(header) >= 12 and header[4:8] == b"ftyp":
        return "video/mp4"
    if category in ("doc", "code"):
        return f"text/{ext or 'plain'}"
    return f"{category}/{ext or 'octet-stream'}"


def _extract_png_meta(path: Path) -> Tuple[Dict[str, Any], List[str]]:
    meta: Dict[str, Any] = {}
    texts: List[str] = []
    with open(path, "rb") as f:
        sig = f.read(8)
        if sig != b"\x89PNG\r\n\x1a\n":
            return meta, texts
        has_trns = False
        color_type = -1
        for _ in range(64):
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            length, ctype = struct.unpack(">I4s", hdr)
            ctype_s = ctype.decode("latin1", errors="ignore")
            if ctype_s == "IHDR" and length >= 13:
                data = f.read(length)
                w, h, bit_depth, color_type = struct.unpack(">IIBB", data[:10])
                meta["width"] = w
                meta["height"] = h
                meta["bit_depth"] = bit_depth
                meta["color_type"] = color_type
                f.seek(4, os.SEEK_CUR)
            elif ctype_s == "tRNS":
                has_trns = True
                f.seek(length + 4, os.SEEK_CUR)
            elif ctype_s in ("tEXt", "iTXt") and length <= 65536:
                raw = f.read(length)
                f.seek(4, os.SEEK_CUR)
                decoded = raw.replace(b"\x00", b": ").decode("utf-8", errors="ignore").strip()
                if decoded:
                    texts.append(decoded[:1500])
            elif ctype_s == "IEND" or ctype_s == "IDAT":
                f.seek(length + 4, os.SEEK_CUR)
                if ctype_s == "IEND":
                    break
            else:
                f.seek(length + 4, os.SEEK_CUR)
        if color_type != -1:
            meta["has_alpha"] = bool(color_type in (4, 6) or has_trns)
    return meta, texts


def _extract_jpeg_meta(path: Path) -> Dict[str, Any]:
    meta: Dict[str, Any] = {}
    with open(path, "rb") as f:
        if f.read(2) != b"\xff\xd8":
            return meta
        for _ in range(128):
            b = f.read(1)
            if not b:
                break
            if b != b"\xff":
                continue
            while b == b"\xff":
                b = f.read(1)
            if not b:
                break
            marker = b[0]
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                continue
            len_bytes = f.read(2)
            if len(len_bytes) < 2:
                break
            seg_len = struct.unpack(">H", len_bytes)[0]
            if marker in (0xC0, 0xC1, 0xC2) and seg_len >= 7:
                data = f.read(5)
                _, h, w = struct.unpack(">BHH", data)
                meta["width"] = w
                meta["height"] = h
                meta["has_alpha"] = False
                break
            f.seek(max(0, seg_len - 2), os.SEEK_CUR)
    return meta


def _extract_webp_gif_bmp_psd_meta(path: Path, header: bytes) -> Dict[str, Any]:
    meta: Dict[str, Any] = {}
    if header.startswith((b"GIF87a", b"GIF89a")) and len(header) >= 10:
        w, h = struct.unpack("<HH", header[6:10])
        meta.update({"width": w, "height": h})
    elif header.startswith(b"BM") and len(header) >= 30:
        w, h, _, bpp = struct.unpack("<iiHH", header[18:30])
        meta.update({"width": abs(w), "height": abs(h), "bit_depth": bpp, "has_alpha": bpp == 32})
    elif header.startswith(b"8BPS") and len(header) >= 22:
        channels, h, w = struct.unpack(">HII", header[12:22])
        meta.update({"width": w, "height": h, "channels": channels, "has_alpha": channels >= 4})
    elif len(header) >= 30 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        chunk = header[12:16]
        if chunk == b"VP8X":
            flags = header[20]
            w = 1 + int.from_bytes(header[24:27], "little")
            h = 1 + int.from_bytes(header[27:30], "little")
            meta.update({"width": w, "height": h, "has_alpha": bool(flags & 0x10)})
        elif chunk == b"VP8L" and len(header) >= 25:
            bits = struct.unpack("<I", header[21:25])[0]
            w = (bits & 0x3FFF) + 1
            h = ((bits >> 14) & 0x3FFF) + 1
            has_alpha = bool((bits >> 28) & 0x1)
            meta.update({"width": w, "height": h, "has_alpha": has_alpha})
    return meta


def _extract_safetensors_or_gguf(path: Path, ext: str, header: bytes) -> Tuple[Dict[str, Any], List[str]]:
    meta: Dict[str, Any] = {}
    texts: List[str] = []
    if ext == "safetensors":
        with open(path, "rb") as f:
            raw_len = f.read(8)
            if len(raw_len) == 8:
                hlen = struct.unpack("<Q", raw_len)[0]
                if 2 <= hlen <= 16 * 1024 * 1024:
                    hjson = json.loads(f.read(hlen).decode("utf-8", errors="replace"))
                    custom_md = hjson.pop("__metadata__", {}) if isinstance(hjson, dict) else {}
                    dtypes = sorted({v.get("dtype", "") for v in hjson.values() if isinstance(v, dict) and v.get("dtype")})
                    meta["tensor_count"] = len(hjson)
                    meta["dtypes"] = dtypes
                    if custom_md:
                        # Keep compact model metadata (e.g. ss_base_model_version, trigger words)
                        compact_md = {k: str(v)[:200] for k, v in list(custom_md.items())[:25]}
                        meta["model_metadata"] = compact_md
                        texts.append(" ".join(f"{k}={v}" for k, v in compact_md.items()))
    elif ext == "gguf" or header.startswith(b"GGUF"):
        if len(header) >= 24:
            _, version, tensor_count, kv_count = struct.unpack("<4sIQQ", header[:24])
            meta.update({"format": "GGUF", "version": version, "tensor_count": tensor_count, "kv_count": kv_count})
    return meta, texts


def _extract_glb_meta(path: Path, header: bytes) -> Tuple[Dict[str, Any], List[str]]:
    meta: Dict[str, Any] = {}
    texts: List[str] = []
    if len(header) >= 20 and header[:4] == b"glTF":
        version, total_len, chunk_len, chunk_type = struct.unpack("<IIII", header[4:20])
        meta["gltf_version"] = version
        if chunk_type == 0x4E4F534A and chunk_len <= 8 * 1024 * 1024:  # 'JSON'
            with open(path, "rb") as f:
                f.seek(20)
                jdata = json.loads(f.read(chunk_len).decode("utf-8", errors="replace"))
                meshes = [m.get("name", "") for m in jdata.get("meshes", []) if m.get("name")]
                mats = [m.get("name", "") for m in jdata.get("materials", []) if m.get("name")]
                anims = [a.get("name", "") for a in jdata.get("animations", []) if a.get("name")]
                meta["mesh_count"] = len(jdata.get("meshes", []))
                meta["material_count"] = len(jdata.get("materials", []))
                meta["animation_count"] = len(jdata.get("animations", []))
                meta["node_count"] = len(jdata.get("nodes", []))
                if jdata.get("asset", {}).get("generator"):
                    meta["generator"] = jdata["asset"]["generator"]
                names = meshes[:30] + mats[:30] + anims[:30]
                if names:
                    texts.append("3D Entities: " + ", ".join(names))
    return meta, texts


def _extract_archive_meta(path: Path, ext: str) -> Tuple[Dict[str, Any], List[str]]:
    meta: Dict[str, Any] = {}
    texts: List[str] = []
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            meta["entry_count"] = len(names)
            texts.append("Archive entries: " + " ".join(names[:150]))
    elif ext in ("tar", "gz", "tgz", "tar.gz", "unitypackage"):
        try:
            with tarfile.open(path, "r:*") as tf:
                names = []
                for idx, member in enumerate(tf):
                    if idx >= 150:
                        break
                    names.append(member.name)
                meta["sampled_entries"] = len(names)
                texts.append("Archive entries: " + " ".join(names))
        except Exception:
            pass
    return meta, texts


def _extract_media_ffprobe(path: Path) -> Dict[str, Any]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {}
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6,
        )
        if proc.returncode != 0 or not proc.stdout:
            return {}
        info = json.loads(proc.stdout)
        meta: Dict[str, Any] = {}
        fmt = info.get("format", {})
        if fmt.get("duration"):
            meta["duration_sec"] = round(float(fmt["duration"]), 2)
        for s in info.get("streams", []):
            stype = s.get("codec_type")
            if stype == "video" and "video_codec" not in meta:
                meta["video_codec"] = s.get("codec_name")
                meta["width"] = s.get("width")
                meta["height"] = s.get("height")
                r_fps = s.get("r_frame_rate", "")
                if "/" in r_fps:
                    n, d = r_fps.split("/", 1)
                    if d.isdigit() and int(d) > 0 and n.isdigit():
                        meta["fps"] = round(int(n) / int(d), 2)
            elif stype == "audio" and "audio_codec" not in meta:
                meta["has_audio"] = True
                meta["audio_codec"] = s.get("codec_name")
                meta["sample_rate"] = s.get("sample_rate")
                meta["channels"] = s.get("channels")
        if "has_audio" not in meta:
            meta["has_audio"] = False
        return meta
    except Exception:
        return {}


def _extract_text_meta(path: Path) -> Tuple[Dict[str, Any], List[str]]:
    meta: Dict[str, Any] = {}
    texts: List[str] = []
    with open(path, "rb") as f:
        chunk = f.read(65536)
    if b"\x00" in chunk[:4096]:
        return meta, texts
    text = chunk.decode("utf-8", errors="replace")
    lines = text.splitlines()
    meta["sampled_lines"] = len(lines)
    headings = [ln.lstrip("#").strip() for ln in lines if ln.lstrip().startswith("#")][:20]
    if headings:
        meta["headings"] = headings
    texts.append(text[:2500])
    return meta, texts


def extract_universal_metadata(path: Path, ext: str, category: str) -> Tuple[str, Dict[str, Any], str]:
    """Extracts MIME type, structured tech_meta dict, and searchable extracted_text for ANY file."""
    header = b""
    try:
        with open(path, "rb") as f:
            header = f.read(64)
    except Exception:
        pass

    mime = sniff_magic_mime(header, ext, category)
    tech_meta: Dict[str, Any] = {}
    extracted_parts: List[str] = []

    try:
        if mime == "image/png":
            m, t = _extract_png_meta(path)
            tech_meta.update(m)
            extracted_parts.extend(t)
        elif mime == "image/jpeg":
            tech_meta.update(_extract_jpeg_meta(path))
        elif category == "image":
            tech_meta.update(_extract_webp_gif_bmp_psd_meta(path, header))
            if ext == "svg":
                m, t = _extract_text_meta(path)
                tech_meta.update(m)
                extracted_parts.extend(t)
        elif category == "model":
            m, t = _extract_safetensors_or_gguf(path, ext, header)
            tech_meta.update(m)
            extracted_parts.extend(t)
        elif ext in ("glb", "vrm") or mime == "model/gltf-binary":
            m, t = _extract_glb_meta(path, header)
            tech_meta.update(m)
            extracted_parts.extend(t)
        elif category == "archive" or ext == "unitypackage" or mime == "application/zip":
            m, t = _extract_archive_meta(path, ext)
            tech_meta.update(m)
            extracted_parts.extend(t)
        elif category in ("video", "audio"):
            tech_meta.update(_extract_media_ffprobe(path))
        elif category in ("doc", "code") and ext not in ("pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx"):
            m, t = _extract_text_meta(path)
            tech_meta.update(m)
            extracted_parts.extend(t)
    except Exception as exc:
        tech_meta["extractor_note"] = str(exc)[:120]

    extracted_text = "\n".join(p for p in extracted_parts if p).strip()[:4000]
    return mime, tech_meta, extracted_text


# =====================================================================
# CAS Blob Storage & Cloud Transfer Helpers
# =====================================================================

def compute_sha256_and_stage(src: Path, staging_dir: Path) -> Tuple[str, int, Path]:
    staging_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = staging_dir / f"ingest_{uuid.uuid4().hex}.part"
    h = hashlib.sha256()
    total = 0
    with open(src, "rb") as fin, open(tmp_path, "wb") as fout:
        while True:
            buf = fin.read(4 * 1024 * 1024)
            if not buf:
                break
            h.update(buf)
            fout.write(buf)
            total += len(buf)
        fout.flush()
        os.fsync(fout.fileno())
    return h.hexdigest(), total, tmp_path


def blob_rel_path_for_hash(sha256_hex: str) -> str:
    return f"blobs/sha256/{sha256_hex[:2]}/{sha256_hex[2:4]}/{sha256_hex}"


def is_rclone_remote(remote_spec: str) -> bool:
    if not remote_spec:
        return False
    # Windows drive letter like "E:\Vault" or "E:/Vault" is a local/mounted filesystem path, NOT rclone remote
    if len(remote_spec) >= 2 and remote_spec[1] == ":" and (len(remote_spec) == 2 or remote_spec[2] in ("\\", "/")):
        return False
    if remote_spec.startswith(("/", "./", "../", ".\\", "..\\", "\\\\")):
        return False
    return ":" in remote_spec


def push_file_to_cloud(local_file: Path, cloud_remote: str, rel_key: str, dry_run: bool = False) -> Tuple[bool, str]:
    rel_posix = rel_key.replace("\\", "/").lstrip("/")
    if is_rclone_remote(cloud_remote):
        dest_uri = f"{cloud_remote.rstrip('/')}/{rel_posix}"
        if dry_run:
            return True, dest_uri
        rclone = shutil.which("rclone")
        if not rclone:
            return False, "rclone executable not found in PATH"
        proc = subprocess.run([rclone, "copyto", str(local_file), dest_uri], capture_output=True, text=True)
        if proc.returncode != 0:
            return False, proc.stderr.strip()
        return True, dest_uri
    else:
        dest_path = Path(cloud_remote) / Path(rel_posix)
        if dry_run:
            return True, str(dest_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_dest = dest_path.with_suffix(dest_path.suffix + f".{uuid.uuid4().hex[:8]}.part")
        shutil.copy2(local_file, tmp_dest)
        make_writable(dest_path)
        os.replace(tmp_dest, dest_path)
        return True, str(dest_path)


def pull_file_from_cloud(cloud_remote: str, rel_key: str, dest_staging: Path) -> Tuple[bool, str]:
    rel_posix = rel_key.replace("\\", "/").lstrip("/")
    dest_staging.parent.mkdir(parents=True, exist_ok=True)
    if is_rclone_remote(cloud_remote):
        src_uri = f"{cloud_remote.rstrip('/')}/{rel_posix}"
        rclone = shutil.which("rclone")
        if not rclone:
            return False, "rclone executable not found in PATH"
        proc = subprocess.run([rclone, "copyto", src_uri, str(dest_staging)], capture_output=True, text=True)
        if proc.returncode != 0:
            return False, proc.stderr.strip()
        return True, src_uri
    else:
        src_path = Path(cloud_remote) / Path(rel_posix)
        if not src_path.exists():
            return False, f"Cloud file not found: {src_path}"
        shutil.copy2(src_path, dest_staging)
        return True, str(src_path)


# =====================================================================
# CLI Subcommand Implementations
# =====================================================================

def cmd_init(args: argparse.Namespace) -> int:
    root_str = args.root or args.store
    if not root_str:
        print("ERROR: --root <FAST_DISK_PATH> is required for `init`.", file=sys.stderr)
        return 2
    root = Path(root_str).expanduser().resolve()
    (root / "blobs" / "sha256").mkdir(parents=True, exist_ok=True)
    (root / "staging").mkdir(parents=True, exist_ok=True)
    (root / "meta" / "backups").mkdir(parents=True, exist_ok=True)

    if platform.system() == "Darwin":
        (root / "blobs" / ".metadata_never_index").touch(exist_ok=True)

    cfg_path = root / "config.json"
    if cfg_path.exists():
        cfg = load_store_config(root)
        if args.max_size_gb is not None:
            cfg["max_size_gb"] = float(args.max_size_gb)
        if args.cloud_remote is not None:
            cfg["cloud_remote"] = args.cloud_remote
    else:
        cfg = {
            "version": 2,
            "store_root": str(root),
            "max_size_gb": float(args.max_size_gb if args.max_size_gb is not None else 100.0),
            "high_watermark": float(args.high_watermark),
            "low_watermark": float(args.low_watermark),
            "cloud_remote": args.cloud_remote or "",
            "created_at": now_iso(),
        }
    save_store_config(root, cfg)

    conn = connect_db(root)
    tokenizer = init_schema(conn)
    conn.close()

    POINTER_FILE.write_text(
        json.dumps({"default_store": str(root), "updated_at": now_iso()}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    out = {
        "status": "INITIALIZED",
        "store_root": str(root),
        "db_path": str(root / "meta" / "zcache_index.db"),
        "fts_tokenizer": tokenizer,
        "max_size_gb": cfg["max_size_gb"],
        "cloud_remote": cfg["cloud_remote"] or None,
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"[OK] ZCache High-Speed Store initialized at: {root}")
        print(f"     SQLite Engine : WAL mode + FTS5 ({tokenizer}) | Quota: {cfg['max_size_gb']} GB")
        if cfg["cloud_remote"]:
            print(f"     Cloud Remote  : {cfg['cloud_remote']}")
    return 0


def cmd_config(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    cfg = load_store_config(root)
    changed = False
    if args.max_size_gb is not None:
        cfg["max_size_gb"] = float(args.max_size_gb)
        changed = True
    if args.cloud_remote is not None:
        cfg["cloud_remote"] = args.cloud_remote
        changed = True
    if args.high_watermark is not None:
        cfg["high_watermark"] = float(args.high_watermark)
        changed = True
    if args.low_watermark is not None:
        cfg["low_watermark"] = float(args.low_watermark)
        changed = True
    if changed:
        cfg["updated_at"] = now_iso()
        save_store_config(root, cfg)
    print(json.dumps(cfg, ensure_ascii=False, indent=2))
    return 0


def _ingest_single_file(
    file_path: Path,
    root: Path,
    cfg: Dict[str, Any],
    conn: sqlite3.Connection,
    summary: str,
    desc: str,
    tags: str,
    pinned: bool,
    custom_meta: Dict[str, Any],
    metadata_only: bool,
    allow_hydrate: bool,
) -> Dict[str, Any]:
    if not allow_hydrate and is_cloud_placeholder(file_path):
        # Automatically index as COLD_CLOUD metadata-only entry to prevent Hydration Storms!
        metadata_only = True

    stat_info = file_path.stat()
    ext, category = classify_extension(file_path.name)
    ts = now_iso()

    if metadata_only:
        uri_key = f"meta:{hashlib.sha256(str(file_path.resolve()).encode('utf-8')).hexdigest()}"
        content_hash = uri_key
        size_bytes = stat_info.st_size
        blob_rel = ""
        cache_state = "COLD_CLOUD"
        mime = f"{category}/{ext or 'octet-stream'}"
        tech_meta = {"placeholder_indexed": True}
        extracted_text = ""
    else:
        content_hash, size_bytes, staged_tmp = compute_sha256_and_stage(file_path, root / "staging")
        blob_rel = blob_rel_path_for_hash(content_hash)
        blob_abs = root / Path(blob_rel)
        if blob_abs.exists():
            staged_tmp.unlink(missing_ok=True)
        else:
            blob_abs.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged_tmp, blob_abs)
            make_readonly(blob_abs)

        mime, tech_meta, extracted_text = extract_universal_metadata(blob_abs, ext, category)
        if cfg.get("cloud_remote"):
            cache_state = "DIRTY_PENDING"
        else:
            cache_state = "HOT_PINNED" if pinned else "HOT_CACHED"

    existing = conn.execute("SELECT * FROM cache_entries WHERE content_hash = ?", (content_hash,)).fetchone()
    if existing:
        merged_tags = normalize_tags(tags, existing["tags"])
        old_custom = json.loads(existing["custom_meta_json"] or "{}")
        old_custom.update(custom_meta)
        new_pin = 1 if (pinned or existing["pinned"]) else 0
        new_state = existing["cache_state"]
        if not metadata_only and existing["cache_state"] == "COLD_CLOUD":
            new_state = "HOT_PINNED" if new_pin else "HOT_CACHED"
        elif new_pin and new_state == "HOT_CACHED":
            new_state = "HOT_PINNED"

        conn.execute(
            """
            UPDATE cache_entries
               SET summary = CASE WHEN ? != '' THEN ? ELSE summary END,
                   ai_description = CASE WHEN ? != '' THEN ? ELSE ai_description END,
                   tags = ?,
                   pinned = ?,
                   cache_state = ?,
                   blob_rel_path = CASE WHEN ? != '' THEN ? ELSE blob_rel_path END,
                   custom_meta_json = ?,
                   access_count = access_count + 1,
                   last_accessed_at = ?
             WHERE id = ?
            """,
            (
                summary, summary,
                desc, desc,
                merged_tags,
                new_pin,
                new_state,
                blob_rel, blob_rel,
                json.dumps(old_custom, ensure_ascii=False),
                ts,
                existing["id"],
            ),
        )
        entry_id = existing["id"]
        action = "DEDUP_UPDATED"
    else:
        norm_tags = normalize_tags(tags)
        cur = conn.execute(
            """
            INSERT INTO cache_entries (
                content_hash, file_name, ext, category, mime_type, size_bytes,
                cache_state, pinned, blob_rel_path, origin_path, cloud_uri,
                summary, ai_description, tags, extracted_text,
                tech_meta_json, custom_meta_json, access_count, created_at, last_accessed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                content_hash,
                file_path.name,
                ext,
                category,
                mime,
                size_bytes,
                cache_state,
                1 if pinned else 0,
                blob_rel,
                str(file_path.resolve()),
                "",
                summary,
                desc,
                norm_tags,
                extracted_text,
                json.dumps(tech_meta, ensure_ascii=False),
                json.dumps(custom_meta, ensure_ascii=False),
                ts,
                ts,
            ),
        )
        entry_id = cur.lastrowid
        action = "INDEXED_META_ONLY" if metadata_only else "CACHED_NEW"

    return {
        "id": entry_id,
        "action": action,
        "file_name": file_path.name,
        "category": category,
        "mime_type": mime,
        "size_bytes": size_bytes,
        "content_hash": content_hash,
        "cache_state": cache_state,
        "tech_meta": tech_meta,
    }


def cmd_put(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    cfg = load_store_config(root)
    target = Path(args.path).expanduser().resolve()
    if not target.exists():
        print(f"ERROR: Path does not exist: {target}", file=sys.stderr)
        return 2

    custom_meta = json.loads(args.meta) if args.meta else {}
    conn = connect_db(root)
    init_schema(conn)

    files_to_process: List[Path] = []
    if target.is_file():
        files_to_process.append(target)
    else:
        skip_dirs = {".git", "__pycache__", "node_modules", ".vs", "ZCacheStore"}
        for dirpath, dirnames, filenames in os.walk(target):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            # Do not ingest the cache store itself
            if Path(dirpath).resolve() == root:
                dirnames[:] = []
                continue
            for fn in filenames:
                files_to_process.append(Path(dirpath) / fn)

    results = []
    for fp in files_to_process:
        try:
            res = _ingest_single_file(
                fp, root, cfg, conn,
                summary=args.summary or "",
                desc=args.desc or "",
                tags=args.tags or "",
                pinned=bool(args.pin),
                custom_meta=custom_meta,
                metadata_only=bool(args.metadata_only),
                allow_hydrate=bool(args.allow_hydrate),
            )
            results.append(res)
        except Exception as exc:
            results.append({"file_name": fp.name, "action": "ERROR", "error": str(exc)})

    conn.commit()

    # Optional immediate projection to a target file path (single file mode)
    if args.project_to and len(results) == 1 and results[0].get("id"):
        _materialize_entry_by_id(conn, root, cfg, results[0]["id"], Path(args.project_to), "auto")
        conn.commit()

    conn.close()

    if args.json:
        print(json.dumps({"count": len(results), "items": results}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            if r["action"] == "ERROR":
                print(f" [ERR] {r['file_name']}: {r['error']}")
            else:
                h_short = r["content_hash"][:12]
                print(
                    f" [{r['action']}] #{r['id']} {r['file_name']} "
                    f"({r['category']} | {human_bytes(r['size_bytes'])} | {h_short} | {r['cache_state']})"
                )
                if r["tech_meta"]:
                    print(f"     TechMeta: {json.dumps(r['tech_meta'], ensure_ascii=False)}")
    return 0


def _find_entry(conn: sqlite3.Connection, selector: str) -> sqlite3.Row:
    if selector.isdigit():
        row = conn.execute("SELECT * FROM cache_entries WHERE id = ?", (int(selector),)).fetchone()
        if row:
            return row
    row = conn.execute("SELECT * FROM cache_entries WHERE content_hash LIKE ?", (selector + "%",)).fetchone()
    if row:
        return row
    row = conn.execute("SELECT * FROM cache_entries WHERE file_name = ? ORDER BY id DESC LIMIT 1", (selector,)).fetchone()
    if row:
        return row
    raise LookupError(f"No cache entry matched selector: '{selector}'")


def cmd_annotate(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    conn = connect_db(root)
    row = _find_entry(conn, args.target)

    new_summary = args.summary if args.summary is not None else row["summary"]
    new_desc = args.desc if args.desc is not None else row["ai_description"]
    new_tags = normalize_tags(args.tags, row["tags"]) if args.tags is not None else row["tags"]

    custom = json.loads(row["custom_meta_json"] or "{}")
    if args.meta:
        custom.update(json.loads(args.meta))

    new_pin = row["pinned"]
    new_state = row["cache_state"]
    if args.pin:
        new_pin = 1
        if new_state == "HOT_CACHED":
            new_state = "HOT_PINNED"
    elif args.unpin:
        new_pin = 0
        if new_state == "HOT_PINNED":
            new_state = "HOT_CACHED"

    conn.execute(
        """
        UPDATE cache_entries
           SET summary = ?,
               ai_description = ?,
               tags = ?,
               custom_meta_json = ?,
               pinned = ?,
               cache_state = ?,
               last_accessed_at = ?
         WHERE id = ?
        """,
        (
            new_summary,
            new_desc,
            new_tags,
            json.dumps(custom, ensure_ascii=False),
            new_pin,
            new_state,
            now_iso(),
            row["id"],
        ),
    )
    conn.commit()
    updated = _find_entry(conn, str(row["id"]))
    conn.close()

    if args.json:
        print(json.dumps(dict(updated), ensure_ascii=False, indent=2))
    else:
        print(f"[OK] Annotated #{updated['id']} ({updated['file_name']})")
        if updated["summary"]:
            print(f"     Summary : {updated['summary']}")
        if updated["ai_description"]:
            print(f"     AI Desc : {updated['ai_description']}")
        if updated["tags"]:
            print(f"     Tags    : {', '.join(format_tags_display(updated['tags']))}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    conn = connect_db(root)
    tok_row = conn.execute("SELECT v FROM store_meta WHERE k = 'fts_tokenizer'").fetchone()
    tokenizer = tok_row["v"] if tok_row else "unicode61"

    query = (args.query or "").strip()
    where_clauses = ["1=1"]
    params: List[Any] = []

    if args.type:
        where_clauses.append("e.category = ?")
        params.append(args.type.lower())
    if args.ext:
        where_clauses.append("e.ext = ?")
        params.append(args.ext.lower().lstrip("."))
    if args.state:
        where_clauses.append("e.cache_state = ?")
        params.append(args.state.upper())
    if args.tag:
        where_clauses.append("e.tags LIKE ?")
        params.append(f"%,{args.tag.strip().lower()},%")
    if args.min_size_mb is not None:
        where_clauses.append("e.size_bytes >= ?")
        params.append(int(float(args.min_size_mb) * 1024 * 1024))
    if args.max_size_mb is not None:
        where_clauses.append("e.size_bytes <= ?")
        params.append(int(float(args.max_size_mb) * 1024 * 1024))

    use_fts = False
    if query:
        # FTS5 trigram excels at >=3 char substrings; <3 char queries use direct indexed LIKE to guarantee 0 misses
        if tokenizer == "trigram" and len(query) >= 3:
            use_fts = True
        elif tokenizer != "trigram" and all(ord(c) < 128 for c in query):
            use_fts = True

    if use_fts:
        safe_q = '"' + query.replace('"', '""') + '"'
        sql = f"""
            SELECT e.*, bm25(cache_fts, 10.0, 8.0, 6.0, 7.0, 2.0, 1.0) AS rank_score
              FROM cache_fts
              JOIN cache_entries e ON e.id = cache_fts.rowid
             WHERE cache_fts MATCH ? AND {' AND '.join(where_clauses)}
             ORDER BY rank_score ASC, e.pinned DESC, e.access_count DESC
             LIMIT ?
        """
        rows = conn.execute(sql, [safe_q] + params + [args.limit * 3]).fetchall()
    elif query:
        tokens = [t for t in query.split() if t]
        for tok in tokens:
            like_pat = f"%{tok}%"
            where_clauses.append(
                "(e.file_name LIKE ? OR e.summary LIKE ? OR e.ai_description LIKE ? "
                "OR e.tags LIKE ? OR e.extracted_text LIKE ? OR e.origin_path LIKE ?)"
            )
            params.extend([like_pat] * 6)
        sql = f"""
            SELECT e.*, 0.0 AS rank_score
              FROM cache_entries e
             WHERE {' AND '.join(where_clauses)}
             ORDER BY e.pinned DESC, e.access_count DESC, e.id DESC
             LIMIT ?
        """
        rows = conn.execute(sql, params + [args.limit * 3]).fetchall()
    else:
        sql = f"""
            SELECT e.*, 0.0 AS rank_score
              FROM cache_entries e
             WHERE {' AND '.join(where_clauses)}
             ORDER BY e.pinned DESC, e.last_accessed_at DESC, e.id DESC
             LIMIT ?
        """
        rows = conn.execute(sql, params + [args.limit * 3]).fetchall()

    conn.close()

    filtered = []
    for r in rows:
        item = dict(r)
        item["tech_meta"] = json.loads(item.pop("tech_meta_json", "{}") or "{}")
        item["custom_meta"] = json.loads(item.pop("custom_meta_json", "{}") or "{}")
        item["tags_list"] = format_tags_display(item["tags"])
        if args.has_alpha and not item["tech_meta"].get("has_alpha"):
            continue
        filtered.append(item)
        if len(filtered) >= args.limit:
            break

    if args.json:
        print(json.dumps({"query": query, "count": len(filtered), "results": filtered}, ensure_ascii=False, indent=2))
        return 0

    print(f"Search Hits: {len(filtered)} (0 bytes fetched from cloud)")
    print("-" * 88)
    for it in filtered:
        pin_badge = "[PIN]" if it["pinned"] else ""
        print(
            f" #{it['id']:<4} {it['file_name']}  ({it['category']} | {human_bytes(it['size_bytes'])} | "
            f"{it['cache_state']}){pin_badge}"
        )
        if it["summary"]:
            print(f"       Summary : {it['summary']}")
        if it["ai_description"]:
            print(f"       AI Desc : {it['ai_description'][:140]}")
        if it["tags_list"]:
            print(f"       Tags    : {', '.join(it['tags_list'])}")
        if it["tech_meta"]:
            print(f"       Specs   : {json.dumps(it['tech_meta'], ensure_ascii=False)}")
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    conn = connect_db(root)
    row = _find_entry(conn, args.target)
    conn.close()
    d = dict(row)
    d["tech_meta"] = json.loads(d.pop("tech_meta_json", "{}") or "{}")
    d["custom_meta"] = json.loads(d.pop("custom_meta_json", "{}") or "{}")
    d["tags_list"] = format_tags_display(d["tags"])
    print(json.dumps(d, ensure_ascii=False, indent=2))
    return 0


def _materialize_entry_by_id(
    conn: sqlite3.Connection, root: Path, cfg: Dict[str, Any], entry_id: int, dest: Path, mode: str
) -> Dict[str, Any]:
    row = conn.execute("SELECT * FROM cache_entries WHERE id = ?", (entry_id,)).fetchone()
    if not row:
        raise LookupError(f"Entry #{entry_id} not found")

    blob_rel = row["blob_rel_path"] or blob_rel_path_for_hash(row["content_hash"])
    blob_abs = root / Path(blob_rel)

    # Auto-rehydrate from external cloud if COLD_CLOUD
    if not blob_abs.exists():
        if row["content_hash"].startswith("meta:") and os.path.exists(row["origin_path"]):
            blob_abs = Path(row["origin_path"])
        elif cfg.get("cloud_remote"):
            staged = root / "staging" / f"rehydrate_{uuid.uuid4().hex}.part"
            ok, msg = pull_file_from_cloud(cfg["cloud_remote"], blob_rel, staged)
            if not ok:
                raise RuntimeError(f"Failed to fetch cold blob from cloud: {msg}")
            h = hashlib.sha256(staged.read_bytes()).hexdigest() if staged.stat().st_size < 64 * 1024 * 1024 else None
            if h and h != row["content_hash"]:
                staged.unlink(missing_ok=True)
                raise RuntimeError("Cloud blob SHA-256 verification failed!")
            blob_abs.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged, blob_abs)
            make_readonly(blob_abs)
            conn.execute(
                "UPDATE cache_entries SET cache_state = ?, blob_rel_path = ? WHERE id = ?",
                ("HOT_PINNED" if row["pinned"] else "HOT_CACHED", blob_rel, entry_id),
            )
        else:
            raise FileNotFoundError(f"Local blob missing ({blob_abs}) and no cloud_remote configured.")

    dest = dest.expanduser().resolve()
    if dest.is_dir():
        dest = dest / row["file_name"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        make_writable(dest)
        dest.unlink()

    actual_mode = mode
    if mode in ("auto", "hardlink"):
        try:
            os.link(blob_abs, dest)
            actual_mode = "hardlink (zero-copy native speed)"
        except OSError:
            if mode == "hardlink":
                raise
            shutil.copy2(blob_abs, dest)
            make_writable(dest)
            actual_mode = "copy (cross-volume fallback)"
    else:
        shutil.copy2(blob_abs, dest)
        make_writable(dest)
        actual_mode = "copy (independent writable file)"

    conn.execute(
        "UPDATE cache_entries SET access_count = access_count + 1, last_accessed_at = ? WHERE id = ?",
        (now_iso(), entry_id),
    )
    return {"id": entry_id, "file_name": row["file_name"], "dest": str(dest), "mode": actual_mode}


def cmd_materialize(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    cfg = load_store_config(root)
    conn = connect_db(root)
    row = _find_entry(conn, args.target)
    res = _materialize_entry_by_id(conn, root, cfg, row["id"], Path(args.dest), args.mode)
    conn.commit()
    conn.close()
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"[OK] Materialized #{res['id']} -> {res['dest']} [{res['mode']}]")
    return 0


def cmd_backup_meta(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    cfg = load_store_config(root)
    conn = connect_db(root)
    snap_path = root / "meta" / "backups" / "zcache_index_snapshot.db"
    snap_path.parent.mkdir(parents=True, exist_ok=True)

    bck = sqlite3.connect(str(snap_path))
    conn.backup(bck)
    bck.close()
    conn.close()

    cloud_uri = ""
    if cfg.get("cloud_remote"):
        ok, info = push_file_to_cloud(snap_path, cfg["cloud_remote"], "_zcache_meta_backup/zcache_index_snapshot.db")
        cloud_uri = info if ok else f"CLOUD_ERROR: {info}"

    print(f"[OK] Online SQLite metadata backup saved: {snap_path}")
    if cloud_uri:
        print(f"     Cloud Snapshot: {cloud_uri}")
    return 0


def cmd_sync_cloud(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    cfg = load_store_config(root)
    cloud = cfg.get("cloud_remote", "")
    if not cloud:
        print("ERROR: No `cloud_remote` configured. Run `config --cloud-remote <PATH_OR_RCLONE>` first.", file=sys.stderr)
        return 2

    conn = connect_db(root)
    dirty_rows = conn.execute("SELECT * FROM cache_entries WHERE cache_state = 'DIRTY_PENDING'").fetchall()
    synced = 0
    errors = []

    for r in dirty_rows:
        blob_abs = root / Path(r["blob_rel_path"])
        if not blob_abs.exists():
            continue
        ok, uri_or_err = push_file_to_cloud(blob_abs, cloud, r["blob_rel_path"], dry_run=args.dry_run)
        if ok:
            synced += 1
            if not args.dry_run:
                next_state = "HOT_PINNED" if r["pinned"] else "HOT_CACHED"
                conn.execute(
                    "UPDATE cache_entries SET cache_state = ?, cloud_uri = ? WHERE id = ?",
                    (next_state, uri_or_err, r["id"]),
                )
        else:
            errors.append({"id": r["id"], "file": r["file_name"], "error": uri_or_err})

    if not args.dry_run:
        conn.commit()
    conn.close()

    if not args.dry_run:
        cmd_backup_meta(args)

    print(
        f"[{'DRY-RUN' if args.dry_run else 'OK'}] Cloud Sync Summary: "
        f"{synced}/{len(dirty_rows)} dirty blobs synced to {cloud} (Errors: {len(errors)})"
    )
    for e in errors:
        print(f"  [ERR] #{e['id']} {e['file']}: {e['error']}")
    return 0 if not errors else 1


def cmd_evict(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    cfg = load_store_config(root)
    max_bytes = int(float(cfg.get("max_size_gb", 100.0)) * (1024 ** 3))
    target_bytes = int(max_bytes * (float(args.target_usage_pct) / 100.0))

    conn = connect_db(root)
    cur_bytes = conn.execute(
        "SELECT COALESCE(SUM(size_bytes), 0) AS s FROM cache_entries WHERE cache_state != 'COLD_CLOUD'"
    ).fetchone()["s"]

    # Triple Immunity Rule: NEVER evict DIRTY_PENDING, HOT_PINNED (pinned=1), or active external hardlinks (st_nlink > 1)
    candidates = conn.execute(
        """
        SELECT * FROM cache_entries
         WHERE cache_state = 'HOT_CACHED' AND pinned = 0
         ORDER BY last_accessed_at ASC, access_count ASC, size_bytes DESC
        """
    ).fetchall()

    evicted = []
    for r in candidates:
        if cur_bytes <= target_bytes:
            break
        if not cfg.get("cloud_remote") and not args.allow_without_cloud:
            continue
        blob_abs = root / Path(r["blob_rel_path"])
        if blob_abs.exists():
            if blob_abs.stat().st_nlink > 1:
                # Active hardlink exists in user workspace — protected!
                continue
            if not args.dry_run:
                make_writable(blob_abs)
                blob_abs.unlink()
        if not args.dry_run:
            conn.execute("UPDATE cache_entries SET cache_state = 'COLD_CLOUD' WHERE id = ?", (r["id"],))
        cur_bytes -= r["size_bytes"]
        evicted.append({"id": r["id"], "file_name": r["file_name"], "freed_bytes": r["size_bytes"]})

    if not args.dry_run:
        conn.commit()
    conn.close()

    freed_total = sum(x["freed_bytes"] for x in evicted)
    print(
        f"[{'DRY-RUN' if args.dry_run else 'OK'}] Evicted {len(evicted)} cold blobs "
        f"(Freed: {human_bytes(freed_total)} | Remaining Hot Usage: {human_bytes(max(0, cur_bytes))}). "
        f"100% of metadata & AI descriptions remain locally searchable."
    )
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    root = resolve_store_root(args.store)
    cfg = load_store_config(root)
    conn = connect_db(root)

    integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
    tok_row = conn.execute("SELECT v FROM store_meta WHERE k = 'fts_tokenizer'").fetchone()
    stats = conn.execute(
        """
        SELECT cache_state, COUNT(*) AS cnt, COALESCE(SUM(size_bytes), 0) AS total_b
          FROM cache_entries
         GROUP BY cache_state
        """
    ).fetchall()

    corrupted = []
    if args.verify_hashes:
        hot_rows = conn.execute(
            "SELECT id, content_hash, blob_rel_path FROM cache_entries WHERE cache_state != 'COLD_CLOUD'"
        ).fetchall()
        for r in hot_rows:
            bp = root / Path(r["blob_rel_path"])
            if not bp.exists():
                corrupted.append({"id": r["id"], "issue": "MISSING_BLOB"})
            else:
                h = hashlib.sha256()
                with open(bp, "rb") as f:
                    while True:
                        b = f.read(4 * 1024 * 1024)
                        if not b:
                            break
                        h.update(b)
                if h.hexdigest() != r["content_hash"]:
                    corrupted.append({"id": r["id"], "issue": "HASH_MISMATCH"})

    conn.close()
    disk = shutil.disk_usage(root)
    free_pct = round((disk.free / disk.total) * 100, 1)

    summary = {
        "status": "HEALTHY" if (integrity == "ok" and not corrupted and free_pct >= 10.0) else "WARNING",
        "store_root": str(root),
        "sqlite_integrity": integrity,
        "fts5_tokenizer": tok_row["v"] if tok_row else "unknown",
        "quota_gb": cfg.get("max_size_gb"),
        "cloud_remote": cfg.get("cloud_remote") or None,
        "volume_free_gb": round(disk.free / (1024 ** 3), 2),
        "volume_free_pct": free_pct,
        "tiers": {r["cache_state"]: {"files": r["cnt"], "bytes": r["total_b"], "human": human_bytes(r["total_b"])} for r in stats},
        "corrupted_blobs": corrupted,
    }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("=" * 72)
        print(f" ZCache Doctor Status : {summary['status']}")
        print(f" Store Root           : {summary['store_root']}")
        print(f" SQLite WAL & FTS5    : integrity={integrity} | tokenizer={summary['fts5_tokenizer']}")
        print(f" Disk Free Space      : {summary['volume_free_gb']} GB ({summary['volume_free_pct']}%) | Quota: {summary['quota_gb']} GB")
        print(f" External Cloud       : {summary['cloud_remote'] or '(Local-only mode)'}")
        print("-" * 72)
        if not summary["tiers"]:
            print(" Tiers                : (Empty store - ready for `put`)")
        for st_name, info in summary["tiers"].items():
            print(f"   - {st_name:<15}: {info['files']} files ({info['human']})")
        if corrupted:
            print(f" [ALERT] Corrupted/missing blobs detected: {corrupted}")
        print("=" * 72)
    return 0 if summary["status"] == "HEALTHY" else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="ZCache AI-Era Universal Local High-Speed Cache & Metadata Search CLI")
    p.add_argument("--store", help="Path to ZCacheStore root (overrides default active store)")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize high-speed cache directory & SQLite FTS5 index")
    p_init.add_argument("--root", help="Target directory on fast local NVMe SSD")
    p_init.add_argument("--max-size-gb", type=float, default=100.0, help="Max cache quota in GB")
    p_init.add_argument("--high-watermark", type=float, default=0.80)
    p_init.add_argument("--low-watermark", type=float, default=0.65)
    p_init.add_argument("--cloud-remote", help="External cloud sync folder path or rclone remote (e.g. r2:vault)")
    p_init.add_argument("--json", action="store_true")
    p_init.set_defaults(func=cmd_init)

    p_cfg = sub.add_parser("config", help="View or update cache store configuration")
    p_cfg.add_argument("--max-size-gb", type=float)
    p_cfg.add_argument("--high-watermark", type=float)
    p_cfg.add_argument("--low-watermark", type=float)
    p_cfg.add_argument("--cloud-remote")
    p_cfg.set_defaults(func=cmd_config)

    p_put = sub.add_parser("put", help="Cache any file or directory and extract searchable metadata")
    p_put.add_argument("path", help="File or directory path to cache")
    p_put.add_argument("--summary", help="One-line concise purpose summary")
    p_put.add_argument("--desc", help="Detailed AI or human semantic description")
    p_put.add_argument("--tags", help="Comma-separated tags (e.g. 'ui,alpha,4k,hero')")
    p_put.add_argument("--meta", help="Custom JSON metadata string")
    p_put.add_argument("--pin", action="store_true", help="Pin in local NVMe (immune to LRU eviction)")
    p_put.add_argument("--project-to", help="Immediately materialize/hardlink single file to destination")
    p_put.add_argument("--metadata-only", action="store_true", help="Index metadata without copying bytes")
    p_put.add_argument("--allow-hydrate", action="store_true", help="Allow reading offline cloud placeholders")
    p_put.add_argument("--json", action="store_true")
    p_put.set_defaults(func=cmd_put)

    p_ann = sub.add_parser("annotate", help="Attach/update AI description, summary, tags, or pin status")
    p_ann.add_argument("target", help="Entry ID, SHA-256 prefix, or exact file name")
    p_ann.add_argument("--summary")
    p_ann.add_argument("--desc")
    p_ann.add_argument("--tags")
    p_ann.add_argument("--meta", help="JSON object merged into custom_meta")
    p_ann.add_argument("--pin", action="store_true")
    p_ann.add_argument("--unpin", action="store_true")
    p_ann.add_argument("--json", action="store_true")
    p_ann.set_defaults(func=cmd_annotate)

    p_srch = sub.add_parser("search", help="Millisecond FTS5 trigram + structured metadata search")
    p_srch.add_argument("query", nargs="?", default="", help="Substring or keyword query (CJK & code friendly)")
    p_srch.add_argument("--type", help="Filter by category: image|video|audio|model|3d|archive|doc|code|binary")
    p_srch.add_argument("--ext", help="Filter by file extension (e.g. png, safetensors, mp4)")
    p_srch.add_argument("--tag", help="Filter by normalized tag")
    p_srch.add_argument("--state", help="Filter by cache state: HOT_PINNED|HOT_CACHED|DIRTY_PENDING|COLD_CLOUD")
    p_srch.add_argument("--has-alpha", action="store_true", help="Only return images with true alpha transparency")
    p_srch.add_argument("--min-size-mb", type=float)
    p_srch.add_argument("--max-size-mb", type=float)
    p_srch.add_argument("--limit", type=int, default=20)
    p_srch.add_argument("--json", action="store_true")
    p_srch.set_defaults(func=cmd_search)

    p_info = sub.add_parser("info", help="Inspect full metadata & extracted technical specs of an entry")
    p_info.add_argument("target", help="Entry ID, SHA-256 prefix, or file name")
    p_info.set_defaults(func=cmd_info)

    p_mat = sub.add_parser("materialize", aliases=["get"], help="Project cached file to local path via Hardlink/Copy")
    p_mat.add_argument("target", help="Entry ID, SHA-256 prefix, or file name")
    p_mat.add_argument("dest", help="Destination file or directory path")
    p_mat.add_argument("--mode", choices=["auto", "hardlink", "copy"], default="auto")
    p_mat.add_argument("--json", action="store_true")
    p_mat.set_defaults(func=cmd_materialize)

    p_sync = sub.add_parser("sync-cloud", help="Push DIRTY_PENDING blobs & metadata snapshot to external cloud")
    p_sync.add_argument("--dry-run", action="store_true")
    p_sync.set_defaults(func=cmd_sync_cloud)

    p_evict = sub.add_parser("evict", help="Evict cold unpinned blobs by LRU watermark (keeps metadata searchable)")
    p_evict.add_argument("--target-usage-pct", type=float, default=65.0)
    p_evict.add_argument("--allow-without-cloud", action="store_true")
    p_evict.add_argument("--dry-run", action="store_true")
    p_evict.set_defaults(func=cmd_evict)

    p_bck = sub.add_parser("backup-meta", help="Online SQLite hot backup of metadata index")
    p_bck.set_defaults(func=cmd_backup_meta)

    p_doc = sub.add_parser("doctor", aliases=["status"], help="Run health, disk space, and blob integrity checks")
    p_doc.add_argument("--verify-hashes", action="store_true")
    p_doc.add_argument("--json", action="store_true")
    p_doc.set_defaults(func=cmd_doctor)

    return p


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
