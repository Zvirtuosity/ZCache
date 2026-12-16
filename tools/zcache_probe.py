#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZCache Hardware, Storage Tier & Cloud Environment Auto-Probe (Zero-Dependency)
------------------------------------------------------------------------------
Read-only diagnostic tool designed for AI Agents and engineers to automatically:
1. Enumerate local volumes and map them to physical media (NVMe / SATA SSD / HDD / USB / Network).
2. Score each volume (0-100) for L1 high-speed cache suitability and calculate safe quota limits.
3. Detect system RAM, OS capabilities (Hardlink / Reflink / Dev Drive ReFS), and installed cloud/media tools
   (rclone, WinFsp/FUSE, ffprobe, SynologyDrive, OneDrive, Google Drive, Dropbox).
4. Recommend the optimal ZCache deployment mode (Mode A / B / C / D) and ready-to-run init command.

Usage:
    python tools/zcache_probe.py          # Human-friendly table & recommendation summary
    python tools/zcache_probe.py --json   # Structured JSON output for AI Agents
"""

import argparse
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List


def _run_cmd(cmd: List[str], timeout: int = 8) -> str:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except Exception:
        pass
    return ""


def get_system_ram_gb() -> float:
    sys_name = platform.system()
    try:
        if sys_name == "Windows":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / (1024 ** 3), 2)
        elif sys_name == "Linux":
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return round(kb / (1024 ** 2), 2)
        elif sys_name == "Darwin":
            out = _run_cmd(["sysctl", "-n", "hw.memsize"])
            if out.isdigit():
                return round(int(out) / (1024 ** 3), 2)
    except Exception:
        pass
    return 0.0


def probe_windows_volumes() -> List[Dict[str, Any]]:
    ps_script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$sysDrive = ($env:SystemDrive -replace ':','').ToUpper()
$vols = Get-Volume | Where-Object { $_.DriveLetter -ne $null -and $_.Size -gt 0 }
$result = @()
foreach ($v in $vols) {
    $dl = [string]$v.DriveLetter
    $media = 'Unspecified'
    $bus = 'Unknown'
    $model = ''
    $part = Get-Partition -DriveLetter $dl
    if ($part) {
        $disk = Get-PhysicalDisk | Where-Object { $_.DeviceId -eq [string]$part.DiskNumber } | Select-Object -First 1
        if (-not $disk) {
            $d2 = Get-Disk -Number $part.DiskNumber
            if ($d2) {
                $bus = [string]$d2.BusType
                $model = [string]$d2.FriendlyName
            }
        } else {
            $media = [string]$disk.MediaType
            $bus = [string]$disk.BusType
            $model = [string]$disk.FriendlyName
        }
    }
    $result += [PSCustomObject]@{
        mount = ($dl + ':\')
        label = [string]$v.FileSystemLabel
        filesystem = [string]$v.FileSystem
        drive_type = [string]$v.DriveType
        media_type = $media
        bus_type = $bus
        model = $model
        total_bytes = [int64]$v.Size
        free_bytes = [int64]$v.SizeRemaining
        is_boot_volume = ($dl.ToUpper() -eq $sysDrive)
    }
}
$result | ConvertTo-Json -Compress
"""
    raw = _run_cmd(["powershell", "-NoProfile", "-Command", ps_script], timeout=10)
    volumes: List[Dict[str, Any]] = []
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                parsed = [parsed]
            if isinstance(parsed, list):
                volumes = parsed
        except Exception:
            volumes = []

    if not volumes:
        # Pure Python ctypes fallback if PowerShell Storage module is restricted
        sys_drive = os.environ.get("SystemDrive", "C:").upper()
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for i in range(26):
            if bitmask & (1 << i):
                letter = chr(ord("A") + i)
                mount = f"{letter}:\\"
                dtype = ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(mount))
                # 3 = DRIVE_FIXED, 2 = DRIVE_REMOVABLE, 4 = DRIVE_REMOTE
                if dtype in (2, 3, 4):
                    try:
                        usage = shutil.disk_usage(mount)
                        volumes.append({
                            "mount": mount,
                            "label": "",
                            "filesystem": "NTFS" if dtype == 3 else "Unknown",
                            "drive_type": "Fixed" if dtype == 3 else ("Removable" if dtype == 2 else "Network"),
                            "media_type": "Unspecified",
                            "bus_type": "USB" if dtype == 2 else ("Network" if dtype == 4 else "Unknown"),
                            "model": "",
                            "total_bytes": usage.total,
                            "free_bytes": usage.free,
                            "is_boot_volume": f"{letter}:" == sys_drive,
                        })
                    except Exception:
                        continue
    return volumes


def probe_posix_volumes() -> List[Dict[str, Any]]:
    sys_name = platform.system()
    volumes: List[Dict[str, Any]] = []
    if sys_name == "Linux":
        raw = _run_cmd(["lsblk", "-J", "-b", "-o", "NAME,ROTA,TRAN,FSTYPE,SIZE,FSAVAIL,MOUNTPOINT,MODEL"])
        if raw:
            try:
                data = json.loads(raw)

                def walk(devs: List[Dict[str, Any]], parent_tran: str = "", parent_rota: Any = None, parent_model: str = ""):
                    for d in devs:
                        tran = d.get("tran") or parent_tran or "Unknown"
                        rota = d.get("rota") if d.get("rota") is not None else parent_rota
                        model = (d.get("model") or parent_model or "").strip()
                        mp = d.get("mountpoint")
                        if mp and not mp.startswith("/snap"):
                            try:
                                usage = shutil.disk_usage(mp)
                                is_nvme = "nvme" in str(tran).lower() or str(d.get("name", "")).startswith("nvme")
                                media = "SSD" if (is_nvme or rota in (0, False, "0")) else ("HDD" if rota in (1, True, "1") else "Unspecified")
                                volumes.append({
                                    "mount": mp,
                                    "label": d.get("name", ""),
                                    "filesystem": d.get("fstype") or "ext4",
                                    "drive_type": "Fixed",
                                    "media_type": media,
                                    "bus_type": "NVMe" if is_nvme else str(tran).upper(),
                                    "model": model,
                                    "total_bytes": usage.total,
                                    "free_bytes": usage.free,
                                    "is_boot_volume": mp == "/",
                                })
                            except Exception:
                                pass
                        if d.get("children"):
                            walk(d["children"], tran, rota, model)

                walk(data.get("blockdevices", []))
            except Exception:
                pass

    if not volumes:
        # Generic POSIX fallback (/ and /Volumes/* or /mnt/*)
        candidates = ["/"]
        for root_dir in ("/Volumes", "/mnt", "/media"):
            if os.path.isdir(root_dir):
                for entry in os.listdir(root_dir):
                    full = os.path.join(root_dir, entry)
                    if os.path.ismount(full):
                        candidates.append(full)
        seen_devs = set()
        for mp in candidates:
            try:
                st = os.stat(mp)
                if st.st_dev in seen_devs:
                    continue
                seen_devs.add(st.st_dev)
                usage = shutil.disk_usage(mp)
                volumes.append({
                    "mount": mp,
                    "label": os.path.basename(mp) or "root",
                    "filesystem": "APFS" if sys_name == "Darwin" else "POSIX",
                    "drive_type": "Fixed",
                    "media_type": "SSD" if sys_name == "Darwin" else "Unspecified",
                    "bus_type": "NVMe" if (sys_name == "Darwin" and mp == "/") else "Unknown",
                    "model": "",
                    "total_bytes": usage.total,
                    "free_bytes": usage.free,
                    "is_boot_volume": mp == "/",
                })
            except Exception:
                continue
    return volumes


def score_volume(vol: Dict[str, Any]) -> Dict[str, Any]:
    total_gb = round(vol["total_bytes"] / (1024 ** 3), 2)
    free_gb = round(vol["free_bytes"] / (1024 ** 3), 2)
    free_pct = round((vol["free_bytes"] / vol["total_bytes"]) * 100, 1) if vol["total_bytes"] > 0 else 0.0

    bus = str(vol.get("bus_type", "")).upper()
    media = str(vol.get("media_type", "")).upper()
    dtype = str(vol.get("drive_type", "")).upper()
    fs = str(vol.get("filesystem", "")).upper()
    model = str(vol.get("model", ""))
    is_boot = bool(vol.get("is_boot_volume", False))

    # Detect NVMe from bus or model string
    is_nvme = "NVME" in bus or "NVME" in model.upper()
    is_usb_or_net = "USB" in bus or "REMOVABLE" in dtype or "NETWORK" in dtype or "REMOTE" in dtype
    is_hdd = "HDD" in media
    is_ssd = is_nvme or "SSD" in media

    reasons: List[str] = []
    if is_usb_or_net:
        score = 0
        tier_class = "F (Blocked: Removable/Network)"
        reasons.append("Removable USB or network mount is unsafe for SQLite WAL & high-IOPS write cache")
    elif free_gb < 15.0 or (is_boot and free_pct < 15.0):
        score = 5
        tier_class = "F (Insufficient Safe Space)"
        reasons.append(f"Free space too low ({free_gb} GB / {free_pct}%)")
    else:
        # 1. Media score (max 55)
        if is_nvme:
            media_score = 55
            reasons.append("NVMe high-IOPS bus (+55)")
        elif is_ssd:
            media_score = 38
            reasons.append("Local SSD (+38)")
        elif is_hdd:
            media_score = 10
            reasons.append("Mechanical HDD - suitable only for L2 warm archive, not L1 metadata (+10)")
        else:
            media_score = 28
            reasons.append("Fixed local storage (+28)")

        # 2. Space score (max 25)
        if free_gb >= 200:
            space_score = 25
        elif free_gb >= 50:
            space_score = 18
        else:
            space_score = 10

        # 3. Boot isolation bonus (max 12)
        isolation_bonus = 0 if is_boot else 12
        if not is_boot:
            reasons.append("Isolated non-boot volume (+12)")
        else:
            reasons.append("Shared OS boot volume (quota capped safely)")

        # 4. Filesystem bonus/penalty (max 8)
        if fs in ("REFS", "APFS", "XFS", "BTRFS"):
            fs_bonus = 8
            reasons.append(f"{fs} supports CoW Block Clone / high-concurrency metadata (+8)")
        elif fs in ("NTFS", "EXT4"):
            fs_bonus = 5
            reasons.append(f"{fs} supports native Hardlinks (+5)")
        elif fs in ("EXFAT", "FAT32", "FAT"):
            fs_bonus = -35
            reasons.append(f"{fs} lacks Hardlinks and atomic ACL safety (-35)")
        else:
            fs_bonus = 2

        score = max(0, min(100, media_score + space_score + isolation_bonus + fs_bonus))
        if is_hdd:
            score = min(score, 39)

        if score >= 85:
            tier_class = "S (Dedicated High-Speed NVMe)"
        elif score >= 70:
            tier_class = "A (High-Speed SSD)"
        elif score >= 55:
            tier_class = "B (Shared/Standard SSD)"
        elif score >= 40:
            tier_class = "C (Basic Local Storage)"
        else:
            tier_class = "D (Cold/Archive HDD Only)"

    # Calculate safe recommended quota
    if score < 40:
        rec_quota_gb = 0
    elif is_boot:
        # Leave at least 20% of total disk untouched, and use at most 45% of currently free space
        safe_pool = max(0.0, free_gb - (total_gb * 0.18))
        rec_quota_gb = int(max(10, min(free_gb * 0.45, safe_pool)))
    else:
        # Dedicated disk: can safely allocate up to 65% of remaining free space while keeping >=25GB free
        safe_pool = max(0.0, free_gb - 25.0)
        rec_quota_gb = int(max(15, min(free_gb * 0.65, safe_pool)))

    enriched = dict(vol)
    enriched.update({
        "total_gb": total_gb,
        "free_gb": free_gb,
        "free_pct": free_pct,
        "is_nvme": is_nvme,
        "is_ssd": is_ssd,
        "score": score,
        "tier_class": tier_class,
        "recommended_quota_gb": rec_quota_gb,
        "supports_hardlink": fs in ("NTFS", "REFS", "EXT4", "XFS", "BTRFS", "APFS", "POSIX"),
        "supports_reflink": fs in ("REFS", "BTRFS", "APFS"),
        "notes": reasons,
    })
    return enriched


def detect_tools_and_clouds(volumes: List[Dict[str, Any]]) -> Dict[str, Any]:
    sys_name = platform.system()
    rclone_path = shutil.which("rclone")
    ffprobe_path = shutil.which("ffprobe")

    has_vfs_driver = False
    vfs_driver_name = "none"
    if sys_name == "Windows":
        for p in (r"C:\Program Files\WinFsp", r"C:\Program Files (x86)\WinFsp"):
            if os.path.exists(p):
                has_vfs_driver = True
                vfs_driver_name = "WinFsp"
                break
    elif sys_name == "Linux":
        if shutil.which("fusermount3") or shutil.which("fusermount") or os.path.exists("/dev/fuse"):
            has_vfs_driver = True
            vfs_driver_name = "FUSE"
    elif sys_name == "Darwin":
        if os.path.exists("/Library/Filesystems/fuse-t.fs") or os.path.exists("/Library/Filesystems/macfuse.fs"):
            has_vfs_driver = True
            vfs_driver_name = "FUSE-T/macFUSE"
        else:
            # macOS built-in nfsmount works with rclone nfsmount
            vfs_driver_name = "Built-in NFSv3 (rclone nfsmount)"

    # Detect local cloud drive sync roots
    cloud_dirs: List[Dict[str, str]] = []
    home = Path.home()
    env_candidates = [
        ("OneDrive", os.environ.get("OneDrive")),
        ("OneDriveCommercial", os.environ.get("OneDriveCommercial")),
    ]
    for name, val in env_candidates:
        if val and os.path.isdir(val):
            cloud_dirs.append({"provider": name, "path": val})

    common_names = [
        ("SynologyDrive", "SynologyDrive"),
        ("GoogleDrive", "Google Drive"),
        ("OneDrive", "OneDrive"),
        ("Dropbox", "Dropbox"),
        ("iCloudDrive", "iCloudDrive"),
    ]
    search_roots = [home] + [Path(v["mount"]) for v in volumes if v.get("score", 0) > 0]
    seen_paths = {os.path.normcase(os.path.abspath(c["path"])) for c in cloud_dirs}

    # Also inspect current working directory ancestry for SynologyDrive / OneDrive
    cwd_parts = Path.cwd().parts
    for idx, part in enumerate(cwd_parts):
        for provider, marker in common_names:
            if part.lower() == marker.lower():
                found = str(Path(*cwd_parts[: idx + 1]))
                norm = os.path.normcase(os.path.abspath(found))
                if norm not in seen_paths and os.path.isdir(found):
                    seen_paths.add(norm)
                    cloud_dirs.append({"provider": provider, "path": found})

    for root in search_roots:
        for provider, folder_name in common_names:
            candidate = root / folder_name
            try:
                if candidate.is_dir():
                    norm = os.path.normcase(os.path.abspath(str(candidate)))
                    if norm not in seen_paths:
                        seen_paths.add(norm)
                        cloud_dirs.append({"provider": provider, "path": str(candidate)})
            except Exception:
                continue

    # List configured rclone remotes if rclone is installed
    rclone_remotes: List[str] = []
    if rclone_path:
        out = _run_cmd([rclone_path, "listremotes"])
        if out:
            rclone_remotes = [line.strip() for line in out.splitlines() if line.strip()]

    return {
        "rclone_installed": bool(rclone_path),
        "rclone_path": rclone_path,
        "rclone_remotes": rclone_remotes,
        "vfs_mount_driver_installed": has_vfs_driver,
        "vfs_driver_name": vfs_driver_name,
        "ffprobe_installed": bool(ffprobe_path),
        "ffprobe_path": ffprobe_path,
        "detected_cloud_sync_dirs": cloud_dirs,
    }


def build_recommendation(scored_vols: List[Dict[str, Any]], env_info: Dict[str, Any]) -> Dict[str, Any]:
    ranked = sorted(scored_vols, key=lambda x: (x["score"], x["free_gb"]), reverse=True)
    best = ranked[0] if ranked and ranked[0]["score"] >= 40 else None

    if not best:
        return {
            "status": "NO_SUITABLE_SSD_FOUND",
            "message": "No local volume with >=15 GB free space and score >=40 was found. Free up disk space or attach a local NVMe SSD.",
        }

    mount_root = best["mount"].rstrip("\\/")
    sep = "\\" if platform.system() == "Windows" else "/"
    rec_store_path = f"{mount_root}{sep}ZCacheStore" if mount_root else "/tmp/ZCacheStore"
    quota_gb = best["recommended_quota_gb"]

    clouds = env_info["detected_cloud_sync_dirs"]
    remotes = env_info["rclone_remotes"]

    # Determine best Python invocation command on current host
    if shutil.which("python"):
        py_cmd = "python"
    elif platform.system() == "Windows" and shutil.which("py"):
        py_cmd = "py"
    elif shutil.which("python3"):
        py_cmd = "python3"
    else:
        py_cmd = f'"{sys.executable}"'

    # Filter out cloud sync folders sitting on critically full local disks (<15% free)
    viable_clouds = []
    for c in clouds:
        try:
            cu = shutil.disk_usage(c["path"])
            if (cu.free / cu.total) >= 0.15 and (cu.free / (1024 ** 3)) >= 20.0:
                viable_clouds.append(c)
        except Exception:
            continue

    if remotes and env_info["vfs_mount_driver_installed"]:
        rec_mode = "Mode D (Hybrid: Local NVMe CAS for Hot AI/Dev Assets + Rclone VFS Full Cache for Cold Cloud)"
        cloud_target = f"{remotes[0]}zcache-vault"
        rationale = (
            f"Both Rclone remotes ({', '.join(remotes)}) and {env_info['vfs_driver_name']} are ready. "
            f"Use {rec_store_path} on {best['mount']} for zero-copy native Hardlink access and FTS5 metadata search."
        )
    elif viable_clouds and not remotes:
        primary_cloud = viable_clouds[0]
        rec_mode = "Mode A + Mode C (Local NVMe CAS Hardlink Pool + Existing Cloud Sync Vault)"
        cloud_target = f"{primary_cloud['path'].rstrip(sep)}{sep}ZCacheVault"
        rationale = (
            f"Detected existing {primary_cloud['provider']} sync root ({primary_cloud['path']}). "
            f"Placing ZCacheStore outside the sync folder on {best['mount']} ({best['tier_class']}) prevents SQLite WAL lock conflicts "
            f"and eliminates On-Demand Hydration Storms during AI search, while backing up cold blobs & metadata snapshots to {cloud_target}."
        )
    else:
        rec_mode = "Mode A (Local NVMe CAS Content-Addressable Cache + Hardlink Native Projection)"
        cloud_target = f"{remotes[0]}zcache-vault" if remotes else ""
        extra_note = ""
        if clouds and not viable_clouds:
            extra_note = (
                " Note: Detected local OneDrive/SynologyDrive sync folders, but their host partitions have <15% free space; "
                "connect an external cloud remote via `rclone` (e.g. Cloudflare R2 / NAS WebDAV / S3) for cold tiering."
            )
        rationale = (
            f"Zero external driver dependency, 100% native {best['filesystem']} I/O throughput on {best['mount']} "
            f"({best['tier_class']}), deduplicated CAS blob storage, and instant local SQLite FTS5 universal file search.{extra_note}"
        )

    init_cmd = f'{py_cmd} tools/zcache_cli.py init --root "{rec_store_path}" --max-size-gb {quota_gb}'
    if cloud_target:
        init_cmd += f' --cloud-remote "{cloud_target}"'

    os_tuning_tips: List[str] = []
    if platform.system() == "Windows":
        os_tuning_tips.append(
            f'Admin PowerShell (optional boost): Add-MpPreference -ExclusionPath "{rec_store_path}" '
            f'# Avoids Windows Defender real-time scan throttling high-IOPS cache reads'
        )
    elif platform.system() == "Darwin":
        os_tuning_tips.append(
            f'Touch "{rec_store_path}/blobs/.metadata_never_index" (done automatically by zcache_cli.py init) to stop Spotlight re-indexing blobs.'
        )

    return {
        "status": "READY",
        "recommended_drive": best["mount"],
        "drive_tier": best["tier_class"],
        "drive_score": best["score"],
        "recommended_store_root": rec_store_path,
        "recommended_max_size_gb": quota_gb,
        "recommended_mode": rec_mode,
        "recommended_cloud_remote": cloud_target or None,
        "rationale": rationale,
        "deploy_command": init_cmd,
        "os_tuning_tips": os_tuning_tips,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="ZCache Hardware & Cloud Tiering Auto-Probe")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON for AI Agents")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    raw_vols = probe_windows_volumes() if platform.system() == "Windows" else probe_posix_volumes()
    scored_vols = sorted([score_volume(v) for v in raw_vols], key=lambda x: (x["score"], x["free_gb"]), reverse=True)
    env_info = detect_tools_and_clouds(scored_vols)
    recommendation = build_recommendation(scored_vols, env_info)

    report = {
        "host": {
            "os": platform.system(),
            "os_release": platform.release(),
            "arch": platform.machine(),
            "python_version": platform.python_version(),
            "ram_gb": get_system_ram_gb(),
        },
        "volumes": scored_vols,
        "environment": env_info,
        "recommendation": recommendation,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print("=" * 84)
    print(" ZCache AI-Era Storage & Cloud Environment Auto-Probe Report")
    print("=" * 84)
    h = report["host"]
    print(f" Host OS : {h['os']} {h['os_release']} ({h['arch']}) | RAM: {h['ram_gb']} GB | Python: {h['python_version']}")
    print(
        f" Tools   : rclone={'YES' if env_info['rclone_installed'] else 'no'} | "
        f"VFS Driver={env_info['vfs_driver_name']} | "
        f"ffprobe={'YES' if env_info['ffprobe_installed'] else 'no'}"
    )
    if env_info["detected_cloud_sync_dirs"]:
        clouds_str = ", ".join(f"{c['provider']}({c['path']})" for c in env_info["detected_cloud_sync_dirs"])
        print(f" Clouds  : {clouds_str}")
    print("-" * 84)
    print(f" {'Mount':<8} {'Score':<7} {'Media / Bus':<18} {'FS':<8} {'Free / Total GB':<20} {'Boot':<6} {'Rec.Quota'}")
    print("-" * 84)
    for v in scored_vols:
        mb = f"{v['media_type']}/{v['bus_type']}"
        ft = f"{v['free_gb']} / {v['total_gb']} ({v['free_pct']}%)"
        boot = "Yes" if v["is_boot_volume"] else "No"
        q = f"{v['recommended_quota_gb']} GB" if v["recommended_quota_gb"] > 0 else "N/A"
        print(f" {v['mount']:<8} {str(v['score'])+'/100':<7} {mb:<18} {v['filesystem']:<8} {ft:<20} {boot:<6} {q}")
    print("-" * 84)

    if recommendation["status"] == "READY":
        print(f" [RECOMMENDED L1 DRIVE] {recommendation['recommended_drive']} -> {recommendation['drive_tier']}")
        print(f" [RECOMMENDED MODE]     {recommendation['recommended_mode']}")
        print(f" [RATIONALE]            {recommendation['rationale']}")
        print(f"\n [ONE-CLICK DEPLOY COMMAND]")
        print(f"   {recommendation['deploy_command']}\n")
        for tip in recommendation["os_tuning_tips"]:
            print(f" [OS I/O BOOST TIP]     {tip}")
    else:
        print(f" [WARNING] {recommendation['message']}")
    print("=" * 84)
    return 0


if __name__ == "__main__":
    sys.exit(main())
