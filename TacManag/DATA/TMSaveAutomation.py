#!/usr/bin/env python3
"""
TM94 Save Watcher → Auto Snapshot Export

Run this script INSIDE your TM94 DATA folder while you play.
Each time you save (S/T/U/V), it detects which slot files changed and exports
a snapshot folder into DATA\\snapshot\\<label>\\files.

Label format:
  Slot<1-4> Week<##> <TeamName>

TeamName is best-effort:
  - Reads human manager name from MANAGER<suffix>.DAT
  - Scans TEAM1<suffix>.DAT + TEAM2<suffix>.DAT for matching manager name
  - Uses the club Nickname field (offset 0x4A, 16 bytes) as the display name
  - Falls back to "UnknownClub" if not found

Copies these files if present:
  TEAM1/TEAM2, PLAYER1/PLAYER2, MANAGER, FIXT1/FIXT2, FIX_EUR, and MISC variant
MISC preference:
  MISC_<suffix>.DAT preferred, else MISC<suffix>.DAT / MISCS.DAT style.
"""

import os
import re
import time
import shutil
from datetime import datetime
from typing import Dict, List, Optional, Tuple

# --- Config ---
POLL_SECONDS = 1.0
DEBOUNCE_SECONDS = 2.0  # wait for file writes to settle after a detected change

SUFFIXES = ["S", "T", "U", "V"]
SLOT_NUM = {"S": 1, "T": 2, "U": 3, "V": 4}

# Which files define a slot save (copy if they exist)
SLOT_FILE_TEMPLATES = [
    "TEAM1{L}.DAT",
    "TEAM2{L}.DAT",
    "PLAYER1{L}.DAT",
    "PLAYER2{L}.DAT",
    "MANAGER{L}.DAT",
    "FIXT1{L}.DAT",
    "FIXT2{L}.DAT",
    "FIX_EUR{L}.DAT",
]

# MISC variants: prefer underscore form
MISC_CANDIDATES = [
    "MISC_{L}.DAT",
    "MISC{L}.DAT",
    "MISC{L}S.DAT",  # occasionally seen odd naming; harmless to attempt
    "MISC{L}.dat",
    "MISCS.DAT",     # fallback name some installs use for S slot (rare)
]

# Snapshot root directory under DATA
SNAPSHOT_DIRNAME = "snapshot"

# --- Helpers ---

def safe_ascii(s: str, maxlen: int = 32) -> str:
    s = s.strip()
    s = re.sub(r"[^\w\-\.\(\) ]+", "", s)
    s = re.sub(r"\s+", " ", s)
    if not s:
        return "Unknown"
    return s[:maxlen].strip()

def read_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()

def read_u16le(data: bytes, off: int) -> int:
    if off + 2 > len(data):
        return 0
    return data[off] | (data[off + 1] << 8)

def decode_tm_str(b: bytes) -> str:
    # TM strings are ASCII, padded with spaces (0x20) and sometimes 0x00
    b = b.split(b"\x00", 1)[0]
    try:
        s = b.decode("ascii", errors="ignore")
    except Exception:
        s = ""
    return s.rstrip(" ")

def find_existing(paths: List[str]) -> Optional[str]:
    for p in paths:
        if os.path.isfile(p):
            return p
    return None

def get_slot_files(data_dir: str, suffix: str) -> List[str]:
    existing = []
    # normal templates
    for tmpl in SLOT_FILE_TEMPLATES:
        p = os.path.join(data_dir, tmpl.format(L=suffix))
        if os.path.isfile(p):
            existing.append(p)

    # misc (pick first that exists)
    misc_paths = [os.path.join(data_dir, c.format(L=suffix)) for c in MISC_CANDIDATES]
    misc = find_existing(misc_paths)
    if misc and misc not in existing:
        existing.append(misc)

    return existing

def get_misc_path(data_dir: str, suffix: str) -> Optional[str]:
    misc_paths = [os.path.join(data_dir, c.format(L=suffix)) for c in MISC_CANDIDATES]
    return find_existing(misc_paths)

def read_week_from_misc(misc_path: str) -> int:
    try:
        data = read_bytes(misc_path)
        return read_u16le(data, 0x0000)  # week
    except Exception:
        return 0

def read_manager_name(manager_path: str) -> str:
    try:
        data = read_bytes(manager_path)
        return decode_tm_str(data[0x00:0x00 + 20])
    except Exception:
        return ""

def scan_managed_club_nickname(team_path: str, manager_name: str, nteams: int) -> Optional[str]:
    """
    TEAM record size 0x200.
    Offsets:
      0x00..0x13 manager name (20)
      0x4A..0x59 nickname (16)
    """
    try:
        data = read_bytes(team_path)
        rec = 0x200
        for i in range(nteams):
            block = data[i * rec:(i + 1) * rec]
            mname = decode_tm_str(block[0x00:0x00 + 20])
            if mname.strip() and mname.strip() == manager_name.strip():
                nick = decode_tm_str(block[0x4A:0x4A + 16])
                return nick.strip() or None
    except Exception:
        pass
    return None

# def best_effort_teamname(data_dir: str, suffix: str) -> str:
    # manager_path = os.path.join(data_dir, f"MANAGER{suffix}.DAT")
    # if not os.path.isfile(manager_path):
        # return "UnknownClub"

    # mgr_name = read_manager_name(manager_path)
    # if not mgr_name.strip():
        # return "UnknownClub"

    # team1_path = os.path.join(data_dir, f"TEAM1{suffix}.DAT")
    # team2_path = os.path.join(data_dir, f"TEAM2{suffix}.DAT")

    # # Prem: 22
    # if os.path.isfile(team1_path):
        # nick = scan_managed_club_nickname(team1_path, mgr_name, 22)
        # if nick:
            # return nick

    # # Div1: 24
    # if os.path.isfile(team2_path):
        # nick = scan_managed_club_nickname(team2_path, mgr_name, 24)
        # if nick:
            # return nick

    # return "UnknownClub"
    
def scan_human_managed_club_nickname(team_path: str, nteams: int) -> Optional[str]:
    """
    TEAM record size 0x200.
    0x14 u16le: human-managed flag (1 if human manager name present)
    0x4A..0x59: nickname (16)
    """
    try:
        data = read_bytes(team_path)
        rec = 0x200
        for i in range(nteams):
            block = data[i * rec:(i + 1) * rec]
            human_flag = read_u16le(block, 0x14)
            if human_flag == 1:
                nick = decode_tm_str(block[0x4A:0x4A + 16]).strip()
                return nick or None
    except Exception:
        pass
    return None

def best_effort_teamname(data_dir: str, suffix: str) -> str:
    team1_path = os.path.join(data_dir, f"TEAM1{suffix}.DAT")
    team2_path = os.path.join(data_dir, f"TEAM2{suffix}.DAT")

    if os.path.isfile(team1_path):
        nick = scan_human_managed_club_nickname(team1_path, 22)
        if nick:
            return nick

    if os.path.isfile(team2_path):
        nick = scan_human_managed_club_nickname(team2_path, 24)
        if nick:
            return nick

    return "UnknownClub"
    

def snapshot_label(suffix: str, week: int, teamname: str) -> str:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    slot = SLOT_NUM.get(suffix, 0)
    return f"{ts}_Slot{slot}_Week{week:02d}_{safe_ascii(teamname, 24)}"

def copy_slot_to_snapshot(data_dir: str, suffix: str) -> Tuple[str, List[str]]:
    snap_root = os.path.join(data_dir, SNAPSHOT_DIRNAME)
    os.makedirs(snap_root, exist_ok=True)

    misc_path = get_misc_path(data_dir, suffix)
    week = read_week_from_misc(misc_path) if misc_path else 0
    teamname = best_effort_teamname(data_dir, suffix)

    label = snapshot_label(suffix, week, teamname)
    out_dir = os.path.join(snap_root, label, "files")
    os.makedirs(out_dir, exist_ok=True)

    copied = []
    for src in get_slot_files(data_dir, suffix):
        try:
            dst = os.path.join(out_dir, os.path.basename(src))
            shutil.copy2(src, dst)
            copied.append(os.path.basename(src))
        except Exception:
            pass

    # also write a small meta file
    try:
        meta_path = os.path.join(snap_root, label, "save_meta.txt")
        with open(meta_path, "w", encoding="utf-8") as f:
            f.write(f"suffix={suffix}\n")
            f.write(f"slot={SLOT_NUM.get(suffix, 0)}\n")
            f.write(f"week={week}\n")
            f.write(f"teamname={teamname}\n")
            f.write(f"timestamp={label.split('_Slot')[0]}\n")
    except Exception:
        pass

    return os.path.join(snap_root, label), copied

def file_mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except Exception:
        return 0.0

def latest_slot_change(data_dir: str, last_seen: Dict[str, float]) -> Optional[str]:
    """
    Returns suffix (S/T/U/V) that most recently changed since last_seen.
    """
    best_suffix = None
    best_mtime = 0.0

    for s in SUFFIXES:
        files = get_slot_files(data_dir, s)
        # Only consider slots that actually exist
        if not files:
            continue
        for p in files:
            mt = file_mtime(p)
            key = p
            prev = last_seen.get(key, 0.0)
            if mt > prev and mt >= best_mtime:
                best_mtime = mt
                best_suffix = s

    return best_suffix

def update_seen(data_dir: str, last_seen: Dict[str, float]) -> None:
    for s in SUFFIXES:
        for p in get_slot_files(data_dir, s):
            last_seen[p] = file_mtime(p)

def main() -> None:
    data_dir = os.getcwd()
    print("TM94 Save Watcher")
    print(f"DATA dir: {data_dir}")
    print(f"Snapshot root: {os.path.join(data_dir, SNAPSHOT_DIRNAME)}")
    print("Watching for saves in slots S/T/U/V... Ctrl+C to stop.\n")

    last_seen: Dict[str, float] = {}
    update_seen(data_dir, last_seen)

    last_export_time = 0.0
    last_export_suffix = None

    while True:
        try:
            sfx = latest_slot_change(data_dir, last_seen)
            if sfx:
                now = time.time()
                # debounce repeated triggers
                if last_export_suffix == sfx and (now - last_export_time) < (DEBOUNCE_SECONDS + 1.0):
                    update_seen(data_dir, last_seen)
                    time.sleep(POLL_SECONDS)
                    continue

                # wait for file writes to settle
                time.sleep(DEBOUNCE_SECONDS)

                snap_path, copied = copy_slot_to_snapshot(data_dir, sfx)
                last_export_time = time.time()
                last_export_suffix = sfx

                print(f"[SNAPSHOT] Detected save in slot {sfx} → {snap_path}")
                print(f"          Copied: {', '.join(copied) if copied else '(no files copied?)'}\n")

                # refresh mtimes so we don't re-trigger immediately
                update_seen(data_dir, last_seen)

            time.sleep(POLL_SECONDS)

        except KeyboardInterrupt:
            print("\nStopped.")
            return

        except Exception as e:
            print(f"[ERROR] {e}")
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
