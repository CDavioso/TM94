# =============================================================================
# FIXTURES TAB – LOCKED GUARDRAILS (PATCH 0)
#
# 1) League FIXT files:
#    - FIXT1.DAT stores GLOBAL team indices 0..21
#    - FIXT2.DAT stores GLOBAL team indices 22..45
#    - NEVER treat FIXT2 as 0..23
#    - NEVER subtract 22
#
# 2) Cup fixtures (FIX_EUR*.DAT):
#    - Team indices are u16
#    - English/playable teams MUST go through:
#         One Resolver to Rule Them All
#    - European teams resolve directly via CLUBS.DAT
#
# 3) Fixtures Tab MUST read from active buffers:
#    - buf_fixt1 / buf_fixt2 / buf_fix_eur / buf_misc
#    - Disk access ONLY if buffer is None
#
# 4) Do NOT reuse Save Repo logic that:
#    - builds division-local index lists
#    - joins fixtures to derived tables
#
# Patch 0 introduces NO functional changes.
# =============================================================================

from __future__ import annotations
from typing import Optional, List, Tuple, Dict, Any
import json, shutil, datetime, random, csv, hashlib, pickle, time
import hashlib
from dataclasses import dataclass

EDITOR_NAME = "Tactical Manager Editor"
EDITOR_VERSION = "0.86.0"

# --- Save Repository (Advanced) ----------------------------------------------
SLOT_SUFFIXES = ("S", "T", "U", "V")
SLOT_FILE_STEMS = (
    "TEAM1", "TEAM2", "PLAYER1", "PLAYER2",
    "MANAGER", "MISC", "FIXT1", "FIXT2",
    "FIX_EUR",
)


# --- Crest palette support (ICONS.CHR / Crests 78Ã64) -------------------------
# Tactical Manager uses small, semantic indexed palettes for crests (typically 16-ish colours),
# rather than the same global UI/pitch palette. In the editor we support an override that
# replaces palette indices 0..63 when previewing crests.

CREST_TEMPLATE_16 = [
    (0, 0, 0),       # 0 background (in-game appears black; not transparent)
    (0, 0, 0),       # 1 black / outline
    (255, 255, 255), # 2 white
    (192, 0, 0),     # 3 primary A
    (0, 64, 160),    # 4 primary B
    (0, 160, 0),     # 5 primary C
    (255, 200, 0),   # 6 accent / gold
    (128, 128, 128), # 7 mid grey
    (64, 64, 64),    # 8 dark grey
    (255, 128, 0),   # 9 orange
    (160, 0, 96),    # 10 magenta/claret-ish
    (0, 160, 160),   # 11 cyan
    (120, 200, 255), # 12 light blue
    (0, 0, 128),     # 13 navy
    (200, 240, 80),  # 14 lime/yellow-green
    (255, 80, 80),   # 15 light red
]


# AI crest import background replacement options (palette index numbers)
# Note: Tactical Manager crests are opaque; there is no true transparency.
CREST_BG_OPTIONS = [
    ("No Change", None),
    ("UI Green", 25),
    ("Black (idx 1)", 1),
    ("White (idx 48)", 48),
    ("Dark Blue", 14),
    ("Light Blue", 40),
    ("Dark Grey", 5),
    ("Light Grey", 42),
    ("Red", 8),
]
# AI crest import layout modes
CREST_LAYOUT_OPTIONS = [
    "Auto",
    "Badge/Shield",
    "Header/Footer",
]


# Simple starter presets (you can fine-tune via the "Editâ¦" button).
CREST_PRESETS_16 = {
    "Template": CREST_TEMPLATE_16,
    "Liverpool": [
        (0,0,0),(0,0,0),(255,255,255),
        (160,0,0),(220,20,20),(255,200,0),(255,140,0),
        (128,128,128),(64,64,64),(255,220,120),(120,0,0),
        (0,0,128),(120,200,255),(0,0,64),(200,200,200),(255,80,80)
    ],
    "Sheffield Wed": [
        (0,0,0),(0,0,0),(255,255,255),
        (0,70,140),(60,160,255),(0,40,90),(220,220,220),
        (160,160,160),(80,80,80),(0,0,128),(120,200,255),
        (0,120,220),(0,0,64),(200,200,200),(40,120,200),(0,0,0)
    ],
    "Ipswich": [
        (0,0,0),(0,0,0),(255,255,255),
        (0,90,180),(0,150,255),(255,220,0),(255,140,0),
        (160,160,160),(80,80,80),(0,0,128),(120,200,255),
        (0,120,0),(200,200,200),(64,64,64),(255,80,80),(160,0,96)
    ],
    "Aston Villa": [
        (0,0,0),(0,0,0),(255,255,255),
        (130,0,60),(180,0,90),(80,170,220),(120,200,255),
        (255,200,0),(255,140,0),(160,160,160),(80,80,80),
        (0,0,128),(0,0,64),(200,200,200),(255,80,80),(200,240,80)
    ],
    "Norwich": [
        (0,0,0),(0,0,0),(255,255,255),
        (0,140,0),(0,200,0),(255,220,0),(255,255,120),
        (160,160,160),(80,80,80),(0,0,128),(0,0,64),
        (0,120,0),(200,200,200),(255,80,80),(200,240,80),(120,200,255)
    ],
}

# --- 64-colour crest palette support -----------------------------------------
# ICONS.CHR crests appear to use a 64-entry palette (indices 0..63).
# We keep the legacy 16-colour presets as "first 64 entries" helpers.

def _expand_16_to_64(p16, fill64=None):
    """Return a 64-colour list where entries 0..15 come from p16 and 16..63 from fill64 (or grayscale)."""
    cols16 = list(p16 or [])
    if len(cols16) < 16:
        cols16 += [(0, 0, 0)] * (16 - len(cols16))
    if fill64 is None:
        fill64 = [(i * 4, i * 4, i * 4) for i in range(64)]
    fill = list(fill64)
    if len(fill) < 64:
        fill += [(0, 0, 0)] * (64 - len(fill))
    out = fill[:64]
    out[:16] = cols16[:16]
    return out

# Default 64-colour template: grayscale ramp with the first 16 taken from the legacy template.
CREST_TEMPLATE_64 = _expand_16_to_64(CREST_TEMPLATE_16, [(i * 4, i * 4, i * 4) for i in range(64)])


# --- Crest/Team order mapping (for Team tab crest previews) ---
ICONS_CHR_TEAM_ORDER = ['ARSENAL', 'CRYSTAL PALACE', 'NORWICH CITY', 'ASTON VILLA', 'NOTTINGHAM FOREST', 'LIVERPOOL', 'SHEFFIELD WED', 'QPR', 'TOTTENHAM', 'SHEFFIELD UTD', 'EVERTON', 'COVENTRY', 'LEEDS UNITED', 'NOTTS COUNTY', 'MAN UNITED', 'OLDHAM ATH', 'WIMBLEDON', 'CHELSEA', 'WEST HAM', 'MAN CITY', 'SOUTHAMPTON', 'LUTON TOWN', 'BIRMINGHAM', 'CHARLTON ATH', 'GRIMSBY TOWN', 'NEWCASTLE', 'OXFORD UTD', 'BRISTOL CITY', 'WOLVES', 'SOUTHEND UTD', 'SUNDERLAND', 'PORTSMOUTH', 'BARNSLEY', 'LEICESTER CITY', 'BLACKBURN ROV', 'TRANMERE ROV', 'MILLWALL', 'DERBY COUNTY', 'WEST BROM', 'MIDDLESBROUGH', 'SWINDON TOWN', 'BOLTON WANDERERS', 'PETERBOROUGH', 'IPSWICH TOWN', 'STOKE CITY', 'WATFORD']
SIDES_DAT_TEAM_ORDER = ['ARSENAL', 'SWINDON TOWN', 'NORWICH CITY', 'ASTON VILLA', 'NEWCASTLE', 'LIVERPOOL', 'SHEFFIELD WED', 'QPR', 'TOTTENHAM', 'SHEFFIELD UTD', 'EVERTON', 'COVENTRY CITY', 'LEEDS UNITED', 'IPSWICH TOWN', 'MANCHESTER UTD', 'OLDHAM ATH', 'WIMBLEDON', 'CHELSEA', 'WEST HAM', 'MAN CITY', 'SOUTHAMPTON', 'BLACKBURN R', 'BIRMINGHAM', 'CHARLTON ATH', 'GRIMSBY TOWN', 'NOTTINGHAM FOREST', 'OXFORD UNITED', 'BRISTOL CITY', 'WOLVERHAMPTON', 'SOUTHEND UTD', 'SUNDERLAND', 'PORTSMOUTH', 'BARNSLEY', 'LEICESTER', 'LUTON TOWN', 'TRANMERE ROV', 'MILLWALL', 'DERBY COUNTY', 'WEST BROMWICH', 'MIDDLESBROUGH', 'CRYSTAL PALACE', 'BOLTON WANDERERS', 'PETERBOROUGH', 'NOTTS COUNTY', 'STOKE CITY', 'WATFORD']


# Explicit TEAM index -> ICONS.CHR tile index mapping (TEAM/PLAYER order -> EXE crest order)
TEAM_INDEX_TO_ICON_INDEX = {
    0: 0,
    1: 40,
    2: 2,
    3: 3,
    4: 25,
    5: 5,
    6: 6,
    7: 7,
    8: 8,
    9: 9,
    10: 10,
    11: 11,
    12: 12,
    13: 43,
    14: 14,
    15: 15,
    16: 16,
    17: 17,
    18: 18,
    19: 19,
    20: 20,
    21: 34,
    22: 22,
    23: 23,
    24: 24,
    25: 4,
    26: 26,
    27: 27,
    28: 28,
    29: 29,
    30: 30,
    31: 31,
    32: 32,
    33: 33,
    34: 21,
    35: 35,
    36: 36,
    37: 37,
    38: 38,
    39: 39,
    40: 1,
    41: 41,
    42: 42,
    43: 13,
    44: 44,
    45: 45,
}
import struct
import tkinter as tk
import tkinter.font as tkfont
import re
import os
import webbrowser
from collections import Counter
try:
    from PIL import Image  # Pillow (optional, enables PNG import/export)
    PIL_AVAILABLE = True
except Exception:
    Image = None
    PIL_AVAILABLE = False


class _HoverTooltip:
    """Small tooltip helper (Tkinter-safe)."""
    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
    def _show(self, _event=None):
        if self.tip is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 10
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 8
            self.tip = tk.Toplevel(self.widget)
            self.tip.wm_overrideredirect(True)
            self.tip.wm_geometry(f"+{x}+{y}")
            lbl = tk.Label(self.tip, text=self.text, justify="left", relief="solid", borderwidth=1, padx=6, pady=3)
            lbl.pack()
        except Exception:
            self.tip = None
    def _hide(self, _event=None):
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None

# --- TM94 header colour indices (TEAM*.DAT 0x09C/0x09D) ---
# Definitive mapping based on in-game verification (clubs in stock data).
TM94_HEADER_COLOURS = {
    0x00: "Royal Blue",
    0x18: "Red",
    0x30: "White",
    0x10: "Yellow",
    0x08: "Green",
    0x40: "Magenta",
    0x20: "Light Blue",
    0x48: "Black",
    0x28: "Dark Blue",
    0x38: "Orange",
}


# Editor-only RGB previews for the few verified header colours.
# This does NOT change what is written to TEAM*.DAT (still the index).
TM94_HEADER_RGB = {
    0x00: (65, 105, 225),   # Royal Blue
    0x18: (220, 20, 60),    # Red
    0x30: (245, 245, 245),  # White
    0x10: (255, 215, 0),    # Yellow
    0x08: (0, 128, 0),      # Green
    0x40: (160, 32, 240),   # Magenta / claret-ish
    0x20: (135, 206, 235),  # Light Blue
    0x48: (0, 0, 0),        # Black
    0x28: (0, 0, 139),      # Dark Blue
    0x38: (255, 140, 0),    # Orange
}

def tm94_colour_rgb_hex(idx: int) -> str:
    idx = idx & 0xFF
    rgb = TM94_HEADER_RGB.get(idx)
    if not rgb:
        return "#777777"  # unknown
    r, g, b = rgb
    return f"#{r:02X}{g:02X}{b:02X}"


def tm94_colour_name(idx: int) -> str:
    idx = idx & 0xFF
    return TM94_HEADER_COLOURS.get(idx, f"Unknown (0x{idx:02X})")

import json

def parse_int_auto(s: str) -> int:
    """Parse either decimal or hex (0x.., $.., or bare hex if it contains A-F)."""
    s = (s or "").strip()
    if not s:
        return 0
    try:
        if s.lower().startswith("0x"):
            return int(s, 16)
        if s.startswith("$"):
            return int(s[1:], 16)
        if re.search(r"[a-fA-F]", s):
            return int(s, 16)
        return int(s, 10)
    except Exception:
        return 0
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

# =========================
# Tactical Manager (1994)
# GUI Player Editor (PL + 1st Division only)
# =========================

# --- Constants ---
REC_SIZE = 0x40

def is_vacant_record(buf: bytes, off: int) -> bool:
    """Authoritative vacancy test: physical record only."""
    try:
        pos = buf[off + 0x1C]
        sn = get_ascii(bytes(buf[off:off + REC_SIZE]), 0x00, 12).strip()
        return (pos == 0x07) or ("VACANT" in (sn or "").upper()) or ((sn or "").strip() == "")
    except Exception:
        return True

SQUAD_SIZE = 20
SQUAD_BYTES = REC_SIZE * SQUAD_SIZE  # 0x500
AGE_BASE = 94

# CLUBS.DAT: 16-byte records = 15 ASCII (space padded) + 1 byte (rep/level/unknown)
CLUB_REC_SIZE = 16


# TEAM*.DAT parsing (team records)
TEAM_REC_SIZE = 0x200

TEAM_OFF_MANAGER = 0x00
TEAM_LEN_MANAGER = 20

TEAM_OFF_STADIUM = 0x2A
TEAM_LEN_STADIUM = 16

TEAM_OFF_CITY = 0x3A
TEAM_LEN_CITY = 16

TEAM_OFF_NICKNAME = 0x4A
TEAM_LEN_NICKNAME = 16

TEAM_OFF_REPUTATION = 0x9B
TEAM_OFF_COL_PRIMARY = 0x9C
TEAM_OFF_COL_SECONDARY = 0x9D

TEAM_OFF_BUDGET = 0x0DC  # 2 bytes, big-endian, Â£000s
TEAM_OFF_TEAMID = 0x99  # 1 byte, stable identity (0..45)

# Backwards-compatible TEAM aliases used in older code paths
TEAM_OFF_REP = TEAM_OFF_REPUTATION
TEAM_OFF_COL1 = TEAM_OFF_COL_PRIMARY
TEAM_OFF_COL2 = TEAM_OFF_COL_SECONDARY
TEAM_OFF_NICK = TEAM_OFF_NICKNAME
TEAM_LEN_NICK = TEAM_LEN_NICKNAME



# MANAGER.DAT parsing (manager records)
# Record size is fixed at 0x40 bytes (64) per record, same as player records.
# Confirmed offsets within each record:
MAN_OFF_NAME = 0x00
MAN_LEN_NAME = 20
MAN_OFF_REP = 0x14
MAN_OFF_CLASS = 0x15
MAN_OFF_SEASON_LOSSES1 = 0x28
MAN_OFF_SEASON_LOSSES2 = 0x2C
MAN_OFF_STREAK_WINS = 0x3E
MAN_OFF_STREAK_LOSSES = 0x3F
MAN_OFF_SEASON_WINS = 0x27
MAN_OFF_SEASON_DRAWS = 0x29
# Smallest possible record size given known offsets (inclusive)
MAN_REC_SIZE = 0x40
MAN_MIN_REC_SIZE = MAN_REC_SIZE  # fixed
# User-provided playable club ranges inside CLUBS.DAT (byte offsets, inclusive start offsets)
PL_START_OFF = 0x0000
PL_END_OFF   = 0x0150  # last PL club record starts here (Blackburn R)
DIV1_START_OFF = 0x0160
DIV1_END_OFF   = 0x02D0  # last Div1 club record starts here (Watford)

def off_to_idx(off: int) -> int:
    return off // CLUB_REC_SIZE

PL_FIRST_IDX = off_to_idx(PL_START_OFF)
PL_LAST_IDX  = off_to_idx(PL_END_OFF)
DIV1_FIRST_IDX = off_to_idx(DIV1_START_OFF)
DIV1_LAST_IDX  = off_to_idx(DIV1_END_OFF)

# --- Helpers ---
def u16le(b: bytes) -> int:
    return b[0] | (b[1] << 8)



def u16be(b: bytes) -> int:
    return (b[0] << 8) | b[1]

def set_u16be(buf: bytearray, off: int, val: int):
    val = max(0, min(65535, int(val)))
    buf[off] = (val >> 8) & 0xFF
    buf[off + 1] = val & 0xFF


def set_u16le(buf, off: int, val: int):
    val = max(0, min(65535, int(val)))
    buf[off] = val & 0xFF
    buf[off + 1] = (val >> 8) & 0xFF

def get_ascii(buf: bytes, off: int, ln: int) -> str:
    return buf[off:off + ln].decode("ascii", errors="ignore").rstrip(" ")


def _safe_u8(rec: bytes, off: int):
    return rec[off] if 0 <= off < len(rec) else None

def _safe_u16le(rec: bytes, off: int):
    if off < 0 or off + 1 >= len(rec):
        return None
    return rec[off] | (rec[off + 1] << 8)


def set_ascii(buf, off: int, ln: int, s: str):
    s = (s or "")[:ln]
    raw = s.encode("ascii", errors="ignore")
    raw = raw + b" " * (ln - len(raw))
    buf[off:off + ln] = raw

def hi_nib(x: int) -> int:
    return (x >> 4) & 0xF

def lo_nib(x: int) -> int:
    return x & 0xF

def pack_nibs(hi: int, lo: int) -> int:
    return ((max(0, min(15, int(hi))) & 0xF) << 4) | (max(0, min(15, int(lo))) & 0xF)

def get_packed_pair(byte_val: int):
    return hi_nib(byte_val), lo_nib(byte_val)

def set_packed_pair(buf, off: int, a: int, b: int):
    buf[off] = pack_nibs(a, b)

# --- Labels ---
POS_LABELS = {
    0x01: "GK", 0x02: "DEF", 0x03: "M/D", 0x04: "MID", 0x05: "M/A", 0x06: "ATT", 0x07: "Vacant"
}
STATUS_LABELS = {
    0x01: "Goalkeeper",
    0x02: "Defender",
    0x03: "Sweeper",
    0x04: "Midfielder",
    0x05: "Winger",
    0x06: "Attacker",
    0x07: "SENT OFF (avoid)",
    0x08: "Sub",
    0x09: "Reserve",
    0x0B: "Injured",
    0x0C: "Vacant",
}


INV_POS = {v: k for k, v in POS_LABELS.items()}
INV_STATUS = {v: k for k, v in STATUS_LABELS.items()}

# --- Team name block system (writable Team Name milestone) -------------------
# We do NOT "guess" executable offsets. Provide a JSON config to enable writes.
# If no config is present, the Team Name field remains read-only.

@dataclass
class TeamNameTargetSpec:
    key: str
    mode: str = "fixed"  # "fixed" for Lists 1/2 + dat tables; "list3_stream" for EXE UI stream
    token_count: int = 0   # only used for list3_stream
    search_hex: Optional[str] = None  # optional signature; not required when base_offset is set
    file_path: str = ""
    base_offset: int = 0
    count: int = 0
    stride: int = 0
    max_len: int = 0  # maximum bytes for the *text* portion (excluding any terminator byte)
    encoding: str = "ascii"
    pad_byte: int = 0x20
    terminator: str = "none"  # "none" | "null"
    align: str = "left"       # "left" | "right"
    guard_offset: Optional[int] = None
    guard_hex: Optional[str] = None

    # Mapping from TeamSlotID -> this list's index. If empty/None, identity is used.
    mapping:Optional[List[int]] = None

    # Optional per-target formatting controls
    transforms:Optional[List[str]] = None  # e.g. ["strip","upper","collapse_spaces"]
    truncate: bool = False               # if True, truncate text to max_len instead of failing
    abbrev_map:Optional[Dict[str, str]] = None  # exact-match overrides after transforms

    def validate_entry_index(self, idx: int) -> None:
        if idx < 0 or idx >= self.count:
            raise ValueError(f"{self.key}: entry index {idx} out of range (0..{self.count-1}).")

    def entry_offset(self, idx: int) -> int:
        self.validate_entry_index(idx)
        return int(self.base_offset) + int(idx) * int(self.stride)


    def map_team_slot_to_index(self, team_slot_id: int) -> int:
        """Map canonical TeamSlotID (UI/CLUBS.DAT order, 0..45) to a target-table index.

        - For most targets (CLUBS.DAT, SIDES.DAT, TEAM*.DAT, PLAYER*.DAT), the canonical slot id
          is already the correct record index (or a simple split is handled by the caller).
        - For EXE team-name lists (List 1/2 fixed tables and List 3 stream), the storage order is
          the EXE/crest order (ICONS.CHR order), so we must translate using TEAM_INDEX_TO_ICON_INDEX.
          This keeps team-name labels fully mutable without breaking routing.
        """
        # CLUBS.DAT MUST always use canonical TeamSlotID indexing.
        # Even if a config file mistakenly includes an EXE/crest-order mapping, ignoring it here
        # prevents destructive writes (e.g. Swindon/Crystal Palace swap traps).
        if str(self.key).lower().strip() in ("clubs", "clubs.dat", "clubs_dat"):
            return int(team_slot_id)

        # Auto-apply canonical->EXE mapping for EXE lists when the config doesn't provide one.
        if not self.mapping and str(self.key).lower().startswith("exe_list_"):
            if team_slot_id not in TEAM_INDEX_TO_ICON_INDEX:
                raise ValueError(f"{self.key}: TEAM_INDEX_TO_ICON_INDEX missing TeamSlotID {team_slot_id}.")
            return int(TEAM_INDEX_TO_ICON_INDEX[team_slot_id])

        # Config-provided mapping (explicit overrides)
        if self.mapping:
            if team_slot_id < 0 or team_slot_id >= len(self.mapping):
                raise ValueError(f"{self.key}: mapping does not cover TeamSlotID {team_slot_id}.")
            return int(self.mapping[team_slot_id])

        # Default: identity mapping
        return int(team_slot_id)


    def _apply_transforms(self, s: str) -> str:
        s = "" if s is None else str(s)

        tx = self.transforms or []
        for t in tx:
            tt = t.lower().strip()
            if tt == "strip":
                s = s.strip()
            elif tt == "upper":
                s = s.upper()
            elif tt == "lower":
                s = s.lower()
            elif tt == "collapse_spaces":
                s = " ".join(s.split())
            else:
                raise ValueError(f"{self.key}: unknown transform {t!r}.")
        return s

    def format_bytes(self, name: str) -> bytes:
        # Normalize
        s = self._apply_transforms(name)

        # Abbreviation override (after transforms)
        if self.abbrev_map:
            s = self.abbrev_map.get(s, s)

        # Validate allowed characters (printable ASCII only for now)
        for ch in s:
            o = ord(ch)
            if o < 32 or o > 126:
                raise ValueError(f"{self.key}: illegal character {ch!r}.")

        b = s.encode(self.encoding, errors="strict")

        # Enforce max length (text capacity)
        if len(b) > self.max_len:
            if self.truncate:
                b = b[: self.max_len]
            else:
                raise ValueError(f"{self.key}: name too long ({len(b)} > {self.max_len}).")

        pad = bytes([self.pad_byte])

        if self.terminator == "null":
            # Layout: [text (max_len bytes, padded)] + [0x00] (+ any extra pad up to stride)
            text_part = (b.rjust(self.max_len, pad) if str(self.align).lower().strip() == "right" else b.ljust(self.max_len, pad))
            out = text_part + b"\x00"
            if len(out) > self.stride:
                # Safety: stride must accommodate max_len + terminator
                raise ValueError(f"{self.key}: stride {self.stride} too small for max_len {self.max_len} + null terminator.")
            out = out.ljust(self.stride, pad)
            return out[: self.stride]

        # No terminator: fixed-size field of 'stride' bytes
        out = (b.rjust(self.stride, pad) if str(self.align).lower().strip() == "right" else b.ljust(self.stride, pad))
        return out[: self.stride]


# --- Embedded fallback teamname_config.json (used if external file missing) ---
EMBEDDED_TEAMNAME_CONFIG = {
    "targets": {
        "exe_list_1": {
            "file_path": "C:\\Games\\TacManag\\DATA\\TACTMAN.EXE",
            "base_offset": 167756,
            "count": 46,
            "stride": 13,
            "max_len": 12,
            "encoding": "ascii",
            "pad_byte": 32,
            "terminator": "null",
            "transforms": [
                "strip",
                "upper",
                "collapse_spaces"
            ],
            "truncate": True,
            "abbrev_map": {
                "CRYSTAL PALACE": "CRYSTAL PAL"
            },
            "guard_offset": None,
            "guard_hex": None,
            "mapping": []
        },
        "exe_list_2": {
            "file_path": "C:\\Games\\TacManag\\DATA\\TACTMAN.EXE",
            "base_offset": 177947,
            "count": 46,
            "stride": 13,
            "max_len": 12,
            "encoding": "ascii",
            "pad_byte": 32,
            "terminator": "null",
            "align": "right",
            "transforms": [
                "strip",
                "upper",
                "collapse_spaces"
            ],
            "truncate": True,
            "abbrev_map": {
                "CRYSTAL PALACE": "CRYSTAL PAL"
            },
            "guard_offset": None,
            "guard_hex": None,
            "mapping": []
        },
        "exe_list_3": {
            "file_path": "C:\\Games\\TacManag\\DATA\\TACTMAN.EXE",
            "mode": "list3_stream",
            "base_offset": 181390,
            "token_count": 46,
            "encoding": "ascii",
            "pad_byte": 32,
            "transforms": [
                "strip",
                "upper",
                "collapse_spaces"
            ],
            "truncate": True,
            "abbrev_map": {},
            "mapping": []
        },
        "clubs": {
            "file_path": "C:\\Games\\TacManag\\DATA\\CLUBS.DAT",
            "mode": "fixed",
            "base_offset": 0,
            "count": 46,
            "stride": 16,
            "max_len": 15,
            "encoding": "ascii",
            "pad_byte": 32,
            "terminator": "none",
            "align": "left",
            "transforms": [
                "strip",
                "upper",
                "collapse_spaces"
            ],
            "truncate": True,
            "abbrev_map": {},
            "mapping": []
        }
    }
}

# --- Embedded TeamName config fallback (used only if teamname_config.json is missing) ---
EMBEDDED_TEAMNAME_CONFIG_JSON = r"""\
{
  "targets": {
    "exe_list_1": {
      "file_path": "C:\\Games\\TacManag\\DATA\\TACTMAN.EXE",
      "base_offset": 167756,
      "count": 46,
      "stride": 13,
      "max_len": 12,
      "encoding": "ascii",
      "pad_byte": 32,
      "terminator": "null",
      "transforms": ["strip", "upper", "collapse_spaces"],
      "truncate": true,
      "abbrev_map": {"CRYSTAL PALACE": "CRYSTAL PAL"},
      "guard_offset": null,
      "guard_hex": null
    },
    "exe_list_2": {
      "file_path": "C:\\Games\\TacManag\\DATA\\TACTMAN.EXE",
      "base_offset": 177947,
      "count": 46,
      "stride": 13,
      "max_len": 12,
      "encoding": "ascii",
      "pad_byte": 32,
      "terminator": "null",
      "align": "right",
      "transforms": ["strip", "upper", "collapse_spaces"],
      "truncate": true,
      "abbrev_map": {"CRYSTAL PALACE": "CRYSTAL PAL"},
      "guard_offset": null,
      "guard_hex": null
    },
    "exe_list_3": {
      "file_path": "C:\\Games\\TacManag\\DATA\\TACTMAN.EXE",
      "mode": "list3_stream",
      "base_offset": 181390,
      "token_count": 46,
      "encoding": "ascii",
      "pad_byte": 32,
      "transforms": ["strip", "upper", "collapse_spaces"],
      "truncate": true,
      "abbrev_map": {},
      "guard_offset": null,
      "guard_hex": null
    },
    "clubs": {
      "file_path": "C:\\Games\\TacManag\\DATA\\CLUBS.DAT",
      "mode": "fixed",
      "base_offset": 0,
      "count": 46,
      "stride": 16,
      "max_len": 15,
      "encoding": "ascii",
      "pad_byte": 32,
      "terminator": "none",
      "align": "left",
      "transforms": ["strip", "upper", "collapse_spaces"],
      "truncate": true,
      "abbrev_map": {},
      "guard_offset": null,
      "guard_hex": null
    }
  }
}
"""

class TeamNameConfig:
    """Holds TeamName target specs loaded from teamname_config.json.

    This class is deliberately lightweight: it only stores a dict of
    TeamNameTargetSpec and keeps the last load error for UI display.
    """

    # These are class-level (shared) so the UI can read them without
    # holding onto an instance.
    last_error:Optional[str] = None
    _last_load_error: str = ""

    def __init__(self, targets: Dict[str, TeamNameTargetSpec]):
        self.targets = targets

    @staticmethod
    def template(defaults: Dict[str, str]) -> Dict[str, Any]:
        return {
            "version": 1,
            "notes": "Fill in offsets/counts/stride/max_len/mapping for exe lists + sides/clubs. Writes stay disabled until this is valid.",
            "targets": {
                "exe_list_1": {"file_path": defaults.get("tactman_exe", "TACTMAN.EXE"), "base_offset": 0, "count": 0, "stride": 16, "max_len": 15, "encoding": "ascii", "pad_byte": 32, "terminator": "none", "align": "left", "guard_offset": None, "guard_hex": None, "mapping": []},
                "exe_list_2": {"file_path": defaults.get("tactman_exe", "TACTMAN.EXE"), "base_offset": 0, "count": 0, "stride": 16, "max_len": 15, "encoding": "ascii", "pad_byte": 32, "terminator": "none", "align": "left", "guard_offset": None, "guard_hex": None, "mapping": []},
                "exe_list_3": {"file_path": defaults.get("tactman_exe", "TACTMAN.EXE"), "base_offset": 0, "count": 0, "stride": 16, "max_len": 15, "encoding": "ascii", "pad_byte": 32, "terminator": "none", "align": "left", "guard_offset": None, "guard_hex": None, "mapping": []},
                "sides":      {"file_path": defaults.get("sides_dat", "SIDES.DAT"),  "base_offset": 0, "count": 0, "stride": 16, "max_len": 15, "encoding": "ascii", "pad_byte": 32, "terminator": "none", "align": "left", "guard_offset": None, "guard_hex": None, "mapping": []},
                "clubs":      {"file_path": defaults.get("clubs_dat", "CLUBS.DAT"),  "base_offset": 0, "count": 0, "stride": 15, "max_len": 15, "encoding": "ascii", "pad_byte": 32, "terminator": "none", "align": "left", "guard_offset": None, "guard_hex": None, "mapping": []},
            },
        }

    @staticmethod
    def try_load(path: Path) -> Optional["TeamNameConfig"]:
        """Load config from JSON file. If file is missing, fall back to embedded JSON."""
        try:
            obj = None
            if path.exists():
                raw = path.read_text(encoding="utf-8", errors="replace")
                if raw and raw[0] == "\ufeff":
                    raw = raw.lstrip("\ufeff")
                obj = json.loads(raw)
            else:
                # Fallback: embedded config
                raw = EMBEDDED_TEAMNAME_CONFIG_JSON
                if raw and raw[0] == "\ufeff":
                    raw = raw.lstrip("\ufeff")
                obj = json.loads(raw)

            targets: Dict[str, TeamNameTargetSpec] = {}
            for key, spec in (obj.get("targets") or {}).items():
                targets[key] = TeamNameTargetSpec(
                    key=key,
                    mode=str(spec.get("mode") or spec.get("type") or "fixed"),
                    token_count=int(spec.get("token_count") or spec.get("count_tokens") or 0),
                    search_hex=str(spec.get("search_hex") or spec.get("signature_hex") or "") or None,
                    file_path=str(spec.get("file_path") or ""),
                    base_offset=int(spec.get("base_offset") or 0),
                    count=int(spec.get("count") or 0),
                    stride=int(spec.get("stride") or 0),
                    max_len=int(spec.get("max_len") or 0),
                    encoding=str(spec.get("encoding") or "ascii"),
                    pad_byte=int(spec.get("pad_byte") or 32),
                    terminator=str(spec.get("terminator") or "none"),
                    align=str(spec.get("align") or "left"),
                    guard_offset=spec.get("guard_offset", None),
                    guard_hex=spec.get("guard_hex", None),
                    # mapping: None means "auto-map" (EXE lists use crest order), [] means explicit identity
                    mapping=list(spec.get("mapping") or []) if spec.get("mapping") is not None else None,
                    transforms=list(spec.get("transforms") or []) if spec.get("transforms") is not None else None,
                    truncate=bool(spec.get("truncate") or False),
                    abbrev_map=dict(spec.get("abbrev_map") or {}) if spec.get("abbrev_map") is not None else None,
                )
            if not targets:
                return None
            TeamNameConfig.last_error = None
            TeamNameConfig._last_load_error = ""
            return TeamNameConfig(targets=targets)
        except Exception as e:
            try:
                TeamNameConfig._last_load_error = str(e)
                TeamNameConfig.last_error = str(e)
            except Exception:
                pass
            return None

# --- List 3 (TACTMAN.EXE) team-name stream helpers ---------------------------------
# List 3 is a UI token stream (league table + squad header names). It is NOT a table.
# We only support safe, write-in-place edits per confirmed rules:
# - Blocks start with: B2 20 <ctrl> 00 B0 00
# - Blocks end with: <len_byte> 00, where len_byte == payload_length + 1
# - Payload contains fixed-width slots separated by 00 bytes; final slot ends before <len_byte>
# - Never shift bytes, never change separators, never change len_byte.

LIST3_HDR_PREFIX = b"\xB2\x20"  # B2 20

class List3ParseError(Exception):
    pass

def _list3_find_block_end(data: bytes, payload_start: int) -> Tuple[int, int]:
    """
    Returns (payload_end_index, len_pos) where:
      payload is data[payload_start:payload_end_index]
      len_pos is index of len_byte
      and data[len_pos+1] == 0x00
    Uses the invariant: len_byte == payload_length + 1.
    """
    max_scan = min(255, len(data) - payload_start - 2)
    for payload_len in range(1, max_scan + 1):
        len_pos = payload_start + payload_len
        if len_pos + 1 >= len(data):
            break
        if data[len_pos + 1] != 0x00:
            continue
        len_byte = data[len_pos]
        if len_byte == (payload_len + 1) & 0xFF:
            return payload_start + payload_len, len_pos
    raise List3ParseError("Could not locate valid <len_byte> 00 terminator for block (length invariant not satisfied).")

def parse_list3_slots(data: bytes, base_offset: int, token_count: int) -> List[Tuple[int, int]]:
    """
    Parse List 3 stream starting at base_offset (which must point at the first 0xB2 of a block header).
    Returns a list of (abs_start_offset, slot_width) for each team slot, in canonical order.
    """
    if base_offset < 0 or base_offset >= len(data):
        raise List3ParseError(f"base_offset 0x{base_offset:X} out of range for file size {len(data)}.")
    slots: List[Tuple[int, int]] = []
    p = base_offset
    # Collect slots sequentially across blocks until we have token_count.
    while p < len(data) and len(slots) < token_count:
        if data[p:p+2] != LIST3_HDR_PREFIX:
            raise List3ParseError(f"Expected List3 block header at 0x{p:X} (B2 20), got {data[p:p+2].hex().upper()}.")
        # Validate header shape: B2 20 ?? 00 B0 00
        if p + 6 > len(data):
            raise List3ParseError("Truncated block header at end of file.")
        ctrl = data[p+2]
        if data[p+3] != 0x00 or data[p+4] != 0xB0 or data[p+5] != 0x00:
            raise List3ParseError(f"Invalid block header bytes at 0x{p:X}: expected B2 20 ?? 00 B0 00.")
        payload_start = p + 6
        payload_end, len_pos = _list3_find_block_end(data, payload_start)
        # Payload validity: len invariant already checked by _list3_find_block_end
        payload = data[payload_start:payload_end]

        # Discover slots: split by 0x00, but keep fixed widths defined by byte spans
        rel = 0
        while rel < len(payload) and len(slots) < token_count:
            # slot ends at next 0x00 or end of payload
            try:
                nxt = payload.index(0x00, rel)
                slot_width = nxt - rel
                slot_abs = payload_start + rel
                # Skip zero-width slots (should prevent infinite loops)
                if slot_width <= 0:
                    rel = nxt + 1
                    continue
                slots.append((slot_abs, slot_width))
                rel = nxt + 1
            except ValueError:
                # final slot
                slot_width = len(payload) - rel
                if slot_width > 0:
                    slots.append((payload_start + rel, slot_width))
                rel = len(payload)

        # Move to next block (immediately after <len_byte> 00)
        next_p = len_pos + 2
        p = next_p

    if len(slots) != token_count:
        raise List3ParseError(f"Parsed {len(slots)} slots, expected {token_count}.")
    return slots

def format_list3_slot_bytes(spec: TeamNameTargetSpec, name: str, slot_width: int) -> bytes:
    """
    Format a name for a List3 fixed-width slot: uppercase, optional transforms/abbrev, allowed charset, pad/truncate.
    """
    s = spec._apply_transforms(name)
    if spec.abbrev_map:
        s = spec.abbrev_map.get(s, s)
    # Allowed: A-Z and space by default (match your rules). Also allow & - . if present in input.
    allowed_extra = set("&-.")
    out_chars = []
    for ch in s:
        if ch == " ":
            out_chars.append(ch)
            continue
        o = ord(ch)
        if 0x41 <= o <= 0x5A:
            out_chars.append(ch)
            continue
        if ch in allowed_extra:
            out_chars.append(ch)
            continue
        # Normalize unsupported to space
        out_chars.append(" ")
    s2 = "".join(out_chars)
    b = s2.encode(spec.encoding or "ascii", errors="strict")
    if len(b) > slot_width:
        if spec.truncate:
            b = b[:slot_width]
        else:
            raise ValueError(f"{spec.key}: name too long for List3 slot ({len(b)} > {slot_width}).")
    pad = bytes([spec.pad_byte or 0x20])
    return b.ljust(slot_width, pad)


# --- CLUBS.DAT parsing (playable only) ---
def read_clubs_dat(path: Path) -> List[Tuple[str, int, int]]:
    """
    Returns list of (name, rep_byte, clubs_index) for ALL records in CLUBS.DAT.
    We filter to playable league ranges after detecting the PLAYER file.
    """
    raw = path.read_bytes()
    clubs: List[Tuple[str, int, int]] = []
    n = len(raw) // CLUB_REC_SIZE
    for i in range(n):
        rec = raw[i * CLUB_REC_SIZE:(i + 1) * CLUB_REC_SIZE]
        name = rec[:15].decode("ascii", errors="ignore").rstrip(" ")
        rep = rec[15]
        clubs.append((name, rep, i))

    # Quirk: first Premier League slot is labeled "RAYL" but is Arsenal.
    if PL_FIRST_IDX < len(clubs):
        nm, rp, idx = clubs[PL_FIRST_IDX]
        if nm == "RAYL":
            clubs[PL_FIRST_IDX] = ("ARSENAL", rp, idx)

    return clubs

def playable_clubs_for_league(all_clubs: List[Tuple[str, int, int]], league: str) -> List[Tuple[str, int, int]]:
    if league == "Premier League":
        lo, hi = PL_FIRST_IDX, PL_LAST_IDX
    elif league == "1st Division":
        lo, hi = DIV1_FIRST_IDX, DIV1_LAST_IDX
    else:
        return []
    out = [c for c in all_clubs if lo <= c[2] <= hi and c[0] != ""]
    out.sort(key=lambda x: x[2])  # preserve CLUBS.DAT ordering
    return out

# --- GUI ---
class App:
    def __init__(self, root: tk.Tk):
        self.root = root

        # --- TeamID routing debug (cleanup patch 5) ---
        self.debug_teamid_routing = False
        self._tooltips = []
        # Team-name block config (optional; enables writable Team Name)
        try:
            self._teamname_cfg_dir = Path(__file__).resolve().parent
        except Exception:
            self._teamname_cfg_dir = Path.cwd()
        self.teamname_config_path = self._teamname_cfg_dir / "teamname_config.json"
        self.teamname_config:Optional[TeamNameConfig] = TeamNameConfig.try_load(self.teamname_config_path)
        if self.teamname_config is None and (not self.teamname_config_path.exists()):
            # Fallback: embedded config so the editor still functions even if the JSON is missing.
            # External teamname_config.json (if present) always wins.
            try:
                self.teamname_config = TeamNameConfig.from_dict(EMBEDDED_TEAMNAME_CONFIG)
            except Exception:
                self.teamname_config = None
        self.teamname_last_report: str = ""
        # Pending (staged) changes
        # - Team names: staged per TeamSlotID; committed to EXE/CLUBS targets only on FileâSave
        self.pending_teamname_plans = {}   # team_slot_id -> list of (file_path, offset, bytes, slice_len)
        self.pending_teamname_labels = {}  # team_slot_id -> effective label for UI
        # Save Commit: backups toggle (default ON)
        self.backup_on_commit_var = tk.BooleanVar(value=True)

        # - Crests: edits are applied into icons_bytes (in-memory) and only written to disk on FileâSave
        self.icons_bytes_disk = None       # last-known on-disk ICONS.CHR snapshot for revert
        self.icons_dirty = False           # in-memory ICONS differs from disk
        self.pending_crest_slots = set()   # set of TeamSlotID with staged crest tiles
        self.managers_staged_records = {}  # manager_index -> bytes (staged/applied) for Reset semantics
        # --- TEAM_ID routing (Patch 1: builders only; not used for routing yet) ---
        self.clubs_index_to_teamid = None      # Dict[int, int]
        self.teamid_to_clubs_index = None      # Dict[int, int]
        self.teamid_to_rosterloc = None        # Dict[int, Tuple[str, int]]  e.g. {25: ("team2", 3)}


        # Ensure common vars exist regardless of which tab creates them first
        self.v_fresh = tk.StringVar()   # Freshness (0x2A) shown as in-game value
        self.v_hat = tk.StringVar()     # Hat tricks (0x2C hi)
        self.v_total = tk.StringVar()   # computed total score
        self.v_injury = tk.StringVar()  # 0x31 lo
        self.v_badbeh = tk.StringVar()  # 0x31 hi
        self.v_wild = tk.StringVar()    # 0x34
        self.root.title("Tactical Manager GUI Player Editor (PL + 1st Division)")

        # Load CLUBS.DAT once (required)
        self.clubs_path = self._find_clubs_dat()
        if not self.clubs_path:
            messagebox.showerror("Missing CLUBS.DAT", "Could not find CLUBS.DAT next to the script or in the same folder.")
            raise SystemExit(1)
        self.all_clubs = read_clubs_dat(self.clubs_path)

        # Player file state
        self.player_path: Optional[Path] = None
        self.data:Optional[bytearray] = None
        self.league_name:Optional[str] = None
        self.playable_clubs: List[Tuple[str, int, int]] = []  # (name, rep, idx)
        self.club_to_offset: Dict[str, int] = {}

        self.current_club:Optional[str] = None
        self.current_player_index:Optional[int] = None
        # Mapping from visible list row -> squad slot index (0..19)
        self.display_to_slot: List[int] = list(range(SQUAD_SIZE))

        # Search mode state (filters players across the loaded league)
        self.search_mode: bool = False
        # Each entry: (club_name, slot_idx, rec_idx, display_label)
        self.search_results: List[Tuple[str, int, int, str]] = []
        
        # Fixtures tab state (Patch 1)
        self.fixtures_comp = 'League'

        
        # Debug: cup resolver tracing
        self.debug_cup_resolve = False

        self._fixtures_last_copied_seed = ""
        self.fixtures_seed = ''
        self.fixtures_seed_var = tk.StringVar(value='')
        self.fixtures_strict_preplay = tk.BooleanVar(value=True)
# Team file state
        self.team_path: Optional[Path] = None
        self.team_data:Optional[bytearray] = None
        # Also keep both TEAM files loaded (TEAM1.DAT + TEAM2.DAT) for crest/team lookup
        self.team1_path: Optional[Path] = None
        self.team2_path: Optional[Path] = None
        self.team1_data: Optional[bytearray] = None
        self.team2_data: Optional[bytearray] = None

        self.team_league_name:Optional[str] = None

        # Managers file state
        self.managers_path: Optional[Path] = None
        self.managers_data:Optional[bytearray] = None
        self.man_rec_size:Optional[int] = None
        self.current_manager_index:Optional[int] = None

        # Team-tab crest editor state (must be initialised before UI build)
        self.icons_path: Optional[Path] = None
        self.icons_bytes: Optional[bytearray] = None
        self.icons_bytes_original: Optional[bytes] = None
        self._crest_editing_active = False
        self._crest_source_present = False   # PNG or AI imported into editor session
        self._crest_ai_source_present = False
        self._crest_modified = False
        self._crest_png_imported = False
        self._crest_ai_panel_open = False
        self._crest_current_tile_index: Optional[int] = None
        self._crest_ui_ready = False

        # Unified Game Database mode (autoload TEAM1/TEAM2 + PLAYER1/PLAYER2, unified team list)
        self.db_mode: bool = False
        self.db_team1_path: Optional[Path] = None
        self.db_team2_path: Optional[Path] = None
        self.db_team1_data: Optional[bytearray] = None
        self.db_team2_data: Optional[bytearray] = None
        self.db_player1_path: Optional[Path] = None
        self.db_player2_path: Optional[Path] = None
        self.db_player1_data: Optional[bytearray] = None
        self.db_player2_data: Optional[bytearray] = None

        self.db_indicator_var = tk.StringVar(value="Base Game")

        # Player Regeneration tool state
        self.regen_db_status_var = tk.StringVar(value="DB not loaded.")
        self.regen_index = []  # list of dicts describing each player record across DB
        self.regen_tree_map = {}  # tree item id -> index in regen_index

        # Safety alias: some builds bind Export → Repo button to _save_repo_export_selected_slot
        if not hasattr(self, '_save_repo_export_selected_slot') and hasattr(self, '_save_repo_export_snapshot'):
            self._save_repo_export_selected_slot = self._save_repo_export_snapshot

        self._build_ui()
        try:
            self._fixtures_debug_log_renderers()
        except Exception:
            pass
        # Auto-load common DATA files from the working directory (QoL)
        try:
            self.root.after(200, self._autoload_startup_files)
        except Exception:
            pass


    def _find_clubs_dat(self) -> Optional[Path]:
        here = Path(__file__).resolve().parent
        for p in [here / "CLUBS.DAT", Path.cwd() / "CLUBS.DAT"]:
            if p.exists():
                return p
        # support sandbox path
        p = Path("/mnt/data/CLUBS.DAT")
        if p.exists():
            return p
        return None

    # ---- Crest helpers (Team tab) ----
    def _find_icons_chr(self, base_dir: Optional[Path]) -> Optional[Path]:
        """Try to locate ICONS.CHR next to TEAM*.DAT or next to the script."""
        try:
            candidates = []
            if base_dir:
                candidates += [base_dir / "ICONS.CHR", base_dir / "icons.chr"]
            here = Path(__file__).resolve().parent
            candidates += [here / "ICONS.CHR", here / "icons.chr", Path.cwd() / "ICONS.CHR", Path.cwd() / "icons.chr"]
            for p in candidates:
                if p.exists():
                    return p
        except Exception:
            pass
        return None

    def _load_icons_chr(self, path: Path) -> bool:
        try:
            data = path.read_bytes()
            self.icons_path = path
            self.icons_bytes_original = data
            # Working buffer (staged). Only written to disk on FileâSave.
            self.icons_bytes = bytearray(data)
            # Preserve an on-disk snapshot for true revert-to-disk semantics.
            if getattr(self, 'icons_bytes_disk', None) is None:
                self.icons_bytes_disk = bytes(data)
            self.icons_dirty = False
            return True
        except Exception as e:
            messagebox.showerror("ICONS.CHR", f"Failed to load ICONS.CHR:\n{e}")
            return False

    @staticmethod
    def _norm_team_name(name: str) -> str:
        s = (name or "").strip().upper()
        s = re.sub(r"\s+", " ", s)
        s = s.replace("MANCHESTER UTD", "MAN UNITED")
        s = s.replace("MAN UTD", "MAN UNITED")
        s = s.replace("COVENTRY CITY", "COVENTRY")
        s = s.replace("BLACKBURN R", "BLACKBURN ROV")
        s = s.replace("LEICESTER", "LEICESTER CITY")
        s = s.replace("WOLVERHAMPTON", "WOLVES")
        s = s.replace("OXFORD UNITED", "OXFORD UTD")
        s = s.replace("WEST BROMWICH", "WEST BROM")
        s = s.replace("CRYSTAL PAL", "CRYSTAL PALACE")
        s = s.replace("NOTT FOREST", "NOTTINGHAM FOREST")
        s = s.replace("BOLTON WNDRS", "BOLTON WANDERERS")
        s = s.replace("BOLTON WANDR", "BOLTON WANDERERS")
        return s

    def _build_team_to_icons_index_map(self) -> dict:
        # Use explicit mapping table to avoid name-normalisation edge cases
        return dict(TEAM_INDEX_TO_ICON_INDEX)

    def _current_team_index(self) -> Optional[int]:
        """Return the canonical TeamSlotID for the currently selected team.

        Prefer the team combobox index (stable even if names change/duplicate), and only
        fall back to name lookup if needed.
        """
        try:
            # Preferred: current index from the team selector
            if hasattr(self, "team_combo"):
                idx = int(self.team_combo.current())
                if idx >= 0:
                    return idx

            # Fallback: lookup by current_club string (legacy)
            if not self.current_club or not self.playable_clubs:
                return None
            names = [c[0] for c in self.playable_clubs]
            return names.index(self.current_club)
        except Exception as e:
            TeamNameConfig.last_error = str(e)
            return None



    def _canonical_club_name_for_team_slot(self, team_slot_id: Optional[int]) -> str:
        """Return the *canonical* club name for routing, based on the selected TeamSlotID.

        The combobox index is the canonical TeamSlotID (0..45, CLUBS.DAT order). Team names are
        editable labels (EXE lists / CLUBS strings), so routing must be driven by the stable slot index.
        """
        try:
            if team_slot_id is None:
                return ""
            slot = int(team_slot_id)
        except Exception:
            return ""

        # Preferred: use CLUBS.DAT master list (46 teams) by record index
        try:
            ac = getattr(self, "all_clubs", None) or []
            # all_clubs entries are typically (name, rep, idx)
            for (name, _rep, idx) in ac:
                if int(idx) == slot:
                    return str(name)
        except Exception:
            pass

        # Fallback: if we only have a per-league playable list, try translating the slot
        try:
            pc = getattr(self, "playable_clubs", None) or []
            # In DB mode playable_clubs may be league-local (0..21 or 0..23). Translate if needed.
            if getattr(self, "team_league_name", None) == "1st Division" and slot >= 22:
                local = slot - 22
            else:
                local = slot
            if 0 <= int(local) < len(pc):
                return str(pc[int(local)][0])
        except Exception:
            pass

        # Fallback: TEAM_ORDER (best effort)
        try:
            if 0 <= slot < len(TEAM_ORDER):
                return str(TEAM_ORDER[slot])
        except Exception:
            pass

        # Last resort: whatever is displayed
        try:
            return str(self.team_var.get() or "").strip()
        except Exception:
            return ""

    def _crest_icon_index_for_club(self, club: str) -> int:
        """Return ICONS.CHR tile index for a given club name using the EXE crest order list (name-based, not team-index-based)."""
        try:
            name = (club or "").strip().upper()
            # Normalise: remove punctuation and collapse spaces
            name = re.sub(r"[^A-Z0-9 ]+", " ", name)
            name = " ".join(name.split())
            # Canonical EXE crest order (0-based indices)
            exe_order = [
                "ARSENAL", "CRYSTAL PAL", "NORWICH CITY", "ASTON VILLA", "NOTT FOREST",
                "LIVERPOOL", "SHEFFIELD W", "Q P R", "TOTTENHAM", "SHEFFIELD U",
                "EVERTON", "COVENTRY", "LEEDS UNITED", "NOTTS COUNTY", "MAN UNITED",
                "OLDHAM ATHL", "WIMBLEDON", "CHELSEA", "WEST HAM", "MAN CITY",
                "SOUTHAMPTON", "LUTON TOWN", "BIRMINGHAM", "CHARLTON ATH", "GRIMSBY TOWN",
                "NEWCASTLE", "OXFORD UTD", "BRISTOL CITY", "WOLVES", "SOUTHEND UTD",
                "SUNDERLAND", "PORTSMOUTH", "BARNSLEY", "LEICESTER C", "BLACKBURN R",
                "TRANMERE ROV", "MILLWALL", "DERBY COUNTY", "WEST BROM", "MIDDLESBRO",
                "SWINDON TOWN", "BOLTON WNDRS", "PETERBOROUGH", "IPSWICH TOWN", "STOKE CITY", "WATFORD",
            ]
            # Build map once
            if not hasattr(self, "_exe_crest_name_to_idx"):
                self._exe_crest_name_to_idx = {n: i for i, n in enumerate(exe_order)}
            m = self._exe_crest_name_to_idx
            # Common normalisations between UI club names and EXE names
            aliases = {
                "MANCHESTER UTD": "MAN UNITED",
                "MAN UTD": "MAN UNITED",
                "MANCHESTER UNITED": "MAN UNITED",
                "QPR": "Q P R",
                "SHEFFIELD WED": "SHEFFIELD W",
                "SHEFFIELD WEDNESDAY": "SHEFFIELD W",
                "SHEFFIELD UTD": "SHEFFIELD U",
                "SHEFFIELD UNITED": "SHEFFIELD U",
                "WOLVERHAMPTON": "WOLVES",
                "WOLVERHAMPTON WANDERERS": "WOLVES",
                "WEST BROMWICH": "WEST BROM",
                "WEST BROMWICH ALBION": "WEST BROM",
                "MIDDLESBROUGH": "MIDDLESBRO",
                "CRYSTAL PALACE": "CRYSTAL PAL",
                "CHARLTON": "CHARLTON ATH",
                "CHARLTON ATHLETIC": "CHARLTON ATH",
                "OLDHAM ATH": "OLDHAM ATHL",
                "OLDHAM ATHLETIC": "OLDHAM ATHL",
                "NOTTINGHAM FOREST": "NOTT FOREST",
                "OXFORD UNITED": "OXFORD UTD",
                "TRANMERE ROVERS": "TRANMERE ROV",
                "BOLTON WANDERERS": "BOLTON WNDRS",
                "PETERBOROUGH UNITED": "PETERBOROUGH",
                "LEICESTER": "LEICESTER C",

                "BIRMINGHAM CITY": "BIRMINGHAM",
                "BIRMINGHAM C": "BIRMINGHAM",
                "WEST BROM A": "WEST BROM",
                "WEST BROM ALBION": "WEST BROM",
                "WEST BROMWICH A": "WEST BROM",
                "BOLTON": "BOLTON WNDRS",
                "BOLTON WANDRS": "BOLTON WNDRS",
                "BOLTON WNDRS": "BOLTON WNDRS",
                "IPSWICH": "IPSWICH TOWN",
                "PETERBOROUGH": "PETERBOROUGH",
                "BOLTON WANDERER": "BOLTON WNDRS",
                "BOLTON WANDR": "BOLTON WNDRS",
            }
            key = aliases.get(name, name)
            if key in m:
                return int(m[key])
            # Fallback: try startswith/contains matching for common truncations
            for ex, idx in m.items():
                if ex == key:
                    return int(idx)
                if ex.startswith(key) or key.startswith(ex) or (key in ex) or (ex in key):
                    return int(idx)
            try:
                self._log_status(f"Crest name not mapped: {club} -> {key}")
            except Exception:
                pass
            return 0
        except Exception:
            return 0


    def _crest_tile_index_for_team_slot(self, team_slot: int) -> int:
        """Return ICONS.CHR crest tile index for a canonical team slot (0..45).

        Patch 3A:
        ICONS.CHR is in TEAM_ID order (EXE/ICONS identity). Team selection is in CLUBS.DAT order.
        We therefore translate: team_slot (clubs_index) -> team_id, then use tile_index = team_id.

        Falls back to the raw slot if TEAM_ID maps are unavailable.
        """
        try:
            s = int(team_slot)
        except Exception:
            return 0
        if s < 0:
            return 0

        # Ensure identity map exists (non-fatal if it fails)
        try:
            if getattr(self, "clubs_index_to_teamid", None) is None:
                self._ensure_clubs_teamid_identity_map()
        except Exception:
            pass

        try:
            m = getattr(self, "clubs_index_to_teamid", None) or {}
            tid = int(m.get(s, s))
        except Exception:
            tid = s

        if tid < 0:
            tid = 0
        if tid > 45:
            tid = 45
        return tid

    def _crest_tile_index_for_current_team(self) -> Optional[int]:
        """Return crest tile index for the currently selected team.

        This MUST be index-based (routing-table safe). Team names are mutable labels and must
        never be used for crest routing.
        """
        try:
            slot = int(self.team_combo.current())
        except Exception:
            slot = -1
        if slot is None or slot < 0:
            return 0
        return self._crest_tile_index_for_team_slot(slot)

    def _extract_crest_pixels(self, tile_index: int, src: bytes) -> bytes:
            rec_stride = 5146
            rec_header = 4
            w, h = 78, 64
            rec_start = tile_index * rec_stride
            pix_start = rec_start + rec_header
            pix_len = w * h
            if pix_start + pix_len > len(src):
                raise ValueError("Crest tile out of range for ICONS.CHR")
            return src[pix_start:pix_start + pix_len]


    def _write_crest_pixels(self, tile_index: int, dst: bytearray, pixels: bytes) -> None:
        """Write 78Ã64 indexed pixels into the given ICONS.CHR buffer at the specified tile index."""
        rec_stride = 5146
        rec_header = 4
        w, h = 78, 64
        rec_start = tile_index * rec_stride
        pix_start = rec_start + rec_header
        pix_len = w * h
        if len(pixels) != pix_len:
            raise ValueError(f"Unexpected crest pixel length: {len(pixels)} (expected {pix_len})")
        if pix_start + pix_len > len(dst):
            raise ValueError("Crest tile out of range for ICONS.CHR")
        dst[pix_start:pix_start + pix_len] = pixels



    def export_team_crest_png(self):
        """Teams tab: Export the current team's crest (AFTER/working) as a paletted PNG (index-preserving)."""
        from tkinter import filedialog, messagebox
        if not PIL_AVAILABLE or Image is None:
            messagebox.showerror("Export crest", "PNG export requires Pillow.\n\nInstall with:\n  pip install pillow")
            return
        tile = self._crest_tile_index_for_current_team()
        if tile is None:
            messagebox.showerror("Export crest", "No crest tile selected for current team.")
            return

        # Prefer team name for filename, fall back to tile index.
        try:
            team_name = str(self.team_var.get() or "").strip().replace(" ", "_")
        except Exception:
            team_name = ""
        tw, th = 78, 64
        initial = f"{team_name}_crest_{int(tile):02d}_{tw}x{th}.png" if team_name else f"crest_{int(tile):02d}_{tw}x{th}.png"

        p = filedialog.asksaveasfilename(
            title="Export crest as PNG",
            defaultextension=".png",
            initialfile=initial,
            filetypes=[("PNG", "*.png")],
        )
        if not p:
            return

        try:
            px = self._extract_crest_pixels(int(tile), bytes(self.icons_bytes))
            img = Image.frombytes("P", (tw, th), px)

            pal64 = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
            if len(pal64) < 64:
                pal64 += [(0, 0, 0)] * (64 - len(pal64))
            pal = pal64[:64] + [(0, 0, 0)] * (256 - 64)
            flat = []
            for r, g, b in pal:
                flat.extend([int(r) & 255, int(g) & 255, int(b) & 255])
            img.putpalette(flat)
            img.save(p, format="PNG")
        except Exception as e:
            messagebox.showerror("Export crest", f"Failed to export PNG:\n{e}")

    def import_team_crest_png(self):
        """Teams tab: Import an indexed (mode 'P') 78Ã64 PNG into the current team's crest tile (in-memory only)."""
        from tkinter import filedialog, messagebox
        if not PIL_AVAILABLE or Image is None:
            messagebox.showerror("Import crest", "PNG import requires Pillow.\n\nInstall with:\n  pip install pillow")
            return
        tile = self._crest_tile_index_for_current_team()
        if tile is None:
            messagebox.showerror("Import crest", "No crest tile selected for current team.")
            return

        p = filedialog.askopenfilename(
            title="Import crest from PNG (indexed)",
            filetypes=[("PNG", "*.png"), ("All files", "*.*")],
        )
        if not p:
            return

        try:
            img = Image.open(p)
            # We require paletted PNG so indices are preserved.
            if img.mode != "P":
                messagebox.showerror("Import crest", "PNG must be indexed (mode 'P').\nExport a crest PNG from the editor to get a correct template.")
                return
            if img.size != (78, 64):
                messagebox.showerror("Import crest", f"PNG must be 78Ã64 pixels.\nGot {img.size[0]}Ã{img.size[1]}.")
                return

            px = bytes(img.tobytes())  # indices
            if len(px) != 78 * 64:
                messagebox.showerror("Import crest", "PNG pixel data size is invalid.")
                return

            # Write into working ICONS buffer only.
            self._write_crest_pixels(int(tile), self.icons_bytes, px)
            self._crest_modified = True
            self._crest_ai_source_present = False  # PNG import is not AI source
            self._crest_png_imported = True
            # If we were not already editing, enter editing so user sees BEFORE/AFTER.
            if not getattr(self, "_crest_editing_active", False):
                self._crest_editing_active = True
                self._update_crest_controls_state()

            # Hide Panel 2 after import; to change import-time settings user must Revert and re-import.
            try:
                if getattr(self, "_ai_import_settings", None) is not None:
                    self._ai_import_settings.grid_remove()
            except Exception:
                pass
            self._ai_panel2_shown = False

            # Refresh previews + badge
            self._update_team_crest_previews()
            self._update_crest_status_badge()
        except Exception as e:
            messagebox.showerror("Import crest", f"Failed to import PNG:\n{e}")

    def _on_ai_import_crest_clicked(self):
        """Teams tab: reveal Panel 2 and import an AI crest into the current team's ICONS.CHR tile (in-memory only)."""
        from tkinter import filedialog, messagebox
        try:
            if not getattr(self, "_crest_editing_active", False):
                return

            if getattr(self, "_ai_panel2_shown", False) is False and getattr(self, "_ai_import_settings", None) is not None:
                self._ai_panel2_shown = True
                try:
                    self._ai_import_settings.grid()
                except Exception:
                    pass

            fp = filedialog.askopenfilename(
                title="Import AI crest image",
                filetypes=[("Image files", "*.png;*.jpg;*.jpeg;*.bmp;*.gif"), ("All files", "*.*")]
            )
            if not fp:
                self._update_crest_controls_state()
                return

            from PIL import Image
            img = Image.open(fp)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA") if "A" in img.getbands() else img.convert("RGB")
            img_rgb = img.convert("RGB")

            # Cache original RGB so we can re-run the pipeline later via "Preview Changes" (future patch).
            self._ai_last_original_rgb = img_rgb.copy()

            # Generate 78Ã64 indexed pixels using current Panel 2 options (master indices enforced).
            tw, th, pixels = self._ai_generate_crest_indices_from_rgb(img_rgb)

            tile = self._crest_tile_index_for_current_team()
            if tile is None:
                raise ValueError("No crest tile selected for current team.")

            # Ensure ICONS buffers exist
            if self.icons_bytes_original is None:
                self._update_team_crest_previews()  # triggers lazy load
            if self.icons_bytes is None:
                self.icons_bytes = bytearray(self.icons_bytes_original or b"")

            # Write into working buffer only
            self._write_crest_pixels(int(tile), self.icons_bytes, pixels)

            self._crest_source_present = True
            self._crest_ai_source_present = True
            self._crest_png_imported = False
            self._crest_modified = True
            # Hide Panel 2 after import; to change import-time settings user must Revert and re-import.
            try:
                if getattr(self, "_ai_import_settings", None) is not None:
                    self._ai_import_settings.grid_remove()
            except Exception:
                pass
            self._ai_panel2_shown = False

            self._update_crest_controls_state()
            self._update_team_crest_previews()
            try:
                if hasattr(self, "root") and self.root is not None:
                    self.root.config(cursor="")
            except Exception:
                pass

        except Exception as e:
            try:
                messagebox.showerror("Import AI crest", f"Failed to import crest image:\n{e}")
            except Exception:
                pass
            self._update_crest_controls_state()

    def _photo_from_indexed(self, pixels: bytes, w: int, h: int, scale: int = 4) -> "tk.PhotoImage":
        base_pal = self._palette256()
        pal = self._with_crest_palette(base_pal) if getattr(self, "crest_palette_on", None) and self.crest_palette_on.get() else base_pal
        if scale and scale != 1:
            w2, h2 = w * scale, h * scale
            scaled = bytearray(w2 * h2)
            for y in range(h):
                row = pixels[y*w:(y+1)*w]
                exp = bytearray()
                for px in row:
                    exp.extend([px]*scale)
                for sy in range(scale):
                    dy = y*scale + sy
                    di = dy*w2
                    scaled[di:di+w2] = exp
            ppm = self._ppm_from_indexed(bytes(scaled), w2, h2, pal)
        else:
            ppm = self._ppm_from_indexed(pixels, w, h, pal)
        return tk.PhotoImage(data=ppm)

    def _crest_auto_revert(self):
        self._crest_editing_active = False
        self._crest_source_present = False
        self._crest_ai_source_present = False
        self._crest_modified = False
        self._crest_ai_panel_open = False
        self._crest_current_tile_index = None
        if getattr(self, "_crest_after_frame", None):
            self._crest_after_frame.grid_remove()
        if getattr(self, "_crest_ai_panel", None):
            self._crest_ai_panel.grid_remove()
        self._update_crest_controls_state()

    def _update_team_crest_previews(self):
        if not getattr(self, "_crest_ui_ready", False):
            return
        # Ensure master palette override is active for crest previews
        try:
            if getattr(self, "crest_palette_64", None) is None or len(getattr(self, "crest_palette_64", [])) < 64:
                self._autoload_master_palette_for_crests()
        except Exception:
            pass
        try:
            self.crest_palette_on.set(True)
        except Exception:
            pass

        tile = self._crest_tile_index_for_current_team()
        self._crest_current_tile_index = tile
        if tile is None:
            return

        # lazy load ICONS if missing
        if self.icons_bytes_original is None:
            base_dir = self.team_path.parent if getattr(self, "team_path", None) else None
            ip = self._find_icons_chr(base_dir)
            if ip:
                self._load_icons_chr(ip)

        if self.icons_bytes_original is None:
            return

        try:
            before_px = self._extract_crest_pixels(tile, self.icons_bytes_original)
            self._crest_before_img = self._photo_from_indexed(before_px, 78, 64, scale=4)
            self._crest_before_canvas.delete("all")
            self._crest_before_canvas.create_image(0, 0, anchor="nw", image=self._crest_before_img)
        except Exception:
            pass

        if self._crest_editing_active and self.icons_bytes is not None:
            try:
                after_px = self._extract_crest_pixels(tile, bytes(self.icons_bytes))
                self._crest_after_img = self._photo_from_indexed(after_px, 78, 64, scale=4)
                self._crest_after_canvas.delete("all")
                self._crest_after_canvas.create_image(0, 0, anchor="nw", image=self._crest_after_img)
            except Exception:
                pass

        self._update_crest_controls_state()

    def _update_crest_controls_state(self):
        if not getattr(self, "_crest_ui_ready", False):
            return
        viewing = not self._crest_editing_active
        # Panel 2 visibility + lock state (AI Import Settings)
        try:
            if getattr(self, "_ai_import_settings", None) is not None:
                if self._crest_editing_active and getattr(self, "_ai_panel2_shown", False):
                    try:
                        self._ai_import_settings.grid()
                    except Exception:
                        pass
                else:
                    try:
                        self._ai_import_settings.grid_remove()
                    except Exception:
                        pass

                # Lock import-time settings once an AI crest has been imported
                locked = bool(getattr(self, "_crest_ai_source_present", False))
                st = "disabled" if locked else "readonly"
                try:
                    self._ai_layout_combo.configure(state=st)
                    self._ai_bg_detect_combo.configure(state=st)
                except Exception:
                    pass
                try:
                    if locked:
                        self._ai_bg_tol.state(["disabled"])
                    else:
                        self._ai_bg_tol.state(["!disabled"])
                except Exception:
                    pass
        except Exception:
            pass

        can_edit = (self._crest_tile_index_for_current_team() is not None)
        try:
            self._btn_edit_crest.configure(state=("normal" if can_edit else "disabled"))
        except Exception:
            pass

        # Update primary crest button label depending on stage
        try:
            if viewing:
                self._btn_edit_crest.configure(text="Edit Crest")
            else:
                self._btn_edit_crest.configure(text=("Apply Changes" if getattr(self, "_crest_modified", False) else "Done"))
        except Exception:
            pass

        # Update crest status badge
        try:
            if getattr(self, "_crest_modified", False):
                self._crest_status_var.set("Modified (Unsaved)")
            elif getattr(self, "_crest_ai_source_present", False):
                self._crest_status_var.set("AI Import")
            else:
                self._crest_status_var.set("Disk")
        except Exception:
            pass

        if viewing:
            # Hide edit-mode tools until the user explicitly enters crest editing
            try:
                if getattr(self, "_crest_btns_edit", None) is not None:
                    self._crest_btns_edit.pack_forget()
            except Exception:
                pass
            try:
                self._crest_after_frame.grid_remove()
            except Exception:
                pass
            # Hide Panel 3 in view mode
            try:
                if getattr(self, "_crest_refine_panel", None) is not None:
                    self._crest_refine_panel.grid_remove()
            except Exception:
                pass
            return

        try:
            self._crest_after_frame.grid()
        except Exception:
            pass

        # Show edit-mode tools
        try:
            if getattr(self, "_crest_btns_edit", None) is not None and not self._crest_btns_edit.winfo_ismapped():
                self._crest_btns_edit.pack(side=tk.LEFT, padx=(8, 0))
        except Exception:
            pass

        # Crest actions in edit mode
        imported_any = bool(getattr(self, "_crest_png_imported", False)) or bool(getattr(self, "_crest_ai_source_present", False))

        # Import buttons become unavailable after *any* import (PNG or AI) until the user clicks Revert Changes.
        try:
            if getattr(self, "_btn_import_png", None) is not None:
                self._btn_import_png.configure(state=("disabled" if imported_any else "normal"))
        except Exception:
            pass
        try:
            if getattr(self, "_btn_import_ai", None) is not None:
                self._btn_import_ai.configure(state=("disabled" if imported_any else "normal"))
        except Exception:
            pass

        # Other actions remain available while editing.
        for btn_name in ["_btn_export_png", "_btn_preview_crest", "_btn_revert_crest"]:
            b = getattr(self, btn_name, None)
            if b is not None:
                try:
                    b.configure(state="normal")
                except Exception:
                    pass


        # Panel 3 (Post-Import Refinement) â visible in edit mode, enabled only after AI import.
        try:
            if getattr(self, "_crest_refine_panel", None) is not None:
                have_indexed = bool(getattr(self, "_crest_ai_source_present", False)) or bool(getattr(self, "_crest_png_imported", False))
                if have_indexed:
                    self._crest_refine_panel.grid()
                else:
                    self._crest_refine_panel.grid_remove()
                st = "normal" if have_indexed else "disabled"
                for w in getattr(self, "_crest_refine_widgets", []):
                    try:
                        w.configure(state=st)
                    except Exception:
                        try:
                            w.state(["!disabled"] if have_indexed else ["disabled"])
                        except Exception:
                            pass
        except Exception:
            pass

        # Preview is only meaningful once we have a cached AI source.
        try:
            have_indexed = bool(getattr(self, "_crest_ai_source_present", False)) or bool(getattr(self, "_crest_png_imported", False))
            can_preview = (bool(getattr(self, "_crest_ai_source_present", False)) and getattr(self, "_ai_last_original_rgb", None) is not None) or bool(getattr(self, "_crest_png_imported", False))
            if getattr(self, "_btn_preview_crest", None) is not None:
                self._btn_preview_crest.configure(state=("normal" if can_preview else "disabled"))
        except Exception:
            pass


    def _update_crest_status_badge(self):
        """Update the small read-only crest status label (Disk / AI Import / Modified)."""
        if not hasattr(self, 'crest_status_var'):
            return
        try:
            if getattr(self, '_crest_modified', False):
                self.crest_status_var.set('Modified (Unsaved)')
            elif getattr(self, '_crest_ai_source_present', False):
                self.crest_status_var.set('AI Import')
            else:
                self.crest_status_var.set('Disk')
        except Exception:
            pass


    def _reset_crest_panel_state(self):
        """Reset Panel 2/3 UI variables to defaults so hidden panels don't 'remember' prior settings."""
        # Panel 2 (AI Import Settings) defaults
        try:
            if hasattr(self, "ai_layout_var") and self.ai_layout_var is not None:
                self.ai_layout_var.set("Auto")
            if hasattr(self, "ai_bg_detect_var") and self.ai_bg_detect_var is not None:
                self.ai_bg_detect_var.set("No Change")
            if hasattr(self, "ai_bg_tol_var") and self.ai_bg_tol_var is not None:
                self.ai_bg_tol_var.set(30)
        except Exception:
            pass

        # Panel 3 (Post-Import Refinement) defaults (Teams-tab vars)
        try:
            if hasattr(self, "_bg_choice") and self._bg_choice is not None:
                self._bg_choice.set("No Change")
            if hasattr(self, "_chk_simplify_var") and self._chk_simplify_var is not None:
                self._chk_simplify_var.set(False)
            if hasattr(self, "_simplify_n") and self._simplify_n is not None:
                self._simplify_n.set("12")
            if hasattr(self, "_chk_speckle_var") and self._chk_speckle_var is not None:
                self._chk_speckle_var.set(False)
            if hasattr(self, "_speckle_strength") and self._speckle_strength is not None:
                self._speckle_strength.set("Low")
        except Exception:
            pass

        # Keep Maps-tab refinement vars aligned too (safe no-ops if absent)
        try:
            if hasattr(self, "ai_simplify_colours_var") and self.ai_simplify_colours_var is not None:
                self.ai_simplify_colours_var.set(False)
            if hasattr(self, "ai_simplify_n_var") and self.ai_simplify_n_var is not None:
                self.ai_simplify_n_var.set(12)
            if hasattr(self, "ai_despeckle_var") and self.ai_despeckle_var is not None:
                self.ai_despeckle_var.set(False)
            if hasattr(self, "ai_despeckle_strength_var") and self.ai_despeckle_strength_var is not None:
                self.ai_despeckle_strength_var.set("Low")
        except Exception:
            pass

    def _enter_crest_edit_mode(self):
        # Reset panel state each session
        self._reset_crest_panel_state()
        self._crest_editing_active = True
        self._crest_source_present = False
        self._crest_ai_source_present = False
        self._crest_modified = False        # Panel 2 (AI Import Settings) is visible/editable as soon as user enters Edit Crest.
        self._ai_panel2_shown = True
        try:
            if getattr(self, "_ai_import_settings", None) is not None:
                self._ai_import_settings.grid()
                # Ensure Panel 2 controls are editable at this stage (import-time settings).
                for w in self._ai_import_settings.winfo_children():
                    try:
                        w.configure(state="normal")
                    except Exception:
                        pass
        except Exception:
            pass

        if self.icons_bytes_original is not None:
            self.icons_bytes = bytearray(self.icons_bytes_original)
        self._update_crest_controls_state()
        self._update_team_crest_previews()

    def _revert_crest_edits(self):
        """Teams tab: Revert crest edits back to the on-disk crest for the current team.

        This is stronger than a simple 'undo preview' â it also clears any staged (Applied)
        crest change for the currently selected team slot.
        """
        # Reset panel state so hidden panels don't retain old settings
        self._reset_crest_panel_state()

        # Determine the crest tile for the currently selected team (index-based routing)
        tile = self._crest_tile_index_for_current_team()
        tsid = None
        try:
            tsid = self._current_team_index()
        except Exception:
            tsid = None

        # Ensure we have an on-disk snapshot for true revert-to-disk semantics
        try:
            if self.icons_bytes_disk is None and self.icons_bytes_original is not None:
                self.icons_bytes_disk = bytes(self.icons_bytes_original)
        except Exception:
            pass

        # If we have both working + effective buffers, restore ONLY this team's tile from disk
        try:
            if tile is not None and self.icons_bytes_disk is not None and self.icons_bytes is not None and self.icons_bytes_original is not None:
                disk_px = self._extract_crest_pixels(tile, self.icons_bytes_disk)
                # Working buffer (edit preview)
                self._write_crest_pixels(tile, self.icons_bytes, disk_px)
                # Effective/current buffer (what the 'Current Team Crest' view shows)
                eff = bytearray(self.icons_bytes_original)
                self._write_crest_pixels(tile, eff, disk_px)
                self.icons_bytes_original = bytes(eff)
        except Exception:
            pass

        # Clear staged marker for this team slot (do not affect other teams' staged crests)
        try:
            if tsid is not None:
                self.pending_crest_slots.discard(int(tsid))
        except Exception:
            pass

        # Recompute dirty state: ICONS differs from disk if any bytes differ or any staged slots exist
        try:
            if self.icons_bytes_disk is not None and self.icons_bytes_original is not None:
                self.icons_dirty = (self.icons_bytes_original != self.icons_bytes_disk) or bool(self.pending_crest_slots)
            else:
                self.icons_dirty = bool(self.pending_crest_slots)
        except Exception:
            self.icons_dirty = bool(self.pending_crest_slots)

        # If nothing is staged anywhere, snap buffers fully back to disk to avoid drift
        try:
            if not self.pending_crest_slots and self.icons_bytes_disk is not None:
                self.icons_bytes_original = bytes(self.icons_bytes_disk)
                if self.icons_bytes is not None:
                    self.icons_bytes = bytearray(self.icons_bytes_disk)
                self.icons_dirty = False
        except Exception:
            pass

        # Reset edit-session flags (stay in edit mode; user can re-import immediately)
        self._crest_source_present = False
        self._crest_ai_source_present = False
        self._crest_modified = False
        self._crest_png_imported = False

        # Panel 2 (AI Import Settings) is visible/editable as soon as user enters Edit Crest.
        self._ai_panel2_shown = True
        try:
            if getattr(self, "_ai_import_settings", None) is not None:
                self._ai_import_settings.grid()
                for w in self._ai_import_settings.winfo_children():
                    try:
                        w.configure(state="normal")
                    except Exception:
                        pass
        except Exception:
            pass

        try:
            if getattr(self, "_crest_refine_panel", None) is not None:
                self._crest_refine_panel.grid_remove()
        except Exception:
            pass

        # Reset cached RGB so Preview Changes cannot operate on stale data
        try:
            self._ai_last_original_rgb = None
        except Exception:
            pass

        self._update_crest_controls_state()
        self._update_team_crest_previews()

    def _on_edit_crest_primary_clicked(self):
        """Primary crest button: enter edit mode, or (in edit mode) save changes + exit / done."""
        if not getattr(self, "_crest_editing_active", False):
            self._enter_crest_edit_mode()
            return

        # In edit mode: if modified, APPLY (stage) changes in memory and exit edit mode.
        if getattr(self, "_crest_modified", False):
            try:
                # Stage: promote the preview buffer to become the current crest snapshot in-session.
                if getattr(self, "icons_bytes", None) is not None:
                    self.icons_bytes_original = bytes(self.icons_bytes)
                    self.icons_dirty = True
                    try:
                        tsid = self._current_team_index()
                        if tsid is not None:
                            self.pending_crest_slots.add(int(tsid))
                    except Exception:
                        pass
                try:
                    self.status_var.set("Crest changes applied (remember to Save).")
                except Exception:
                    pass
            except Exception:
                pass

        # Exit edit mode (keep working buffer as-is; explicit DB save already handled above)
        self._reset_crest_panel_state()
        self._crest_editing_active = False
        self._crest_source_present = False
        self._crest_ai_source_present = False
        self._crest_modified = False
        self._ai_panel2_shown = False
        try:
            self._ai_last_original_rgb = None
        except Exception:
            pass
        try:
            if getattr(self, "_ai_import_settings", None) is not None:
                self._ai_import_settings.grid_remove()
        except Exception:
            pass

        try:
            self._update_crest_controls_state()
            self._update_team_crest_previews()
        except Exception:
            pass

    def _preview_crest_edits(self):
        """Apply crest changes in memory and refresh the Teams-tab AFTER preview.

        - If an AI source is present (cached RGB), we re-run the AI pipeline and then apply Panel 3 refinement.
        - If a PNG crest was imported (indexed), we apply Panel 3 refinement directly to the current indexed crest.
        """
        from tkinter import messagebox
        import threading

        if not getattr(self, "_crest_editing_active", False):
            return

        tile = self._crest_tile_index_for_current_team()
        if tile is None:
            return

        ai_mode = bool(getattr(self, "_crest_ai_source_present", False)) and getattr(self, "_ai_last_original_rgb", None) is not None
        png_mode = bool(getattr(self, "_crest_png_imported", False))

        if not ai_mode and not png_mode:
            return

        # Disable button + show busy cursor
        try:
            if hasattr(self, "_btn_preview_crest"):
                self._btn_preview_crest.configure()
        except Exception:
            pass
        try:
            if hasattr(self, "root") and self.root is not None:
                self.root.config(cursor="watch")
                self.root.update_idletasks()
        except Exception:
            pass

        # Capture Panel 3 options on the UI thread (avoid Tk var access from worker thread)
        try:
            _p3_bg_choice = str(getattr(self, "_bg_choice", None).get()) if getattr(self, "_bg_choice", None) is not None else "No Change"
        except Exception:
            _p3_bg_choice = "No Change"
        try:
            _p3_simplify_on = bool(getattr(self, "_chk_simplify_var", None).get()) if getattr(self, "_chk_simplify_var", None) is not None else False
        except Exception:
            _p3_simplify_on = False
        try:
            _p3_simplify_n = int(getattr(self, "_simplify_n", None).get()) if getattr(self, "_simplify_n", None) is not None else 12
        except Exception:
            _p3_simplify_n = 12
        try:
            _p3_speck_on = bool(getattr(self, "_chk_speckle_var", None).get()) if getattr(self, "_chk_speckle_var", None) is not None else False
        except Exception:
            _p3_speck_on = False
        try:
            _p3_speck_strength = str(getattr(self, "_speckle_strength", None).get()) if getattr(self, "_speckle_strength", None) is not None else "Low"
        except Exception:
            _p3_speck_strength = "Low"

        # Cache tol on UI thread too
        try:
            _tol = int(getattr(self, 'ai_bg_tol_var', None).get()) if getattr(self, 'ai_bg_tol_var', None) is not None else None
        except Exception:
            _tol = None

        def worker():
            try:
                # Ensure we have working ICONS bytes to read/write
                if self.icons_bytes_original is None:
                    self._update_team_crest_previews()
                if self.icons_bytes is None:
                    self.icons_bytes = bytearray(self.icons_bytes_original or b"")

                # Step 1: get base indexed pixels
                if ai_mode:
                    rgb = getattr(self, "_ai_last_original_rgb", None)
                    tw, th, pixels = self._ai_generate_crest_indices_from_rgb(rgb)
                    if not pixels:
                        raise RuntimeError("AI import returned no pixels")
                else:
                    # PNG mode: refine current indexed crest directly
                    pixels = bytearray(self._extract_crest_pixels(int(tile), bytes(self.icons_bytes)))
                    tw, th = 78, 64

                # Step 2: apply post-import refinement (Panel 3)
                try:
                    _tw, _th, refined = self._ai_generate_crest_indices_from_existing_indices(
                        bytes(pixels),
                        bg_choice=_p3_bg_choice,
                        simplify_on=_p3_simplify_on,
                        simplify_n=_p3_simplify_n,
                        despeckle_on=_p3_speck_on,
                        despeckle_strength=_p3_speck_strength,
                        tol_override=_tol
                    )
                    if refined is not None and len(refined) == len(pixels):
                        pixels = refined
                except Exception:
                    pass

                def apply_on_ui_thread():
                    try:
                        self._write_crest_pixels(int(tile), self.icons_bytes, pixels)
                        self._crest_source_present = True
                        self._crest_modified = True
                        # If we came from PNG import, we keep png_mode flag; if AI, keep AI flag.
                        self._update_crest_controls_state()
                        self._update_team_crest_previews()
                    except Exception as e:
                        try:
                            messagebox.showerror("Preview Changes", f"Failed to preview crest changes:\n{e}")
                        except Exception:
                            pass
                    finally:
                        try:
                            if hasattr(self, "root") and self.root is not None:
                                self.root.config(cursor="")
                        except Exception:
                            pass
                        try:
                            # Recompute enable state rather than forcing normal
                            self._update_crest_controls_state()
                        except Exception:
                            pass

                try:
                    if hasattr(self, "root") and self.root is not None:
                        self.root.after(0, apply_on_ui_thread)
                    else:
                        apply_on_ui_thread()
                except Exception:
                    apply_on_ui_thread()

            except Exception as e:
                def show_err():
                    try:
                        messagebox.showerror("Preview Changes", f"Failed to preview crest changes:\n{e}")
                    except Exception:
                        pass
                    finally:
                        try:
                            if hasattr(self, "root") and self.root is not None:
                                self.root.config(cursor="")
                        except Exception:
                            pass
                        try:
                            self._update_crest_controls_state()
                        except Exception:
                            pass
                try:
                    if hasattr(self, "root") and self.root is not None:
                        self.root.after(0, show_err)
                    else:
                        show_err()
                except Exception:
                    show_err()

        threading.Thread(target=worker, daemon=True).start()

    def _save_current_crest_to_icons(self):
        if not self.icons_path or self.icons_bytes is None:
            return
        try:
            self.icons_path.write_bytes(bytes(self.icons_bytes))
            self.icons_bytes_original = bytes(self.icons_bytes)
            self._crest_modified = False
            self.status_var.set("Crest saved to ICONS.CHR")
            self._update_team_crest_previews()
        except Exception as e:
            messagebox.showerror("Save Crest", f"Failed to save ICONS.CHR:\n{e}")

    def _teamtab_preview_cleanup(self):
        if not self._crest_editing_active or self._crest_current_tile_index is None:
            return
        if self.icons_bytes is None:
            return
        tile = self._crest_current_tile_index
        try:
            # Configure for crests preset pipeline
            self.map_preset_kind = "crests78x64"
            self.map_w.set("78"); self.map_h.set("64")
            self.map_record_header.set("4"); self.map_record_stride.set("5146")
            self.map_tileset_mode.set(True)
            self.crest_palette_on.set(True)
            self.map_tile_index.set(str(tile))
            self.map_bytes = bytes(self.icons_bytes)
            # For post-import refinement preview, treat current working bytes as the "original" base.
            self.map_bytes_original = bytes(self.icons_bytes)

            # Map Team-tab options into existing options used by preview_map_changes


            # Map Team-tab Panel 3 options into the variables used by preview_map_changes (Maps pipeline)


            bg_choice_val = getattr(self, "_bg_choice", None).get() if getattr(self, "_bg_choice", None) is not None else "No Change"


            simplify_on_val = bool(getattr(self, "_chk_simplify_var", None).get()) if getattr(self, "_chk_simplify_var", None) is not None else False


            simplify_n_val = str(getattr(self, "_simplify_n", None).get()) if getattr(self, "_simplify_n", None) is not None else "12"


            despeckle_on_val = bool(getattr(self, "_chk_speckle_var", None).get()) if getattr(self, "_chk_speckle_var", None) is not None else False


            despeckle_strength_val = getattr(self, "_speckle_strength", None).get() if getattr(self, "_speckle_strength", None) is not None else "Low"



            # Background override


            if hasattr(self, "ai_bg_choice") and getattr(self, "ai_bg_choice", None) is not None:


                try:


                    self.ai_bg_choice.set(bg_choice_val)


                except Exception:


                    pass



            # Simplify (support both legacy vars and current Maps vars)


            if hasattr(self, "ai_simplify_colours_var") and getattr(self, "ai_simplify_colours_var", None) is not None:


                try:


                    self.ai_simplify_colours_var.set(bool(simplify_on_val))


                except Exception:


                    pass


            if hasattr(self, "ai_simplify_n_var") and getattr(self, "ai_simplify_n_var", None) is not None:


                try:


                    self.ai_simplify_n_var.set(str(simplify_n_val))


                except Exception:


                    pass


            # Older/alternate names (keep for compatibility)


            if hasattr(self, "ai_simplify_on") and getattr(self, "ai_simplify_on", None) is not None:


                try:


                    self.ai_simplify_on.set(bool(simplify_on_val))


                except Exception:


                    pass


            if hasattr(self, "ai_simplify_n") and getattr(self, "ai_simplify_n", None) is not None:


                try:


                    self.ai_simplify_n.set(str(simplify_n_val))


                except Exception:


                    pass



            # Despeckle (support both legacy vars and current Maps vars)


            if hasattr(self, "ai_despeckle_var") and getattr(self, "ai_despeckle_var", None) is not None:


                try:


                    self.ai_despeckle_var.set(bool(despeckle_on_val))


                except Exception:


                    pass


            if hasattr(self, "ai_despeckle_strength_var") and getattr(self, "ai_despeckle_strength_var", None) is not None:


                try:


                    self.ai_despeckle_strength_var.set(str(despeckle_strength_val))


                except Exception:


                    pass


            # Older/alternate names (keep for compatibility)


            if hasattr(self, "ai_despeckle_on") and getattr(self, "ai_despeckle_on", None) is not None:


                try:


                    self.ai_despeckle_on.set(bool(despeckle_on_val))


                except Exception:


                    pass


            if hasattr(self, "ai_despeckle_strength") and getattr(self, "ai_despeckle_strength", None) is not None:


                try:


                    self.ai_despeckle_strength.set(str(despeckle_strength_val))


                except Exception:


                    pass

            self.preview_map_changes()  # updates self.map_bytes

            if self.map_bytes:
                self.icons_bytes = bytearray(self.map_bytes)
                self._crest_source_present = True
                self._crest_modified = True
                self._update_team_crest_previews()
        except Exception as e:
            messagebox.showerror("Preview Changes", f"Failed to preview crest changes:\n{e}")
    def _update_db_indicator(self):
        """Update the read-only UI indicator showing which database is active."""
        try:
            src = getattr(self, 'db_source', 'none')
            if src == 'base':
                label = 'Base Game'
            elif src.startswith('slot:'):
                label = f"Save Slot {src.split(':',1)[1]}"
            else:
                label = 'Manual File'
            if hasattr(self, 'db_indicator_var'):
                self.db_indicator_var.set(label)
        except Exception:
            pass

    def _log_status(self, msg: str):
        """Update status bar (if visible) and print to console for debugging."""
        try:
            self.status_var.set(msg)
            self._update_db_indicator()
        except Exception:
            pass
        try:
            print(msg)
        except Exception:
            pass


    def _enter_manual_mode_clear_db(self, reason: str = ""):
        """Manual file loads take precedence: exit DB mode and clear autoload buffers."""
        try:
            self.db_mode = False
            self.db_source = "none"
            self._update_db_indicator()
            self.db_team1_path = self.db_team2_path = None
            self.db_team1_data = self.db_team2_data = None
            self.db_player1_path = self.db_player2_path = None
            self.db_player1_data = self.db_player2_data = None
            if reason:
                self._log_status("Manual mode: " + reason)
            else:
                self._log_status("Manual mode: autoload buffers cleared")
        except Exception:
            pass

    def _build_unified_team_list_from_all_clubs(self) -> List[str]:
        """Build the team dropdown list in **CLUBS.DAT record order** (canonical routing order).

        Important: this list must be stable by index. Team names are treated as *labels* (mutable),
        and must never be used to infer identity or routing.
        """
        try:
            if not getattr(self, "clubs_path", None):
                return []
            all_clubs = read_clubs_dat(Path(self.clubs_path))
            # Keep canonical 46-team set in file order (0..45). Arsenal quirk already fixed in read_clubs_dat().
            out: List[str] = []
            for (name, _rep, idx) in all_clubs:
                if 0 <= idx <= 45:
                    out.append(name)
            return out
        except Exception:
            return []


    # ---------------------------------------------------------------------
    # TEAM_ID routing helpers (Patch 1: build maps only; do not use yet)
    # ---------------------------------------------------------------------

    def _get_team_buffers_for_teamid_maps(self):
        """
        Return (team1_bytes, team2_bytes) for whichever mode is active.

        CRITICAL:
        - In slot DB mode, maps MUST be built from the slot TEAM buffers (TEAM1S/TEAM2S etc),
          otherwise promotion/relegation breaks identity resolution.
        """
        try:
            if hasattr(self, "_team_buffers"):
                t1, t2 = self._team_buffers()
                return t1, t2
        except Exception:
            pass

        # Fallbacks if something is very early/partial:
        t1 = getattr(self, "db_team1_data", None) if getattr(self, "db_mode", False) else None
        t2 = getattr(self, "db_team2_data", None) if getattr(self, "db_mode", False) else None
        if t1 is not None or t2 is not None:
            return t1, t2

        t1 = getattr(self, "team1_data", None)
        t2 = getattr(self, "team2_data", None)
        return t1, t2



    def _get_base_team_buffers_clubs_order(self):
        """Return (TEAM1, TEAM2) bytes from *base* (unsuffixed) files if available.

        This is used to build the stable clubs_index -> team_id identity map, because save-slot
        TEAM*.DAT buffers may be repacked by promotion/relegation and are not in CLUBS.DAT order.
        """
        try:
            base = Path.cwd()
            p1 = base / "TEAM1.DAT"
            p2 = base / "TEAM2.DAT"
            t1 = p1.read_bytes() if p1.exists() else None
            t2 = p2.read_bytes() if p2.exists() else None
            # Validate sizing (must be exact multiples of TEAM_REC_SIZE)
            if t1 is not None and (len(t1) % TEAM_REC_SIZE) != 0:
                t1 = None
            if t2 is not None and (len(t2) % TEAM_REC_SIZE) != 0:
                t2 = None
            if t1 is None and t2 is None:
                return None, None
            return bytearray(t1) if t1 is not None else None, bytearray(t2) if t2 is not None else None
        except Exception:
            return None, None


    def _read_teamid_from_record(self, rec: bytes):
        """Return int TeamID from a 0x200 TEAM record, or None if unavailable."""
        try:
            if rec is None or len(rec) <= TEAM_OFF_TEAMID:
                return None
            tid = int(rec[TEAM_OFF_TEAMID])
            return tid
        except Exception:
            return None

    def _ensure_clubs_teamid_identity_map(self):
        """
        Build clubs_index -> team_id identity map.

        Rule:
        - Base DB mode: identity can be built from base TEAM1/TEAM2 (unsuffixed), because they are in CLUBS order.
        - Slot DB mode: NEVER use base TEAM1/TEAM2 for identity. Slot TEAM buffers are repacked by promo/releg,
          so identity must be built from the currently loaded slot TEAM buffers.
        """
        # --- choose buffers correctly ---
        try:
            src = str(getattr(self, "db_source", "") or "")
        except Exception:
            src = ""

        if src.lower().startswith("slot:"):
            # Slot mode: build identity from slot buffers ONLY
            t1, t2 = self._get_team_buffers_for_teamid_maps()
        else:
            # Base/manual: prefer base TEAM files in CLUBS order when available
            t1, t2 = self._get_base_team_buffers_clubs_order()
            if t1 is None and t2 is None:
                t1, t2 = self._get_team_buffers_for_teamid_maps()

        # --- now build the map (original behaviour preserved) ---
        self.clubs_index_to_teamid = {}

        try:
            rec_size = TEAM_REC_SIZE if "TEAM_REC_SIZE" in globals() else 0x200
            # TEAM1 slots 0..21
            if isinstance(t1, (bytes, bytearray)):
                for slot in range(22):
                    off = slot * rec_size
                    if off + rec_size <= len(t1):
                        tid = self._read_teamid_from_record(bytes(t1[off:off + rec_size]))
                        if tid is not None:
                            self.clubs_index_to_teamid[int(slot)] = int(tid)

            # TEAM2 slots 22..45
            if isinstance(t2, (bytes, bytearray)):
                for j in range(24):
                    off = j * rec_size
                    if off + rec_size <= len(t2):
                        tid = self._read_teamid_from_record(bytes(t2[off:off + rec_size]))
                        if tid is not None:
                            self.clubs_index_to_teamid[int(22 + j)] = int(tid)
        except Exception:
            # On failure leave map partially filled; callers already handle missing keys.
            pass


    def _rebuild_teamid_to_rosterloc(self):
        """
        Scan the currently loaded TEAM buffers and build:
          teamid_to_rosterloc[tid] = ("team1", slot) or ("team2", slot)
        Patch 1 builds only; Patch 2 uses it for routing.
        """
        t1, t2 = self._get_team_buffers_for_teamid_maps()
        if t1 is None and t2 is None:
            self.teamid_to_rosterloc = None
            return

        out = {}
        warnings = []

        def scan(buf, key: str):
            if buf is None:
                return
            n = len(buf) // TEAM_REC_SIZE
            for slot in range(n):
                rec = bytes(buf[slot * TEAM_REC_SIZE:(slot + 1) * TEAM_REC_SIZE])
                tid = self._read_teamid_from_record(rec)
                if tid is None:
                    continue
                if tid in out:
                    warnings.append(f"Duplicate TeamID {tid} seen again in {key} slot {slot}")
                    continue
                out[tid] = (key, slot)

        scan(t1, "team1")
        scan(t2, "team2")

        # Validate
        if len(out) != 46:
            warnings.append(f"teamid_to_rosterloc built {len(out)}/46 entries")
        bad = [tid for tid in out.keys() if tid < 0 or tid > 45]
        if bad:
            warnings.append(f"TeamID out of range in rosterloc: {sorted(set(bad))}")

        self.teamid_to_rosterloc = out

        try:
            for w in warnings[:8]:
                self._log_status(f"[TEAM_ID LOC] {w}")
        except Exception:
            pass

    def _ensure_teamid_maps_ready(self) -> bool:
        """Ensure TeamID maps are built and look sane.

        Returns True if maps appear complete enough for routing, else False.
        Identity map (clubs_index->team_id) must be built from *base* TEAM1/TEAM2.
        Roster location map (team_id->(team1/team2,slot)) is built from the currently loaded TEAM buffers.
        """
        try:
            self._ensure_clubs_teamid_identity_map()
            self._rebuild_teamid_to_rosterloc()
            m = getattr(self, "clubs_index_to_teamid", None)
            locm = getattr(self, "teamid_to_rosterloc", None)
            if not isinstance(m, dict) or len(m) < 46:
                return False
            if not isinstance(locm, dict) or len(locm) < 46:
                return False
            return True
        except Exception:
            return False

    def _resolve_league_slot_name(self, file_key: str, idx: int) -> str:
        """
        Resolve a league fixture team byte to club name (promo/releg safe).

        TM94 encoding:
        - FIXT1 uses 0..21
        - FIXT2 uses 22..45

        So for team2 we subtract 22 to get TEAM2 roster slot.
        """
        try:
            ii = int(idx)
        except Exception:
            return f"Team {idx}"

        try:
            rec_size = TEAM_REC_SIZE if "TEAM_REC_SIZE" in globals() else 0x200
            t1, t2 = self._team_buffers()

            if str(file_key) == "team1":
                slot = ii
                buf = t1
            else:
                slot = ii - 22
                buf = t2

            if slot < 0:
                return f"Team {ii}"

            if not isinstance(buf, (bytes, bytearray)):
                return f"Team {ii}"

            off = slot * rec_size + 0x99
            if off >= len(buf):
                return f"Team {ii}"

            tid = int(buf[off])
            nm = self._sr__teamid_to_clubname(tid) if hasattr(self, "_sr__teamid_to_clubname") else ""
            nm = str(nm or "").strip()
            return nm if nm else f"TeamID {tid}"
        except Exception:
            return f"Team {ii}"


    
    def _resolve_team_context_from_slot(self, clubs_index: int):
        """Resolve selected dropdown slot (CLUBS order) into stable identity + current roster location.

        Returns: (team_id, file_key, roster_slot) where file_key is "team1" or "team2".
        Uses:
          - clubs_index_to_teamid built from BASE TEAM1/TEAM2 (CLUBS order)
          - teamid_to_rosterloc built from CURRENT loaded TEAM buffers (save/base as loaded)

        Returns (None, None, None) on failure.
        """
        if not self._ensure_teamid_maps_ready():
            return None

        try:
            if clubs_index is None:
                return None, None, None
            if not isinstance(getattr(self, "clubs_index_to_teamid", None), dict) or len(self.clubs_index_to_teamid) < 46:
                self._ensure_clubs_teamid_identity_map()
            if not isinstance(getattr(self, "teamid_to_rosterloc", None), dict) or len(self.teamid_to_rosterloc) < 46:
                self._rebuild_teamid_to_rosterloc()

            m = getattr(self, "clubs_index_to_teamid", None)
            locm = getattr(self, "teamid_to_rosterloc", None)
            if not isinstance(m, dict) or not isinstance(locm, dict):
                return None, None, None

            team_id = m.get(int(clubs_index))
            if team_id is None:
                return None, None, None

            loc = locm.get(int(team_id))
            if not loc:
                return int(team_id), None, None

            file_key, roster_slot = loc
            return int(team_id), str(file_key), int(roster_slot)
        except Exception:
            return None, None, None

    def _db_switch_active_for_team(self, club: str = "", clubs_index: Optional[int] = None):
        """DB mode: route TEAM/PLAYER by stable TEAM_ID (TEAM rec[0x99]) -> roster location (TEAM1/TEAM2 + local slot).
        try:
            if self.tabs.select() == str(self.tab_fixtures):
                self._fixtures_refresh_view()
        except Exception:
            pass


        Falls back to legacy name-based league routing if TEAM_ID maps are unavailable/incomplete.
        """
        try:
            if not getattr(self, "db_mode", False):
                return

            # Determine dropdown slot (global 0..45)
            if clubs_index is None:
                try:
                    clubs_index = self._current_team_index()
                except Exception:
                    clubs_index = None

            # If we can't determine slot, fallback to legacy logic.
            if clubs_index is None:
                raise ValueError("No clubs_index")

            # Build/refresh TEAM_ID maps (Patch 1 builders)
            try:
                self._ensure_clubs_teamid_identity_map()
                self._rebuild_teamid_to_rosterloc()
            except Exception:
                pass

            m = getattr(self, "clubs_index_to_teamid", None)
            locm = getattr(self, "teamid_to_rosterloc", None)

            # Require full maps for safe routing
            if not isinstance(m, dict) or len(m) < 46:
                raise ValueError("clubs_index_to_teamid incomplete")
            if not isinstance(locm, dict) or len(locm) < 46:
                raise ValueError("teamid_to_rosterloc incomplete")

            team_id = m.get(int(clubs_index))
            if team_id is None:
                raise ValueError(f"No TeamID for clubs_index {clubs_index}")

            loc = locm.get(int(team_id))
            if not loc:
                raise ValueError(f"No roster loc for TeamID {team_id}")

            file_key, slot = loc  # ("team1"|"team2", local_slot)

            # Switch active TEAM/PLAYER buffers based on where the team currently lives.
            if file_key == "team1":
                if self.db_team1_data is not None:
                    self.team_data = self.db_team1_data
                    self.team_path = self.db_team1_path
                    self.team_league_name = "Premier League"
                if self.db_player1_data is not None:
                    self.data = self.db_player1_data
                    self.player_path = self.db_player1_path
                    self.league_name = "Premier League"
            elif file_key == "team2":
                if self.db_team2_data is not None:
                    self.team_data = self.db_team2_data
                    self.team_path = self.db_team2_path
                    self.team_league_name = "1st Division"
                if self.db_player2_data is not None:
                    self.data = self.db_player2_data
                    self.player_path = self.db_player2_path
                    self.league_name = "1st Division"
            else:
                raise ValueError(f"Unknown file_key {file_key}")

            # Ensure we have a canonical club label for UI + offsets
            if not club:
                try:
                    club = self._canonical_club_name_for_team_slot(int(clubs_index))
                except Exception:
                    club = ""

            # Critical: PLAYER routing must be by *local roster slot* (not by name/league list).
            if club:
                self.club_to_offset = {club: int(slot) * SQUAD_BYTES}
            else:
                self.club_to_offset = {}

            # Optional debug line (helps confirm live routing)
            try:
                if getattr(self, "debug_teamid_routing", False):
                    self._log_status(f"[TEAM_ID ROUTE] clubs_index={clubs_index} team_id={team_id} -> {file_key} slot={slot}")
            except Exception:
                pass
            # --- Active buffers (Patch 4b1) ---
            try:
                self.buf_fixt1   = bytes(self.db_fixt1_data)   if getattr(self, "db_fixt1_data", None)   else None
                self.buf_fixt2   = bytes(self.db_fixt2_data)   if getattr(self, "db_fixt2_data", None)   else None
                self.buf_fix_eur = bytes(self.db_fix_eur_data) if getattr(self, "db_fix_eur_data", None) else None
                self.buf_misc    = bytes(self.db_misc_data)    if getattr(self, "db_misc_data", None)    else None
            except Exception:
                self.buf_fixt1 = None
                self.buf_fixt2 = None
                self.buf_fix_eur = None
                self.buf_misc = None
            return

        except Exception:
            # --- Legacy fallback (previous behaviour) ---
            try:
                if not getattr(self, "db_mode", False):
                    return
                pl = playable_clubs_for_league(self.all_clubs, "Premier League")
                d1 = playable_clubs_for_league(self.all_clubs, "1st Division")
                pl_names = {n for (n, rep, idx) in pl}
                d1_names = {n for (n, rep, idx) in d1}

                if club in pl_names:
                    if self.db_team1_data is not None:
                        self.team_data = self.db_team1_data
                        self.team_path = self.db_team1_path
                        self.team_league_name = "Premier League"
                    if self.db_player1_data is not None:
                        self.data = self.db_player1_data
                        self.player_path = self.db_player1_path
                        self.league_name = "Premier League"
                        self.playable_clubs = pl
                        self.squad_first_idx = PL_FIRST_IDX
                        self.squad_last_idx = PL_LAST_IDX
                        self.club_to_offset = {name: i * SQUAD_BYTES for i, (name, rep, idx) in enumerate(self.playable_clubs)}

                elif club in d1_names:
                    if self.db_team2_data is not None:
                        self.team_data = self.db_team2_data
                        self.team_path = self.db_team2_path
                        self.team_league_name = "1st Division"
                    if self.db_player2_data is not None:
                        self.data = self.db_player2_data
                        self.player_path = self.db_player2_path
                        self.league_name = "1st Division"
                        self.playable_clubs = d1
                        self.squad_first_idx = DIV1_FIRST_IDX
                        self.squad_last_idx = DIV1_LAST_IDX
                        self.club_to_offset = {name: i * SQUAD_BYTES for i, (name, rep, idx) in enumerate(self.playable_clubs)}
            except Exception:
                pass
               
        
       
                
    def _find_existing_case_insensitive(self, base: Path, names: List[str]) -> Optional[Path]:
        """Return first existing file in base matching any name (case-insensitive)."""
        try:
            existing = {p.name.upper(): p for p in base.iterdir() if p.is_file()}
            for n in names:
                p = existing.get(str(n).upper())
                if p is not None:
                    return p
        except Exception:
            pass
        return None

    def _reload_db_mode_from_cwd(self):
        """Re-enter DB mode by reloading TEAM1/2 + PLAYER1/2 + ICONS + palette from the working directory."""
        try:
            # Force a fresh reload of ICONS.CHR and MasterPalette.json when the user explicitly
            # chooses "Load Base Game (DATA folder)".
            try:
                self.icons_path = None
                self.icons_bytes_original = None
                self.icons_bytes = None
            except Exception:
                pass
            # Note: palette reload is already triggered inside _autoload_startup_files() via
            # _autoload_master_palette_for_crests(). We do not clear crest_palette_64 here;
            # if MasterPalette.json is missing we keep the currently loaded palette.

            # Reuse the same loader used at startup
            self._autoload_startup_files()
            try:
                self._log_status("DB mode: reloaded game database from folder")
            except Exception:
                pass
        except Exception as e:
            try:
                self._log_status(f"DB mode reload failed: {e}")
            except Exception:
                pass

    def _extract_save_slot_letter(self, p: Path) -> Optional[str]:
        """Return save slot letter S/T/U/V if filename ends with it before .DAT (case-insensitive)."""
        try:
            m = re.search(r"([STUV])(?=\.DAT$)", p.name.upper())
            return m.group(1) if m else None
        except Exception as e:
            TeamNameConfig.last_error = str(e)
            return None

    def _manager_slot_filename(self, slot: str) -> str:
        """Return the manager file name for a save slot. Slot S uses MANAGERS.DAT."""
        s = (slot or "").upper().strip()[:1]
        if s == "S":
            return "MANAGERS.DAT"
        return f"MANAGER{s}.DAT"

    def _autoswitch_saved_slot_from_path(self, p: Path):
        """If user manually opens a slotted file (â¦S/T/U/V.DAT), load the matching saved-slot files."""
        slot = self._extract_save_slot_letter(Path(p))
        if not slot:
            return
        base = Path(p).resolve().parent
        self._log_status(f"Auto-switching save slot {slot}â¦")

        def find_one(name: str) -> Optional[Path]:
            return self._find_existing_case_insensitive(base, [name])

        # TEAM1/TEAM2
        try:
            t1 = find_one(f"TEAM1{slot}.DAT")
            if t1 is not None:
                raw = Path(t1).read_bytes()
                if len(raw) % TEAM_REC_SIZE == 0:
                    self.db_team1_path = Path(t1); self.db_team1_data = bytearray(raw)
        except Exception:
            pass
        try:
            t2 = find_one(f"TEAM2{slot}.DAT")
            if t2 is not None:
                raw = Path(t2).read_bytes()
                if len(raw) % TEAM_REC_SIZE == 0:
                    self.db_team2_path = Path(t2); self.db_team2_data = bytearray(raw)
        except Exception:
            pass

        # PLAYER1/PLAYER2
        try:
            p1 = find_one(f"PLAYER1{slot}.DAT")
            if p1 is not None:
                raw = Path(p1).read_bytes()
                if len(raw) % REC_SIZE == 0:
                    self.db_player1_path = Path(p1); self.db_player1_data = bytearray(raw)
        except Exception:
            pass
        try:
            p2 = find_one(f"PLAYER2{slot}.DAT")
            if p2 is not None:
                raw = Path(p2).read_bytes()
                if len(raw) % REC_SIZE == 0:
                    self.db_player2_path = Path(p2); self.db_player2_data = bytearray(raw)
        except Exception:
            pass

        # MANAGERS
        try:
            mng = find_one(self._manager_slot_filename(slot)) or find_one("MANAGER.DAT")
            if mng is not None:
                self._load_managers_file_from_path(Path(mng))
        except Exception:
            pass

        have_any = any([self.db_team1_data, self.db_team2_data, self.db_player1_data, self.db_player2_data])
        if have_any:
            self.db_mode = True
            self.db_source = f"slot:{slot}"
            self._update_db_indicator()
            try:
                teams = self._db_master_team_list()
                self.team_combo["values"] = teams
            except Exception:
                pass
            club = self.team_var.get() if hasattr(self, 'team_var') else ""
            if not club:
                try:
                    self.team_var.set(self._db_master_team_list()[0])
                except Exception:
                    pass
                club = self.team_var.get()
            self.current_club = club
            self._db_switch_active_for_team(club)
            try:
                self.on_select_team()
            except Exception:
                pass
            self._log_status(f"DB mode: save slot {slot} loaded")
        else:
            self._log_status(f"Save slot {slot}: no companion files found")

    def _open_icons_chr_safe(self):
        try:
            self.open_icons_chr()
        except Exception:
            try:
                self._log_status("Open ICONS.CHR: not available")
            except Exception:
                pass

    def _load_slot_database(self, slot: str):
        """Load TEAM/PLAYER/MANAGER buffers for a save slot (S/T/U/V) from the current folder."""
        slot = (slot or "").upper().strip()
        if slot not in {"S","T","U","V"}:
            return
        base = Path.cwd()
        # Load into DB buffers for this slot
        self.db_team1_path = self.db_team2_path = None
        self.db_team1_data = self.db_team2_data = None
        self.db_player1_path = self.db_player2_path = None
        self.db_player1_data = self.db_player2_data = None
        # Fixtures / cups / misc DB buffers
        self.db_fixt1_path = self.db_fixt2_path = None
        self.db_fixt1_data = self.db_fixt2_data = None
        self.db_fix_eur_path = None
        self.db_fix_eur_data = None
        self.db_misc_path = None
        self.db_misc_data = None
        self._log_status(f"Loading save slot {slot}â¦")

        def load_team(path: Path) -> Optional[bytearray]:
            raw = path.read_bytes()
            return bytearray(raw) if (len(raw) % TEAM_REC_SIZE == 0) else None

        def load_player(path: Path) -> Optional[bytearray]:
            raw = path.read_bytes()
            return bytearray(raw) if (len(raw) % REC_SIZE == 0) else None


        def load_any(path: Path) -> Optional[bytearray]:
            raw = path.read_bytes()
            return bytearray(raw) if len(raw) > 0 else None


        
        # FIXT1 / FIXT2 (league fixtures) with slot override + base fallback
        try:
            p = self._find_existing_case_insensitive(base, [f"FIXT1{slot}.DAT"])
            if p is None:
                p = self._find_existing_case_insensitive(base, ["FIXT1.DAT"])
            if p:
                self.db_fixt1_path = Path(p)
                self.db_fixt1_data = load_any(Path(p))
                try:
                    self._log_status(f"[SLOT FIXT] FIXT1 -> {self.db_fixt1_path.name} ({len(self.db_fixt1_data) if self.db_fixt1_data else 0} bytes)")
                except Exception:
                    pass
        except Exception:
            pass

        try:
            p = self._find_existing_case_insensitive(base, [f"FIXT2{slot}.DAT"])
            if p is None:
                p = self._find_existing_case_insensitive(base, ["FIXT2.DAT"])
            if p:
                self.db_fixt2_path = Path(p)
                self.db_fixt2_data = load_any(Path(p))
                try:
                    self._log_status(f"[SLOT FIXT] FIXT2 -> {self.db_fixt2_path.name} ({len(self.db_fixt2_data) if self.db_fixt2_data else 0} bytes)")
                except Exception:
                    pass
        except Exception:
            pass

# FIX_EUR (cups) with slot override + base fallback
        try:
            p = self._find_existing_case_insensitive(base, [f"FIX_EUR{slot}.DAT"])
            if p is None:
                p = self._find_existing_case_insensitive(base, ["FIX_EUR.DAT"])
            if p:
                self.db_fix_eur_path = Path(p)
                self.db_fix_eur_data = load_any(Path(p))
        except Exception:
            pass

        # MISC (competition state) with slot override + base fallback
        try:
            p = (
                self._find_existing_case_insensitive(base, [f"MISC_{slot}.DAT"])
                or self._find_existing_case_insensitive(base, [f"MISC{slot}.DAT"])
                or self._find_existing_case_insensitive(base, ["MISC.DAT"])
            )
            if p:
                self.db_misc_path = Path(p)
                self.db_misc_data = load_any(Path(p))
        except Exception:
            pass


        # Patch 5d0: capture pristine league fixture baselines for seed replay (slot load)
        try:
            self._league_fixt1_base = bytes(self.db_fixt1_data) if getattr(self,'db_fixt1_data',None) else None
            self._league_fixt2_base = bytes(self.db_fixt2_data) if getattr(self,'db_fixt2_data',None) else None
        except Exception:
            self._league_fixt1_base = None
            self._league_fixt2_base = None

        try:
            p = self._find_existing_case_insensitive(base, [f"TEAM1{slot}.DAT"])
            if p: self.db_team1_path = Path(p); self.db_team1_data = load_team(Path(p))
        except Exception: pass
        try:
            p = self._find_existing_case_insensitive(base, [f"TEAM2{slot}.DAT"])
            if p: self.db_team2_path = Path(p); self.db_team2_data = load_team(Path(p))
        except Exception: pass
        try:
            p = self._find_existing_case_insensitive(base, [f"PLAYER1{slot}.DAT"])
            if p: self.db_player1_path = Path(p); self.db_player1_data = load_player(Path(p))
        except Exception: pass
        try:
            p = self._find_existing_case_insensitive(base, [f"PLAYER2{slot}.DAT"])
            if p: self.db_player2_path = Path(p); self.db_player2_data = load_player(Path(p))
        except Exception: pass

        # Manager{slot}.dat, else fallback to base Manager.dat
        try:
            mp = self._find_existing_case_insensitive(base, [self._manager_slot_filename(slot)])
            if mp is None: mp = self._find_existing_case_insensitive(base, ["MANAGER.DAT"])
            if mp is not None: self._load_managers_file_from_path(Path(mp))
        except Exception:
            pass

        have_any = any([self.db_team1_data, self.db_team2_data, self.db_player1_data, self.db_player2_data])
        if not have_any:
            self.db_mode = False; self.db_source = "none"
            self._log_status(f"Save slot {slot}: required files not found")
            return

        # Patch 6a: capture pristine baselines (fixt/fix_eur/misc)
        try:
            self._fixtures_capture_baselines_if_missing()
        except Exception:
            pass

        self.db_mode = True
        self.db_source = f"slot:{slot}"
        try: self.team_combo["values"] = self._db_master_team_list()
        except Exception: pass
        if not self.team_var.get():
            try: self.team_var.set(self._db_master_team_list()[0])
            except Exception: pass
        self.current_club = self.team_var.get()
        self._db_switch_active_for_team(self.current_club)
        try: self.on_select_team()
        except Exception: pass
        self._log_status(f"DB mode: save slot {slot} loaded")

    def _save_current_database(self):
        """Commit TEAM/PLAYER/MANAGER (and ICONS if loaded) for the active DB (base or slot)."""
        src = getattr(self, "db_source", "none")
        if src == "none":
            try:
                messagebox.showinfo("Save", "You are in manual file mode. Use the Advanced open/save workflow (or load a slot).")
            except Exception:
                pass
            return
        base = Path.cwd()
        slot = src.split(":",1)[1].upper() if src.startswith("slot:") else None
        def target(stem: str) -> Path:
            return (base / f"{stem}{slot}.DAT") if slot in {"S","T","U","V"} else (base / f"{stem}.DAT")
        try:
            backups = {}
            commit_epoch = time.time()
            def _touch(p: Path):
                try:
                    os.utime(str(p), (commit_epoch, commit_epoch))
                except Exception:
                    pass

            # 1) Commit any staged Team Name writes (EXE lists / CLUBS.DAT)
            for team_slot_id, plan in getattr(self, 'pending_teamname_plans', {}).items():
                for fp_s, off, b, sl in plan:
                    fp = Path(fp_s)
                    self._backup_once(fp, backups)
                    with open(fp, 'r+b') as f:
                        f.seek(int(off))
                        f.write(b)
                    # Verify
                    got = fp.read_bytes()[int(off):int(off)+int(sl)]
                    if got != b[:int(sl)]:
                        raise IOError(f'TeamName verify failed for {fp.name} at 0x{int(off):X}')
                    _touch(fp)

            # 2) Backup + write DB buffers (TEAM/PLAYER/MANAGER)
            if self.db_team1_data is not None:
                out = target('TEAM1'); self._backup_once(out, backups); out.write_bytes(bytes(self.db_team1_data)); _touch(out)
            if self.db_team2_data is not None:
                out = target('TEAM2'); self._backup_once(out, backups); out.write_bytes(bytes(self.db_team2_data)); _touch(out)
            if self.db_player1_data is not None:
                out = target('PLAYER1'); self._backup_once(out, backups); out.write_bytes(bytes(self.db_player1_data)); _touch(out)
            if self.db_player2_data is not None:
                out = target('PLAYER2'); self._backup_once(out, backups); out.write_bytes(bytes(self.db_player2_data)); _touch(out)
            if getattr(self, 'managers_data', None) is not None:
                out = target('MANAGER'); self._backup_once(out, backups); out.write_bytes(bytes(self.managers_data)); _touch(out)

            # 2a) Commit Fixtures/Cup state buffers (Fixtures tab randomiser) on Save Commit
            # These are loaded into DB buffers on startup/slot load and MUST be written back here.
            if getattr(self, 'db_fixt1_data', None) is not None:
                out = (base / f'FIXT1{slot}.DAT') if slot in {'S','T','U','V'} else (base / 'FIXT1.DAT')
                self._backup_once(out, backups); out.write_bytes(bytes(self.db_fixt1_data)); _touch(out)
            if getattr(self, 'db_fixt2_data', None) is not None:
                out = (base / f'FIXT2{slot}.DAT') if slot in {'S','T','U','V'} else (base / 'FIXT2.DAT')
                self._backup_once(out, backups); out.write_bytes(bytes(self.db_fixt2_data)); _touch(out)
            if getattr(self, 'db_fix_eur_data', None) is not None:
                out = (base / f'FIX_EUR{slot}.DAT') if slot in {'S','T','U','V'} else (base / 'FIX_EUR.DAT')
                self._backup_once(out, backups); out.write_bytes(bytes(self.db_fix_eur_data)); _touch(out)
            if getattr(self, 'db_misc_data', None) is not None:
                # Prefer underscore naming for slots (canonical in this tool)
                out = (base / f'MISC_{slot}.DAT') if slot in {'S','T','U','V'} else (base / 'MISC.DAT')
                self._backup_once(out, backups); out.write_bytes(bytes(self.db_misc_data)); _touch(out)



            # 2b) Save Repository: commit staged FIXT/MISC/FIX_EUR bytes (only on Save Commit)
            try:
                imp = getattr(self, 'pending_save_repo_import', None)
                if imp and slot in {'S','T','U','V'} and imp.get('target_slot') == slot:
                    files = imp.get('files') or {}
                    # Write MISC as MISC_{slot}.DAT (underscore form is canonical for repo)
                    if 'MISC' in files:
                        out = base / f'MISC_{slot}.DAT'
                        self._backup_once(out, backups)
                        out.write_bytes(files['MISC'])
                        _touch(out)
                    # FIXT1/FIXT2
                    if 'FIXT1' in files:
                        out = base / f'FIXT1{slot}.DAT'
                        self._backup_once(out, backups)
                        out.write_bytes(files['FIXT1'])
                        _touch(out)
                    if 'FIXT2' in files:
                        out = base / f'FIXT2{slot}.DAT'
                        self._backup_once(out, backups)
                        out.write_bytes(files['FIXT2'])
                        _touch(out)
                    # European fixtures: write to both names to keep baseline consistent if both exist
                    eur = files.get('FIX_EUR') or files.get('FIX_EUR')
                    if eur is not None:
                        out1 = base / f'FIX_EUR{slot}.DAT'
                        self._backup_once(out1, backups)
                        out1.write_bytes(eur)
                        _touch(out1)
                        out2 = base / f'FIX_EUR{slot}.DAT'
                        self._backup_once(out2, backups)
                        out2.write_bytes(eur)
                        _touch(out2)
                    # Clear pending import after successful commit
                    try:
                        self.pending_save_repo_import = None
                    except Exception:
                        pass
                    try:
                        self._save_repo_update_staged_banner()
                    except Exception:
                        pass
            except Exception:
                pass

            # 3) Backup + write ICONS.CHR (if loaded)
            if getattr(self, 'icons_bytes', None) is not None and getattr(self, 'icons_path', None) is not None:
                ip = Path(self.icons_path)
                self._backup_once(ip, backups)
                ip.write_bytes(bytes(self.icons_bytes))
                _touch(ip)
                # Update on-disk snapshot
                try:
                    self.icons_bytes_disk = bytes(self.icons_bytes)
                    self.icons_dirty = False
                    try:
                        self.pending_crest_slots.clear()
                    except Exception:
                        pass
                    try:
                        self.pending_crest_slots.clear()
                    except Exception:
                        pass
                except Exception:
                    pass

            # Clear staged teamname changes after successful commit
            try:
                self.pending_teamname_plans.clear()
                self.pending_teamname_labels.clear()
            except Exception:
                pass

            self._log_status('Saved: ' + ('base game' if slot is None else f'save slot {slot}'))
        except Exception as e:
            self._log_status(f'Save failed: {e}')


    def _autoload_startup_files(self):
        """Attempt to auto-load common TacManag DATA files from the working directory on startup (DB mode)."""
        base = Path.cwd()
        self.db_mode = True
        self.db_source = "base"
        self._update_db_indicator()
        loaded_any = False
        # --- FIXT state leak guard (Patch 6h9v) ---
        # Always clear league fixture caches when (re)loading base DB to avoid slot->base leaks.
        self._league_fixt1_base = None
        self._league_fixt2_base = None
        self.db_fixt1_baseline = None
        self.db_fixt2_baseline = None
        # ----------------------------------------------
        self._log_status(f"Startup autoload: scanning {base}")

        # TEAM1/TEAM2 into DB buffers
        try:
            p1 = self._find_existing_case_insensitive(base, ["TEAM1.DAT", "TEAMS1.DAT"])
            if p1 is not None:
                raw = Path(p1).read_bytes()
                if len(raw) % TEAM_REC_SIZE == 0:
                    self.db_team1_path = Path(p1)
                    self.db_team1_data = bytearray(raw)
                    loaded_any = True
                    self._log_status(f"Auto-loaded {Path(p1).name} (TEAM1).")
        except Exception as e:
            self._log_status(f"TEAM1 autoload failed: {e}")

        try:
            p2 = self._find_existing_case_insensitive(base, ["TEAM2.DAT", "TEAMS2.DAT"])
            if p2 is not None:
                raw = Path(p2).read_bytes()
                if len(raw) % TEAM_REC_SIZE == 0:
                    self.db_team2_path = Path(p2)
                    self.db_team2_data = bytearray(raw)
                    loaded_any = True
                    self._log_status(f"Auto-loaded {Path(p2).name} (TEAM2).")
        except Exception as e:
            self._log_status(f"TEAM2 autoload failed: {e}")

        # PLAYER1/PLAYER2 into DB buffers
        try:
            p = self._find_existing_case_insensitive(base, ["PLAYER1.DAT", "PLAYER1S.DAT"])
            if p is not None:
                raw = Path(p).read_bytes()
                if len(raw) % REC_SIZE == 0:
                    self.db_player1_path = Path(p)
                    self.db_player1_data = bytearray(raw)
                    loaded_any = True
                    self._log_status(f"Auto-loaded {Path(p).name} (PLAYER1).")
        except Exception as e:
            self._log_status(f"PLAYER1 autoload failed: {e}")

        try:
            p = self._find_existing_case_insensitive(base, ["PLAYER2.DAT"])
            if p is not None:
                raw = Path(p).read_bytes()
                if len(raw) % REC_SIZE == 0:
                    self.db_player2_path = Path(p)
                    self.db_player2_data = bytearray(raw)
                    loaded_any = True
                    self._log_status(f"Auto-loaded {Path(p).name} (PLAYER2).")
        except Exception as e:
            self._log_status(f"PLAYER2 autoload failed: {e}")
            
        # --- League fixtures (Patch 3e) ---
        try:
            p = self._find_existing_case_insensitive(base, ["FIXT1.DAT"])
            if p is not None:
                raw = Path(p).read_bytes()
                self.db_fixt1_path = Path(p)
                self.db_fixt1_data = bytearray(raw)
                loaded_any = True
                self._log_status(f"Auto-loaded {Path(p).name} (FIXT1).")
        except Exception as e:
            self._log_status(f"FIXT1 autoload failed: {e}")

        try:
            p = self._find_existing_case_insensitive(base, ["FIXT2.DAT"])
            if p is not None:
                raw = Path(p).read_bytes()
                self.db_fixt2_path = Path(p)
                self.db_fixt2_data = bytearray(raw)
                loaded_any = True
                self._log_status(f"Auto-loaded {Path(p).name} (FIXT2).")
        except Exception as e:
            self._log_status(f"FIXT2 autoload failed: {e}")

        # --- FIXT baselines + cache clear (Patch 6h9v) ---
        try:
            self.db_fixt1_baseline = bytes(self.db_fixt1_data) if getattr(self, 'db_fixt1_data', None) else None
            self.db_fixt2_baseline = bytes(self.db_fixt2_data) if getattr(self, 'db_fixt2_data', None) else None
        except Exception:
            self.db_fixt1_baseline = None
            self.db_fixt2_baseline = None
        # Clear any slot-derived cached league blocks; they are re-derived on demand.
        self._league_fixt1_base = None
        self._league_fixt2_base = None
        # ----------------------------------------------

    

        
        # --- Cups fixtures (Patch 4b1) ---
        try:
            p = self._find_existing_case_insensitive(base, ["FIX_EUR.DAT"])
            if p is not None:
                raw = Path(p).read_bytes()
                if len(raw) > 0:
                    self.db_fix_eur_path = Path(p)
                    self.db_fix_eur_data = bytearray(raw)
                    loaded_any = True
                    self._log_status(f"Auto-loaded {Path(p).name} (FIX_EUR).")
        except Exception as e:
            self._log_status(f"FIX_EUR autoload failed: {e}")

        # --- MISC (Patch 4b1) ---
        try:
            p = self._find_existing_case_insensitive(base, ["MISC.DAT"])
            if p is not None:
                raw = Path(p).read_bytes()
                if len(raw) > 0:
                    self.db_misc_path = Path(p)
                    self.db_misc_data = bytearray(raw)
                    loaded_any = True
                    self._log_status(f"Auto-loaded {Path(p).name} (MISC).")
        except Exception as e:
            self._log_status(f"MISC autoload failed: {e}")

        # Managers (DB mode always loads base Manager.dat)
        try:
            # Always reload in DB mode — do NOT guard on managers_data existing
            p = self._find_existing_case_insensitive(base, ["MANAGER.DAT", "Manager.dat"])
            if p is not None:
                self._load_managers_file_from_path(Path(p))
                loaded_any = True
                self._log_status(f"Auto-loaded {Path(p).name} (manager base).")
            else:
                # Clear stale managers if missing
                self.managers_path = None
                self.managers_data = None
                self.managers_disk_data = None
                self.man_rec_size = None
                try:
                    self.mgr_combo["values"] = []
                except Exception:
                    pass
        except Exception as e:
            self._log_status(f"Managers autoload failed: {e}")


        # ICONS.CHR
        try:
            if getattr(self, "icons_bytes_original", None) is None:
                ip = self._find_existing_case_insensitive(base, ["ICONS.CHR"])
                if ip is None:
                    ip = self._find_icons_chr(base)
                if ip:
                    self._load_icons_chr(ip)
                    loaded_any = True
                    self._log_status(f"Auto-loaded {Path(ip).name} (ICONS).")
        except Exception as e:
            self._log_status(f"ICONS autoload failed: {e}")

        # Master palette
        try:
            self._autoload_master_palette_for_crests()
        except Exception:
            pass
        try:
            self.crest_palette_on.set(True)
        except Exception:
            pass

        if not loaded_any:
            self.db_mode = False
            self._log_status("Startup autoload: no files found")
            return

        # Unified dropdown (ICONS order, using exact clubs.dat names)
        try:
            teams = self._build_unified_team_list_from_all_clubs()
            if teams:
                self.team_combo['values'] = teams
                self.team_var.set(teams[0])
                self.current_club = teams[0]
        except Exception:
            pass

        # Patch 6a: capture pristine baselines (fixt/fix_eur/misc)
        try:
            self._fixtures_capture_baselines_if_missing()
        except Exception:
            pass

        # Route active buffers and refresh UI
        try:
            self._db_switch_active_for_team(self.current_club or '')
            self.on_select_team()
        except Exception:
            pass

    def _ensure_team_assets_loaded(self):
        """Auto-load TEAM1.DAT + TEAM2.DAT + ICONS.CHR + MasterPalette.json when Team tab is selected."""
        try:
            base = Path.cwd()
            # If a TEAM is already loaded, prefer its folder
            try:
                if getattr(self, "team_path", None):
                    base = Path(self.team_path).resolve().parent
            except Exception:
                pass

            # Load TEAM1 as the active TEAM file (silent, no dialogs)
            if getattr(self, "team_path", None) is None or getattr(self, "team_data", None) is None:
                p1 = base / "TEAM1.DAT"
                if not p1.exists():
                    p1 = base / "team1.dat"
                if p1.exists():
                    try:
                        self._load_team_file_from_path(p1)
                        self._log_status(f"Loaded {Path(p1).name} ({self.team_league_name}).")
                        self._after_team_loaded()
                    except Exception:
                        pass

            # Load TEAM2 into memory (do not switch active TEAM view)
            try:
                p2 = base / "TEAM2.DAT"
                if not p2.exists():
                    p2 = base / "team2.dat"
                if p2.exists() and getattr(self, "team2_data", None) is None:
                    raw = Path(p2).read_bytes()
                    if len(raw) % TEAM_REC_SIZE == 0:
                        self.team2_path = Path(p2)
                        self.team2_data = bytearray(raw)
            except Exception:
                pass

            # Ensure ICONS + palette are available even before Edit Crest
            try:
                if getattr(self, "icons_bytes_original", None) is None:
                    ip = self._find_icons_chr(base)
                    if ip:
                        self._load_icons_chr(ip)
            except Exception:
                pass
            try:
                self._autoload_master_palette_for_crests()
            except Exception:
                pass
            try:
                self.crest_palette_on.set(True)
            except Exception:
                pass
            try:
                self._update_team_crest_previews()
            except Exception:
                pass

        except Exception:
            pass

    def _on_notebook_tab_changed(self, event=None):
        try:
            nb = getattr(self, "tabs", None)
            if nb is None:
                return
            tab_id = nb.select()
            tab_text = nb.tab(tab_id, "text")
            if tab_text and tab_text.strip().lower() == "team":
                self._ensure_team_assets_loaded()
        except Exception:
            pass


    def _on_adv_tab_changed(self, event=None):
        """Refresh Advanced sub-tabs when selected (regen needs DB status + index)."""
        try:
            nb = getattr(self, "adv_tabs", None)
            if nb is None:
                return
            tab_id = nb.select()
            tab_text = nb.tab(tab_id, "text")
            if tab_text and tab_text.strip().lower() == "player regeneration":
                self._regen_refresh_player_index(auto=True)
        except Exception:
            pass


    def _step_team_selection(self, delta: int):
        """Step team selection in Team tab by delta (+1 next, -1 prev)."""
        try:
            values = list(self.team_combo["values"])
            if not values:
                return
            cur = self.team_var.get()
            try:
                idx = values.index(cur)
            except ValueError:
                idx = 0
            idx = (idx + delta) % len(values)
            self.team_var.set(values[idx])
            try:
                self.on_select_team()
            except Exception:
                pass

        except Exception:
            pass

    def _build_ui(self):
        menubar = tk.Menu(self.root)
        fm = tk.Menu(menubar, tearoff=0)
        fm.add_command(label="Load Base Game (DATA folder)", command=self._reload_db_mode_from_cwd)
        fm.add_separator()
        fm.add_command(label="Load Slot 1 (S files)", command=lambda: self._load_slot_database("S"))
        fm.add_command(label="Load Slot 2 (T files)", command=lambda: self._load_slot_database("T"))
        fm.add_command(label="Load Slot 3 (U files)", command=lambda: self._load_slot_database("U"))
        fm.add_command(label="Load Slot 4 (V files)", command=lambda: self._load_slot_database("V"))
        fm.add_separator()
        fm.add_checkbutton(label="Backups on Save Commit", variable=self.backup_on_commit_var)
        fm.add_command(label="Save (commit current database)", command=self._save_current_database)
        fm.add_separator()
        fm.add_separator()
        adv = tk.Menu(fm, tearoff=0)
        adv.add_command(label="Open Custom PLAYERâ¦", command=self.open_player_file)
        adv.add_command(label="Open Custom TEAMâ¦", command=self.open_team_file)
        adv.add_command(label="Open Custom MANAGERâ¦", command=self.open_managers_file)
        adv.add_command(label="Open Custom ICONS.CHRâ¦", command=self._open_icons_chr_safe)
        fm.add_cascade(label="Advanced", menu=adv)
        menubar.add_cascade(label="File", menu=fm)
        self.file_menu = fm

        # Help menu
        hm = tk.Menu(menubar, tearoff=0)
        hm.add_command(label="About", command=self.show_about_dialog)
        hm.add_command(label="Crest Import Workflow", command=self.show_crest_workflow)
        hm.add_command(label="Open Readme", command=self.open_readme)
        menubar.add_cascade(label="Help", menu=hm)

        self.root.config(menu=menubar)

        self.status_var = tk.StringVar(value="")
        self._log_status("Ready.") if hasattr(self, "_log_status") else None

        # Status bar (always visible)
        try:
            self._status_frame = ttk.Frame(self.root)
            self._status_frame.pack(side='bottom', fill='x')
            self._status_bar = ttk.Label(self._status_frame, textvariable=self.status_var, anchor='w')
            self._status_bar.pack(side='left', fill='x', expand=True)
        except Exception as e:
            try: print('Status bar init failed:', e)
            except Exception: pass


        # --- Main right-hand scrollbar (whole editor body) ---
        # Keep the status/action bar fixed at the bottom, and make the main UI scrollable.
        self._body = ttk.Frame(self.root)
        # Pack before the status bar so it takes remaining space.
        self._body.pack(side='top', fill=tk.BOTH, expand=True)

        self._body_canvas = tk.Canvas(self._body, highlightthickness=0)
        self._body_vscroll = ttk.Scrollbar(self._body, orient='vertical', command=self._body_canvas.yview)
        self._body_canvas.configure(yscrollcommand=self._body_vscroll.set)

        self._body_vscroll.pack(side='right', fill='y')
        self._body_canvas.pack(side='left', fill=tk.BOTH, expand=True)

        self._body_inner = ttk.Frame(self._body_canvas)
        self._body_window_id = self._body_canvas.create_window((0, 0), window=self._body_inner, anchor='nw')

        def _on_inner_configure(_event=None):
            try:
                self._body_canvas.configure(scrollregion=self._body_canvas.bbox('all'))
            except Exception:
                pass

        def _on_canvas_configure(_event=None):
            # Keep inner frame width synced to canvas width so layouts behave normally.
            try:
                self._body_canvas.itemconfigure(self._body_window_id, width=self._body_canvas.winfo_width())
            except Exception:
                pass

        self._body_inner.bind('<Configure>', _on_inner_configure)
        self._body_canvas.bind('<Configure>', _on_canvas_configure)

        def _on_mousewheel(event):
            # Windows / Mac
            try:
                if event.delta:
                    self._body_canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')
            except Exception:
                pass

        def _on_mousewheel_linux(event):
            # Linux (Button-4/5)
            try:
                if event.num == 4:
                    self._body_canvas.yview_scroll(-3, 'units')
                elif event.num == 5:
                    self._body_canvas.yview_scroll(3, 'units')
            except Exception:
                pass

        # Bind globally so scrolling works wherever the mouse is.
        self.root.bind_all('<MouseWheel>', _on_mousewheel, add='+')
        self.root.bind_all('<Button-4>', _on_mousewheel_linux, add='+')
        self.root.bind_all('<Button-5>', _on_mousewheel_linux, add='+')

        outer = ttk.Panedwindow(self._body_inner, orient=tk.HORIZONTAL)
        outer.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(outer, padding=8)
        outer.add(left, weight=1)

        team_frame = ttk.LabelFrame(left, text="Team (playable only)", padding=8)
        team_frame.pack(fill=tk.X)

        self.team_var = tk.StringVar()
        # Team selector with Prev/Next navigation
        nav = ttk.Frame(team_frame)
        nav.pack(fill=tk.X, expand=False)
        ttk.Button(nav, text="Prev", width=6, command=lambda: self._step_team_selection(-1)).pack(side=tk.LEFT)
        self.team_combo = ttk.Combobox(nav, state="readonly", textvariable=self.team_var, values=[])
        self.team_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        ttk.Button(nav, text="Next", width=6, command=lambda: self._step_team_selection(1)).pack(side=tk.LEFT)
        self.team_combo.bind("<<ComboboxSelected>>", lambda e: self.on_select_team())


        list_frame = ttk.LabelFrame(left, text="Players (20-man squad)", padding=8)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=(8, 0))

        self.player_list = tk.Listbox(list_frame, height=24)
        self.player_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.player_list.bind("<<ListboxSelect>>", lambda e: self.on_select_player())

        sb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.player_list.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.player_list.config(yscrollcommand=sb.set)

        right = ttk.Frame(outer, padding=8)
        outer.add(right, weight=3)

        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill=tk.BOTH, expand=True)

        self.tabs.bind("<<NotebookTabChanged>>", self._on_notebook_tab_changed)


        # Player tab now combines Basic + Attributes side-by-side (closer to in-game UI)
        self.tab_player = ttk.Frame(self.tabs, padding=10)
        player_cols = ttk.Frame(self.tab_player)
        player_cols.pack(fill=tk.BOTH, expand=True)
        # Left: Basic, Right: Attributes
        self.tab_basic = ttk.Frame(player_cols, padding=0)
        self.tab_attr = ttk.Frame(player_cols, padding=0)
        self.tab_basic.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.tab_attr.grid(row=0, column=1, sticky="nsew")
        player_cols.grid_rowconfigure(0, weight=1)
        player_cols.grid_columnconfigure(0, weight=1)
        player_cols.grid_columnconfigure(1, weight=2)

        self.tabs.add(self.tab_player, text="Player")
        self.tab_search = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(self.tab_search, text="Search")
        self.tab_team = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.tab_team, text="Team")
        self.tab_mgr = ttk.Frame(self.tabs, padding=8)

        self.tabs.add(self.tab_mgr, text="Manager")

        # Advanced tab (container for future sub-tabs)
        self.tab_adv = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.tab_adv, text="Advanced")

        self.adv_tabs = ttk.Notebook(self.tab_adv)
        self.adv_tabs.pack(fill=tk.BOTH, expand=True)

        self.adv_tabs.bind("<<NotebookTabChanged>>", self._on_adv_tab_changed)

        self.tab_maps = ttk.Frame(self.adv_tabs, padding=8)
        self.adv_tabs.add(self.tab_maps, text="Maps")


        self.tab_regen = ttk.Frame(self.adv_tabs, padding=8)
        self.adv_tabs.add(self.tab_regen, text="Player Regeneration")

        # Save Repository (scaffolding)
        self.tab_save_repo = ttk.Frame(self.adv_tabs, padding=8)
        self.adv_tabs.add(self.tab_save_repo, text="Save Repository")

        self._build_basic_tab()
        self._build_attr_tab()
        self._build_search_tab()
        self._build_team_tab()
        self._build_mgr_tab()
        self._build_maps_tab()
        self._build_regen_tab()
        self._build_save_repo_tab()
        
        # --- Fixtures tab
        self.tab_fixtures = ttk.Frame(self.tabs)

        # Layout: row 0 = buttons, row 1 = spacer, row 2 = content
        self.tab_fixtures.grid_rowconfigure(1, minsize=8)
        self.tab_fixtures.grid_rowconfigure(2, weight=1)
        self.tab_fixtures.grid_columnconfigure(0, weight=1)

        # Buttons
        comp_frame = ttk.Frame(self.tab_fixtures)
        self._fixtures_comp_frame = comp_frame
        comp_frame.grid(row=0, column=0, sticky="w", padx=8, pady=6)
        # --- Fixtures randomiser controls (Patch 5a) ---
        rand_frame = ttk.Frame(self.tab_fixtures)
        rand_frame.grid(row=1, column=0, sticky="w", padx=8, pady=2)
        ttk.Label(rand_frame, text="Seed:").grid(row=0, column=0, sticky="w")
        self._fixtures_seed_entry = ttk.Entry(rand_frame, width=28, textvariable=self.fixtures_seed_var)
        self._fixtures_seed_entry.grid(row=0, column=1, sticky="w", padx=(6, 10))
        # Patch 6a hotfix: ensure strict var exists before checkbox wiring
        try:
            if not hasattr(self, "fixtures_strict_var"):
                self.fixtures_strict_var = tk.BooleanVar(value=True)
        except Exception:
            try:
                self.fixtures_strict_var = tk.BooleanVar(value=True)
            except Exception:
                pass

        self._fixtures_chk_strict = ttk.Checkbutton(rand_frame, text="Strict (unplayed only)", variable=self.fixtures_strict_var)
        self._fixtures_chk_strict.grid(row=0, column=20, sticky="w", padx=(10, 0))
        self._fixtures_btn_rand_this = ttk.Button(
            rand_frame, text="Generate Seed", command=self._fixtures_generate_and_apply_seed
        )
        self._fixtures_btn_rand_this.grid(row=0, column=2, sticky="w", padx=(0, 6))
        self._fixtures_btn_rand_all = ttk.Button(
            rand_frame, text="Input Seed", command=self._fixtures_apply_seed_from_box
        )
        self._fixtures_btn_rand_all.grid(row=0, column=3, sticky="w", padx=(0, 10))
        self._fixtures_btn_copy_seed = ttk.Button(rand_frame, text="Copy", command=self._fixtures_copy_seed)
        self._fixtures_btn_copy_seed.grid(row=0, column=4, sticky="w", padx=(0, 6))
        self._fixtures_btn_paste_seed = ttk.Button(rand_frame, text="Paste", command=self._fixtures_paste_seed)
        self._fixtures_btn_paste_seed.grid(row=0, column=5, sticky="w", padx=(0, 10))
        self._fixtures_chk_strict = ttk.Checkbutton(
            rand_frame, text="Strict pre-play only", variable=self.fixtures_strict_preplay
        )
        self._fixtures_chk_strict.grid(row=0, column=6, sticky="w")


        self.tabs.add(self.tab_fixtures, text="Fixtures & Results")

        # Fixtures tab layout: fixed top bar, expandable content
        self.tab_fixtures.grid_rowconfigure(0, weight=0)  # top controls
        self.tab_fixtures.grid_rowconfigure(1, weight=0)  # spacer
        self.tab_fixtures.grid_rowconfigure(2, weight=1)  # content
        self.tab_fixtures.grid_columnconfigure(0, weight=1)

        # Content container
        self._fixtures_content_frame = ttk.Frame(self.tab_fixtures)
        self._fixtures_content_frame.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0,8))
        self._fixtures_content_frame.grid_rowconfigure(0, weight=1)
        self._fixtures_content_frame.grid_columnconfigure(0, weight=1)


        def _set_fixtures_comp(name):
            self.fixtures_comp = name
            self._fixtures_refresh_view()

        for i, name in enumerate([
            "League",
            "FA Cup",
            "League Cup",
            "UEFA Cup",
            "CWC",
            "EC",
        ]):
            ttk.Button(
                comp_frame,
                text=name,
                width=12,
                command=lambda n=name: _set_fixtures_comp(n)
            ).grid(row=0, column=i, padx=2)

        self.tabs.add(self.tab_fixtures, text="Fixtures & Results")

    def _on_tab_changed(self, event=None):
        try:
            sel = self.tabs.select()
            tab = self.tabs.nametowidget(sel)
            if tab is getattr(self, 'tab_fixtures', None):
                self._fixtures_refresh_view()
        except Exception:
            pass

    
    def _row(self, parent, r, label, widget):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
        widget.grid(row=r, column=1, sticky="ew", pady=2)
        parent.grid_columnconfigure(1, weight=1)


    # --- Team colour UI helpers (palette previews) -------------------------

    def _apply_palette_override(self, pal):
        """
        If tm94_palette_override.json exists alongside this script, override specific palette indices.
        This improves the preview swatches without affecting the underlying stored index values.
        """
        try:
            p = Path(__file__).with_name("tm94_palette_override.json")
            if not p.exists():
                return pal
            data = json.loads(p.read_text(encoding="utf-8"))
            m = data.get("index_to_hex", {})
            for k, v in m.items():
                try:
                    idx = int(k)
                    if not (0 <= idx < 256):
                        continue
                    if isinstance(v, str) and v.startswith("#") and len(v) == 7:
                        r = int(v[1:3], 16)
                        g = int(v[3:5], 16)
                        b = int(v[5:7], 16)
                        pal[idx] = (r, g, b)
                except Exception:
                    continue
            return pal
        except Exception:
            return pal



    def _palette256(self):
        """
        Approximate 256-colour palette for preview swatches.
        TM94 stores palette indices; the *exact* runtime palette is game-driven,
        but this visual aid makes editing far clearer.
        """
        if getattr(self, "_pal256", None) is not None:
            return self._pal256

        ega16 = [
            (0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
            (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
            (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
            (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
        ]
        pal = list(ega16)
        steps = [0, 51, 102, 153, 204, 255]  # 6x6x6 cube (216)
        for r in steps:
            for g in steps:
                for b in steps:
                    pal.append((r, g, b))
                    if len(pal) >= 232:
                        break
                if len(pal) >= 232:
                    break
            if len(pal) >= 232:
                break
        for i in range(24):  # grayscale (232â255)
            v = int(i * 255 / 23)
            pal.append((v, v, v))

        pal = self._apply_palette_override(pal)

        self._pal256 = pal[:256]
        return self._pal256

    def _palette_quantize_vga6(self, pal):
        """Quantize an 8-bit (0-255) RGB palette to VGA 6-bit DAC levels, then rescale back to 0-255."""
        out = []
        for (r, g, b) in pal:
            r6 = int(round(r * 63 / 255))
            g6 = int(round(g * 63 / 255))
            b6 = int(round(b * 63 / 255))
            out.append((int(round(r6 * 255 / 63)), int(round(g6 * 255 / 63)), int(round(b6 * 255 / 63))))
        return out


    def _rgb_hex(self, rgb):
        r, g, b = rgb
        return f"#{r:02x}{g:02x}{b:02x}"

    def _parse_u8(self, s, default=0):
        try:
            v = int(str(s).strip(), 0)
        except Exception:
            v = default
        return max(0, min(255, v))

    def _make_colour_editor(self, parent, var: tk.StringVar):
        """
        Returns a frame containing:
        - Spinbox (0..255) bound to `var`
        - Swatch preview (Canvas)
        """
        pal = self._palette256()
        frame = ttk.Frame(parent)

        sb = ttk.Spinbox(frame, values=(0, 8, 16, 24, 32, 40, 48, 56, 64, 72), width=6, textvariable=var, state='readonly', wrap=True)
        sb.pack(side=tk.LEFT)

        sw = tk.Canvas(frame, width=36, height=18, highlightthickness=1, highlightbackground="#333")
        sw.pack(side=tk.LEFT, padx=(8, 0))

        name_lbl = ttk.Label(frame, text="")
        name_lbl.pack(side=tk.LEFT, padx=(8, 0))

        def refresh(*_):
            idx = self._parse_u8(var.get(), 0)
            # keep var canonical
            if var.get().strip() != str(idx):
                var.set(str(idx))
            sw.delete("all")
            fill_hex = tm94_colour_rgb_hex(idx)
            # If we have a known preview, use it; otherwise fall back to loaded palette.
            if (idx & 0xFF) not in TM94_HEADER_RGB:
                fill_hex = self._rgb_hex(pal[idx])
            sw.create_rectangle(0, 0, 36, 18, fill=fill_hex, outline="")
            name_lbl.config(text=tm94_colour_name(idx))

        var.trace_add("write", refresh)
        refresh()
        return frame

    def _open_team_colour_picker(self):
        """Palette grid + examples sourced from the currently loaded TEAM*.DAT."""
        pal = self._palette256()

        win = tk.Toplevel(self.root)
        win.title("Team header colours (palette indices)")
        win.geometry("720x520")

        ttk.Label(
            win,
            text="Click a swatch to set Colour 1 (0x09C). Shift+Click sets Colour 2 (0x09D).",
            wraplength=680
        ).pack(anchor="w", padx=10, pady=(10, 6))

        top = ttk.Frame(win)
        top.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        # Palette grid (left)
        grid = ttk.Frame(top)
        grid.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)

        def set_colour(idx, secondary=False):
            if secondary:
                self.t_col2.set(str(idx))
            else:
                self.t_col1.set(str(idx))

        for idx in range(256):
            r = idx // 16
            c = idx % 16
            cv = tk.Canvas(grid, width=20, height=20, highlightthickness=1, highlightbackground="#444")
            cv.grid(row=r, column=c, padx=1, pady=1)
            cv.create_rectangle(0, 0, 20, 20, fill=self._rgb_hex(pal[idx]), outline="")
            # keep label tiny (optional)
            # cv.create_text(10, 10, text=str(idx), font=("TkDefaultFont", 6))

            def on_click(e, i=idx):
                set_colour(i, secondary=bool(e.state & 0x0001))  # Shift
            cv.bind("<Button-1>", on_click)

        # Examples (right)
        right = ttk.Frame(top)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(14, 0))

        ttk.Label(right, text="Examples from loaded TEAM file").pack(anchor="w")

        cols = ("idx", "col1", "col2")
        tv = ttk.Treeview(right, columns=cols, show="headings", height=18)
        tv.heading("idx", text="Team idx")
        tv.heading("col1", text="Colour 1 (idx)")
        tv.heading("col2", text="Colour 2 (idx)")
        tv.column("idx", width=70, anchor="center")
        tv.column("col1", width=90, anchor="center")
        tv.column("col2", width=90, anchor="center")
        tv.pack(fill=tk.BOTH, expand=True, pady=(6, 0))

        # Populate from currently loaded TEAM*.DAT (if any)
        if self.team_data is not None:
            try:
                total = len(self.team_data) // TEAM_REC_SIZE
                for i in range(total):
                    sl = self._team_slice(i)
                    rec = self.team_data[sl]
                    c1 = rec[TEAM_COL1_OFF]
                    c2 = rec[TEAM_COL2_OFF]
                    tv.insert("", "end", values=(i, f"0x{c1:02X} {tm94_colour_name(c1)}", f"0x{c2:02X} {tm94_colour_name(c2)}"))
            except Exception:
                pass

        btns = ttk.Frame(right)
        btns.pack(fill=tk.X, pady=(8, 0))

        def apply_from_selected():
            sel = tv.selection()
            if not sel:
                return
            vals = tv.item(sel[0], "values")
            if len(vals) >= 3:
                self.t_col1.set(str(vals[1]))
                self.t_col2.set(str(vals[2]))

        ttk.Button(btns, text="Copy selected colours â current team", command=apply_from_selected).pack(side=tk.LEFT)

        ttk.Label(
            win,
            text="Note: swatches are an approximate palette preview (indices are still the real values).",
            wraplength=680
        ).pack(anchor="w", padx=10, pady=(0, 10))

    # ----------------------------------------------------------------------
    # ---- Tabs ----
    def _build_basic_tab(self):
        f = self.tab_basic
        self.v_first = tk.StringVar()
        self.v_surname = tk.StringVar()
        self.v_wages = tk.StringVar()
        self.v_value = tk.StringVar()
        self.v_pos = tk.StringVar()
        self.v_status = tk.StringVar()
        self.v_age = tk.StringVar()
        self.v_caps = tk.StringVar()

        r = 0
        self._row(f, r, "First name", ttk.Entry(f, textvariable=self.v_first)); r += 1
        self._row(f, r, "Surname", ttk.Entry(f, textvariable=self.v_surname)); r += 1
        self._row(f, r, "Wages (u16)", ttk.Entry(f, textvariable=self.v_wages)); r += 1
        self._row(f, r, "Value (u16)", ttk.Entry(f, textvariable=self.v_value)); r += 1
        self._row(f, r, "Position (0x1C)", ttk.Combobox(f, textvariable=self.v_pos, state="readonly",
                                                        values=list(POS_LABELS.values()))); r += 1
        self._row(f, r, "Role/Status (0x1D)", ttk.Combobox(f, textvariable=self.v_status, state="readonly",
                                                           values=list(STATUS_LABELS.values()))); r += 1
        self._row(f, r, "Age", ttk.Entry(f, textvariable=self.v_age)); r += 1
        self._row(f, r, "International caps", ttk.Entry(f, textvariable=self.v_caps)); r += 1

        ttk.Separator(f, orient=tk.HORIZONTAL).grid(row=r, column=0, columnspan=2, sticky="ew", pady=(12, 8)); r += 1

        seasonf = ttk.LabelFrame(f, text="Season", padding=8)
        seasonf.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self._build_season_tab(parent=seasonf)
        r += 1

        discf = ttk.LabelFrame(f, text="Discipline", padding=8)
        discf.grid(row=r, column=0, columnspan=2, sticky="ew")
        self._build_disc_tab(parent=discf)
        r += 1

        ttk.Separator(f, orient=tk.HORIZONTAL).grid(row=r, column=0, columnspan=2, sticky="ew", pady=(12, 8)); r += 1

        # Quick tools (moved under Discipline, left side)
        qtf = ttk.Frame(f)
        qtf.grid(row=r, column=0, columnspan=2, sticky="w")

        self.apply_btn = ttk.Button(qtf, text="Apply changes", command=self.apply_changes, )
        self.apply_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.reset_btn = ttk.Button(qtf, text="Reset", command=self.reset_current_player, )
        self.reset_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.revert_btn = ttk.Button(qtf, text="Revert", command=self.reload_current_player, )
        self.revert_btn.pack(side=tk.LEFT, padx=(0, 12))

        ttk.Separator(qtf, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)

        self.god_btn = ttk.Button(qtf, text="GOD Player", command=self.god_player, )
        self.god_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.god_team_btn = ttk.Button(qtf, text="GOD Team", command=self.god_team, )
        self.god_team_btn.pack(side=tk.LEFT)

        # Backwards-compat aliases (some handlers toggle *_attr names)
        self.god_btn_attr = self.god_btn
        self.god_team_btn_attr = self.god_team_btn

        # Extra quick tools row: 15-cap buttons (for engine testing)
        qtf2 = ttk.Frame(f)
        qtf2.grid(row=r + 1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        # Small indent to visually nest under the row above
        ttk.Separator(qtf2, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

        self.god15_btn = ttk.Button(qtf2, text="GOD Player (15)", command=self.god_player_15, )
        self.god15_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.god15_team_btn = ttk.Button(qtf2, text="GOD Team (15)", command=self.god_team_15, )
        self.god15_team_btn.pack(side=tk.LEFT)

        # Optional aliases (match existing enable/disable patterns)
        self.god15_btn_attr = self.god15_btn
        self.god15_team_btn_attr = self.god15_team_btn

        r += 2

    def _build_attr_tab(self):

        f = self.tab_attr
        self.stats = {k: tk.StringVar() for k in [
            "Passing", "Shooting", "Control", "Fitness", "Stamina", "Heading", "Vision", "Tackling",
            "Reliability", "Influence", "Attitude", "Experience", "Speed", "Marking"
        ]}
        self.v_fresh = tk.StringVar()
        # Compact aligned grid: labels left-aligned, stat boxes right-aligned, consistent columns.
        # Use a single grid frame so all rows share the same column geometry (vertical alignment).
        attrgrid = ttk.Frame(f)
        attrgrid.grid(row=0, column=0, columnspan=2, sticky="w")
        # Column geometry tuned for short stat labels + small numeric boxes.
        attrgrid.grid_columnconfigure(0, minsize=170)
        attrgrid.grid_columnconfigure(1, minsize=60)
        attrgrid.grid_columnconfigure(2, minsize=120)
        attrgrid.grid_columnconfigure(3, minsize=60)
        # Arrange attributes to mirror in-game UI (left/right columns).
        # Left column: Speed, Control, Tackling, Passing, Heading, Shooting, Marking, Vision
        # Right column: Experience, Stamina, Fitness, Freshness, Influence, Attitude, Reliability, Total Score
        layout_rows = [
            ("Speed", self.stats["Speed"], "Experience", self.stats["Experience"], 6, 6, "normal", "normal"),
            ("Control", self.stats["Control"], "Stamina", self.stats["Stamina"], 6, 6, "normal", "normal"),
            ("Tackling", self.stats["Tackling"], "Fitness", self.stats["Fitness"], 6, 6, "normal", "normal"),
            ("Passing", self.stats["Passing"], "Freshness (0x2A, in-game)", self.v_fresh, 6, 8, "normal", "normal"),
            ("Heading", self.stats["Heading"], "Influence", self.stats["Influence"], 6, 6, "normal", "normal"),
            ("Shooting", self.stats["Shooting"], "Attitude", self.stats["Attitude"], 6, 6, "normal", "normal"),
            ("Marking", self.stats["Marking"], "Reliability", self.stats["Reliability"], 6, 6, "normal", "normal"),
            ("Vision", self.stats["Vision"], "Total score (attrs + morale 10 - negatives)", self.v_total, 6, 8, "normal", "readonly"),
        ]
        def add_stat_row(row_idx, left_label, left_var,
                         right_label=None, right_var=None,
                         left_state="normal", right_state="normal", left_width=6, right_width=6):
            # Row in attrgrid: L label, L entry, R label, R entry
            ttk.Label(attrgrid, text=left_label).grid(row=row_idx, column=0, sticky="w", pady=2)
            if left_var is not None:
                ttk.Entry(attrgrid, textvariable=left_var, width=left_width, justify="right", state=left_state).grid(
                    row=row_idx, column=1, sticky="e", padx=(8, 18), pady=2
                )
            else:
                ttk.Label(attrgrid, text="").grid(row=row_idx, column=1, sticky="e", padx=(8, 18), pady=2)

            if right_label and right_var is not None:
                ttk.Label(attrgrid, text=right_label).grid(row=row_idx, column=2, sticky="w", pady=2)
                ttk.Entry(attrgrid, textvariable=right_var, width=right_width, justify="right", state=right_state).grid(
                    row=row_idx, column=3, sticky="e", padx=(8, 0), pady=2
                )
            else:
                ttk.Label(attrgrid, text="").grid(row=row_idx, column=2, sticky="w", pady=2)
                ttk.Label(attrgrid, text="").grid(row=row_idx, column=3, sticky="e", padx=(8, 0), pady=2)
        r = 0
        for l_lbl, l_var, r_lbl, r_var, l_w, r_w, l_state, r_state in layout_rows:
            add_stat_row(r, l_lbl, l_var, r_lbl, r_var, left_state=l_state, right_state=r_state, left_width=l_w, right_width=r_w)
            r += 1

        # Outer widgets live in the Attributes tab grid *after* the attrgrid block.
        outer_r = 1

        # --- Negatives (moved from its own tab; small panel under Attributes) ---
        negf = ttk.LabelFrame(f, text="Negatives", padding=8)
        negf.grid(row=outer_r, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        negf.columnconfigure(1, weight=1)
        nr = 0
        ttk.Label(negf, text="Negative modifiers (editor-safe)").grid(row=nr, column=0, columnspan=2, sticky="w", pady=(0, 6)); nr += 1
        ttk.Label(negf, text="Prone to Injury (0x31 lo)").grid(row=nr, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Entry(negf, textvariable=self.v_injury, width=8).grid(row=nr, column=1, sticky="w", pady=2); nr += 1
        ttk.Label(negf, text="Prone to Bad Behaviour (0x31 hi)").grid(row=nr, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Entry(negf, textvariable=self.v_badbeh, width=8).grid(row=nr, column=1, sticky="w", pady=2); nr += 1
        ttk.Label(negf, text="Prone to Wild Tackling (0x34)").grid(row=nr, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Entry(negf, textvariable=self.v_wild, width=8).grid(row=nr, column=1, sticky="w", pady=2); nr += 1
        ttk.Label(negf, text="Heavily Marked: not mapped (likely unused)").grid(row=nr, column=0, columnspan=2, sticky="w", pady=(6, 0)); nr += 1

        outer_r += 1

        # --- Meta / Internals (moved into Player tab; below Negatives) ---
        metaf = ttk.LabelFrame(f, text="Meta / Internals", padding=8)
        metaf.grid(row=outer_r, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        self._build_meta_tab(parent=metaf)
        outer_r += 1

        # --- GOD quick tools (Attributes tab) ---

    def _build_season_tab(self, parent=None):
        f = parent if parent is not None else getattr(self, 'tab_season', None)
        self.v_apps = tk.StringVar()
        self.v_goals = tk.StringVar()
        self.v_cup = tk.StringVar()
        self.v_mom = tk.StringVar()
        self.v_subapps = tk.StringVar()
        self.v_pens = tk.StringVar()
        r = 0
        self._row(f, r, "League apps (0x18)", ttk.Entry(f, textvariable=self.v_apps)); r += 1
        self._row(f, r, "League goals (0x1A)", ttk.Entry(f, textvariable=self.v_goals)); r += 1
        self._row(f, r, "Cup goals (0x1B)", ttk.Entry(f, textvariable=self.v_cup)); r += 1
        self._row(f, r, "Penalty goals (0x2C lo)", ttk.Entry(f, textvariable=self.v_pens)); r += 1
        self._row(f, r, "Hat tricks (0x2C hi)", ttk.Entry(f, textvariable=self.v_hat)); r += 1
        self._row(f, r, "MoM (0x25)", ttk.Entry(f, textvariable=self.v_mom)); r += 1
        self._row(f, r, "Sub apps (0x27)", ttk.Entry(f, textvariable=self.v_subapps)); r += 1

    def _build_disc_tab(self, parent=None):
        f = parent if parent is not None else getattr(self, 'tab_disc', None)
        self.v_red = tk.StringVar()
        self.v_yellow = tk.StringVar()
        self.v_penpts = tk.StringVar()
        self.v_susp = tk.StringVar()
        r = 0
        self._row(f, r, "Red cards (0x21 hi)", ttk.Entry(f, textvariable=self.v_red)); r += 1
        self._row(f, r, "Yellow cards (0x21 lo)", ttk.Entry(f, textvariable=self.v_yellow)); r += 1
        self._row(f, r, "Penalty points (0x36)", ttk.Entry(f, textvariable=self.v_penpts)); r += 1
        self._row(f, r, "Weeks suspended (0x3D)", ttk.Entry(f, textvariable=self.v_susp)); r += 1
        ttk.Label(f, text="OFF = sent off (match-only). Do not set via editor.").grid(row=r, column=0,
                                                                                      columnspan=2, sticky="w",
                                                                                      pady=(10, 0))

    def _build_meta_tab(self, parent=None):
        f = parent if parent is not None else getattr(self, 'tab_meta', None)
        if f is None:
            return
        self.v_gid = tk.StringVar()
        self.v_transfer = tk.StringVar()
        self.v_neg = tk.StringVar()
        self.v_flags = tk.StringVar()

        self.v_x16 = tk.StringVar()
        self.v_x19 = tk.StringVar()
        self.v_x29 = tk.StringVar()
        self.v_x3c = tk.StringVar()

        r = 0
        self._row(f, r, "Global ID (0x17)", ttk.Entry(f, textvariable=self.v_gid, state="readonly")); r += 1
        self._row(f, r, "Transfer flag (0x2F)", ttk.Entry(f, textvariable=self.v_transfer)); r += 1
        self._row(f, r, "Negative score modifier (0x35)", ttk.Entry(f, textvariable=self.v_neg)); r += 1
        self._row(f, r, "Flags (0x3B) hex", ttk.Entry(f, textvariable=self.v_flags)); r += 1

        ttk.Separator(f, orient=tk.HORIZONTAL).grid(row=r, column=0, columnspan=2, sticky="ew", pady=10); r += 1
        ttk.Label(f, text="Engine internals (read-only)").grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        self._row(f, r, "0x16", ttk.Entry(f, textvariable=self.v_x16, state="readonly")); r += 1
        self._row(f, r, "0x19", ttk.Entry(f, textvariable=self.v_x19, state="readonly")); r += 1
        self._row(f, r, "0x29", ttk.Entry(f, textvariable=self.v_x29, state="readonly")); r += 1
        self._row(f, r, "0x3C", ttk.Entry(f, textvariable=self.v_x3c, state="readonly")); r += 1


    # ---- Search tab ----

    def _build_neg_tab(self):
        f = self.tab_neg

        # Stored as packed nibbles in 0x31
        # low nibble: Prone to Injury
        # high nibble: Prone to Bad Behaviour
        self.v_injury = tk.StringVar()
        self.v_badbeh = tk.StringVar()

        # Stored as byte in 0x34
        self.v_wild = tk.StringVar()

        r = 0
        ttk.Label(f, text="Negative modifiers (editor-safe)").grid(row=r, column=0, columnspan=2, sticky="w",
                                                                   pady=(0, 8))
        r += 1

        self._row(f, r, "Prone to Injury (0x31 lo)", ttk.Entry(f, textvariable=self.v_injury)); r += 1
        self._row(f, r, "Prone to Bad Behaviour (0x31 hi)", ttk.Entry(f, textvariable=self.v_badbeh)); r += 1
        self._row(f, r, "Prone to Wild Tackling (0x34)", ttk.Entry(f, textvariable=self.v_wild)); r += 1

        # Heavily Marked appears unused/always 0 in observed data
        lab = ttk.Label(f, text="Heavily Marked: not mapped (likely unused)")
        lab.grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 0))
    def _build_search_tab(self):
        """Search players.

        Default scope is the entire loaded database:
          - Base DB: PLAYER1 + PLAYER2
          - Save-slot DB mode: both halves of the active save slot

        Users may optionally restrict to the currently active player file.

        Criteria:
          - Minimum thresholds for core attributes (0â15)
          - Position filter (optional)
          - Name substring filter (optional)
          - Age range filter (optional)
          - "Required matches": how many of the specified thresholds must be met
        Matching players appear in the left-hand Player List.
        """
        f = self.tab_search
        f.columnconfigure(0, weight=1)

        note = ttk.Label(
            f,
            text="Set minimum values (0â15). Players meeting >= the thresholds will be listed.\n"
                 "Default scope is the entire loaded DB; tick 'Current file only' to restrict.\n"
                 "Tip: leave a field blank to ignore it.",
            justify="left"
        )
        note.grid(row=2, column=0, sticky="w", pady=(0, 8))

        # Controls row
        ctrl = ttk.Frame(f)
        ctrl.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctrl.columnconfigure(15, weight=1)

        ttk.Label(ctrl, text="Position:").grid(row=2, column=0, sticky="w")
        self.search_pos = tk.StringVar(value="Any")
        pos_vals = ["Any"] + [POS_LABELS[k] for k in sorted(POS_LABELS.keys()) if POS_LABELS[k] != "Vacant"]
        self.search_pos_combo = ttk.Combobox(ctrl, state="readonly", width=8, textvariable=self.search_pos, values=pos_vals)
        self.search_pos_combo.grid(row=0, column=1, sticky="w", padx=(6, 14))

        ttk.Label(ctrl, text="Name:").grid(row=0, column=2, sticky="w")
        self.search_name = tk.StringVar(value="")
        ttk.Entry(ctrl, textvariable=self.search_name, width=18).grid(row=0, column=3, sticky="w", padx=(6, 14))

        ttk.Label(ctrl, text="Age â¥:").grid(row=0, column=4, sticky="w")
        self.search_age_min = tk.StringVar(value="")
        ttk.Entry(ctrl, textvariable=self.search_age_min, width=4).grid(row=0, column=5, sticky="w", padx=(6, 14))

        ttk.Label(ctrl, text="Age â¤:").grid(row=0, column=6, sticky="w")
        self.search_age_max = tk.StringVar(value="")
        ttk.Entry(ctrl, textvariable=self.search_age_max, width=4).grid(row=0, column=7, sticky="w", padx=(6, 14))

        ttk.Label(ctrl, text="Required matches:").grid(row=0, column=8, sticky="w")
        self.search_req = tk.StringVar(value="All")
        self.search_total_min = tk.StringVar(value="")
        self.search_req_combo = ttk.Combobox(ctrl, state="readonly", width=6, textvariable=self.search_req,
                                             values=["All", "1", "2", "3", "4", "5", "6", "7",
                                                     "8", "9", "10", "11", "12", "13", "14", "15", "16"])
        self.search_req_combo.grid(row=0, column=9, sticky="w", padx=(6, 14))

        self.search_btn = ttk.Button(ctrl, text="Search", command=self.run_search)
        self.search_btn.grid(row=0, column=10, sticky="w", padx=(6, 10))

        # Scope toggle: default to whole DB when we have both halves loaded.
        self.search_current_file_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(ctrl, text="Current file only", variable=self.search_current_file_only).grid(
            row=0, column=11, sticky="w", padx=(0, 14)
        )

        self.clear_btn = ttk.Button(ctrl, text="Clear results", command=self.clear_search_results)
        # Initialise Search controls state
        self._sync_search_state()
        self.clear_btn.grid(row=0, column=12, sticky="w", padx=(0, 14))

        self.search_count_var = tk.StringVar(value="")
        ttk.Label(ctrl, textvariable=self.search_count_var).grid(row=0, column=13, sticky="w")

# Criteria grid (core stats)
        grid = ttk.LabelFrame(f, text="Core attributes (minimums)", padding=10)
        grid.grid(row=2, column=0, sticky="nsew")

        # Two-column layout to match the Player tab:
        # Left column:  Speed, Control, Tackling, Passing, Heading, Shooting, Marking, Vision
        # Right column: Experience, Stamina, Fitness, Freshness, Influence, Attitude, Reliability, Total score
        for c in range(4):
            grid.columnconfigure(c, weight=1)

        self.search_min_vars = {}

        left_stats = [
            ("Speed", "Speed"),
            ("Control", "Control"),
            ("Tackling", "Tackling"),
            ("Passing", "Passing"),
            ("Heading", "Heading"),
            ("Shooting", "Shooting"),
            ("Marking", "Marking"),
            ("Vision", "Vision"),
        ]
        right_stats = [
            ("Experience", "Experience"),
            ("Stamina", "Stamina"),
            ("Fitness", "Fitness"),
            ("Freshness", "Freshness (0x2A, in-game)"),
            ("Influence", "Influence"),
            ("Attitude", "Attitude"),
            ("Reliability", "Reliability"),
            ("__TOTAL__", "Total score (attrs + morale 10 - negatives)"),
        ]

        for r in range(8):
            # Left side
            key_l, label_l = left_stats[r]
            ttk.Label(grid, text=label_l).grid(row=r, column=0, sticky="w")
            v_l = tk.StringVar(value="")
            ttk.Entry(grid, textvariable=v_l, width=5).grid(row=r, column=1, sticky="w", padx=(6, 14), pady=2)
            self.search_min_vars[key_l] = v_l

            # Right side
            key_r, label_r = right_stats[r]
            ttk.Label(grid, text=label_r).grid(row=r, column=2, sticky="w")
            if key_r == "__TOTAL__":
                # Total score uses its own variable (not 0-10)
                ttk.Entry(grid, textvariable=self.search_total_min, width=6).grid(row=r, column=3, sticky="w", padx=(6, 14), pady=2)
            else:
                v_r = tk.StringVar(value="")
                ttk.Entry(grid, textvariable=v_r, width=5).grid(row=r, column=3, sticky="w", padx=(6, 14), pady=2)
                self.search_min_vars[key_r] = v_r

        # Enable search button once a PLAYER file is loaded
        # (we call _sync_search_state from open file handlers too).

    def _sync_search_state(self):
        # Keep Search UI always visible/legible. Handlers already guard against missing data.
        # We only toggle Clear-results availability based on whether we're currently in search mode.
        if hasattr(self, "search_btn"):
            try:
                self.search_btn.config(state="normal")
            except Exception:
                pass
        if hasattr(self, "clear_btn"):
            try:
                self.clear_btn.config(state=("normal" if getattr(self, "search_mode", False) else "disabled"))
            except Exception:
                pass

    def _stats_from_rec(self, rec: bytes) -> dict:
        passing, shooting = get_packed_pair(rec[0x20])
        stamina, heading = get_packed_pair(rec[0x24])
        vision, tackling = get_packed_pair(rec[0x26])
        rel, infl = get_packed_pair(rec[0x28])
        att, exp = get_packed_pair(rec[0x2B])
        spd, mark = get_packed_pair(rec[0x2D])
        return {
            "Passing": passing,
            "Shooting": shooting,
            "Control": rec[0x22],
            "Fitness": rec[0x23],
            "Stamina": stamina,
            "Heading": heading,
            "Vision": vision,
            "Tackling": tackling,
            "Reliability": rel,
            "Influence": infl,
            "Attitude": att,
            "Experience": exp,
            "Speed": spd,
            "Marking": mark,
                    "Freshness": rec[0x2A],
        }

    def run_search(self):
        # Determine scope: by default we search the entire loaded DB (both halves).
        # Users can restrict to the currently active player file for custom/advanced usage.
        try:
            current_only = bool(self.search_current_file_only.get())
        except Exception:
            current_only = False

        # Collect search sources (data buffer + club->squad offset map).
        sources = []
        if current_only:
            if self.data is None:
                messagebox.showinfo("Search", "Open a PLAYER*.DAT first.")
                return
            sources.append((self.league_name, self.data, dict(self.club_to_offset)))
        else:
            # Prefer full DB if available (base DB mode and save-slot DB mode)
            if (getattr(self, 'db_player1_data', None) is not None and
                    getattr(self, 'db_player2_data', None) is not None and
                    getattr(self, 'db_mode', False)):
                # Save-slot DB mode: build club->offset maps by TEAM_ID resolved roster location.
                try:
                    if not getattr(self, 'clubs_index_to_teamid', None) or not getattr(self, 'teamid_to_rosterloc', None):
                        self._ensure_clubs_teamid_identity_map()
                        self._rebuild_teamid_to_rosterloc()
                except Exception:
                    pass

                prem_map = {}
                div1_map = {}

                for team_slot in range(46):
                    club_name = self._canonical_club_name_for_team_slot(team_slot)
                    if not club_name:
                        continue
                    try:
                        _tid, file_key, roster_slot = self._resolve_team_context_from_slot(team_slot)
                    except Exception:
                        file_key = None
                        roster_slot = None

                    if file_key == "team1":
                        prem_map[club_name] = int(roster_slot) * SQUAD_BYTES
                    elif file_key == "team2":
                        div1_map[club_name] = int(roster_slot) * SQUAD_BYTES
                    else:
                        # fallback to legacy split if resolution fails
                        if team_slot < 22:
                            prem_map[club_name] = int(team_slot) * SQUAD_BYTES
                        else:
                            div1_map[club_name] = int(team_slot - 22) * SQUAD_BYTES

                sources.append(("Premier League", self.db_player1_data, prem_map))
                sources.append(("1st Division", self.db_player2_data, div1_map))

            else:
                # Base DB mode (or partial DB): use league lists
                if getattr(self, 'db_player1_data', None) is not None:
                    pl = playable_clubs_for_league(self.all_clubs, "Premier League")
                    sources.append(("Premier League", self.db_player1_data,
                                    {name: i * SQUAD_BYTES for i, (name, _rep, _idx) in enumerate(pl)}))
                if getattr(self, 'db_player2_data', None) is not None:
                    d1 = playable_clubs_for_league(self.all_clubs, "1st Division")
                    sources.append(("1st Division", self.db_player2_data,
                                    {name: i * SQUAD_BYTES for i, (name, _rep, _idx) in enumerate(d1)}))

            # Fallback: single loaded file
            if not sources:
                if self.data is None:
                    messagebox.showinfo("Search", "Open a PLAYER*.DAT first.")
                    return
                sources.append((self.league_name, self.data, dict(self.club_to_offset)))
        # Optional name query (matches first or second name; case-insensitive substring)
        name_q = (self.search_name.get() if hasattr(self, "search_name") else "").strip().lower()

        # Optional age filter (blank = ignore)
        age_min = None
        age_max = None
        age_min_raw = (self.search_age_min.get() if hasattr(self, 'search_age_min') else '').strip()
        age_max_raw = (self.search_age_max.get() if hasattr(self, 'search_age_max') else '').strip()
        if age_min_raw != '':
            try:
                age_min = int(age_min_raw)
            except ValueError:
                messagebox.showerror("Search", f"Invalid Age â¥: '{age_min_raw}'. Use an integer or leave blank.")
                return
        if age_max_raw != '':
            try:
                age_max = int(age_max_raw)
            except ValueError:
                messagebox.showerror("Search", f"Invalid Age â¤: '{age_max_raw}'. Use an integer or leave blank.")
                return
        if (age_min is not None) and (age_max is not None) and (age_min > age_max):
            messagebox.showerror("Search", f"Age â¥ ({age_min}) cannot be greater than Age â¤ ({age_max}).")
            return


        # Parse minimum thresholds (blank = ignore)
        mins = {}
        for k, v in self.search_min_vars.items():
            s = (v.get() or "").strip()
            if s == "":
                continue
            try:
                mins[k] = max(0, min(15, int(s)))
            except ValueError:
                messagebox.showerror("Search", f"Invalid value for {k}: '{s}'. Use 0â15 or leave blank.")
                return

        # Total score minimum (blank = ignore)
        total_min_raw = (self.search_total_min.get() if hasattr(self, 'search_total_min') else '').strip()
        total_min = None
        if total_min_raw != '':
            try:
                total_min = int(total_min_raw)
            except ValueError:
                messagebox.showerror('Search', f"Invalid Total score â¥: '{total_min_raw}'. Use an integer or leave blank.")
                return
        if (not mins) and (total_min is None) and (name_q == "") and (age_min is None) and (age_max is None):
            messagebox.showinfo("Search", "Enter at least one minimum attribute value, Total score â¥, a Name query, or an Age filter (or use Clear results).")
            return

        # Required matches setting
        req_raw = (self.search_req.get() or "All").strip()
        req_n = None
        if req_raw.lower() != "all":
            try:
                req_n = max(1, int(req_raw))
            except ValueError:
                req_n = None

        # Position filter
        pos_filter = (self.search_pos.get() or "Any").strip()

        results = []

        # Iterate all players across the chosen sources
        for src_league, src_data, src_club_to_off in sources:
            # club_to_offset gives squad byte offsets for each club in this league.
            for club_name, squad_off in src_club_to_off.items():
                base_rec = squad_off // REC_SIZE
                for slot in range(SQUAD_SIZE):
                    rec_idx = base_rec + slot
                    rec = bytes(src_data[self._rec_slice(rec_idx)])
                    total_score = self._compute_total_score(rec)

                    # skip vacant/blank
                    fn = get_ascii(rec, 0x0C, 6).strip()
                    sn = get_ascii(rec, 0x00, 12).strip()
                    pos = POS_LABELS.get(rec[0x1C], None)
                    st = rec[0x1D]

                    # Name filter (case-insensitive substring match on first/second/full name)
                    if name_q:
                        full_nm = f"{fn} {sn}".strip().lower()
                        if (name_q not in fn.lower()) and (name_q not in sn.lower()) and (name_q not in full_nm):
                            continue

                    # Age filter (computed from record)
                    try:
                        age_val = AGE_BASE - rec[0x1E]
                    except Exception:
                        age_val = None
                    if age_val is not None:
                        if age_min is not None and age_val < age_min:
                            continue
                        if age_max is not None and age_val > age_max:
                            continue

                    if (fn == "" and sn == "") or rec[0x1C] == 0x07 or st == 0x0C:
                        continue
                    if pos_filter != "Any" and pos != pos_filter:
                        continue

                    stats = self._stats_from_rec(rec)
                    matches = 0
                    # Hard filter on total score if specified
                    if total_min is not None and total_score < total_min:
                        continue
                    # Count total score as a matched criterion for the match counter display
                    if total_min is not None:
                        matches += 1
                    for k, minv in mins.items():
                        if int(stats.get(k, 0)) >= minv:
                            matches += 1

                    needed = len(mins) if req_n is None else min(req_n, len(mins))
                    if matches >= needed:
                        name = f"{fn} {sn}".strip()
                        # Include league tag if searching entire DB, to make results clearer.
                        league_tag = "" if current_only else f"[{src_league}] "
                        label = f"{league_tag}TS:{total_score}  {club_name} â {name} ({pos})  [{matches}/{len(mins)}]"
                        results.append((club_name, slot, rec_idx, label))

        # Sort results: most matches first, then club, then name
        results.sort(key=lambda t: (-int(re.search(r"\[(\d+)/", t[3]).group(1)) if re.search(r"\[(\d+)/", t[3]) else 0,
                                    t[0], t[3]))

        self.search_results = results
        self.search_mode = True
        self.player_list.delete(0, tk.END)
        for _club, _slot, _rec_idx, label in results:
            self.player_list.insert(tk.END, label)
        self.display_to_slot = []  # not used in search mode

        self.search_count_var.set(f"{len(results)} match(es)")
        self.clear_btn.config(state="normal")
        self._sync_search_state()
        if current_only:
            self.status_var.set(f"Search results â {self.league_name}")
        else:
            self.status_var.set("Search results â Entire DB")

        # Disable apply/god until a player is selected
        self.apply_btn.config()
        self.reset_btn.config()
        self.revert_btn.config()
        self.god_btn.config()
        if hasattr(self, "god15_btn"):
            self.god15_btn.config()
        if hasattr(self, 'god_btn_attr'):
            self.god_btn_attr.config()

    def clear_search_results(self, silent: bool = False):
        """
        Exit search mode and restore the normal 20-man squad view for the currently selected club.
        """
        if not getattr(self, "search_mode", False):
            return
        self.search_mode = False
        self.search_results = []
        self.search_count_var.set("")
        self.clear_btn.config()
        self._sync_search_state()

        # Restore list for current club if possible
        club = self.current_club or self.team_var.get()
        if club and club in self.club_to_offset and self.data is not None:
            self._populate_player_list(self.club_to_offset[club])
            if not silent:
                self.status_var.set(f"{display_name} â {self.league_name}")
        else:
            self.player_list.delete(0, tk.END)
            if not silent:
                self.status_var.set("Search cleared.")

    def _build_team_tab(self):
        f = self.tab_team
        self.t_teamname = tk.StringVar()
        self.t_manager = tk.StringVar()
        self.t_stadium = tk.StringVar()
        self.t_city = tk.StringVar()
        self.t_nick = tk.StringVar()
        self.t_rep = tk.StringVar()
        self.t_col1 = tk.StringVar()
        self.t_col2 = tk.StringVar()
        self.t_budget = tk.StringVar()
        self.t_control = tk.StringVar()

        r = 0
        tn_row = ttk.Frame(f)
        self.teamname_entry = ttk.Entry(tn_row, textvariable=self.t_teamname)
        self.teamname_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._row(f, r, "Team name", tn_row); r += 1
        self._sync_teamname_widgets()
        self._row(f, r, "Control (derived)", ttk.Label(f, textvariable=self.t_control)); r += 1
        self._row(f, r, "Manager name (effective)", ttk.Entry(f, textvariable=self.t_manager)); r += 1
        self._row(f, r, "Stadium (0x2A, 16)", ttk.Entry(f, textvariable=self.t_stadium)); r += 1
        self._row(f, r, "City/Area (0x3A, 16)", ttk.Entry(f, textvariable=self.t_city)); r += 1
        self._row(f, r, "Nickname (0x4A, 16)", ttk.Entry(f, textvariable=self.t_nick)); r += 1
        self._row(f, r, "Club reputation (0x09B)", ttk.Entry(f, textvariable=self.t_rep)); r += 1
        self._row(f, r, "Header colour 1 (0x09C)", self._make_colour_editor(f, self.t_col1)); r += 1
        self._row(f, r, "Header colour 2 (0x09D)", self._make_colour_editor(f, self.t_col2)); r += 1

        # Palette picker + examples
        pick = ttk.Frame(f)
        pick.grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 0))
        r += 1
        self._row(f, r, "Transfer budget Â£000s (0x0DC BE)", ttk.Entry(f, textvariable=self.t_budget)); r += 1

        btns = ttk.Frame(f)
        btns.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.team_apply_btn = ttk.Button(btns, text="Apply Changes", command=self.apply_team_changes, )
        self.team_apply_btn.pack(side=tk.LEFT)
        self.team_reset_btn = ttk.Button(btns, text="Reset", command=self.reset_current_team, )
        self.team_reset_btn.pack(side=tk.LEFT, padx=(8, 0))
        self.team_revert_btn = ttk.Button(btns, text="Revert", command=self.revert_current_team, )
        self.team_revert_btn.pack(side=tk.LEFT, padx=(8, 0))

        ttk.Label(
            f,
            text="TEAM*.DAT uses fixed 0x200 team blocks. Budget is big-endian and stored in Â£000s.",
            wraplength=520
        ).grid(row=r+1, column=0, columnspan=2, sticky="w", pady=(10, 0))

        # ---- Crests (tidy user UI) ----
        crest_box = ttk.LabelFrame(f, text="Crests", padding=8)
        crest_box.grid(row=r+2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        crest_box.columnconfigure(0, weight=1)
        crest_box.columnconfigure(1, weight=1)

        leftc = ttk.Frame(crest_box)
        leftc.grid(row=0, column=0, sticky="n")
        ttk.Label(leftc, text="Current Team Crest").pack(anchor="w")
        self._crest_before_canvas = tk.Canvas(leftc, width=78*4, height=64*4, bg="#222222", highlightthickness=1, highlightbackground="#555555")
        self._crest_before_canvas.pack(pady=(6, 0))

        self._crest_after_frame = ttk.Frame(crest_box)
        self._crest_after_frame.grid(row=0, column=1, sticky="n")
        ttk.Label(self._crest_after_frame, text="Edited Crest (Preview)").pack(anchor="w")
        self._crest_after_canvas = tk.Canvas(self._crest_after_frame, width=78*4, height=64*4, bg="#222222", highlightthickness=1, highlightbackground="#555555")
        self._crest_after_canvas.pack(pady=(6, 0))

        crest_btns = ttk.Frame(crest_box)
        crest_btns.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        # View-mode entry point (always visible)
        self._btn_edit_crest = ttk.Button(crest_btns, text="Edit Crest", command=self._on_edit_crest_primary_clicked)
        self._btn_edit_crest.pack(side=tk.LEFT)

        # Crest status badge (read-only)
        self._crest_status_var = tk.StringVar(value="Disk")
        self._lbl_crest_status = ttk.Label(crest_btns, textvariable=self._crest_status_var)
        self._lbl_crest_status.pack(side=tk.LEFT, padx=(8, 0))

        # Edit-mode tools (hidden until Edit Crest is clicked)
        self._crest_btns_edit = ttk.Frame(crest_btns)
        self._crest_btns_edit.pack(side=tk.LEFT, padx=(8, 0))

        self._btn_export_png = ttk.Button(self._crest_btns_edit, text="Export Crest PNGâ¦", command=self.export_team_crest_png)
        self._btn_export_png.pack(side=tk.LEFT)

        self._btn_import_png = ttk.Button(self._crest_btns_edit, text="Import Crest PNGâ¦", command=self.import_team_crest_png)
        self._btn_import_png.pack(side=tk.LEFT, padx=(8, 0))

        self._btn_import_ai = ttk.Button(self._crest_btns_edit, text="Import AI Crestâ¦", command=self._on_ai_import_crest_clicked)
        self._btn_import_ai.pack(side=tk.LEFT, padx=(8, 0))

        self._btn_preview_crest = ttk.Button(self._crest_btns_edit, text="Preview Changes", command=self._preview_crest_edits)
        self._btn_preview_crest.pack(side=tk.LEFT, padx=(8, 0))

        self._btn_revert_crest = ttk.Button(self._crest_btns_edit, text="Revert Changes", command=self._revert_crest_edits)
        self._btn_revert_crest.pack(side=tk.LEFT, padx=(8, 0))
        # Crest Cleanup panel is deferred until later in the UI pipeline

        # Panel 2 (AI Import Settings) â hidden until the user clicks "Import AI Crestâ¦"
        self._ai_panel2_shown = False
        self._ai_import_settings = ttk.LabelFrame(crest_box, text="AI Import Settings (import-time only)")
        self._ai_import_settings.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self._ai_import_settings.grid_remove()
        self._ai_import_settings.columnconfigure(1, weight=1)

        # Vars (created here so pipeline helpers can read them)
        self.ai_layout_var = tk.StringVar(value="Auto")
        self.ai_bg_detect_var = tk.StringVar(value="No Change")
        self.ai_bg_tol_var = tk.IntVar(value=30)

        ttk.Label(self._ai_import_settings, text="Layout").grid(row=2, column=0, sticky="w", padx=(8, 6), pady=(6, 2))
        self._ai_layout_combo = ttk.Combobox(self._ai_import_settings, textvariable=self.ai_layout_var, values=CREST_LAYOUT_OPTIONS, state="readonly", width=18)
        self._ai_layout_combo.grid(row=0, column=1, sticky="w", padx=(0, 8), pady=(6, 2))

        ttk.Label(self._ai_import_settings, text="Set Background As").grid(row=2, column=0, sticky="w", padx=(8, 6), pady=(2, 2))
        bg_names = [n for (n, _idx) in CREST_BG_OPTIONS]
        self._ai_bg_detect_combo = ttk.Combobox(self._ai_import_settings, textvariable=self.ai_bg_detect_var, values=bg_names, state="readonly", width=18)
        self._ai_bg_detect_combo.grid(row=1, column=1, sticky="w", padx=(0, 8), pady=(2, 2))

        ttk.Label(self._ai_import_settings, text="Background Tolerance").grid(row=2, column=0, sticky="w", padx=(8, 6), pady=(2, 6))
        self._ai_bg_tol = ttk.Scale(self._ai_import_settings, from_=0, to=100, orient="horizontal", command=lambda _v: None)
        self._ai_bg_tol.grid(row=2, column=1, sticky="ew", padx=(0, 8), pady=(2, 6))
        # Tooltip (only meaningful once controls are locked after import)
        try:
            tip = "Revert and re-import to change these settings."
            self._tooltips.append(_HoverTooltip(self._ai_layout_combo, tip))
            self._tooltips.append(_HoverTooltip(self._ai_bg_detect_combo, tip))
            self._tooltips.append(_HoverTooltip(self._ai_bg_tol, tip))
        except Exception:
            pass

        try:
            self._ai_bg_tol.set(int(self.ai_bg_tol_var.get()))
        except Exception:
            self._ai_bg_tol.set(30)

        # Hide by default (progressive disclosure)
        self._ai_import_settings.grid_remove()

        # Panel 3 (Post-Import Refinement) â visible in edit mode, enabled only after AI import.
        self._crest_refine_panel = ttk.LabelFrame(crest_box, text="Post-Import Refinement")
        self._crest_refine_panel.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        # Hidden until an indexed crest exists (AI import or PNG import)
        self._crest_refine_panel.grid_remove()
        self._crest_refine_panel.columnconfigure(1, weight=1)

        # Vars (named to match existing preview_map_changes wiring)
        self._bg_choice = tk.StringVar(value="No Change")
        self._chk_simplify_var = tk.BooleanVar(value=False)
        self._simplify_n = tk.StringVar(value="12")
        self._chk_speckle_var = tk.BooleanVar(value=False)
        self._speckle_strength = tk.StringVar(value="Low")

        ttk.Label(self._crest_refine_panel, text="Change Background").grid(row=2, column=0, sticky="w", padx=(8, 6), pady=(6, 2))
        bg_names2 = [n for (n, _idx) in CREST_BG_OPTIONS]
        self._ref_bg_combo = ttk.Combobox(self._crest_refine_panel, textvariable=self._bg_choice, values=bg_names2, state="readonly", width=18)
        self._ref_bg_combo.grid(row=0, column=1, sticky="w", padx=(0, 8), pady=(6, 2))

        self._ref_simplify_chk = ttk.Checkbutton(self._crest_refine_panel, text="Simplify Colours", variable=self._chk_simplify_var)
        self._ref_simplify_chk.grid(row=2, column=0, sticky="w", padx=(8, 6), pady=(2, 2))
        self._ref_simplify_combo = ttk.Combobox(self._crest_refine_panel, textvariable=self._simplify_n, values=["4","6","8","12","16","24"], state="readonly", width=6)
        self._ref_simplify_combo.grid(row=1, column=1, sticky="w", padx=(0, 8), pady=(2, 2))

        self._ref_speckle_chk = ttk.Checkbutton(self._crest_refine_panel, text="Clean Small Speckles", variable=self._chk_speckle_var)
        self._ref_speckle_chk.grid(row=2, column=0, sticky="w", padx=(8, 6), pady=(2, 6))
        self._ref_speckle_combo = ttk.Combobox(self._crest_refine_panel, textvariable=self._speckle_strength, values=["Low","Medium","High"], state="readonly", width=10)
        self._ref_speckle_combo.grid(row=2, column=1, sticky="w", padx=(0, 8), pady=(2, 6))

        self._crest_refine_widgets = [
            self._ref_bg_combo,
            self._ref_simplify_chk,
            self._ref_simplify_combo,
            self._ref_speckle_chk,
            self._ref_speckle_combo,
        ]

        # Hidden until crest editing mode is entered
        self._crest_refine_panel.grid_remove()

        self._crest_after_frame.grid_remove()
        self._crest_ui_ready = True
        # Apply master crest palette + palette override for accurate crest colours
        try:
            self._autoload_master_palette_for_crests()
        except Exception:
            pass
        try:
            self.crest_palette_on.set(True)
        except Exception:
            pass

        self._update_crest_controls_state()
        self._update_team_crest_previews()



    def _build_mgr_tab(self):
        f = self.tab_mgr
        self.m_sel_var = tk.StringVar()
        self.m_name = tk.StringVar()
        self.m_rep = tk.StringVar()
        self.m_class = tk.StringVar()
        self.m_controlled_team_name = tk.StringVar()
        self.m_wins = tk.StringVar()
        self.m_draws = tk.StringVar()
        self.m_loss1 = tk.StringVar()
        self.m_loss2 = tk.StringVar()
        self.m_streak_w = tk.StringVar()
        self.m_streak_l = tk.StringVar()
        self.m_wins = tk.StringVar()
        self.m_draws = tk.StringVar()
        self.m_unk16 = tk.StringVar()
        self.m_unk17 = tk.StringVar()
        self.m_3032 = tk.StringVar()

        top = ttk.Frame(f)
        top.pack(fill=tk.X)
        ttk.Label(top, text="Manager record").pack(side=tk.LEFT)
        self.mgr_combo = ttk.Combobox(top, state="readonly", textvariable=self.m_sel_var, values=[])
        self.mgr_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0))
        self.mgr_combo.bind("<<ComboboxSelected>>", lambda e: self.on_select_manager())

        form = ttk.Frame(f)
        form.pack(fill=tk.BOTH, expand=True, pady=(10, 0))

        r = 0
        self._row(form, r, "Name (0x00, 20)", ttk.Entry(form, textvariable=self.m_name)); r += 1
        self._row(form, r, "Reputation (0x14)", ttk.Entry(form, textvariable=self.m_rep)); r += 1
        self._row(form, r, "Controlled TeamID (0x15)", ttk.Entry(form, textvariable=self.m_class)); r += 1
        self._row(form, r, "Controlled team (derived)", ttk.Label(form, textvariable=self.m_controlled_team_name)); r += 1

        ttk.Separator(form, orient=tk.HORIZONTAL).grid(row=r, column=0, columnspan=2, sticky="ew", pady=10); r += 1

        self._row(form, r, "Season losses A (0x28)", ttk.Entry(form, textvariable=self.m_loss1)); r += 1
        self._row(form, r, "Season losses B (0x2C)", ttk.Entry(form, textvariable=self.m_loss2)); r += 1
        self._row(form, r, "Win streak (0x3E)", ttk.Entry(form, textvariable=self.m_streak_w)); r += 1
        self._row(form, r, "Loss streak (0x3F)", ttk.Entry(form, textvariable=self.m_streak_l)); r += 1

        btns = ttk.Frame(f)
        btns.pack(fill=tk.X, pady=(10, 0))
        self.mgr_apply_btn = ttk.Button(btns, text="Apply MANAGER changes", command=self.apply_manager_changes, )
        self.mgr_apply_btn.pack(side=tk.LEFT)
        self.mgr_reset_btn = ttk.Button(btns, text="Reset", command=self.reset_current_manager_from_buffer, )
        self.mgr_reset_btn.pack(side=tk.LEFT, padx=(8, 0))
        self.mgr_revert_btn = ttk.Button(btns, text="Revert", command=self.revert_current_manager, )
        self.mgr_revert_btn.pack(side=tk.LEFT, padx=(8, 0))

        ttk.Separator(btns, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        ttk.Button(btns, text="Take Control (selected team)", command=self.on_take_control_selected_team).pack(side=tk.LEFT)
        ttk.Button(btns, text="Resign", command=self.on_resign_manager_control).pack(side=tk.LEFT, padx=(8,0))

        ttk.Label(
            f,
            text="MANAGERS.DAT record size is fixed at 0x40 bytes per record. Offsets used: name 0x00, rep 0x14, controlled TeamID 0x15, losses 0x28/0x2C, streak 0x3E/0x3F, wins 0x56, draws 0x58.",
            wraplength=520
        ).pack(anchor="w", pady=(8, 0))

    def _infer_manager_rec_size(self, raw: bytes) -> int:
        # Try common fixed sizes that are >= known minimum, choose smallest that divides file length.
        candidates = [0x5A, 0x5C, 0x60, 0x64, 0x68, 0x70, 0x80, 0x90, 0xA0, 0x100]
        candidates = [c for c in candidates if c >= MAN_MIN_REC_SIZE and (len(raw) % c == 0)]
        if candidates:
            return min(candidates)
        # Fallback: if file length is multiple of 0x10-ish, pick closest that keeps at least 2 records
        for c in range(MAN_MIN_REC_SIZE, MAN_MIN_REC_SIZE + 0x80):
            if len(raw) % c == 0:
                return c
        # Last resort: assume minimal size
        return MAN_MIN_REC_SIZE

    def _load_managers_file_from_path(self, p: Path):
        """Load a MANAGERS*.DAT file from a given path without prompting."""
        raw = Path(p).read_bytes()
        self.man_rec_size = MAN_REC_SIZE
        if (len(raw) % MAN_REC_SIZE) != 0:
            raise ValueError(f"Invalid MANAGERS.DAT length for 0x40-byte records. File size={len(raw)} is not divisible by {MAN_REC_SIZE}.")
        self.managers_path = Path(p)
        self.managers_data = bytearray(raw)
        self.managers_disk_data = bytearray(raw)
        nrecs = len(self.managers_data) // self.man_rec_size
        vals = []
        for i in range(nrecs):
            rec = bytes(self.managers_data[i*self.man_rec_size:(i+1)*self.man_rec_size])
            nm = get_ascii(rec, MAN_OFF_NAME, MAN_LEN_NAME)
            if not nm.strip():
                nm = "EMPTY"
            vals.append(f"{i:02d}  {nm}")
        try:
            self.mgr_combo["values"] = vals
            if vals:
                self.mgr_combo.current(0)
                self.on_select_manager()
        except Exception:
            pass
        try:
            self.file_menu.entryconfig("Save MANAGERS", state="normal")
            self.file_menu.entryconfig("Save MANAGERS Asâ¦", state="normal")
        except Exception:
            pass
        try:
            self.status_var.set(f"Loaded {self.managers_path.name} ({nrecs} managers, rec=0x{self.man_rec_size:X}).")
        except Exception:
            pass
        self._sync_search_state()

    def open_managers_file(self):
        self._enter_manual_mode_clear_db("opened MANAGERS file")

        try:
            p = filedialog.askopenfilename(
                title="Open MANAGERS.DAT / MANAGERL.DAT / MANAGER.DAT",
                filetypes=[("DAT files", "*.DAT"), ("All files", "*.*")]
            )
            if not p:
                return
            try:
                self._load_managers_file_from_path(Path(p))
            except Exception as e:
                messagebox.showerror("Invalid MANAGERS file", str(e))
                return


        except Exception as e:
            import traceback
            messagebox.showerror("open_managers_file error", f"Failed: {e}\n\n{traceback.format_exc()}")

        # Ensure search UI stays in sync after loading managers (no-op if not in search mode)
        self._sync_search_state()

    def save_managers_file(self):
        if not self.managers_path or self.managers_data is None:
            return
        self.managers_path.write_bytes(bytes(self.managers_data))
        self.status_var.set(f"Saved MANAGERS to {self.managers_path.name}")

    def save_managers_as(self):
        if self.managers_data is None:
            return
        p = filedialog.asksaveasfilename(
            title="Save MANAGERS As",
            defaultextension=".DAT",
            filetypes=[("DAT files", "*.DAT"), ("All files", "*.*")]
        )
        if not p:
            return
        Path(p).write_bytes(bytes(self.managers_data))
        self.status_var.set(f"Saved MANAGERS as {Path(p).name}")

    def on_select_manager(self):
        if self.managers_data is None or self.man_rec_size is None:
            self.current_manager_index = None
            self.mgr_apply_btn.config()
            self.mgr_reset_btn.config()
            self.mgr_revert_btn.config()
            return
        sel = self.mgr_combo.current()
        if sel < 0:
            return
        self.current_manager_index = sel
        self._load_manager_record(sel)
        self.mgr_apply_btn.config(state="normal")
        self.mgr_reset_btn.config(state="normal")
        self.mgr_revert_btn.config(state="normal")

    def _mgr_slice(self, idx: int) -> slice:
        off = idx * self.man_rec_size
        return slice(off, off + self.man_rec_size)

    def _load_manager_record(self, idx: int):
        # Load precedence: per-record staged snapshot (after Apply) -> applied-file snapshot -> current working buffer
        if hasattr(self, 'managers_staged_records') and idx in self.managers_staged_records:
            rec = bytes(self.managers_staged_records[idx])
        elif getattr(self, "managers_applied_data", None) is not None:
            rec = bytes(self.managers_applied_data[self._mgr_slice(idx)])
        else:
            rec = bytes(self.managers_data[self._mgr_slice(idx)])
        self.m_name.set(get_ascii(rec, MAN_OFF_NAME, MAN_LEN_NAME))
        rep = _safe_u8(rec, MAN_OFF_REP)
        cls = _safe_u8(rec, MAN_OFF_CLASS)
        self.m_rep.set("" if rep is None else str(rep))
        self.m_class.set("" if cls is None else str(cls))
        try:
            self._update_manager_controlled_team_derived()
        except Exception:
            pass

        b16 = _safe_u8(rec, 0x16)
        b17 = _safe_u8(rec, 0x17)
        self.m_unk16.set("" if b16 is None else str(b16))
        self.m_unk17.set("" if b17 is None else str(b17))

        self.m_3032.set(f"{rec[0x30]:02X} {rec[0x31]:02X} {rec[0x32]:02X}")

        sw = _safe_u8(rec, MAN_OFF_STREAK_WINS)
        sl = _safe_u8(rec, MAN_OFF_STREAK_LOSSES)
        self.m_streak_w.set("" if sw is None else str(sw))
        self.m_streak_l.set("" if sl is None else str(sl))

        w = _safe_u8(rec, MAN_OFF_SEASON_WINS)
        d = _safe_u8(rec, MAN_OFF_SEASON_DRAWS)
        self.m_wins.set("" if w is None else str(w))
        self.m_draws.set("" if d is None else str(d))

    def apply_manager_changes(self):
        if self.current_manager_index is None:
            return
        idx = self.current_manager_index
        sl = self._mgr_slice(idx)
        rec = bytearray(self.managers_data[sl])

        set_ascii(rec, MAN_OFF_NAME, MAN_LEN_NAME, self.m_name.get())

        def put_u8(off, sval):
            try:
                v = int(str(sval).strip() or "0")
            except Exception:
                v = 0
            if 0 <= off < len(rec):
                rec[off] = v & 0xFF

        put_u8(MAN_OFF_REP, self.m_rep.get())
        put_u8(MAN_OFF_CLASS, self.m_class.get())
        put_u8(0x16, self.m_unk16.get())
        put_u8(0x17, self.m_unk17.get())

        parts = str(self.m_3032.get()).strip().split()
        if len(parts) == 3:
            try:
                if 0x30 < len(rec): rec[0x30] = int(parts[0], 16) & 0xFF
                if 0x31 < len(rec): rec[0x31] = int(parts[1], 16) & 0xFF
                if 0x32 < len(rec): rec[0x32] = int(parts[2], 16) & 0xFF
            except Exception:
                pass

        put_u8(MAN_OFF_STREAK_WINS, self.m_streak_w.get())
        put_u8(MAN_OFF_STREAK_LOSSES, self.m_streak_l.get())
        put_u8(MAN_OFF_SEASON_WINS, self.m_wins.get())
        put_u8(MAN_OFF_SEASON_DRAWS, self.m_draws.get())

        self.managers_data[sl] = rec
        # Update applied-file snapshot used by Reset semantics
        if getattr(self, 'managers_applied_data', None) is None:
            self.managers_applied_data = bytearray(self.managers_data)
        else:
            self.managers_applied_data[sl] = rec
        # Mark this record as staged/applied for per-record Reset semantics
        if not hasattr(self, 'managers_staged_records'):
            self.managers_staged_records = {}
        self.managers_staged_records[idx] = bytes(rec)
        self.status_var.set("Manager record updated (not yet saved)")

    def _update_manager_controlled_team_derived(self):
        """Derived controlled team name (promo/relegation safe).

        MAN_OFF_CLASS is a *dynamic English slot* (0..45):
          - 0..21  => TEAM1 roster slot
          - 22..45 => TEAM2 roster slot (slot-22)
        We must resolve: dyn_slot -> TeamID (TEAM[0x99]) -> CLUBS name.
        """
        try:
            dyn_slot = int(str(self.m_class.get()).strip() or "0")
        except Exception:
            dyn_slot = 0

        name = "(none)"
        if dyn_slot == 0x63:
            name = "(none)"
        elif 0 <= dyn_slot <= 45:
            try:
                # Reuse the already-correct promo/releg resolver used by cup fixtures
                name = str(self._fixtures_resolve_cup_team(int(dyn_slot)))
            except Exception:
                name = f"Slot {dyn_slot}"
        else:
            name = f"Slot {dyn_slot}"

        try:
            self.m_controlled_team_name.set(name)
        except Exception:
            pass


    def _team_buffers(self):
        """
        Return (team1_buf, team2_buf) for playable teams.

        Locked behaviour (promotion/releg safe):
        - Base DB mode: db_team1_data/db_team2_data
        - Slot DB mode: MUST return the TEAM1{S/T/U/V}/TEAM2{S/T/U/V} pair if those are what were loaded.
          Detect via db_team1_path/db_team2_path filenames first (most deterministic).
          Then fall back to other known holders.
        - Manual mode: team_data/team2_data
        """
        def _is_buf(x):
            rs = TEAM_REC_SIZE if "TEAM_REC_SIZE" in globals() else 0x200
            return isinstance(x, (bytes, bytearray)) and len(x) >= rs

        def _upname(p):
            try:
                return (getattr(p, "name", "") or "").upper()
            except Exception:
                return ""

        try:
            src = str(getattr(self, "db_source", "") or "")
        except Exception:
            src = ""

        # --- Slot DB mode ---
        if src.lower().startswith("slot:"):
            slot = src.split(":", 1)[1].strip().upper()[:1]  # S/T/U/V
            want1 = f"TEAM1{slot}.DAT" if slot else ""
            want2 = f"TEAM2{slot}.DAT" if slot else ""

            # 1) Deterministic best: db_team* if their paths match the slot filenames
            b1 = getattr(self, "db_team1_data", None)
            b2 = getattr(self, "db_team2_data", None)
            n1 = _upname(getattr(self, "db_team1_path", None))
            n2 = _upname(getattr(self, "db_team2_path", None))
            if want1 and want2 and n1 == want1 and n2 == want2 and _is_buf(b1) and _is_buf(b2):
                return b1, b2

            # 2) Next: explicit slot buffers (some loaders store TEAM1S/TEAM2S here)
            s1 = getattr(self, "team1_data", None)
            s2 = getattr(self, "team2_data", None)
            if _is_buf(s1) and _is_buf(s2):
                return s1, s2

            # 3) Next: routed active buffers (only if BOTH exist)
            t1 = getattr(self, "team_data", None)
            t2 = getattr(self, "team2_data", None)
            if _is_buf(t1) and _is_buf(t2):
                return t1, t2

            # 4) Last resort: if db buffers are at least valid, use them
            if _is_buf(b1) and _is_buf(b2):
                return b1, b2

            return b1, b2

        # --- Base DB mode ---
        if getattr(self, "db_mode", False):
            return getattr(self, "db_team1_data", None), getattr(self, "db_team2_data", None)

        # --- Manual mode ---
        return getattr(self, "team_data", None), getattr(self, "team2_data", None)






    def _get_team_rec_slice_by_teamid(self, team_id: int):
        """Map TeamID (0..45) to (which, slice) using One Resolver (promo/releg safe)."""
        try:
            team_id = int(team_id)
        except Exception:
            return None, None
        if not (0 <= team_id <= 45):
            return None, None

        # Ensure routing maps exist
        try:
            if not getattr(self, 'clubs_index_to_teamid', None) or not getattr(self, 'teamid_to_rosterloc', None):
                self._ensure_clubs_teamid_identity_map()
                self._rebuild_teamid_to_rosterloc()
        except Exception:
            pass

        loc = getattr(self, 'teamid_to_rosterloc', None)
        if not isinstance(loc, dict):
            return None, None

        entry = loc.get(int(team_id))
        if not entry or len(entry) != 2:
            return None, None

        file_key, roster_slot = entry[0], entry[1]
        try:
            roster_slot = int(roster_slot)
        except Exception:
            return None, None

        off = roster_slot * TEAM_REC_SIZE
        if str(file_key) == "team1":
            return 1, slice(off, off + TEAM_REC_SIZE)
        if str(file_key) == "team2":
            return 2, slice(off, off + TEAM_REC_SIZE)

        return None, None


    def _ensure_team_buffers_for_control(self):
        """Ensure TEAM1/TEAM2 buffers are loaded (non-db mode)."""
        try:
            self._ensure_team_assets_loaded()
        except Exception:
            pass

    def _write_team_control(self, team_id: int, human: bool, manager_name: str = "") -> bool:
        """Write TEAM control flag + human manager name (promo/releg safe; TeamID routed via resolver)."""
        self._ensure_team_buffers_for_control()
        t1, t2 = self._team_buffers()
        which, sl = self._get_team_rec_slice_by_teamid(team_id)
        if which is None or sl is None:
            return False

        buf = t1 if which == 1 else t2
        if buf is None or sl.stop > len(buf):
            return False

        rec = bytearray(buf[sl])
        # control flag u16le at 0x14
        rec[0x14:0x16] = (1 if human else 0).to_bytes(2, "little")
        # manager name at 0x16..0x29 (20 bytes)
        if human:
            set_ascii(rec, 0x16, 20, manager_name)
        else:
            set_ascii(rec, 0x16, 20, "")
        buf[sl] = rec
        return True


    def on_take_control_selected_team(self):
        """Assign current manager slot to the currently selected team (promo/releg safe)."""
        try:
            club_slot = self._current_team_index()  # canonical CLUBS index (0..45)
            club_slot = int(club_slot) if club_slot is not None else None
        except Exception:
            club_slot = None

        if club_slot is None:
            messagebox.showerror("Take Control", "Select a team first.")
            return

        if getattr(self, "current_manager_index", None) is None or getattr(self, "managers_data", None) is None:
            messagebox.showerror("Take Control", "Load MANAGER*.DAT first.")
            return

        # Ensure routing maps exist
        try:
            if not getattr(self, 'clubs_index_to_teamid', None) or not getattr(self, 'teamid_to_rosterloc', None):
                self._ensure_clubs_teamid_identity_map()
                self._rebuild_teamid_to_rosterloc()
        except Exception:
            pass

        # Resolve selected club -> current roster location + TeamID
        try:
            team_id, file_key, roster_slot = self._resolve_team_context_from_slot(int(club_slot))
        except Exception:
            team_id, file_key, roster_slot = None, None, None

        if team_id is None or file_key not in ("team1", "team2") or roster_slot is None:
            messagebox.showerror("Take Control", "Resolver failed: can't map selected club to current TEAM roster slot.")
            return

        team_id = int(team_id)
        roster_slot = int(roster_slot)
        dyn_slot = roster_slot if file_key == "team1" else (22 + roster_slot)

        mgr_idx = int(self.current_manager_index)
        mgr_rec = bytearray(self.managers_data[self._mgr_slice(mgr_idx)])
        mgr_name = get_ascii(mgr_rec, MAN_OFF_NAME, MAN_LEN_NAME)

        DEFAULT_NONE = 0x63

        def _teamid_from_dynslot(ds: int):
            try:
                ds = int(ds)
            except Exception:
                return None
            if not (0 <= ds <= 45):
                return None
            rec_size = TEAM_REC_SIZE
            if ds < 22:
                buf = getattr(self, "db_team1_data", None) or getattr(self, "team_data", None) or getattr(self, "team1_data", None)
                off = ds * rec_size
            else:
                buf = getattr(self, "db_team2_data", None) or getattr(self, "team2_data", None)
                off = (ds - 22) * rec_size
            try:
                if isinstance(buf, (bytes, bytearray)) and off + 0x99 < len(buf):
                    return int(buf[off + 0x99])
            except Exception:
                pass
            return None

        # Deconflict: clear any other manager already controlling this dyn_slot
        try:
            for i in range(getattr(self, "manager_count", 0)):
                if i == mgr_idx:
                    continue
                r = self.managers_data[self._mgr_slice(i)]
                if _safe_u8(r, MAN_OFF_CLASS) == dyn_slot:
                    rr = bytearray(r)
                    rr[MAN_OFF_CLASS] = DEFAULT_NONE
                    self.managers_data[self._mgr_slice(i)] = rr
        except Exception:
            pass

        # Release old team for this manager (if any)
        old_dyn = _safe_u8(mgr_rec, MAN_OFF_CLASS)
        if old_dyn is not None and old_dyn != DEFAULT_NONE and old_dyn != dyn_slot:
            owned_elsewhere = False
            try:
                for i in range(getattr(self, "manager_count", 0)):
                    if i == mgr_idx:
                        continue
                    r = self.managers_data[self._mgr_slice(i)]
                    if _safe_u8(r, MAN_OFF_CLASS) == old_dyn:
                        owned_elsewhere = True
                        break
            except Exception:
                pass

            if not owned_elsewhere:
                old_tid = _teamid_from_dynslot(int(old_dyn))
                if old_tid is not None:
                    self._write_team_control(int(old_tid), False, "")

        # Assign new dyn_slot into MANAGER record
        mgr_rec[MAN_OFF_CLASS] = int(dyn_slot) & 0xFF
        self.managers_data[self._mgr_slice(mgr_idx)] = mgr_rec

        # Mark TEAM record as human-controlled by TeamID (resolver routes to correct record)
        ok = self._write_team_control(team_id, True, mgr_name)
        if not ok:
            messagebox.showerror("Take Control", f"Couldn't update TEAM data for TeamID {team_id}.")
            return

        # Update UI vars
        self.m_class.set(str(dyn_slot))
        self._update_manager_controlled_team_derived()
        self.status_var.set(f"Manager {mgr_idx+1} now controls slot {dyn_slot} ({self.m_controlled_team_name.get()}).")


    def on_resign_manager_control(self):
        """Unassign current manager slot (dyn_slot->0x63) and clear TEAM flag if no longer owned (promo/releg safe)."""
        if getattr(self, "current_manager_index", None) is None or getattr(self, "managers_data", None) is None:
            messagebox.showerror("Resign", "Load MANAGER*.DAT first.")
            return

        mgr_idx = int(self.current_manager_index)
        rec = bytearray(self.managers_data[self._mgr_slice(mgr_idx)])
        DEFAULT_NONE = 0x63
        old_dyn = _safe_u8(rec, MAN_OFF_CLASS)

        def _teamid_from_dynslot(ds: int):
            try:
                ds = int(ds)
            except Exception:
                return None
            if not (0 <= ds <= 45):
                return None
            rec_size = TEAM_REC_SIZE
            if ds < 22:
                buf = getattr(self, "db_team1_data", None) or getattr(self, "team_data", None) or getattr(self, "team1_data", None)
                off = ds * rec_size
            else:
                buf = getattr(self, "db_team2_data", None) or getattr(self, "team2_data", None)
                off = (ds - 22) * rec_size
            try:
                if isinstance(buf, (bytes, bytearray)) and off + 0x99 < len(buf):
                    return int(buf[off + 0x99])
            except Exception:
                pass
            return None

        rec[MAN_OFF_CLASS] = DEFAULT_NONE
        self.managers_data[self._mgr_slice(mgr_idx)] = rec

        if old_dyn is not None and old_dyn != DEFAULT_NONE:
            owned_elsewhere = False
            try:
                for i in range(getattr(self, "manager_count", 0)):
                    if i == mgr_idx:
                        continue
                    r = self.managers_data[self._mgr_slice(i)]
                    if _safe_u8(r, MAN_OFF_CLASS) == old_dyn:
                        owned_elsewhere = True
                        break
            except Exception:
                pass

            if not owned_elsewhere:
                old_tid = _teamid_from_dynslot(int(old_dyn))
                if old_tid is not None:
                    self._write_team_control(int(old_tid), False, "")

        self.m_class.set(str(DEFAULT_NONE))
        self._update_manager_controlled_team_derived()
        self.status_var.set(f"Manager {mgr_idx+1} resigned.")


    def reset_current_manager_from_buffer(self):
        """Reset Manager UI from the current working buffer (what Apply writes to).

        This intentionally bypasses any disk snapshots or per-record staged dictionaries.
        It is the most direct 'Reset to Applied' implementation for the Manager tab.
        """
        if getattr(self, "current_manager_index", None) is None:
            return
        if getattr(self, "managers_data", None) is None or getattr(self, "man_rec_size", None) is None:
            return

        idx = self.current_manager_index
        rec = bytes(self.managers_data[self._mgr_slice(idx)])

        # Populate UI variables from record bytes
        self.m_name.set(get_ascii(rec, MAN_OFF_NAME, MAN_LEN_NAME))
        rep = _safe_u8(rec, MAN_OFF_REP)
        cls = _safe_u8(rec, MAN_OFF_CLASS)
        self.m_rep.set("" if rep is None else str(rep))
        self.m_class.set("" if cls is None else str(cls))
        try:
            self._update_manager_controlled_team_derived()
        except Exception:
            pass

        b16 = _safe_u8(rec, 0x16)
        b17 = _safe_u8(rec, 0x17)
        self.m_unk16.set("" if b16 is None else str(b16))
        self.m_unk17.set("" if b17 is None else str(b17))

        self.m_3032.set(f"{rec[0x30]:02X} {rec[0x31]:02X} {rec[0x32]:02X}")

        sw = _safe_u8(rec, MAN_OFF_STREAK_WINS)
        sls = _safe_u8(rec, MAN_OFF_STREAK_LOSSES)
        self.m_streak_w.set("" if sw is None else str(sw))
        self.m_streak_l.set("" if sls is None else str(sls))

        w = _safe_u8(rec, MAN_OFF_SEASON_WINS)
        d = _safe_u8(rec, MAN_OFF_SEASON_DRAWS)
        self.m_wins.set("" if w is None else str(w))
        self.m_draws.set("" if d is None else str(d))

    def reset_current_manager(self):
        """Reset MANAGER UI back to last applied/staged state (in-memory buffer)."""
        if self.current_manager_index is None:
            return
        self._load_manager_record(self.current_manager_index)

    def revert_current_manager(self):
        """Revert the current manager back to on-disk state and clear staged changes for this record."""
        if self.current_manager_index is None:
            return
        idx = self.current_manager_index
        sl = self._mgr_slice(idx)
        try:
            if getattr(self, "managers_disk_data", None) is not None and len(self.managers_disk_data) >= sl.stop:
                self.managers_data[sl] = self.managers_disk_data[sl]
            elif self.managers_path and Path(self.managers_path).exists():
                raw = Path(self.managers_path).read_bytes()
                if len(raw) % self.man_rec_size != 0:
                    raise ValueError("MANAGERS file size mismatch.")
                # Update both disk snapshot and working buffer
                self.managers_disk_data = bytearray(raw)
                self.managers_data[sl] = self.managers_disk_data[sl]
        except Exception as e:
            try:
                messagebox.showerror("Revert MANAGER", f"Failed to revert manager from disk:\n{e}")
            except Exception:
                pass
        # Clear staged/applied record so subsequent Reset reflects disk
        if hasattr(self, 'managers_staged_records') and idx in self.managers_staged_records:
            del self.managers_staged_records[idx]
        # Clear per-record staged snapshot
        if hasattr(self, 'managers_staged_records') and idx in self.managers_staged_records:
            try:
                del self.managers_staged_records[idx]
            except Exception:
                pass
        # Keep applied-file snapshot consistent with working buffer after revert
        if getattr(self, 'managers_applied_data', None) is not None and len(self.managers_applied_data) >= sl.stop:
            self.managers_applied_data[sl] = self.managers_data[sl]
        self._load_manager_record(idx)

    # ---- File operations ----

    # ---- TEAM*.DAT operations ----
    def _find_team_dat_default(self, league: str) -> Optional[Path]:
        here = Path(__file__).resolve().parent
        if league == "Premier League":
            candidates = [here / "TEAM1.DAT", Path.cwd() / "TEAM1.DAT", Path("/mnt/data/TEAM1.DAT")]
        elif league == "1st Division":
            candidates = [here / "TEAM2.DAT", Path.cwd() / "TEAM2.DAT", Path("/mnt/data/TEAM2.DAT")]
        else:
            candidates = []
        for p in candidates:
            if p.exists():
                return p
        return None

    def _after_team_loaded(self):
        """Run the same UI refresh logic as open_team_file after team_data/team_path are set."""
        # Ensure club dropdown is populated even if a PLAYER file isn't loaded yet.
        if getattr(self, "team_league_name", None):
            if self.league_name is None:
                self.league_name = self.team_league_name
            if (not self.playable_clubs) or (self.team_league_name != self.league_name):
                self.playable_clubs = playable_clubs_for_league(self.all_clubs, self.team_league_name)
                self.club_to_offset = {name: i * SQUAD_BYTES for i, (name, rep, idx) in enumerate(self.playable_clubs)}
                try:
                    self.team_combo["values"] = [name for (name, rep, idx) in self.playable_clubs]
                    if self.playable_clubs:
                        self.team_combo.current(0)
                        self.current_club = self.team_var.get()
                except Exception:
                    pass
        # Apply icons + master palette and refresh crest preview
        try:
            ip = self._find_icons_chr(self.team_path.parent if self.team_path else None)
            if ip:
                self._load_icons_chr(ip)
        except Exception:
            pass
        try:
            self._autoload_master_palette_for_crests()
        except Exception:
            pass
        try:
            self.crest_palette_on.set(True)
        except Exception:
            pass
        try:
            self._update_team_crest_previews()
        except Exception:
            pass


        # If user manually loads a TEAM file while a mismatched PLAYER league is active, clear players to avoid stale/wrong squads.
        try:
            if (not getattr(self, "db_mode", False)
                    and self.data is not None
                    and self.league_name is not None
                    and self.team_league_name != self.league_name):
                self.data = None
                self.player_path = None
                try:
                    self.player_list.delete(0, tk.END)
                except Exception:
                    pass
                try:
                    self._log_status(f"Loaded {self.team_path.name} ({self.team_league_name}); cleared PLAYER data (league mismatch)")
                    try:
                        self._autoswitch_saved_slot_from_path(Path(p))
                    except Exception:
                        pass

                except Exception:
                    pass
        except Exception:
            pass

    def _load_team_file_from_path(self, p: Path):
        """Load a TEAM*.DAT file from a given path without prompting."""
        raw = Path(p).read_bytes()
        if len(raw) % TEAM_REC_SIZE != 0:
            raise ValueError(f"File size {len(raw)} is not a multiple of {TEAM_REC_SIZE}.")
        data = bytearray(raw)
        teams = len(data) // TEAM_REC_SIZE
        league_name = None
        if teams == (PL_LAST_IDX - PL_FIRST_IDX + 1):
            league_name = "Premier League"
        elif teams == (DIV1_LAST_IDX - DIV1_FIRST_IDX + 1):
            league_name = "1st Division"
        else:
            raise ValueError(f"Unsupported TEAM file team count: {teams} (expected 22 or 24)")

        # Store in TEAM1/TEAM2 slots if filename matches, otherwise just set current
        name = Path(p).name.upper()
        if name == "TEAM1.DAT":
            self.team1_path = Path(p)
            self.team1_data = data
        elif name == "TEAM2.DAT":
            self.team2_path = Path(p)
            self.team2_data = data

        # Keep existing behaviour: this becomes the active TEAM file in the editor
        self.team_path = Path(p)
        self.team_data = data
        self.team_league_name = league_name

        return league_name

    def open_team_file(self):
        self._enter_manual_mode_clear_db("opened TEAM file")

        try:
            p = filedialog.askopenfilename(
                title="Open TEAM1.DAT (PL) or TEAM2.DAT (1st Division)",
                filetypes=[("DAT files", "*.DAT"), ("All files", "*.*")]
            )
            if not p:
                return
            try:
                self._load_team_file_from_path(Path(p))
            except Exception as e:
                messagebox.showerror("Invalid TEAM file", str(e))
                return

            # Ensure club dropdown is populated even if a PLAYER file isn't loaded yet.
            if self.team_league_name:
                # If no player league is active, temporarily treat the TEAM league as active for selection purposes.
                if self.league_name is None:
                    self.league_name = self.team_league_name

                # If we don't yet have a playable club list (or it's for another league), rebuild it from CLUBS.DAT.
                if (not self.playable_clubs) or (self.team_league_name != self.league_name):
                    self.playable_clubs = playable_clubs_for_league(self.all_clubs, self.team_league_name)
                    self.club_to_offset = {name: i * SQUAD_BYTES for i, (name, rep, idx) in enumerate(self.playable_clubs)}
                    self.team_combo["values"] = [name for (name, rep, idx) in self.playable_clubs]
                    if self.playable_clubs:
                        self.team_combo.current(0)
                        # If we don't have player data loaded, we still want team editing to work.
                        self.current_club = self.team_var.get()
                        self._after_team_loaded()
                        try:
                            self.on_select_team()
                        except Exception:
                            pass

                        # Auto-revert crest edits when switching teams
                        self._crest_auto_revert()
                        self._update_team_crest_previews()

            # Ensure dropdowns are populated even if no PLAYER file is loaded.
            self.ensure_clubs_loaded()

            self.file_menu.entryconfig("Save TEAM", state="normal")
            self.file_menu.entryconfig("Save TEAM Asâ¦", state="normal")

            if self.league_name and self.team_league_name == self.league_name and self.current_club:
                self._load_team_for_current_club()

            self.status_var.set(f"Loaded {self.team_path.name} ({self.team_league_name}).")
            try:
                self._autoswitch_saved_slot_from_path(Path(p))
            except Exception:
                pass

            # Auto-load ICONS.CHR + MasterPalette.json for crest previews
            try:
                ip = self._find_icons_chr(self.team_path.parent if self.team_path else None)
                if ip:
                    self._load_icons_chr(ip)
            except Exception:
                pass
            try:
                self._autoload_master_palette_for_crests()
            except Exception:
                pass
            try:
                self.crest_palette_on.set(True)
            except Exception:
                pass
            self._update_team_crest_previews()


        except Exception as e:
            import traceback
            messagebox.showerror('open_team_file error', 'Failed: %s\n\n%s' % (e, traceback.format_exc()))
            return
    def save_team_file(self):
        if not self.team_path or self.team_data is None:
            return
        self.team_path.write_bytes(bytes(self.team_data))
        self.status_var.set(f"Saved TEAM to {self.team_path.name}")

    def save_team_as(self):
        if self.team_data is None:
            return
        p = filedialog.asksaveasfilename(
            title="Save TEAM As",
            defaultextension=".DAT",
            filetypes=[("DAT files", "*.DAT"), ("All files", "*.*")]
        )
        if not p:
            return
        Path(p).write_bytes(bytes(self.team_data))
        self.status_var.set(f"Saved TEAM as {Path(p).name}")

    def _team_index_for_current_club(self) -> Optional[int]:
        """Return TEAM*.DAT record index for the currently selected club.

        In DB mode, the team combobox index is the *global* TeamSlotID (0..45). TEAM1.DAT holds
        slots 0..21 and TEAM2.DAT holds slots 22..45, so TEAM2 uses a local index of (slot-22).
        In manual (single-league) mode, the combobox is league-local already.
        """
        slot = self._current_team_index()
        if slot is None:
            return None

        # If TEAM data isn't loaded, we can't translate safely.
        try:
            rec_count = int(len(self.team_data) // TEAM_REC_SIZE) if self.team_data is not None else 0
        except Exception:
            rec_count = 0

        league = getattr(self, "team_league_name", None)

        # DB mode: use TEAM_ID -> rosterloc to get the *actual* local slot in TEAM1/TEAM2.
        if getattr(self, "db_mode", False):
            try:
                self._ensure_clubs_teamid_identity_map()
                self._rebuild_teamid_to_rosterloc()
                m = getattr(self, "clubs_index_to_teamid", None)
                locm = getattr(self, "teamid_to_rosterloc", None)
                if isinstance(m, dict) and isinstance(locm, dict) and len(m) >= 46 and len(locm) >= 46:
                    tid = m.get(int(slot))
                    if tid is not None:
                        loc = locm.get(int(tid))
                        if loc:
                            _file_key, local_slot = loc
                            return int(local_slot)
            except Exception:
                pass

            # Fallback to legacy translation if maps unavailable
            if league == "Premier League":
                return int(slot)
            if league == "1st Division":
                return int(slot) - 22
            return int(slot)

        # Manual mode: dropdown is typically league-local (0..21 or 0..23).
        # If we detect a global slot while using TEAM2 (24 records), translate.
        if league == "1st Division" and int(slot) >= 22 and rec_count <= 24:
            return int(slot) - 22

        return int(slot)

    def _load_team_for_current_club(self):
        if self.team_data is None:
            if hasattr(self, "team_apply_btn"):
                self.team_apply_btn.config()
                self.team_reset_btn.config()
                self.team_revert_btn.config()
            return
        # Allow TEAM editing if no PLAYER file is loaded yet.
        # In DB mode we expect TEAM/PLAYER leagues to be routed consistently; in manual mode allow TEAM view regardless.
        if getattr(self, "db_mode", False) and self.league_name is not None and self.team_league_name != self.league_name:
            if hasattr(self, "team_apply_btn"):
                self.team_apply_btn.config()
                self.team_reset_btn.config()
                self.team_revert_btn.config()
            return
        t_idx = self._team_index_for_current_club()
        if t_idx is None:
            self.team_apply_btn.config()
            self.team_reset_btn.config()
            self.team_revert_btn.config()
            return
        self._load_team_record(t_idx)
        self.team_apply_btn.config(state="normal")
        self.team_reset_btn.config(state="normal")
        self.team_revert_btn.config(state="normal")

    def _team_slice(self, team_index: int) -> slice:
        off = team_index * TEAM_REC_SIZE
        return slice(off, off + TEAM_REC_SIZE)

    def _load_team_record(self, team_index: int):
        rec = bytes(self.team_data[self._team_slice(team_index)])

        # Display name should reflect the effective label for the canonical TeamSlotID when available.
        try:
            tsid = self._current_team_index()
            eff = None
            if tsid is not None:
                eff = getattr(self, 'pending_teamname_labels', {}).get(int(tsid))
                if not eff:
                    # fall back to current dropdown label (built from CLUBS.DAT disk order)
                    try:
                        vals = list(self.team_combo['values'])
                        if 0 <= int(tsid) < len(vals):
                            eff = vals[int(tsid)]
                    except Exception:
                        pass
            if eff:
                self.t_teamname.set(eff)
            elif getattr(self, 'playable_clubs', None) and 0 <= team_index < len(self.playable_clubs):
                self.t_teamname.set(self.playable_clubs[team_index][0])
            else:
                self.t_teamname.set(TEAM_ORDER[team_index])
        except Exception:
            self.t_teamname.set(getattr(self, "current_club", ""))

        # --- Resolver-safe Human/CPU detection ---
        # Managers store MAN_OFF_CLASS as *dynamic English slot* (0..45):
        #  0..21 => TEAM1 roster slot, 22..45 => TEAM2 roster slot (+22)
        # Team tab selection is a canonical CLUBS slot. We must resolve CLUBS slot -> current dyn slot.
        ctl = "CPU"
        eff_mgr = get_ascii(rec, TEAM_OFF_MANAGER, TEAM_LEN_MANAGER)

        try:
            tsid = self._current_team_index()
            tsid = int(tsid) if tsid is not None else None
        except Exception:
            tsid = None

        # Compute dyn_slot for currently selected CLUBS team in the *current loaded TEAM buffers*
        dyn_slot = None
        if tsid is not None:
            try:
                # This is your One Resolver helper used elsewhere: returns (team_id, file_key, roster_slot)
                team_id, file_key, roster_slot = self._resolve_team_context_from_slot(int(tsid))
                if file_key == "team1":
                    dyn_slot = int(roster_slot)
                elif file_key == "team2":
                    dyn_slot = 22 + int(roster_slot)
            except Exception:
                dyn_slot = None

        if dyn_slot is not None and getattr(self, "managers_data", None) is not None:
            try:
                md = bytes(self.managers_data)
                for mi in range(0, min(len(md), 46 * MAN_REC_SIZE), MAN_REC_SIZE):
                    mrec = md[mi:mi + MAN_REC_SIZE]
                    if len(mrec) < MAN_REC_SIZE:
                        break
                    ms = int(mrec[MAN_OFF_CLASS])
                    if ms == 0x63:
                        continue
                    if ms == dyn_slot:
                        ctl = "Human"
                        eff_mgr = get_ascii(mrec, MAN_OFF_NAME, MAN_LEN_NAME)
                        break
            except Exception:
                pass

        try:
            if hasattr(self, "t_control"):
                self.t_control.set(ctl)
        except Exception:
            pass

        self.t_manager.set(eff_mgr)
        # ----------------------------------------

        self.t_stadium.set(get_ascii(rec, TEAM_OFF_STADIUM, TEAM_LEN_STADIUM))
        self.t_city.set(get_ascii(rec, TEAM_OFF_CITY, TEAM_LEN_CITY))
        self.t_nick.set(get_ascii(rec, TEAM_OFF_NICK, TEAM_LEN_NICK))
        self.t_rep.set(str(rec[TEAM_OFF_REP]))
        self.t_col1.set(str(rec[TEAM_OFF_COL1]))
        self.t_col2.set(str(rec[TEAM_OFF_COL2]))
        self.t_budget.set(str(u16be(rec[TEAM_OFF_BUDGET:TEAM_OFF_BUDGET + 2])))


    def apply_team_changes(self):
        if self.team_data is None or self.team_league_name != self.league_name:
            return
        t_idx = self._team_index_for_current_club()
        if t_idx is None:
            return
        sl = self._team_slice(t_idx)
        rec = memoryview(self.team_data)[sl]

        # --- Stage Team Name (mutable label) alongside TEAM info ---
        try:
            ok, _msg = self._teamname_is_configured()
            if ok:
                new_name = (self.t_teamname.get() or '').strip()
                if new_name:
                    eff = re.sub(r'\s+', ' ', new_name).strip().upper()
                    team_slot_id = self._current_team_index()
                    cur_label = None
                    if team_slot_id is not None and getattr(self, 'all_clubs', None) is not None and 0 <= int(team_slot_id) < len(self.all_clubs):
                        cur_label = (self.all_clubs[int(team_slot_id)][0] or '').strip().upper()
                    if eff and eff != (cur_label or ''):
                        self._apply_team_name_change(eff)
        except Exception:
            pass


        set_ascii(rec, TEAM_OFF_MANAGER, TEAM_LEN_MANAGER, self.t_manager.get())
        set_ascii(rec, TEAM_OFF_STADIUM, TEAM_LEN_STADIUM, self.t_stadium.get())
        set_ascii(rec, TEAM_OFF_CITY, TEAM_LEN_CITY, self.t_city.get())
        set_ascii(rec, TEAM_OFF_NICK, TEAM_LEN_NICK, self.t_nick.get())

        try:
            rep = int(self.t_rep.get() or 0)
            col1 = int(self.t_col1.get() or 0)
            col2 = int(self.t_col2.get() or 0)
            budget = int(self.t_budget.get() or 0)
        except ValueError:
            messagebox.showerror("Invalid value", "Reputation/colours/budget must be integers.")
            return

        rec[TEAM_OFF_REP] = max(0, min(255, rep))
        rec[TEAM_OFF_COL1] = max(0, min(255, col1))
        rec[TEAM_OFF_COL2] = max(0, min(255, col2))
        set_u16be(rec, TEAM_OFF_BUDGET, max(0, min(65535, budget)))

        self.status_var.set(f"Changes applied for {self.current_club}. Remember to Save (Commit).")

    def reset_current_team(self):
        """Reset TEAM UI back to the last Applied (staged) state for this team.

        This discards any *unapplied* edits currently in the widgets, but does not clear staging.
        """
        self._load_team_for_current_club()
        try:
            self._update_team_crest_previews()
        except Exception:
            pass

    def revert_current_team(self):
        """Revert current team back to on-disk state and clear staged changes for this team.

        Clears staged team name + staged crest (for this team) and restores TEAM*.DAT block bytes
        for this team from disk. Does not affect other teams' staged changes.
        """
        # Clear staged Team Name for this slot (do not affect other teams)
        try:
            tsid = self._current_team_index()
            if tsid is not None:
                self.pending_teamname_plans.pop(int(tsid), None)
                self.pending_teamname_labels.pop(int(tsid), None)
                # Restore dropdown label from *on-disk* CLUBS.DAT (fresh read; do not trust mutable in-memory labels)
                disk_label = ''
                try:
                    if getattr(self, 'clubs_path', None):
                        disk_list = read_clubs_dat(Path(self.clubs_path))
                        if 0 <= int(tsid) < len(disk_list):
                            disk_label = (disk_list[int(tsid)][0] or '').strip()
                except Exception:
                    # Fallback to stored snapshot if present
                    try:
                        src = getattr(self, 'all_clubs_disk', None)
                        if src is not None and 0 <= int(tsid) < len(src):
                            disk_label = (src[int(tsid)][0] or '').strip()
                    except Exception:
                        disk_label = ''
                # also restore our mutable in-session club list entry
                try:
                    if getattr(self, 'all_clubs', None) is not None and 0 <= int(tsid) < len(self.all_clubs):
                        _nm, _rep, _idx = self.all_clubs[int(tsid)]
                        self.all_clubs[int(tsid)] = (disk_label, _rep, _idx)
                except Exception:
                    pass
                try:
                    vals = list(self.team_combo['values'])
                    if 0 <= int(tsid) < len(vals):
                        vals[int(tsid)] = disk_label
                        self.team_combo['values'] = vals
                        try:
                            self.team_combo.current(int(tsid))
                            # Force displayed text to update immediately
                            self.team_combo.set(disk_label)
                        except Exception:
                            pass
                        try:
                            self.player_team_combo['values'] = vals
                        except Exception:
                            pass
                except Exception:
                    pass
        except Exception:
            pass

        # Revert TEAM*.DAT record bytes for this team from disk
        try:
            tsid = self._current_team_index()
            if tsid is not None:
                slot = int(tsid)
                base_dir = None
                if getattr(self, 'db_mode', False) and getattr(self, 'db_team1_path', None) is not None:
                    base_dir = Path(self.db_team1_path).parent
                elif getattr(self, 'team_path', None) is not None:
                    base_dir = Path(self.team_path).parent
                if base_dir is not None:
                    if slot < 22:
                        team_path = getattr(self, 'db_team1_path', None) or (base_dir / 'TEAM1.DAT')
                        buf = getattr(self, 'db_team1_data', None)
                        local_idx = slot
                    else:
                        team_path = getattr(self, 'db_team2_path', None) or (base_dir / 'TEAM2.DAT')
                        buf = getattr(self, 'db_team2_data', None)
                        local_idx = slot - 22
                    team_path = Path(str(team_path))
                    if team_path.exists() and buf is not None:
                        raw = team_path.read_bytes()
                        off = local_idx * TEAM_REC_SIZE
                        blk = raw[off:off+TEAM_REC_SIZE]
                        if len(blk) == TEAM_REC_SIZE:
                            buf[off:off+TEAM_REC_SIZE] = blk
        except Exception:
            pass

        # Revert only the current team's crest tile (if staged) back to disk snapshot.
        try:
            tsid = self._current_team_index()
            if tsid is not None and getattr(self, 'icons_bytes_disk', None) is not None and getattr(self, 'icons_bytes', None) is not None:
                if int(tsid) in getattr(self, 'pending_crest_slots', set()):
                    tile = self._crest_tile_index_for_current_team()
                    if tile is not None:
                        px = self._extract_crest_pixels(int(tile), self.icons_bytes_disk)
                        self._write_crest_pixels(int(tile), self.icons_bytes, px)
                        self.pending_crest_slots.discard(int(tsid))
                        # Refresh current snapshot
                        self.icons_bytes_original = bytes(self.icons_bytes)
                        self.icons_dirty = bool(self.pending_crest_slots)
        except Exception:
            pass
        self._load_team_for_current_club()
        try:
            self._update_team_crest_previews()
        except Exception:
            pass

    def ensure_clubs_loaded(self):
        """Load CLUBS.DAT and ensure the Team dropdown reflects **CLUBS.DAT record order** (canonical 0..45).

        Important: dropdown indices are the canonical TeamSlotID and must remain stable.
        Team names are treated as mutable labels; never use the label text to infer identity.
        """
        try:
            # Resolve clubs_path if not already set
            if not getattr(self, 'clubs_path', None):
                base_dir = None
                if getattr(self, 'player_path', None):
                    base_dir = Path(self.player_path).parent
                elif getattr(self, 'team_path', None):
                    base_dir = Path(self.team_path).parent
                else:
                    base_dir = Path.cwd()
                cp = base_dir / 'CLUBS.DAT'
                if not cp.exists():
                    cp = Path.cwd() / 'CLUBS.DAT'
                if not cp.exists():
                    return
                self.clubs_path = str(cp)

            # Refresh canonical club list (46 in file order)
            self.all_clubs = read_clubs_dat(Path(self.clubs_path))
            # Preserve a read-only snapshot of the on-disk CLUBS.DAT state for hard Revert.
            # Note: staging may mutate dropdown labels / effective names, but disk snapshot must remain stable
            # until an explicit Save (Commit) or Load Base Game reloads from disk.
            self.all_clubs_disk = list(self.all_clubs)
            teams = [name for (name, _rep, idx) in self.all_clubs if 0 <= idx <= 45 and name]

            if not teams:
                return

            # Preserve current selection by index
            try:
                cur = int(self.team_combo.current())
            except Exception:
                cur = 0

            self.team_combo['values'] = teams
            try:
                self.player_team_combo['values'] = teams
            except Exception:
                pass

            if cur < 0 or cur >= len(teams):
                cur = 0

            try:
                self.team_combo.current(cur)
            except Exception:
                pass
            try:
                self.player_team_combo.current(cur)
            except Exception:
                pass

        except Exception:
            return

    def _load_player_file_from_path(self, p: Path):
        """Load a PLAYER*.DAT file from a given path without prompting."""
        raw = Path(p).read_bytes()
        if len(raw) % REC_SIZE != 0:
            raise ValueError(f"File size {len(raw)} is not a multiple of {REC_SIZE}.")
        self.player_path = Path(p)
        self.data = bytearray(raw)

        squads = len(self.data) // SQUAD_BYTES
        if squads == (PL_LAST_IDX - PL_FIRST_IDX + 1):
            self.league_name = "Premier League"
            self.playable_clubs = playable_clubs_for_league(self.all_clubs, self.league_name)
            self.squad_first_idx = PL_FIRST_IDX
            self.squad_last_idx = PL_LAST_IDX
        elif squads == (DIV1_LAST_IDX - DIV1_FIRST_IDX + 1):
            self.league_name = "1st Division"
            self.playable_clubs = playable_clubs_for_league(self.all_clubs, self.league_name)
            self.squad_first_idx = DIV1_FIRST_IDX
            self.squad_last_idx = DIV1_LAST_IDX
        else:
            raise ValueError(f"Opened file contains {squads} squads. Editor supports PL (22) and 1st Division (24).")

        # Populate club dropdown
        self.club_to_offset = {name: i * SQUAD_BYTES for i, (name, rep, idx) in enumerate(self.playable_clubs)}
        try:
            self.team_combo["values"] = [name for (name, rep, idx) in self.playable_clubs]
            if self.playable_clubs:
                self.team_combo.current(0)
                self.current_club = self.team_var.get()
        except Exception:
            pass

        # Enable buttons/menu items similarly to open_player_file
        try:
            self.file_menu.entryconfig("Save", state="normal")
            self.file_menu.entryconfig("Save Asâ¦", state="normal")
        except Exception:
            pass
        try:
            self.apply_btn.config(state="normal")
            self.reset_btn.config(state="normal")
            self.revert_btn.config(state="normal")
            self.god_btn.config(state="normal")
            if hasattr(self, "god15_btn"):
                self.god15_btn.config(state="normal")
            if hasattr(self, 'god_btn_attr'):
                self.god_btn_attr.config(state="normal")
            self.god_team_btn.config(state="normal")
            if hasattr(self, "god15_team_btn"):
                self.god15_team_btn.config(state="normal")
            if hasattr(self, 'god_team_btn_attr'):
                self.god_team_btn_attr.config(state="normal")
        except Exception:
            pass

        # Refresh player list
        try:
            self.on_select_team()
        except Exception:
            pass

    def open_player_file(self):
        self._enter_manual_mode_clear_db("opened PLAYER file")

        p = filedialog.askopenfilename(
            title="Open PLAYER1/PLAYER1S (PL) or PLAYER2 (1st Division)",
            filetypes=[("DAT files", "*.DAT"), ("All files", "*.*")]
        )
        if not p:
            return
        try:
            self._load_player_file_from_path(Path(p))
            self.status_var.set(f"Loaded {Path(p).name} ({self.league_name}).")
            try:
                self._autoswitch_saved_slot_from_path(Path(p))
            except Exception:
                pass

        except Exception as e:
            messagebox.showerror("Invalid PLAYER file", str(e))
            return


        # Auto-load matching TEAM*.DAT if present (optional)
        default_team = self._find_team_dat_default(self.league_name)
        if default_team and (self.team_path is None or self.team_league_name != self.league_name):
            try:
                rawt = default_team.read_bytes()
                if len(rawt) % TEAM_REC_SIZE == 0:
                    self.team_path = default_team
                    self.team_data = bytearray(rawt)
                    self.team_league_name = self.league_name
                    self.file_menu.entryconfig("Save TEAM", state="normal")
                    self.file_menu.entryconfig("Save TEAM Asâ¦", state="normal")
                    self._load_team_for_current_club()
            except Exception:
                pass
        # Enable/disable Search tab controls now that PLAYER data is loaded
        self._sync_search_state()


    def save_player_file(self):
        if not self.player_path or self.data is None:
            return
        self.player_path.write_bytes(bytes(self.data))
        self.status_var.set(f"Saved to {self.player_path.name}")

    def save_as(self):
        if self.data is None:
            return
        p = filedialog.asksaveasfilename(
            title="Save As",
            defaultextension=".DAT",
            filetypes=[("DAT files", "*.DAT"), ("All files", "*.*")]
        )
        if not p:
            return
        Path(p).write_bytes(bytes(self.data))
        self.status_var.set(f"Saved as {Path(p).name}")

    # ---- Team + player selection ----
    def on_select_team(self):
        # Selecting a team exits Search mode (restores normal 20-man squad view)
        if getattr(self, "search_mode", False):
            self.clear_search_results(silent=True)
        try:
            if self.tabs.select() == str(self.tab_fixtures):
                self._fixtures_refresh_view()
        except Exception:
            pass


        # IMPORTANT: routing must be driven by the stable TeamSlotID (combobox index),
        # not by the displayed name text (which is a mutable label once EXE lists/clubs are edited).
        slot_id = self._current_team_index()
        display_name = self.team_var.get()
        club = self._canonical_club_name_for_team_slot(slot_id)

        self._db_switch_active_for_team(club, clubs_index=slot_id)

        if not club:
            return
        self.current_club = club
        # Crest preview should always track the current team selection
        if getattr(self, "_crest_editing_active", False):
            # Team switch safety: silently abandon crest edit workspace
            try:
                self._revert_crest_edits()
            except Exception:
                pass
            self._crest_editing_active = False
            try:
                self._update_crest_controls_state()
            except Exception:
                pass
        try:
            if getattr(self, "crest_palette_64", None) is None or len(getattr(self, "crest_palette_64", [])) < 64:
                self._autoload_master_palette_for_crests()
        except Exception:
            pass
        try:
            self.crest_palette_on.set(True)
        except Exception:
            pass
        self._update_team_crest_previews()


        # Always refresh TEAM tab fields when switching clubs (independent of PLAYER file)
        try:
            self._load_team_for_current_club()
        except Exception:
            pass

        # Refresh player list only if a PLAYER*.DAT is loaded.
        if self.data is not None and club in self.club_to_offset:
            self._populate_player_list(self.club_to_offset[club])
            self.status_var.set(f"{display_name} â {self.league_name}")
        else:
            self.status_var.set(f"{display_name}")

        # TEAM editing works as long as TEAM data is loaded.
        self._load_team_for_current_club()

    def _populate_player_list(self, squad_off: int):
        self.player_list.delete(0, tk.END)

        if self.data is None:
            # No PLAYER file loaded; nothing to show.
            return

        # Build list of slots, pushing vacant records to the bottom.
        # Vacant is typically indicated by Position=0x07 and/or Status=0x0C, and/or blank name.
        slots = []
        base_rec = squad_off // REC_SIZE
        for slot in range(SQUAD_SIZE):
            rec_idx = base_rec + slot
            rec_off = rec_idx * REC_SIZE
            rec = bytes(self.data[rec_off:rec_off + REC_SIZE])
            fn = get_ascii(rec, 0x0C, 6)
            sn = get_ascii(rec, 0x00, 12)
            pos = rec[0x1C]
            st = rec[0x1D]
            is_blank = (fn.strip() == "" and sn.strip() == "")
            is_vacant = (pos == 0x07) or (st == 0x0C) or is_blank
            slots.append((is_vacant, slot, fn, sn))

        # Sort: non-vacant first; keep original slot order within each group
        slots.sort(key=lambda t: (t[0], t[1]))

        # Save mapping from displayed row to actual slot index
        self.display_to_slot = [t[1] for t in slots]

        # Display rows as 01â20
        for row, (_is_vacant, slot, fn, sn) in enumerate(slots, start=1):
            self.player_list.insert(tk.END, f"{row:02d}  {fn} {sn}".strip())

        self.apply_btn.config()
        self.reset_btn.config()
        self.revert_btn.config()
        self.god_btn.config()
        if hasattr(self, "god15_btn"):
            self.god15_btn.config()
        if hasattr(self, 'god_btn_attr'):
            self.god_btn_attr.config()
        self.god_team_btn.config(state="normal")
        if hasattr(self, "god15_team_btn"):
            self.god15_team_btn.config(state="normal")
        if hasattr(self, 'god_team_btn_attr'):
            self.god_team_btn_attr.config(state="normal")
        self.current_player_index = None

    def on_select_player(self):
        if self.data is None:
            return
        sel = self.player_list.curselection()
        if not sel:
            return
        row = sel[0]

        # Search mode: list rows map to global record indices across all clubs.
        if getattr(self, "search_mode", False):
            if row < 0 or row >= len(self.search_results):
                return
            club_name, slot, rec_idx, _label = self.search_results[row]
            # Jump the team combobox to the matched player's club, then load the player.
            if club_name in (self.team_combo["values"] or ()):
                # NOTE: We intentionally do *not* call on_select_team() here because that
                # would exit Search mode and wipe the results list. Instead, we update
                # the active club context + TEAM tab fields/crest previews directly.
                self.team_var.set(club_name)
                self.current_club = club_name
                try:
                    self._db_switch_active_for_team(club_name)
                except Exception:
                    pass
                # Ensure the TEAM tab reflects the searched player's club when the user
                # switches tabs (manager name, tactics, etc.), not just the crest.
                try:
                    if getattr(self, "crest_palette_64", None) is None or len(getattr(self, "crest_palette_64", [])) < 64:
                        self._autoload_master_palette_for_crests()
                except Exception:
                    pass
                try:
                    self.crest_palette_on.set(True)
                except Exception:
                    pass
                try:
                    self._update_team_crest_previews()
                except Exception:
                    pass
                try:
                    self._load_team_for_current_club()
                except Exception:
                    pass
            self.current_player_index = rec_idx
            self._load_player(rec_idx)
            self.apply_btn.config(state="normal")
            self.reset_btn.config(state="normal")
            self.revert_btn.config(state="normal")
            self.god_btn.config(state="normal")
            if hasattr(self, "god15_btn"):
                self.god15_btn.config(state="normal")
            if hasattr(self, 'god_btn_attr'):
                self.god_btn_attr.config(state="normal")
            # Keep search list visible; do not repopulate squad list automatically.
            return

        # Normal mode: list rows map to current club squad slots.
        if not self.current_club:
            return
        if row < 0 or row >= len(self.display_to_slot):
            return
        slot = self.display_to_slot[row]

        base_rec = self.club_to_offset[self.current_club] // REC_SIZE
        rec_idx = base_rec + slot
        self.current_player_index = rec_idx
        self._load_player(rec_idx)
        self.apply_btn.config(state="normal")
        self.reset_btn.config(state="normal")
        self.revert_btn.config(state="normal")
        self.god_btn.config(state="normal")
        if hasattr(self, 'god_btn_attr'):
            self.god_btn_attr.config(state="normal")

    def _rec_slice(self, rec_index: int) -> slice:
        off = rec_index * REC_SIZE
        return slice(off, off + REC_SIZE)

    def _compute_total_score(self, rec: bytes) -> int:
        """
        Total score = sum(core attributes) + assumed Morale(10) - negative modifiers.
        Negatives used:
          - 0x31 low nibble: Prone to Injury
          - 0x31 high nibble: Prone to Bad Behaviour
          - 0x34: Prone to Wild Tackling
          - 0x35: Hidden total-score penalty
        """
        def hi_nib(b): return (b >> 4) & 0x0F
        def lo_nib(b): return b & 0x0F

        passing = hi_nib(rec[0x20]); shooting = lo_nib(rec[0x20])
        control = int(rec[0x22] & 0x0F)
        fitness = int(rec[0x23] & 0x0F)
        stamina = hi_nib(rec[0x24]); heading = lo_nib(rec[0x24])
        vision = hi_nib(rec[0x26]); tackling = lo_nib(rec[0x26])
        reliability = hi_nib(rec[0x28]); influence = lo_nib(rec[0x28])
        attitude = hi_nib(rec[0x2B]); experience = lo_nib(rec[0x2B])
        speed = hi_nib(rec[0x2D]); marking = lo_nib(rec[0x2D])

        # Freshness (0x2A) is an in-game value (0â255 in file; typically 0â20)
        freshness = int(rec[0x2A] & 0xFF)

        core_sum = (passing + shooting + control + fitness + stamina + heading +
                    vision + tackling + reliability + influence + attitude +
                    experience + speed + marking + freshness)

        morale = 10

        b31 = rec[0x31]
        prone_injury = b31 & 0x0F
        bad_beh = (b31 >> 4) & 0x0F
        wild = rec[0x34] & 0xFF
        hidden_pen = rec[0x35] & 0xFF

        return int(core_sum + morale - prone_injury - bad_beh - wild - hidden_pen)

    def _load_player(self, rec_index: int):
        rec = bytes(self.data[self._rec_slice(rec_index)])

        self.v_first.set(get_ascii(rec, 0x0C, 6))
        self.v_surname.set(get_ascii(rec, 0x00, 12))
        self.v_wages.set(str(str(u16be(rec[0x12:0x14]))))
        self.v_value.set(str(str(u16be(rec[0x14:0x16]))))

        self.v_pos.set(POS_LABELS.get(rec[0x1C], f"0x{rec[0x1C]:02X}"))
        self.v_status.set(STATUS_LABELS.get(rec[0x1D], f"0x{rec[0x1D]:02X}"))

        self.v_age.set(str(AGE_BASE - rec[0x1E]))
        self.v_caps.set(str(rec[0x1F]))
        self.v_fresh.set(str(rec[0x2A]))

        # season
        self.v_apps.set(str(rec[0x18]))
        self.v_goals.set(str(rec[0x1A]))
        self.v_cup.set(str(rec[0x1B]))
        # Hat tricks / Penalty goals are packed in 0x2C (hi nibble / lo nibble)
        b2c = rec[0x2C]
        ht = (b2c >> 4) & 0x0F
        pens = b2c & 0x0F
        self.v_hat.set(str(ht))
        self.v_pens.set(str(pens))
        self.v_mom.set(str(rec[0x25]))
        self.v_subapps.set(str(rec[0x27]))

        # discipline
        red, yellow = get_packed_pair(rec[0x21])
        self.v_red.set(str(red))
        self.v_yellow.set(str(yellow))
        ht, pens = get_packed_pair(rec[0x2C])
        self.v_penpts.set(str(rec[0x36]))
        self.v_susp.set(str(rec[0x3D]))

        # attributes
        passing, shooting = get_packed_pair(rec[0x20])
        self.stats["Passing"].set(str(passing))
        self.stats["Shooting"].set(str(shooting))
        self.stats["Control"].set(str(rec[0x22]))
        self.stats["Fitness"].set(str(rec[0x23]))
        stamina, heading = get_packed_pair(rec[0x24])
        self.stats["Stamina"].set(str(stamina))
        self.stats["Heading"].set(str(heading))
        vision, tackling = get_packed_pair(rec[0x26])
        self.stats["Vision"].set(str(vision))
        self.stats["Tackling"].set(str(tackling))
        rel, infl = get_packed_pair(rec[0x28])
        self.stats["Reliability"].set(str(rel))
        self.stats["Influence"].set(str(infl))
        att, exp = get_packed_pair(rec[0x2B])
        self.stats["Attitude"].set(str(att))
        self.stats["Experience"].set(str(exp))
        spd, mark = get_packed_pair(rec[0x2D])
        self.stats["Speed"].set(str(spd))
        self.stats["Marking"].set(str(mark))

        # meta
        self.v_gid.set(str(rec[0x17]))
        self.v_transfer.set(str(rec[0x2F]))
        self.v_neg.set(str(rec[0x35]))
        self.v_flags.set(f"0x{rec[0x3B]:02X}")

        # negatives
        b31 = rec[0x31]
        self.v_injury.set(str(b31 & 0x0F))
        self.v_badbeh.set(str((b31 >> 4) & 0x0F))
        self.v_wild.set(str(rec[0x34]))
        self.v_total.set(str(self._compute_total_score(rec)))

        # internals read-only
        self.v_x16.set(f"{rec[0x16]} (0x{rec[0x16]:02X})")
        self.v_x19.set(f"{rec[0x19]} (0x{rec[0x19]:02X})")
        self.v_x29.set(f"{rec[0x29]} (0x{rec[0x29]:02X})")
        self.v_x3c.set(f"{rec[0x3C]} (0x{rec[0x3C]:02X})")


    def reset_current_player(self):
        """Reset the Player UI back to the last *applied/staged* state (in-memory buffer).

        This discards any un-applied widget edits without touching disk. Use Revert
        to restore the on-disk state (and clear staged changes).
        """
        if self.current_player_index is None:
            return
        try:
            self._load_player(self.current_player_index)
        except Exception:
            pass

    def reload_current_player(self):
        """Revert current player (and underlying PLAYER buffer) back to last-on-disk state.

        In recent UI refactors, this button ended up only reloading the widgets
        from the *in-memory* buffer (self.data), which meant it could no longer
        discard unsaved edits. Here we restore the original behavior: re-read
        the active PLAYER*.DAT from disk, replace the active buffer, then reload
        the currently-selected player record.
        """
        if self.current_player_index is None:
            return

        # If we know where the active PLAYER file lives, re-read it to discard
        # unsaved in-memory edits.
        try:
            if getattr(self, 'player_path', None) is not None:
                p = Path(self.player_path)
                if p.exists():
                    raw = p.read_bytes()
                    if len(raw) % REC_SIZE != 0:
                        raise ValueError(f"PLAYER file size {len(raw)} is not a multiple of {REC_SIZE}.")
                    self.data = bytearray(raw)

                    # Keep DB-mode mirrors in sync (so switching leagues doesn't
                    # bring back the edited buffer).
                    if getattr(self, 'db_mode', False):
                        try:
                            if getattr(self, 'db_player1_path', None) and Path(self.db_player1_path) == p:
                                self.db_player1_data = self.data
                            if getattr(self, 'db_player2_path', None) and Path(self.db_player2_path) == p:
                                self.db_player2_data = self.data
                        except Exception:
                            pass
        except Exception as e:
            try:
                messagebox.showerror("Revert PLAYER", f"Failed to reload PLAYER file from disk:\n{e}")
            except Exception:
                pass

        # Refresh the UI from the (now reverted) active buffer
        self._load_player(self.current_player_index)

    # ---- GOD logic (mutates underlying file buffer via memoryview) ----
    def _apply_god_to_record(self, rec, maxv: int = 10):
        """
        Max out desirable attributes for a single 0x40-byte player record (in-place).
        - Max core attributes to 10
        - Max freshness
        - Heal injured roster state
        - Clear negative traits (0x30â0x34)
        - Clear hidden score penalty scalar (0x35)
        - Clear suspension + penalty points
        Does NOT touch: names, position, global id, internal bytes, captain/pen-taker flags.
        """
        # Core attributes to maxv (TM94 uses 4-bit nibbles: 0â15)
        maxv = int(max(0, min(15, maxv)))
        set_packed_pair(rec, 0x20, maxv, maxv)  # Passing/Shooting
        rec[0x22] = maxv  # Control (low nibble used in-game; safe to store 0â15)
        rec[0x23] = maxv  # Fitness
        set_packed_pair(rec, 0x24, maxv, maxv)  # Stamina/Heading
        set_packed_pair(rec, 0x26, maxv, maxv)  # Vision/Tackling
        set_packed_pair(rec, 0x28, maxv, maxv)  # Reliability/Influence
        set_packed_pair(rec, 0x2B, maxv, maxv)  # Attitude/Experience
        set_packed_pair(rec, 0x2D, maxv, maxv)  # Speed/Marking

        # Freshness max: UI 20 -> raw 40 (0x28) since stored doubled

        # Heal roster injury flag: Injured -> Reserve (safe)
        if rec[0x1D] == 0x0B:
            rec[0x1D] = 0x09

        # Clear negative traits (4 bytes) + wild-tackling modifier
        rec[0x30] = 0
        rec[0x31] = 0
        rec[0x32] = 0
        rec[0x33] = 0
        rec[0x34] = 0

        # Clear hidden total-score penalty scalar
        rec[0x35] = 0

        # Discipline clean-up
        rec[0x3D] = 0  # weeks suspended
        rec[0x36] = 0  # penalty points

    def god_player(self):
        if self.data is None or self.current_player_index is None:
            return
        rec = memoryview(self.data)[self._rec_slice(self.current_player_index)]
        self._apply_god_to_record(rec)
        self._load_player(self.current_player_index)
        self.status_var.set("GOD applied to player (remember to Save).")

    def god_team(self):
        if self.data is None or not self.current_club:
            return
        squad_off = self.club_to_offset[self.current_club]
        base_rec = squad_off // REC_SIZE

        changed = 0
        for slot in range(SQUAD_SIZE):
            rec_idx = base_rec + slot
            rec_view = memoryview(self.data)[self._rec_slice(rec_idx)]

            # Skip vacant slots
            fn = get_ascii(bytes(rec_view), 0x0C, 6).strip()
            sn = get_ascii(bytes(rec_view), 0x00, 12).strip()
            pos = rec_view[0x1C]
            st = rec_view[0x1D]
            is_blank = (fn == "" and sn == "")
            is_vacant = (pos == 0x07) or (st == 0x0C) or is_blank
            if is_vacant:
                continue

            self._apply_god_to_record(rec_view)
            changed += 1

        # Refresh list and clear player selection
        self._populate_player_list(squad_off)
        self.status_var.set(f"GOD applied to team ({changed} players). Remember to Save.")


    def god_player_15(self):
        """Set the currently selected player's core attributes to 15 (0â15 TM94 range)."""
        if self.data is None or self.current_player_index is None:
            return
        rec = memoryview(self.data)[self._rec_slice(self.current_player_index)]
        self._apply_god_to_record(rec, 15)
        self._load_player(self.current_player_index)
        self.status_var.set("GOD(15) applied to player (remember to Save).")

    def god_team_15(self):
        """Set the current team's (non-vacant) squad core attributes to 15 (0â15 TM94 range)."""
        if self.data is None or not self.current_club:
            return
        squad_off = self.club_to_offset[self.current_club]
        base_rec = squad_off // REC_SIZE

        changed = 0
        for slot in range(SQUAD_SIZE):
            rec_idx = base_rec + slot
            rec_view = memoryview(self.data)[self._rec_slice(rec_idx)]

            # Skip vacant slots
            fn = get_ascii(bytes(rec_view), 0x0C, 6).strip()
            sn = get_ascii(bytes(rec_view), 0x00, 12).strip()
            pos = rec_view[0x1C]
            st = rec_view[0x1D]
            is_blank = (fn == "" and sn == "")
            is_vacant = (pos == 0x07) or (st == 0x0C) or is_blank
            if is_vacant:
                continue

            self._apply_god_to_record(rec_view, 15)
            changed += 1

        # Refresh list and clear player selection
        self._populate_player_list(squad_off)
        self.status_var.set(f"GOD(15) applied to team ({changed} players). Remember to Save.")

    # ---- Apply changes (mutates underlying file buffer via memoryview) ----
    def apply_changes(self):
        if self.data is None or self.current_player_index is None:
            return

        rec = memoryview(self.data)[self._rec_slice(self.current_player_index)]

        try:
            set_ascii(rec, 0x00, 12, self.v_surname.get())
            set_ascii(rec, 0x0C, 6, self.v_first.get())

            set_u16be(rec, 0x12, parse_int_auto(self.v_wages.get()))
            set_u16be(rec, 0x14, parse_int_auto(self.v_value.get()))

            if self.v_pos.get() in INV_POS:
                rec[0x1C] = INV_POS[self.v_pos.get()]
            if self.v_status.get() in INV_STATUS:
                rec[0x1D] = INV_STATUS[self.v_status.get()]

            age = max(15, min(60, int(float(self.v_age.get() or 0))))
            rec[0x1E] = max(0, min(255, AGE_BASE - age))
            rec[0x1F] = max(0, min(255, int(self.v_caps.get() or 0)))

            fresh_ui = float(self.v_fresh.get() or 0)

            rec[0x18] = max(0, min(255, int(self.v_apps.get() or 0)))
            rec[0x1A] = max(0, min(255, int(self.v_goals.get() or 0)))
            rec[0x1B] = max(0, min(255, int(self.v_cup.get() or 0)))
            rec[0x25] = max(0, min(255, int(self.v_mom.get() or 0)))
            rec[0x27] = max(0, min(255, int(self.v_subapps.get() or 0)))

            set_packed_pair(rec, 0x21, int(self.v_red.get() or 0), int(self.v_yellow.get() or 0))
            set_packed_pair(rec, 0x2C, int(self.v_hat.get() or 0), int(self.v_pens.get() or 0))
            rec[0x36] = max(0, min(255, int(self.v_penpts.get() or 0)))
            rec[0x3D] = max(0, min(255, int(self.v_susp.get() or 0)))

            def stat(name): return max(0, min(15, int(self.stats[name].get() or 0)))
            set_packed_pair(rec, 0x20, stat("Passing"), stat("Shooting"))
            rec[0x22] = stat("Control")
            rec[0x23] = stat("Fitness")
            set_packed_pair(rec, 0x24, stat("Stamina"), stat("Heading"))
            set_packed_pair(rec, 0x26, stat("Vision"), stat("Tackling"))
            set_packed_pair(rec, 0x28, stat("Reliability"), stat("Influence"))
            set_packed_pair(rec, 0x2B, stat("Attitude"), stat("Experience"))
            set_packed_pair(rec, 0x2D, stat("Speed"), stat("Marking"))

            rec[0x2F] = max(0, min(255, int(self.v_transfer.get() or 0)))

            # Cap 0x35 at 0x00â0x20 (recommended safe editor range)
            rec[0x35] = max(0, min(0x20, int(self.v_neg.get() or 0)))
            # negatives (0x31 packed nibbles, 0x34 byte)
            inj = max(0, min(15, int(self.v_injury.get() or 0)))
            bad = max(0, min(15, int(self.v_badbeh.get() or 0)))
            rec[0x31] = ((bad & 0x0F) << 4) | (inj & 0x0F)
            rec[0x34] = max(0, min(255, int(self.v_wild.get() or 0)))



            flags_s = self.v_flags.get().strip().lower()
            flags = int(flags_s, 16) if flags_s.startswith("0x") else int(flags_s or 0)
            rec[0x3B] = max(0, min(255, flags))

        except Exception as e:
            messagebox.showerror("Apply failed", str(e))
            return

        self._load_player(self.current_player_index)

        # Refresh the visible row text for this player (preserve displayed numbering 01â20)
        sel = self.player_list.curselection()
        if sel:
            row = sel[0]
            prefix = f"{row + 1:02d}  "
            self.player_list.delete(row)
            self.player_list.insert(row, prefix + f"{self.v_first.get().strip()} {self.v_surname.get().strip()}".strip())
            self.player_list.selection_set(row)

        self.status_var.set("Changes applied (remember to Save).")


    # =========================
    # MAP viewer (indexed 8-bit)
    # =========================

    def _load_palette_any(self, path: Path) -> List[Tuple[int, int, int]]:
        """Load a 256-colour palette for .MAP previews.

        Supports:
          - .json: expects {"colors":[[r,g,b],...]} (like menu_ui_palette_256.json)
          - .gpl: GIMP Palette
          - .pal: raw 768-byte RGB triplets OR JASC-PAL text

        Returns list of 256 (r,g,b) tuples.
        """
        p = Path(path)
        ext = p.suffix.lower()

        # Start with fallback palette
        pal = list(self._palette256())

        try:
            if ext == ".json":
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "colors" in data and isinstance(data["colors"], list):
                    arr = data["colors"]
                    for i, rgb in enumerate(arr[:256]):
                        if isinstance(rgb, (list, tuple)) and len(rgb) >= 3:
                            pal[i] = (int(rgb[0]) & 255, int(rgb[1]) & 255, int(rgb[2]) & 255)
                return pal

            if ext == ".gpl":
                lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
                idx = 0
                for line in lines:
                    s = line.strip()
                    if not s or s.startswith("#"):
                        continue
                    low = s.lower()
                    if low.startswith("gimp palette") or low.startswith("name:") or low.startswith("columns:"):
                        continue
                    parts = s.split()
                    if len(parts) >= 3:
                        try:
                            r = int(parts[0]); g = int(parts[1]); b = int(parts[2])
                            if idx < 256:
                                pal[idx] = (r & 255, g & 255, b & 255)
                                idx += 1
                        except Exception:
                            pass
                return pal

            if ext == ".pal":
                raw = p.read_bytes()

                # JASC-PAL (text)
                if raw.startswith(b"JASC-PAL"):
                    txt = raw.decode("ascii", errors="ignore").splitlines()
                    idx = 0
                    for line in txt:
                        line = line.strip()
                        if not line or line.startswith("JASC-PAL") or line == "0100" or line.isdigit():
                            continue
                        parts = line.split()
                        if len(parts) >= 3:
                            try:
                                r = int(parts[0]); g = int(parts[1]); b = int(parts[2])
                                if idx < 256:
                                    pal[idx] = (r & 255, g & 255, b & 255)
                                    idx += 1
                            except Exception:
                                pass
                    return pal

                # Raw RGB triplets (768 bytes)
                if len(raw) >= 768:
                    for i in range(256):
                        pal[i] = (raw[i*3], raw[i*3+1], raw[i*3+2])
                    return pal

        except Exception:
            pass

        return pal

    def _ppm_from_indexed(self, pixels: bytes, w: int, h: int, pal: List[Tuple[int, int, int]]) -> bytes:
        """Build a binary PPM (P6) image from indexed pixels using palette.

        Tk PhotoImage can load PPM bytes via PhotoImage(data=...).
        """
        header = f"P6\n{w} {h}\n255\n".encode("ascii")
        out = bytearray(w * h * 3)
        o = 0
        # pixels length assumed w*h
        for i in range(w * h):
            r, g, b = pal[pixels[i]]
            out[o] = r
            out[o + 1] = g
            out[o + 2] = b
            o += 3
        return header + bytes(out)

    def _guess_map_sizes(self, nbytes: int) -> List[Tuple[int, int, int]]:
        """Return candidate (skip, w, h) triples to quickly try decoding."""
        common_w = [16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 120, 128, 160, 176, 192, 200, 224, 240, 256, 320]
        common_h = [16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 120, 128, 160, 176, 192, 200, 224, 240, 256, 320]
        skips = [0, 4, 8, 16, 32, 64, 128, 256]

        cands: List[Tuple[int, int, int]] = []
        for skip in skips:
            if nbytes <= skip:
                continue
            usable = nbytes - skip
            for w in common_w:
                if w > 0 and usable % w == 0:
                    h = usable // w
                    if h in common_h:
                        cands.append((skip, w, h))

        # square-ish fallback guesses
        for skip in skips:
            usable = nbytes - skip
            if usable <= 0:
                continue
            root = int(usable ** 0.5)
            for w in range(max(8, root - 8), root + 9):
                if w > 0 and usable % w == 0:
                    h = usable // w
                    if 8 <= w <= 512 and 8 <= h <= 512:
                        cands.append((skip, w, h))

        # de-dupe preserving order
        seen = set()
        out = []
        for t in cands:
            if t not in seen:
                seen.add(t)
                out.append(t)
        return out[:40]

    def _build_maps_tab(self):
        f = self.tab_maps
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=3)

        # State
        self.map_path: Optional[Path] = None
        self.map_bytes: Optional[bytes] = None
        self.map_palette: List[Tuple[int, int, int]] = list(self._palette256())
        self.map_palette_vga6 = tk.BooleanVar(value=True)  # quantize to VGA 6-bit DAC
        # Crest palette override (indices 0..63) used for ICONS.CHR / crests preset
        self.crest_palette_on = tk.BooleanVar(value=False)
        self.crest_force_master_on_import = tk.BooleanVar(value=True)  # Force palette indices to match master map on import
        self.crest_palette_name = tk.StringVar(value="Template")
        self.crest_palette_64: List[Tuple[int,int,int]] = list(CREST_TEMPLATE_64)
        self.map_preset_kind: str = ""

        self.map_w = tk.StringVar(value="0")
        self.map_h = tk.StringVar(value="0")
        self.map_skip = tk.StringVar(value="0")
        self.map_stride = tk.StringVar(value="0")  # 0 => width
        self.map_record_stride = tk.StringVar(value="0")  # 0 => tile_bytes (tileset mode)
        self.map_record_header = tk.StringVar(value="0")  # bytes to skip at start of each record (tileset mode)

        self.map_info = tk.StringVar(value="No map loaded.")
        self.map_guess_var = tk.StringVar(value="")
        self.map_auto_apply = tk.BooleanVar(value=True)

        # Tileset mode (treat file as sequential tiles of tile_w x tile_h bytes)
        self.map_tileset_mode = tk.BooleanVar(value=False)
        self.map_tile_w = tk.StringVar(value="16")
        self.map_tile_h = tk.StringVar(value="16")
        self.map_tile_index = tk.StringVar(value="0")
        # Keep Before/After previews in sync when stepping tile index
        self.map_tile_index.trace_add("write", self._on_map_tile_index_change)
        self.map_tiles_info = tk.StringVar(value="Tileset: off")

        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.columnconfigure(0, weight=1)

        btnrow = ttk.Frame(left)
        btnrow.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Button(btnrow, text="Open .MAP / .CHRâ¦", command=self.open_map_file).pack(side=tk.LEFT)
        ttk.Button(btnrow, text="Save asâ¦", command=self.save_map_as).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(btnrow, text="Load paletteâ¦", command=self.load_map_palette).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Checkbutton(btnrow, text="VGA 6-bit", variable=self.map_palette_vga6, command=self.render_map_preview).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(btnrow, text="Load flag palette", command=self.load_flag_palette).pack(side=tk.LEFT, padx=(8, 0))

        presets = ttk.LabelFrame(left, text="Presets", padding=6)
        presets.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Button(presets, text="Flags 32Ã32 (seq)", command=lambda: self.apply_map_preset("flags32")).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(presets, text="Flags 48Ã48 (seq)", command=lambda: self.apply_map_preset("flags48")).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(presets, text="Tiles 16Ã16 (seq)", command=lambda: self.apply_map_preset("tiles16")).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(presets, text="Bitmap 96Ã115", command=lambda: self.apply_map_preset("bitmap")).pack(side=tk.LEFT)
        ttk.Button(presets, text="Crests 78Ã64 (ICONS)", command=lambda: self.apply_map_preset("crests78x64")).pack(side=tk.LEFT, padx=(6, 0))

        crestf = ttk.LabelFrame(left, text="Crest palette (ICONS.CHR)", padding=6)
        crestf.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        crestf.columnconfigure(0, weight=1)

        ttk.Checkbutton(
            crestf,
            text="Override palette indices 0â63 when previewing crests",
            variable=self.crest_palette_on,
            command=self.render_map_preview
        ).grid(row=0, column=0, columnspan=4, sticky="w")

        # Palette actions (tidy row)
        crest_actions = ttk.Frame(crestf)
        crest_actions.grid(row=1, column=0, columnspan=5, sticky="ew", pady=(6, 0))
        ttk.Button(crest_actions, text="Editâ¦", command=self.edit_crest_palette).pack(side=tk.LEFT)
        ttk.Button(crest_actions, text="Loadâ¦", command=self.load_crest_palette).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(crest_actions, text="Saveâ¦", command=self.save_crest_palette).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(crest_actions, text="Extract palette from screenshotâ¦", command=self.extract_crest_palette_from_screenshot).pack(side=tk.LEFT, padx=(8, 0))

        # Crest image actions (tidy row)
        crest_io = ttk.Frame(crestf)
        crest_io.grid(row=2, column=0, columnspan=5, sticky="ew", pady=(6, 0))
        ttk.Button(crest_io, text="Export crest PNGâ¦", command=self.export_current_crest_png).pack(side=tk.LEFT)
        ttk.Button(crest_io, text="Import crest PNGâ¦", command=self.import_current_crest_png).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(crest_io, text="Import AI crestâ¦", command=self.import_ai_crest_image).pack(side=tk.LEFT, padx=(8, 0))

        # AI import options
        if not hasattr(self, "ai_bg_tol_var"):
            self.ai_bg_tol_var = tk.IntVar(value=30)    # default tolerance
        ttk.Label(crestf, text="BG tolerance:").grid(row=3, column=1, sticky="e", padx=(8, 0), pady=(6, 0))
        self.ai_bg_tol_spin = ttk.Spinbox(crestf, from_=0, to=100, textvariable=self.ai_bg_tol_var, width=6)
        self.ai_bg_tol_spin.grid(row=3, column=2, sticky="w", padx=(8, 0), pady=(6, 0))

        if not hasattr(self, "ai_bg_colour_var"):
            self.ai_bg_colour_var = tk.StringVar(value="None")

        ttk.Label(crestf, text="Background:").grid(row=4, column=1, sticky="e", padx=(8, 0), pady=(6, 0))
        self.ai_bg_colour_combo = ttk.Combobox(
            crestf,
            textvariable=self.ai_bg_colour_var,
            values=[name for name, _idx in CREST_BG_OPTIONS],
            state="readonly",
            width=18,
        )
        self.ai_bg_colour_combo.grid(row=4, column=2, sticky="w", padx=(8, 0), pady=(6, 0))

        if not hasattr(self, "ai_layout_mode_var"):
            self.ai_layout_mode_var = tk.StringVar(value="Auto")

        ttk.Label(crestf, text="Layout:").grid(row=5, column=1, sticky="e", padx=(8, 0), pady=(2, 0))
        self.ai_layout_mode_combo = ttk.Combobox(
            crestf,
            textvariable=self.ai_layout_mode_var,
            values=CREST_LAYOUT_OPTIONS,
            state="readonly",
            width=18,
        )
        self.ai_layout_mode_combo.grid(row=5, column=2, sticky="w", padx=(8, 0), pady=(2, 0))



        # Step 3: Simplify colours (posterize/quantize BEFORE resize) for AI imports
        if not hasattr(self, "ai_simplify_colours_var"):
            self.ai_simplify_colours_var = tk.BooleanVar(value=False)
        if not hasattr(self, "ai_simplify_n_var"):
            self.ai_simplify_n_var = tk.IntVar(value=12)

        ttk.Checkbutton(
            crestf,
            text="Simplify colours (pre-quantize, no dither)",
            variable=self.ai_simplify_colours_var
        ).grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))

        ttk.Label(crestf, text="Colours:").grid(row=7, column=1, sticky="e", padx=(8, 0), pady=(2, 0))
        self.ai_simplify_n_combo = ttk.Combobox(
            crestf,
            textvariable=self.ai_simplify_n_var,
            values=[4, 6, 8, 12, 16, 24],
            state="readonly",
            width=18,
        )
        self.ai_simplify_n_combo.grid(row=7, column=2, sticky="w", padx=(8, 0), pady=(2, 0))

        # Step 4: Remove tiny details / speckle clean-up (post-resize) for AI imports
        # This is a conservative despeckle that targets isolated 1px noise after quantize+resize.
        if not hasattr(self, "ai_despeckle_var"):
            self.ai_despeckle_var = tk.BooleanVar(value=False)
        if not hasattr(self, "ai_despeckle_strength_var"):
            self.ai_despeckle_strength_var = tk.StringVar(value="Low")

        ttk.Checkbutton(
            crestf,
            text="Clean small speckles (post-resize)",
            variable=self.ai_despeckle_var
        ).grid(row=8, column=0, columnspan=3, sticky="w", pady=(8, 0))

        ttk.Label(crestf, text="Strength:").grid(row=9, column=1, sticky="e", padx=(8, 0), pady=(2, 0))
        self.ai_despeckle_strength_combo = ttk.Combobox(
            crestf,
            textvariable=self.ai_despeckle_strength_var,
            values=["Low", "Medium", "High"],
            state="readonly",
            width=18,
        )
        self.ai_despeckle_strength_combo.grid(row=9, column=2, sticky="w", padx=(8, 0), pady=(2, 0))


        def _update_ai_bg_controls(*_):
            # Option A: background replacement controlled by dropdown ("None" = no replacement)
            try:
                sel = str(self.ai_bg_colour_var.get())
            except Exception:
                sel = "None"
            enabled = (sel != "None")
            tol_state = "normal" if enabled else "disabled"
            try:
                self.ai_bg_tol_spin.configure(state=tol_state)
            except Exception:
                pass

        try:
            self.ai_bg_colour_var.trace_add("write", _update_ai_bg_controls)
        except Exception:
            # older tkinter
            self.ai_bg_colour_var.trace("w", _update_ai_bg_controls)
        _update_ai_bg_controls()

        ttk.Button(crestf, text="Saveâ¦", command=self.save_crest_palette).grid(row=2, column=4, sticky="e", padx=(8, 0), pady=(6, 0))

        ttk.Checkbutton(crestf, text="Force master indices on import", variable=self.crest_force_master_on_import).grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))


        ttk.Label(left, textvariable=self.map_info, wraplength=320, justify="left").grid(row=2, column=0, sticky="w", pady=(0, 8))

        form = ttk.LabelFrame(left, text="Decode settings", padding=8)
        form.grid(row=3, column=0, sticky="ew")
        form.columnconfigure(1, weight=1)

        def _row(r, label, var):
            ttk.Label(form, text=label).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
            ttk.Entry(form, textvariable=var, width=10).grid(row=r, column=1, sticky="w", pady=2)

        _row(0, "Width", self.map_w)
        _row(1, "Height", self.map_h)
        _row(2, "Skip bytes", self.map_skip)
        _row(3, "Stride (0=width)", self.map_stride)

        act = ttk.Frame(left)
        act.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        ttk.Checkbutton(act, text="Auto-apply guess on open", variable=self.map_auto_apply).pack(side=tk.LEFT)
        ttk.Button(act, text="Preview changes", command=self.preview_map_changes).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(act, text="Revert changes", command=self.revert_map_changes).pack(side=tk.LEFT, padx=(8, 0))


        tiles = ttk.LabelFrame(left, text="Tileset mode", padding=8)
        tiles.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        tiles.columnconfigure(1, weight=1)

        ttk.Checkbutton(
            tiles,
            text="Treat file as sequential tiles",
            variable=self.map_tileset_mode,
            command=self._update_tileset_limits
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))

        ttk.Label(tiles, text="Tile W").grid(row=2, column=0, sticky="w")
        ttk.Entry(tiles, textvariable=self.map_tile_w, width=6).grid(row=1, column=1, sticky="w", padx=(6, 12))
        ttk.Label(tiles, text="Tile H").grid(row=1, column=2, sticky="w")
        ttk.Entry(tiles, textvariable=self.map_tile_h, width=6).grid(row=1, column=3, sticky="w", padx=(6, 0))

        ttk.Label(tiles, text="Record stride").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(tiles, textvariable=self.map_record_stride, width=8).grid(row=2, column=1, sticky="w", padx=(6, 12), pady=(6, 0))
        ttk.Label(tiles, text="Record header").grid(row=2, column=2, sticky="w", pady=(6, 0))
        ttk.Entry(tiles, textvariable=self.map_record_header, width=8).grid(row=2, column=3, sticky="w", padx=(6, 0), pady=(6, 0))


        ttk.Label(tiles, text="Tile index").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.map_tile_spin = tk.Spinbox(
            tiles, from_=0, to=0, width=8,
            textvariable=self.map_tile_index,
            command=self.render_map_preview
        )
        self.map_tile_spin.grid(row=3, column=1, sticky="w", padx=(6, 12), pady=(6, 0))
        ttk.Button(tiles, text="Prev", command=lambda: self._step_tile(-1)).grid(row=3, column=2, sticky="w", pady=(6, 0))
        ttk.Button(tiles, text="Next", command=lambda: self._step_tile(1)).grid(row=3, column=3, sticky="w", pady=(6, 0))

        ttk.Label(tiles, textvariable=self.map_tiles_info).grid(row=4, column=0, columnspan=4, sticky="w", pady=(6, 0))


        guessbox = ttk.LabelFrame(left, text="Auto-guess sizes", padding=8)
        guessbox.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        guessbox.columnconfigure(0, weight=1)
        self.map_guess_combo = ttk.Combobox(guessbox, state="readonly", textvariable=self.map_guess_var, values=[])
        self.map_guess_combo.grid(row=0, column=0, sticky="ew")
        ttk.Button(guessbox, text="Use selected guess", command=self.apply_selected_map_guess).grid(row=0, column=1, padx=(8, 0))

        right = ttk.Frame(f)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        after_box = ttk.LabelFrame(right, text="After (current)")
        after_box.grid(row=0, column=0, sticky="nsew", padx=4, pady=(4, 2))
        after_box.rowconfigure(0, weight=1)
        after_box.columnconfigure(0, weight=1)
        self.map_preview_label = ttk.Label(after_box, text="(preview)", anchor="center")
        self.map_preview_label.grid(row=0, column=0, sticky="nsew")

        before_box = ttk.LabelFrame(right, text="Before (from file)")
        before_box.grid(row=1, column=0, sticky="nsew", padx=4, pady=(2, 4))
        before_box.rowconfigure(0, weight=1)
        before_box.columnconfigure(0, weight=1)
        self.map_before_label = ttk.Label(before_box, text="(before)", anchor="center")
        self.map_before_label.grid(row=0, column=0, sticky="nsew")



    def _build_regen_tab(self):
        """
        Advanced â Player Regeneration

        UX focus:
          - Preview (Retirements / Regens / Diagnostics) is the primary surface.
          - Controls live below the preview.
          - DB browsing stays in the main Player/Search/Team UX (left panel), not here.
        """
        f = getattr(self, "tab_regen", None)
        if f is None:
            return

        # Single-column layout: Preview (top) + Controls (bottom)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=3)
        f.rowconfigure(1, weight=0)

        top = ttk.Frame(f)
        top.grid(row=0, column=0, sticky="nsew")
        bottom = ttk.Frame(f)
        bottom.grid(row=1, column=0, sticky="ew", pady=(8, 0))

        # --- Preview (primary) ---
        pv = ttk.LabelFrame(top, text="Preview", padding=10)
        pv.pack(fill="both", expand=True)

        self.regen_preview_summary_var = tk.StringVar(value="No preview generated.")
        ttk.Label(pv, textvariable=self.regen_preview_summary_var, justify="left").pack(anchor="w", pady=(0, 6))

        nb = ttk.Notebook(pv)
        nb.pack(fill="both", expand=True)

        # --- Retirements tab ---
        t_ret = ttk.Frame(nb)
        nb.add(t_ret, text="Retirements")

        ret_cols = ("team","slot","name","age0","age1","pos","apps","subs","goals","mom","pens","di","di_band","sps_pct","part","base_p","p","roll","result")
        # Keep preview stable: ~20 visible rows is enough; rely on scrollbars beyond that.
        self.regen_ret_tree = ttk.Treeview(t_ret, columns=ret_cols, show="headings", height=12)
        for c, h, w, a in [
            ("team","Team",160,"w"), ("slot","Slot",45,"center"), ("name","Player",220,"w"),
            ("age0","Age",40,"center"), ("age1","New",40,"center"),
            ("pos","Pos",55,"center"), ("apps","Apps",45,"center"), ("subs","Sub",45,"center"),
            ("goals","G",35,"center"), ("mom","MoM",45,"center"), ("pens","Pen",40,"center"),
            ("di","DI",35,"center"), ("di_band","DI Band",70,"w"),
            ("sps_pct","SPS%",55,"center"), ("part","Part",55,"center"),
            ("base_p","BaseP",60,"center"), ("p","ModP",60,"center"), ("roll","Roll",55,"center"),
            ("result","Result",70,"w")
        ]:
            self.regen_ret_tree.heading(c, text=h)
            self.regen_ret_tree.column(c, width=w, anchor=a)

        # enable click-to-sort on columns
        self._make_treeview_sortable(self.regen_ret_tree, ret_cols, numeric_cols={"slot","age0","age1","apps","subs","goals","mom","pens","di","sps_pct","base_p","p","roll"})

        rysb = ttk.Scrollbar(t_ret, orient="vertical", command=self.regen_ret_tree.yview)
        rxsb = ttk.Scrollbar(t_ret, orient="horizontal", command=self.regen_ret_tree.xview)
        self.regen_ret_tree.configure(yscrollcommand=rysb.set, xscrollcommand=rxsb.set)
        self.regen_ret_tree.grid(row=0, column=0, sticky="nsew")
        rysb.grid(row=0, column=1, sticky="ns")
        rxsb.grid(row=1, column=0, sticky="ew")
        t_ret.grid_rowconfigure(0, weight=1)
        t_ret.grid_rowconfigure(1, weight=0)
        t_ret.grid_columnconfigure(0, weight=1)

        # --- Regens tab ---
        t_reg = ttk.Frame(nb)
        nb.add(t_reg, text="Regens")

        reg_cols = ("seq","new_team","new_slot","new_name","pos","tier","wk_scope","dest_rep","key","src_team","src_slot","src_name","src_csv")
        # Keep preview stable: ~20 visible rows is enough; rely on scrollbars beyond that.
        self.regen_new_tree = ttk.Treeview(t_reg, columns=reg_cols, show="headings", height=12)
        for c, h, w, a in [
            ("seq","#",35,"center"),
            ("new_team","Assigned Team",180,"w"), ("new_slot","Slot",45,"center"),
            ("new_name","New Player",240,"w"), ("pos","Pos",55,"center"),
            ("tier","Tier",45,"center"), ("wk_scope","WK",60,"center"), ("dest_rep","Rep",40,"center"), ("key","Key Stats",140,"w"),
            ("src_team","From Team",180,"w"), ("src_slot","Slot",45,"center"), ("src_name","Retired Player",220,"w"), ("src_csv","Source CSV",160,"w")
        ]:
            self.regen_new_tree.heading(c, text=h)
            self.regen_new_tree.column(c, width=w, anchor=a)

        # enable click-to-sort on columns
        self._make_treeview_sortable(self.regen_new_tree, reg_cols, numeric_cols={"seq","new_slot","src_slot","dest_rep"})

        nysb = ttk.Scrollbar(t_reg, orient="vertical", command=self.regen_new_tree.yview)
        nxsb = ttk.Scrollbar(t_reg, orient="horizontal", command=self.regen_new_tree.xview)
        self.regen_new_tree.configure(yscrollcommand=nysb.set, xscrollcommand=nxsb.set)
        self.regen_new_tree.grid(row=0, column=0, sticky="nsew")
        nysb.grid(row=0, column=1, sticky="ns")
        nxsb.grid(row=1, column=0, sticky="ew")
        t_reg.grid_rowconfigure(0, weight=1)
        t_reg.grid_rowconfigure(1, weight=0)
        t_reg.grid_columnconfigure(0, weight=1)

        # --- Diagnostics tab ---
        t_diag = ttk.Frame(nb)
        nb.add(t_diag, text="Diagnostics")
        t_diag.columnconfigure(0, weight=1)
        t_diag.rowconfigure(1, weight=1)

        if not hasattr(self, "regen_diag_var"):
            self.regen_diag_var = tk.StringVar(value="No preview yet.")
        ttk.Label(t_diag, textvariable=self.regen_diag_var, justify="left", wraplength=980).grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 2))

        diag_cols = ("team", "count")
        self.regen_assign_tree = ttk.Treeview(t_diag, columns=diag_cols, show="headings", height=10)
        self.regen_assign_tree.heading("team", text="Team")
        self.regen_assign_tree.heading("count", text="# Assigned")
        self.regen_assign_tree.column("team", width=260, anchor="w")
        self.regen_assign_tree.column("count", width=90, anchor="center")

        self._make_treeview_sortable(self.regen_assign_tree, diag_cols, numeric_cols={"count"})

        dysb = ttk.Scrollbar(t_diag, orient="vertical", command=self.regen_assign_tree.yview)
        self.regen_assign_tree.configure(yscrollcommand=dysb.set)
        self.regen_assign_tree.grid(row=1, column=0, sticky="nsew", padx=(6,0), pady=(2,6))
        dysb.grid(row=1, column=1, sticky="ns", pady=(2,6))

        # --- Controls (unified area) ---
        controls = ttk.LabelFrame(bottom, text="Controls", padding=10)
        controls.pack(fill="x", expand=False)

        # Header/status (compact)
        hdr = ttk.Frame(controls)
        hdr.pack(fill="x", pady=(0, 8))
        ttk.Label(hdr, text="End of Season Regeneration", font=("TkDefaultFont", 10, "bold")).pack(side="left")
        ttk.Label(hdr, text="   ").pack(side="left")
        ttk.Label(hdr, text="DB status:").pack(side="left")
        ttk.Label(hdr, textvariable=self.regen_db_status_var).pack(side="left", padx=(6, 0))
        ttk.Button(hdr, text="Re-scan Player DB", command=self._regen_refresh_player_index).pack(side="right")

        # --- Regen Style (UX-1: UI only; presets will be wired in a later patch) ---
        if not hasattr(self, "regen_style_var"):
            self.regen_style_var = tk.StringVar(value="hybrid")
        if not hasattr(self, "regen_style_summary_var"):
            self.regen_style_summary_var = tk.StringVar(value="")
        if not hasattr(self, "regen_style_custom_var"):
            self.regen_style_custom_var = tk.StringVar(value="")

        style_row = ttk.Frame(controls)
        style_row.pack(fill="x", pady=(0, 8))
        ttk.Label(style_row, text="Regeneration Realism:").pack(side="left")

        rb_frame = ttk.Frame(style_row)
        rb_frame.pack(side="left", padx=(8, 0))
        ttk.Radiobutton(rb_frame, text="Random", value="random", variable=self.regen_style_var, command=self._regen_style_on_change).pack(side="left")
        ttk.Radiobutton(rb_frame, text="Hybrid", value="hybrid", variable=self.regen_style_var, command=self._regen_style_on_change).pack(side="left", padx=(8, 0))
        ttk.Radiobutton(rb_frame, text="Realism", value="realism", variable=self.regen_style_var, command=self._regen_style_on_change).pack(side="left", padx=(8, 0))

        ttk.Label(style_row, textvariable=self.regen_style_summary_var).pack(side="left", padx=(12, 0))
        ttk.Label(style_row, textvariable=self.regen_style_custom_var).pack(side="left", padx=(6, 0))

        # initialise style summary + preset snapshot
        self._regen_style_on_change(init=True)

                # --- Basic options (always visible) ---
        # Ensure key vars exist before wiring widgets
        if not hasattr(self, 'regen_wonderkids_per_season_var'):
            self.regen_wonderkids_per_season_var = tk.IntVar(value=0)

        # Core status indicators beside the realism selector
        ttk.Label(style_row, text='   Season aging/evolution: ON').pack(side='left', padx=(14, 0))
        ttk.Label(style_row, text='   GK safety: ON').pack(side='left', padx=(12, 0))

        # Wonderkids per season sits directly under the realism selector
        wk_row = ttk.Frame(controls)
        wk_row.pack(fill='x', pady=(0, 6))
        ttk.Label(wk_row, text='Wonderkids per season:').pack(side='left')
        ttk.Spinbox(wk_row, from_=0, to=100, width=5, textvariable=self.regen_wonderkids_per_season_var).pack(side='left', padx=(8, 0))

        # --- Advanced expand/collapse (expands down; collapses back up) ---
        if not hasattr(self, '_regen_adv_open_var'):
            self._regen_adv_open_var = tk.BooleanVar(value=False)

        adv_toggle_row = ttk.Frame(controls)
        adv_toggle_row.pack(fill='x', pady=(0, 8))

        # Advanced region is hosted in a fixed-height shell to avoid notebook/layout reflow stutter
        # when expanding/collapsing. We swap a same-height spacer with the advanced content.
        adv_shell = ttk.Frame(controls)
        adv_shell.pack(fill='x', pady=(0, 8))
        adv_shell.pack_propagate(False)

        adv_spacer = ttk.Frame(adv_shell)
        advf = ttk.Frame(adv_shell)  # actual advanced content container
        self._regen_adv_container = advf

        def _regen_set_adv(open_: bool):
            try:
                self._regen_adv_open_var.set(bool(open_))
            except Exception:
                pass
            if open_:
                # show advanced content, hide spacer
                try:
                    adv_spacer.pack_forget()
                except Exception:
                    pass
                try:
                    advf.pack(fill='both', expand=True)
                except Exception:
                    pass
                try:
                    adv_btn.configure(text='Done')
                except Exception:
                    pass
            else:
                # hide advanced content, show spacer (same height as adv content)
                try:
                    advf.pack_forget()
                except Exception:
                    pass
                try:
                    adv_spacer.pack(fill='both', expand=True)
                except Exception:
                    pass
                try:
                    adv_btn.configure(text='Advanced')
                except Exception:
                    pass

        def _regen_toggle_adv():
            try:
                now = bool(self._regen_adv_open_var.get())
            except Exception:
                now = False
            _regen_set_adv(not now)

        adv_btn = ttk.Button(adv_toggle_row, text='Advanced', command=_regen_toggle_adv)
        adv_btn.pack(side='left')

        # Default collapsed (we'll size the shell after building contents below)
        _regen_set_adv(False)

        rw = ttk.LabelFrame(advf, text="Regen and Wonderkids", padding=10)
        rw.pack(fill="x", pady=(0, 8))

        rw_cols = ttk.Frame(rw)
        rw_cols.pack(fill="x")
        rw_cols.columnconfigure(0, weight=0)
        rw_cols.columnconfigure(1, weight=1)

        rw_left = ttk.Frame(rw_cols)
        rw_left.grid(row=0, column=0, sticky="nw")
        rw_right = ttk.Frame(rw_cols)
        rw_right.grid(row=0, column=1, sticky="nw", padx=(16, 0))

        # Vars (Config pack 1)
        if not hasattr(self, "regen_spread_mode_var"):
            self.regen_spread_mode_var = tk.StringVar(value="round_robin")
        if not hasattr(self, "regen_ret_start_age_var"):
            self.regen_ret_start_age_var = tk.IntVar(value=34)
        if not hasattr(self, "regen_ret_forced_age_var"):
            self.regen_ret_forced_age_var = tk.IntVar(value=42)
        if not hasattr(self, "regen_perf_protect_var"):
            self.regen_perf_protect_var = tk.BooleanVar(value=True)
        if not hasattr(self, "regen_age_min_var"):
            self.regen_age_min_var = tk.IntVar(value=16)
        if not hasattr(self, "regen_age_max_var"):
            self.regen_age_max_var = tk.IntVar(value=21)
        if not hasattr(self, "regen_reset_caps_var"):
            self.regen_reset_caps_var = tk.BooleanVar(value=True)
        if not hasattr(self, "regen_kaggle_club_pref_var"):
            self.regen_kaggle_club_pref_var = tk.StringVar(value="off")
        if not hasattr(self, "regen_kaggle_all_allow_fallback_var"):
            self.regen_kaggle_all_allow_fallback_var = tk.BooleanVar(value=False)
        if not hasattr(self, "regen_wk_scope_var"):
            self.regen_wk_scope_var = tk.StringVar(value="academy")
        if not hasattr(self, "regen_wk_rep_scaling_var"):
            self.regen_wk_rep_scaling_var = tk.BooleanVar(value=True)

        # Left: Regen + Wonderkids knobs (compact grid)

        # UI/display mapping: Off/Mixed/Strong/Full -> internal off/hybrid/strong/all
        _ui_to_int = {"Off": "off", "Mixed": "hybrid", "Strong": "strong", "Full": "all"}
        _int_to_ui = {v: k for k, v in _ui_to_int.items()}
        if not hasattr(self, 'regen_realism_mode_ui_var'):
            try:
                cur = str(self.regen_kaggle_club_pref_var.get() or 'off').strip().lower()
            except Exception:
                cur = 'off'
            self.regen_realism_mode_ui_var = tk.StringVar(value=_int_to_ui.get(cur, 'Off'))
            def _sync_ui_to_int(*_):
                try:
                    ui = str(self.regen_realism_mode_ui_var.get() or 'Off')
                    self.regen_kaggle_club_pref_var.set(_ui_to_int.get(ui, 'off'))
                except Exception:
                    pass
            def _sync_int_to_ui(*_):
                try:
                    cur2 = str(self.regen_kaggle_club_pref_var.get() or 'off').strip().lower()
                    self.regen_realism_mode_ui_var.set(_int_to_ui.get(cur2, 'Off'))
                except Exception:
                    pass
            try:
                self.regen_realism_mode_ui_var.trace_add('write', _sync_ui_to_int)
            except Exception:
                try:
                    self.regen_realism_mode_ui_var.trace('w', _sync_ui_to_int)
                except Exception:
                    pass
            try:
                self.regen_kaggle_club_pref_var.trace_add('write', _sync_int_to_ui)
            except Exception:
                try:
                    self.regen_kaggle_club_pref_var.trace('w', _sync_int_to_ui)
                except Exception:
                    pass

        # Left: Regen + Wonderkids knobs (grouped)
        cfg = ttk.Frame(rw_left)
        cfg.pack(anchor="nw")
        cfg.grid_columnconfigure(0, weight=0)
        cfg.grid_columnconfigure(1, weight=0)
        cfg.grid_columnconfigure(2, weight=0)

        # --- Mode dropdowns (uniform look) ---
        row = 0
        ddw = 12

        ttk.Label(cfg, text="Spread:").grid(row=row, column=0, sticky="w")
        spread_cb = ttk.Combobox(
            cfg,
            textvariable=self.regen_spread_mode_var,
            values=("round_robin", "shuffled", "clustered"),
            width=ddw,
            state="readonly",
        )
        spread_cb.grid(row=row, column=1, sticky="w", padx=(6, 0))
        ttk.Label(cfg, text="(dest only)").grid(row=row, column=2, sticky="w", padx=(8, 0))

        row += 1
        ttk.Label(cfg, text="Realism mode:").grid(row=row, column=0, sticky="w", pady=(6, 0))
        _kcp = ttk.Combobox(
            cfg,
            state="readonly",
            width=ddw,
            values=("Off", "Mixed", "Strong", "Full"),
            textvariable=self.regen_realism_mode_ui_var,
        )
        _kcp.grid(row=row, column=1, sticky="w", padx=(6, 0), pady=(6, 0))

        row += 1
        ttk.Label(cfg, text="Wonderkids:").grid(row=row, column=0, sticky="w", pady=(6, 0))
        wk_cb = ttk.Combobox(
            cfg,
            state="readonly",
            width=ddw,
            values=("academy", "global"),
            textvariable=self.regen_wk_scope_var,
        )
        wk_cb.grid(row=row, column=1, sticky="w", padx=(6, 0), pady=(6, 0))

        # --- Age ranges (aligned, with Min/Max headers) ---
        row += 1
        ages = ttk.Frame(cfg)
        ages.grid(row=row, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ages.grid_columnconfigure(0, weight=0)
        ages.grid_columnconfigure(1, weight=0)
        ages.grid_columnconfigure(2, weight=0)

        ttk.Label(ages, text="").grid(row=2, column=0, sticky="w")
        ttk.Label(ages, text="Min").grid(row=0, column=1, sticky="w", padx=(6, 0))
        ttk.Label(ages, text="Max").grid(row=0, column=2, sticky="w", padx=(12, 0))

        ttk.Label(ages, text="Retire age:").grid(row=2, column=0, sticky="w", pady=(2, 0))
        ttk.Spinbox(ages, from_=30, to=45, width=4, textvariable=self.regen_ret_start_age_var).grid(
            row=1, column=1, sticky="w", padx=(6, 0), pady=(2, 0)
        )
        ttk.Spinbox(ages, from_=34, to=45, width=4, textvariable=self.regen_ret_forced_age_var).grid(
            row=1, column=2, sticky="w", padx=(12, 0), pady=(2, 0)
        )

        ttk.Label(ages, text="Regen age:").grid(row=2, column=0, sticky="w", pady=(4, 0))
        ttk.Spinbox(ages, from_=16, to=21, width=4, textvariable=self.regen_age_min_var).grid(
            row=2, column=1, sticky="w", padx=(6, 0), pady=(4, 0)
        )
        ttk.Spinbox(ages, from_=16, to=21, width=4, textvariable=self.regen_age_max_var).grid(
            row=2, column=2, sticky="w", padx=(12, 0), pady=(4, 0)
        )

        # --- Toggles (grouped last) ---
        row += 1
        togg = ttk.Frame(cfg)
        togg.grid(row=row, column=0, columnspan=3, sticky="w", pady=(10, 0))
        togg.grid_columnconfigure(0, weight=0)
        togg.grid_columnconfigure(1, weight=0)

        ttk.Checkbutton(togg, text="Perf protection", variable=self.regen_perf_protect_var).grid(row=2, column=0, sticky="w")
        ttk.Checkbutton(togg, text="Reset int caps (regens)", variable=self.regen_reset_caps_var).grid(row=2, column=0, sticky="w", pady=(4, 0))

        ttk.Checkbutton(togg, text="Allow fallback", variable=self.regen_kaggle_all_allow_fallback_var).grid(row=0, column=1, sticky="w", padx=(18, 0))
        ttk.Checkbutton(togg, text="Rep scaling", variable=self.regen_wk_rep_scaling_var).grid(row=1, column=1, sticky="w", padx=(18, 0), pady=(4, 0))


        # Vars (Config pack 2: Stat model)
        if not hasattr(self, 'regen_key_weight_var'):
            self.regen_key_weight_var = tk.DoubleVar(value=1.50)
        if not hasattr(self, 'regen_core_weight_var'):
            self.regen_core_weight_var = tk.DoubleVar(value=1.00)
        if not hasattr(self, 'regen_noncore_weight_var'):
            self.regen_noncore_weight_var = tk.DoubleVar(value=0.70)

        if not hasattr(self, 'regen_keyattrs_gk_var'):
            self.regen_keyattrs_gk_var = tk.StringVar(value="Control,Speed,Vision")
        if not hasattr(self, 'regen_keyattrs_def_var'):
            self.regen_keyattrs_def_var = tk.StringVar(value="Tackling,Marking,Heading")
        if not hasattr(self, 'regen_keyattrs_mid_var'):
            self.regen_keyattrs_mid_var = tk.StringVar(value="Passing,Control,Tackling")
        if not hasattr(self, 'regen_keyattrs_fwd_var'):
            self.regen_keyattrs_fwd_var = tk.StringVar(value="Shooting,Speed,Heading")

        if not hasattr(self, 'regen_tier_cap_a_var'):
            self.regen_tier_cap_a_var = tk.IntVar(value=15)
        if not hasattr(self, 'regen_tier_cap_b_var'):
            self.regen_tier_cap_b_var = tk.IntVar(value=15)
        if not hasattr(self, 'regen_tier_cap_c_var'):
            self.regen_tier_cap_c_var = tk.IntVar(value=15)
        if not hasattr(self, 'regen_tier_cap_d_var'):
            self.regen_tier_cap_d_var = tk.IntVar(value=15)
        if not hasattr(self, 'regen_highlight_over_var'):
            self.regen_highlight_over_var = tk.IntVar(value=10)

        # Right: Stat model editor
        sm = ttk.LabelFrame(rw_right, text="Stat Model", padding=8)
        sm.pack(anchor="nw")

        sm_grid = ttk.Frame(sm)
        sm_grid.pack(fill="x")

        rr = 0
        ttk.Label(sm_grid, text="AQS weights (key/core/support)").grid(row=rr, column=0, sticky="w")
        ttk.Spinbox(sm_grid, from_=0.5, to=3.0, increment=0.05, width=6, textvariable=self.regen_key_weight_var).grid(row=rr, column=1, sticky="w", padx=(8,0))
        ttk.Spinbox(sm_grid, from_=0.5, to=3.0, increment=0.05, width=6, textvariable=self.regen_core_weight_var).grid(row=rr, column=2, sticky="w", padx=(8,0))
        ttk.Spinbox(sm_grid, from_=0.3, to=2.0, increment=0.05, width=6, textvariable=self.regen_noncore_weight_var).grid(row=rr, column=3, sticky="w", padx=(8,0))

        rr += 1
        ttk.Label(sm_grid, text="Key stats GK/DEF").grid(row=rr, column=0, sticky="w", pady=(4,0))
        ttk.Entry(sm_grid, textvariable=self.regen_keyattrs_gk_var, width=26).grid(row=rr, column=1, sticky="w", padx=(8,0), pady=(4,0))
        ttk.Entry(sm_grid, textvariable=self.regen_keyattrs_def_var, width=26).grid(row=rr, column=2, columnspan=2, sticky="w", padx=(8,0), pady=(4,0))

        rr += 1
        ttk.Label(sm_grid, text="Key stats MID/FWD").grid(row=rr, column=0, sticky="w", pady=(4,0))
        ttk.Entry(sm_grid, textvariable=self.regen_keyattrs_mid_var, width=26).grid(row=rr, column=1, sticky="w", padx=(8,0), pady=(4,0))
        ttk.Entry(sm_grid, textvariable=self.regen_keyattrs_fwd_var, width=26).grid(row=rr, column=2, columnspan=2, sticky="w", padx=(8,0), pady=(4,0))

        rr += 1
        ttk.Label(sm_grid, text="Tier max core stat (A/B/C)").grid(row=rr, column=0, sticky="w", pady=(4,0))
        ttk.Spinbox(sm_grid, from_=8, to=15, width=5, textvariable=self.regen_tier_cap_a_var).grid(row=rr, column=1, sticky="w", padx=(8,0), pady=(4,0))
        ttk.Spinbox(sm_grid, from_=6, to=15, width=5, textvariable=self.regen_tier_cap_b_var).grid(row=rr, column=2, sticky="w", padx=(8,0), pady=(4,0))
        ttk.Spinbox(sm_grid, from_=4, to=15, width=5, textvariable=self.regen_tier_cap_c_var).grid(row=rr, column=3, sticky="w", padx=(8,0), pady=(4,0))

        rr += 1
        ttk.Label(sm_grid, text="Tier max core stat (D) + highlight >").grid(row=rr, column=0, sticky="w", pady=(4,0))
        ttk.Spinbox(sm_grid, from_=2, to=15, width=5, textvariable=self.regen_tier_cap_d_var).grid(row=rr, column=1, sticky="w", padx=(8,0), pady=(4,0))
        ttk.Spinbox(sm_grid, from_=9, to=15, width=5, textvariable=self.regen_highlight_over_var).grid(row=rr, column=2, sticky="w", padx=(8,0), pady=(4,0))

        sm_grid.grid_columnconfigure(3, weight=1)

        # --- Season Progression Model (Advanced) ---
        # UI-only in this patch: shows defaults and helps users understand what "Apply" changes.
        spm = ttk.LabelFrame(advf, text="Season Progression Model", padding=10)
        spm.pack(fill="x", pady=(0, 8))

        spm_top = ttk.Frame(spm)
        spm_top.pack(fill="x")
        ttk.Label(spm_top, text="These settings control the end-of-season aging/evolution pass run during Apply.").pack(side="left")

        # Defaults (display only; wiring comes in a later incremental patch)
        if not hasattr(self, 'spm_enable_var'):
            self.spm_enable_var = tk.BooleanVar(value=True)
        if not hasattr(self, 'spm_di_limiter_var'):
            self.spm_di_limiter_var = tk.BooleanVar(value=True)
        if not hasattr(self, 'spm_neg_evolve_var'):
            self.spm_neg_evolve_var = tk.BooleanVar(value=True)

        spm_flags = ttk.Frame(spm)
        spm_flags.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(spm_flags, text="Enable season aging/evolution", variable=self.spm_enable_var, ).pack(side="left")
        ttk.Checkbutton(spm_flags, text="DI limiter (reduces mental gains for poor DI)", variable=self.spm_di_limiter_var, ).pack(side="left", padx=(12, 0))
        ttk.Checkbutton(spm_flags, text="Negative evolution (injury/behaviour/wild)", variable=self.spm_neg_evolve_var, ).pack(side="left", padx=(12, 0))

        # Banded deltas table
        # Editable in this patch; values are wired into Apply (season aging evolution).
        if not hasattr(self, 'spm_band_31_34_phys'): self.spm_band_31_34_phys = tk.IntVar(value=-1)
        if not hasattr(self, 'spm_band_31_34_tech'): self.spm_band_31_34_tech = tk.IntVar(value=+1)
        if not hasattr(self, 'spm_band_31_34_ment'): self.spm_band_31_34_ment = tk.IntVar(value=+1)
        if not hasattr(self, 'spm_band_35_39_phys'): self.spm_band_35_39_phys = tk.IntVar(value=-2)
        if not hasattr(self, 'spm_band_35_39_tech'): self.spm_band_35_39_tech = tk.IntVar(value=0)
        if not hasattr(self, 'spm_band_35_39_ment'): self.spm_band_35_39_ment = tk.IntVar(value=+1)
        if not hasattr(self, 'spm_band_40_41_phys'): self.spm_band_40_41_phys = tk.IntVar(value=-2)
        if not hasattr(self, 'spm_band_40_41_tech'): self.spm_band_40_41_tech = tk.IntVar(value=-1)
        if not hasattr(self, 'spm_band_40_41_ment'): self.spm_band_40_41_ment = tk.IntVar(value=0)

        if not hasattr(self, 'spm_neg_30_35_inj'): self.spm_neg_30_35_inj = tk.IntVar(value=+1)
        if not hasattr(self, 'spm_neg_30_35_bad'): self.spm_neg_30_35_bad = tk.IntVar(value=-1)
        if not hasattr(self, 'spm_neg_30_35_wild'): self.spm_neg_30_35_wild = tk.IntVar(value=-1)
        if not hasattr(self, 'spm_neg_36p_inj'): self.spm_neg_36p_inj = tk.IntVar(value=+2)
        if not hasattr(self, 'spm_neg_36p_bad'): self.spm_neg_36p_bad = tk.IntVar(value=-2)
        if not hasattr(self, 'spm_neg_36p_wild'): self.spm_neg_36p_wild = tk.IntVar(value=-2)

        def _spm_reset_defaults():
            self.spm_enable_var.set(True)
            self.spm_di_limiter_var.set(True)
            self.spm_neg_evolve_var.set(True)
            self.spm_band_31_34_phys.set(-1); self.spm_band_31_34_tech.set(+1); self.spm_band_31_34_ment.set(+1)
            self.spm_band_35_39_phys.set(-2); self.spm_band_35_39_tech.set(0); self.spm_band_35_39_ment.set(+1)
            self.spm_band_40_41_phys.set(-2); self.spm_band_40_41_tech.set(-1); self.spm_band_40_41_ment.set(0)
            self.spm_neg_30_35_inj.set(+1); self.spm_neg_30_35_bad.set(-1); self.spm_neg_30_35_wild.set(-1)
            self.spm_neg_36p_inj.set(+2); self.spm_neg_36p_bad.set(-2); self.spm_neg_36p_wild.set(-2)


        spm_tables = ttk.Frame(spm)
        spm_tables.pack(fill="x", pady=(8, 0))
        spm_tables.columnconfigure(0, weight=0)
        spm_tables.columnconfigure(1, weight=1)

        bands = ttk.LabelFrame(spm_tables, text="Banded evolution deltas (default)", padding=8)
        bands.grid(row=0, column=0, sticky="nw")

        # IMPORTANT: Do not mix pack/grid within the same container. This LabelFrame already
        # has packed children, so we place the grid-based table inside an inner Frame.
        bands_grid = ttk.Frame(bands)
        bands_grid.pack(fill="x")
        ttk.Label(bands_grid, text="Age band", width=10).grid(row=2, column=0, sticky="w")
        ttk.Label(bands_grid, text="PHYS", width=6).grid(row=0, column=1, sticky="w")
        ttk.Label(bands_grid, text="TECH", width=6).grid(row=0, column=2, sticky="w")
        ttk.Label(bands_grid, text="MENT", width=6).grid(row=0, column=3, sticky="w")

        def _spm_band_row(parent, r, band, v_phys, v_tech, v_ment):
            ttk.Label(parent, text=band, width=10).grid(row=r, column=0, sticky="w", pady=1)
            ttk.Spinbox(parent, from_=-5, to=5, width=6, textvariable=v_phys).grid(row=r, column=1, sticky="w", pady=1)
            ttk.Spinbox(parent, from_=-5, to=5, width=6, textvariable=v_tech).grid(row=r, column=2, sticky="w", pady=1)
            ttk.Spinbox(parent, from_=-5, to=5, width=6, textvariable=v_ment).grid(row=r, column=3, sticky="w", pady=1)

        _spm_band_row(bands_grid, 1, "31-34", self.spm_band_31_34_phys, self.spm_band_31_34_tech, self.spm_band_31_34_ment)
        _spm_band_row(bands_grid, 2, "35-39", self.spm_band_35_39_phys, self.spm_band_35_39_tech, self.spm_band_35_39_ment)
        _spm_band_row(bands_grid, 3, "40-41", self.spm_band_40_41_phys, self.spm_band_40_41_tech, self.spm_band_40_41_ment)

        neg = ttk.LabelFrame(spm_tables, text="Negative evolution (default)", padding=8)
        neg.grid(row=0, column=1, sticky="nw", padx=(12, 0))
        ttk.Label(neg, text="Age band", width=10).grid(row=2, column=0, sticky="w")
        ttk.Label(neg, text="Injury", width=8).grid(row=0, column=1, sticky="w")
        ttk.Label(neg, text="Bad beh.", width=8).grid(row=0, column=2, sticky="w")
        ttk.Label(neg, text="Wild tack.", width=8).grid(row=0, column=3, sticky="w")
        ttk.Label(neg, text="30-35", width=10).grid(row=2, column=0, sticky="w", pady=1)
        ttk.Spinbox(neg, from_=-5, to=5, width=8, textvariable=self.spm_neg_30_35_inj).grid(row=1, column=1, sticky="w", pady=1)
        ttk.Spinbox(neg, from_=-5, to=5, width=8, textvariable=self.spm_neg_30_35_bad).grid(row=1, column=2, sticky="w", pady=1)
        ttk.Spinbox(neg, from_=-5, to=5, width=8, textvariable=self.spm_neg_30_35_wild).grid(row=1, column=3, sticky="w", pady=1)

        ttk.Label(neg, text="36+", width=10).grid(row=2, column=0, sticky="w", pady=1)
        ttk.Spinbox(neg, from_=-5, to=5, width=8, textvariable=self.spm_neg_36p_inj).grid(row=2, column=1, sticky="w", pady=1)
        ttk.Spinbox(neg, from_=-5, to=5, width=8, textvariable=self.spm_neg_36p_bad).grid(row=2, column=2, sticky="w", pady=1)
        ttk.Spinbox(neg, from_=-5, to=5, width=8, textvariable=self.spm_neg_36p_wild).grid(row=2, column=3, sticky="w", pady=1)

        spm_btns = ttk.Frame(spm)
        spm_btns.pack(fill="x", pady=(8, 0))
        ttk.Button(spm_btns, text="Reset to defaults", command=_spm_reset_defaults).pack(side="left")

        # --- Kaggle regen pool (optional) ---
        if not hasattr(self, "kaggle_root_var"):
            self.kaggle_root_var = tk.StringVar(value="")

            # Default Kaggle folders: DATA_CSV / DATA_JSON under the editor directory (if present)
            try:
                base_dir = os.path.dirname(os.path.abspath(__file__))
            except Exception:
                base_dir = os.getcwd()
            default_csv = os.path.join(base_dir, "DATA_CSV")
            default_json = os.path.join(base_dir, "DATA_JSON")
            try:
                if (not self.kaggle_root_var.get().strip()) and os.path.isdir(default_csv):
                    self.kaggle_root_var.set(default_csv)
            except Exception:
                pass
            # Keep a JSON root var for future use / consistency (doesn't affect current logic)
            try:
                if not hasattr(self, "kaggle_json_root_var"):
                    self.kaggle_json_root_var = tk.StringVar(value=default_json if os.path.isdir(default_json) else "")
                elif (not self.kaggle_json_root_var.get().strip()) and os.path.isdir(default_json):
                    self.kaggle_json_root_var.set(default_json)
            except Exception:
                pass

        if not hasattr(self, "kaggle_season_year_var"):
            self.kaggle_season_year_var = tk.IntVar(value=1993)
        if not hasattr(self, "kaggle_use_var"):
            self.kaggle_use_var = tk.BooleanVar(value=True)

        kg = ttk.LabelFrame(advf, text="Realism Player Pool (optional)", padding=10)
        kg.pack(fill="x", pady=(0, 8))

        kg_row = ttk.Frame(kg)
        kg_row.pack(fill="x")

        ttk.Button(kg_row, text="Select Root Folder…", command=self._regen_select_kaggle_root).pack(side="left")
        ttk.Button(kg_row, text="Build Index", command=self._regen_kaggle_build_index).pack(side="left", padx=(8,0))
        ttk.Button(kg_row, text="Rebuild Index", command=self._regen_kaggle_rebuild_index).pack(side="left", padx=(6,0))
        ttk.Button(kg_row, text="Clear All Cache", command=self._regen_kaggle_clear_all_cache).pack(side="left", padx=(6,0))
        ttk.Label(kg_row, text="Season year").pack(side="left", padx=(10, 4))
        ttk.Spinbox(kg_row, from_=1992, to=2024, width=6, textvariable=self.kaggle_season_year_var).pack(side="left")
        try:
            self.kaggle_season_year_var.trace_add('write', lambda *_: self._regen_style_update_realism_guard())
        except Exception:
            try:
                self.kaggle_season_year_var.trace('w', lambda *_: self._regen_style_update_realism_guard())
            except Exception:
                pass
        ttk.Checkbutton(kg_row, text="Use realism names/ages/positions", variable=self.kaggle_use_var).pack(side="left", padx=(10, 0))
        ttk.Label(kg, textvariable=self.kaggle_root_var, wraplength=820, justify="left").pack(anchor="w", pady=(6, 0))

        # Lock the advanced shell height after all advanced widgets are created.
        # This prevents the notebook/preview region from reflowing (stutter) when toggling Advanced/Done.
        try:
            adv_shell.update_idletasks()
            h = int(advf.winfo_reqheight() or 1)
            if h < 1:
                h = 1
            adv_shell.configure(height=h)
            adv_spacer.configure(height=h)
            # Re-apply current state now that heights are known
            try:
                _regen_set_adv(bool(self._regen_adv_open_var.get()))
            except Exception:
                pass

        except Exception:
            pass

# --- Actions ---
        act = ttk.Frame(controls)
        act.pack(fill="x")
        self.regen_preview_btn = ttk.Button(act, text="Generate Preview", command=self._regen_generate_preview)
        self.regen_preview_btn.pack(side="right")
        self.regen_apply_btn = ttk.Button(act, text="Apply to Staging", command=self._regen_apply, )
        self.regen_apply_btn.pack(side="right", padx=(8, 8))
        self.regen_revert_btn = ttk.Button(act, text="Revert", command=self._regen_revert, )
        self.regen_revert_btn.pack(side="right")

        # Initial refresh if DB already loaded
        self._regen_refresh_player_index(auto=True)
        self._regen_style_update_realism_guard()




    def _regen_style_on_change(self, init: bool = False):
        """UX-2: Apply a preset bundle when the Regen Style selector changes.

        This is intentionally lightweight: it only sets existing tk Variables.
        Advanced users can still override settings after selecting a style.
        """
        try:
            style = getattr(self, "regen_style_var", None)
            style_val = style.get() if style else "hybrid"

            # Apply preset
            self._regen_style_apply_preset(style_val)

            # Attach change traces once (to detect Custom overrides)
            if not getattr(self, "_regen_style_traces_attached", False):
                self._regen_style_attach_custom_traces()
                self._regen_style_traces_attached = True

            # Refresh summary + Custom marker
            self._regen_style_update_summary()
            self._regen_style_update_realism_guard()
            if init:
                # init should reflect the preset state as non-custom
                self.regen_style_custom_var.set("")
        except Exception:
            pass

    def _regen_style_apply_preset(self, style_val: str):
        """Apply style presets by setting existing config variables."""
        # Defaults that are safe if some vars are missing in older builds
        def _set(varname: str, value):
            v = getattr(self, varname, None)
            if v is None:
                return
            try:
                v.set(value)
            except Exception:
                pass

        if style_val == "random":
            _set("regen_kaggle_club_pref_var", "off")
            _set("regen_kaggle_all_allow_fallback_var", False)
            _set("kaggle_use_var", False)
            _set("regen_perf_protect_var", False)
            _set("regen_wk_scope_var", "global")
            _set("regen_wk_rep_scaling_var", False)
            # leave wonderkids count as-is (user toggle), but default to 0 if unset
            if getattr(self, "regen_wonderkids_per_season_var", None) is not None and self.regen_wonderkids_per_season_var.get() is None:
                _set("regen_wonderkids_per_season_var", 0)
        elif style_val == "realism":
            _set("regen_kaggle_club_pref_var", "all")
            _set("regen_kaggle_all_allow_fallback_var", False)
            _set("kaggle_use_var", True)
            _set("regen_perf_protect_var", True)
            _set("regen_wk_scope_var", "academy")
            _set("regen_wk_rep_scaling_var", False)  # Kaggle realism: do not double-scale by default
        else:  # hybrid
            _set("regen_kaggle_club_pref_var", "strong")
            _set("regen_kaggle_all_allow_fallback_var", True)  # best-effort completion
            _set("kaggle_use_var", True)
            _set("regen_perf_protect_var", True)
            _set("regen_wk_scope_var", "academy")
            _set("regen_wk_rep_scaling_var", True)

        # Snapshot preset values for Custom detection
        self._regen_style_preset_snapshot = self._regen_style_capture_key_settings()

    def _regen_style_capture_key_settings(self) -> dict:
        """Capture the key settings that the style presets manage."""
        keys = [
            "regen_kaggle_club_pref_var",
            "regen_kaggle_all_allow_fallback_var",
            "kaggle_use_var",
            "regen_perf_protect_var",
            "regen_wk_scope_var",
            "regen_wk_rep_scaling_var",
        ]
        snap = {}
        for k in keys:
            v = getattr(self, k, None)
            if v is None:
                continue
            try:
                snap[k] = v.get()
            except Exception:
                pass
        return snap

    def _regen_style_attach_custom_traces(self):
        """Attach traces so if the user overrides preset-managed knobs we show (Custom)."""
        def _on_change(*_):
            try:
                preset = getattr(self, "_regen_style_preset_snapshot", {}) or {}
                cur = self._regen_style_capture_key_settings()
                is_custom = False
                for k, pv in preset.items():
                    if k in cur and cur[k] != pv:
                        is_custom = True
                        break
                self.regen_style_custom_var.set("(Custom)" if is_custom else "")
            except Exception:
                pass

        for k in [
            "regen_kaggle_club_pref_var",
            "regen_kaggle_all_allow_fallback_var",
            "kaggle_use_var",
            "regen_perf_protect_var",
            "regen_wk_scope_var",
            "regen_wk_rep_scaling_var",
        ]:
            v = getattr(self, k, None)
            if v is None:
                continue
            try:
                v.trace_add("write", _on_change)
            except Exception:
                try:
                    v.trace("w", _on_change)
                except Exception:
                    pass

    def _regen_style_update_summary(self):
        """Update the short summary next to the Regen Style selector."""
        style = getattr(self, "regen_style_var", None)
        style_val = style.get() if style else "hybrid"
        if style_val == "random":
            msg = "Procedural / sandbox (Realism: Off)"
        elif style_val == "realism":
            msg = "Realism (Full, no fallback)"
        else:
            msg = "Hybrid (Strong + fallback)"
        try:
            self.regen_style_summary_var.set(msg)
        except Exception:
            pass


    def _regen_style_update_realism_guard(self):
        """UX-4: In Realism style, require Kaggle index before allowing Generate Preview.

        This is a UI guard only; _regen_generate_preview still validates at runtime.
        """
        try:
            btn = getattr(self, 'regen_preview_btn', None)
            if btn is None:
                return

            style = getattr(self, 'regen_style_var', None)
            style_val = (style.get() if style else 'hybrid').lower()

            # Default: enabled
            def _enable():
                try:
                    btn.config(state='normal')
                except Exception:
                    pass

            def _disable(msg: str):
                try:
                    btn.config(state='disabled')
                except Exception:
                    pass
                try:
                    # keep message short; user can open Advanced to build index
                    self.regen_db_status_var.set(msg)
                except Exception:
                    pass

            if style_val != 'realism':
                _enable()
                return

            # Only gate if Full Realism is in effect and Kaggle is enabled
            pref = getattr(self, 'regen_kaggle_club_pref_var', None)
            pref_mode = (pref.get() if pref else 'off')
            usekg = getattr(self, 'kaggle_use_var', None)
            usekg_on = bool(usekg.get()) if usekg is not None else False
            if str(pref_mode).lower() != 'all' or not usekg_on:
                _enable()
                return

            try:
                season_year = int(getattr(self, 'kaggle_season_year_var', None).get())
            except Exception:
                season_year = 1993

            ready = False
            try:
                ready = bool(self._kaggle_teamindex_is_ready(int(season_year)))
            except Exception:
                ready = False

            if not ready:
                _disable('Realism: Build the Realism Index first (Regen and Wonderkids ▸ Realism Player Pool).')
            else:
                _enable()
        except Exception:
            pass
    def _regen_refresh_player_index(self, auto: bool = False):
        """
        Build a DB-wide index of all player records from the currently loaded DB buffers.
        This reads from staging buffers (db_player1_data/db_player2_data) and does not write.
        """
        try:
            # Regen tab no longer includes the legacy DB browser tree, but we still want
            # a lightweight DB index + vacancy counts for diagnostics and status.
            tree = getattr(self, "regen_tree", None)

            # Clear current view (if the legacy tree exists in older builds)
            if tree is not None:
                for iid in tree.get_children():
                    tree.delete(iid)
            self.regen_index = []
            self.regen_tree_map = {}

            # Validate DB mode + buffers
            if not getattr(self, "db_mode", False):
                self.regen_db_status_var.set("Not in DB mode (load TEAM/PLAYER database first).")
                return

            p1 = getattr(self, "db_player1_data", None)
            p2 = getattr(self, "db_player2_data", None)

            if p1 is None or p2 is None:
                self.regen_db_status_var.set("DB mode active, but PLAYER1/PLAYER2 not loaded.")
                return

            # Build records
            total = 0
            vacant = 0

            rows = []
            for team_slot in range(46):
                # DB/save safe routing: resolve current roster location by TEAM_ID
                team_id, file_key, roster_slot = self._resolve_team_context_from_slot(team_slot)
                if file_key == "team1":
                    data = p1
                    is_prem = True
                elif file_key == "team2":
                    data = p2
                    is_prem = False
                else:
                    # fallback to legacy split if resolution fails
                    is_prem = (team_slot < 22)
                    data = p1 if is_prem else p2
                    roster_slot = team_slot if is_prem else (team_slot - 22)
                team_off = int(roster_slot) * SQUAD_BYTES

                team_name = self._label_for_team_slot_plain(team_slot)
                for slot in range(SQUAD_SIZE):
                    rec_off = team_off + slot * REC_SIZE
                    rec = bytes(data[rec_off:rec_off + REC_SIZE])

                    sn = get_ascii(rec, 0x00, 12).strip()
                    fn = get_ascii(rec, 0x0C, 6).strip()
                    name = (fn + " " + sn).strip()

                    pos = rec[0x1C]
                    st = rec[0x1D]
                    is_blank = (fn == "" and sn == "")
                    is_vac = is_vacant_record(data, rec_off)

                    apps = int(rec[0x18])
                    subs = int(rec[0x27])
                    starts = max(0, apps - subs)
                    goals = int(rec[0x1A])
                    mom = int(rec[0x25])

                    # Age decode (stored as AGE_BASE - age)
                    try:
                        age = int(AGE_BASE - int(rec[0x1E]))
                    except Exception:
                        age = 0

                    pos_lbl = POS_LABELS.get(pos, f"0x{pos:02X}")

                    if is_vac:
                        vacant += 1
                    else:
                        total += 1

                    rows.append({
                        "is_vacant": is_vac,
                        "team_slot": team_slot,
                        "team_name": team_name,
                        "team_base": team_off,
                        "phys_slot": slot,
                        "file_key": ("team1" if is_prem else "team2"),
                        "slot": slot,
                        "name": name if name else "(Vacant)",
                        "age": age,
                        "pos": pos,
                        "pos_lbl": pos_lbl,
                        "apps": apps,
                        "subs": subs,
                        "starts": starts,
                        "goals": goals,
                        "mom": mom,
                        "file": 1 if is_prem else 2,
                        "rec_off": rec_off
                    })

            # Sort: non-vacant first; then by team, then slot
            rows.sort(key=lambda r: (r["is_vacant"], r["team_slot"], r["slot"]))

            # Populate index (and legacy tree if present)
            for i, r in enumerate(rows):
                self.regen_index.append(r)
                iid = f"r{i}"
                self.regen_tree_map[iid] = i
                if tree is not None:
                    tree.insert(
                        "", "end", iid=iid,
                        values=(
                            r["team_name"],
                            f"{r['slot']+1:02d}",
                            r["name"],
                            r["age"],
                            r["pos_lbl"],
                            r["apps"],
                            r["subs"],
                            r["starts"],
                            r["goals"],
                            r["mom"],
                        )
                    )

            self.regen_db_status_var.set(f"DB loaded: {total} players, {vacant} vacant slots (PLAYER1/PLAYER2 staging).")

            if not auto:
                self.status_var.set("Regen tab: player index refreshed.")
        except Exception as e:
            try:
                self.regen_db_status_var.set(f"Regen refresh failed: {e}")
            except Exception:
                pass


    def _label_for_team_slot(self, team_slot: int) -> str:
        try:
            if hasattr(self, 'all_clubs') and 0 <= team_slot < len(self.all_clubs):
                name = (self.all_clubs[team_slot][0] or '').strip()
                if name:
                    return f"{name} ({team_slot})"
        except Exception:
            pass
        try:
            if 'TEAM_ORDER' in globals() and 0 <= team_slot < len(TEAM_ORDER):
                return f"{TEAM_ORDER[team_slot]} ({team_slot})"
        except Exception:
            pass
        return str(team_slot)

    def _label_for_team_slot_plain(self, team_slot: int) -> str:
        """Return the club name for a canonical CLUBS index without any UI suffixes."""
        try:
            if hasattr(self, 'all_clubs') and 0 <= team_slot < len(self.all_clubs):
                name = (self.all_clubs[team_slot][0] or '').strip()
                if name:
                    return name
        except Exception:
            pass
        return str(team_slot)


    def _regen_on_tree_select(self, event=None):
        try:
            tree = getattr(self, "regen_tree", None)
            if tree is None:
                return
            sel = tree.selection()
            if not sel:
                return
            iid = sel[0]
            idx = self.regen_tree_map.get(iid)
            if idx is None:
                return
            r = self.regen_index[idx]

            # Pull the record bytes again from staging buffer
            p1 = getattr(self, "db_player1_data", None)
            p2 = getattr(self, "db_player2_data", None)
            data = p1 if r["file"] == 1 else p2
            if data is None:
                return
            rec = bytes(data[r["rec_off"]:r["rec_off"] + REC_SIZE])

            # Build details text
            sn = get_ascii(rec, 0x00, 12).strip()
            fn = get_ascii(rec, 0x0C, 6).strip()
            name = (fn + " " + sn).strip() or "(Vacant)"
            age = int(AGE_BASE - int(rec[0x1E])) if rec else 0
            pos_lbl = POS_LABELS.get(rec[0x1C], f"0x{rec[0x1C]:02X}")
            st_lbl = STATUS_LABELS.get(rec[0x1D], f"0x{rec[0x1D]:02X}")

            apps = int(rec[0x18]); subs = int(rec[0x27]); starts = max(0, apps - subs)
            goals = int(rec[0x1A]); mom = int(rec[0x25])

            hexline = " ".join(f"{b:02X}" for b in rec[:32]) + (" ..." if len(rec) > 32 else "")

            txt = (
                f"Team: {r['team_name']}  (TeamSlotID {r['team_slot']})\n"
                f"Squad slot: {r['slot']+1:02d}   Source: PLAYER{r['file']}   Record offset: 0x{r['rec_off']:X}\n"
                f"Name: {name}\n"
                f"Pos: {pos_lbl}   Status: {st_lbl}   Age: {age}\n"
                f"Season: Apps={apps}  Sub={subs}  Starts={starts}  Goals={goals}  MoM={mom}\n"
                f"Bytes: {hexline}\n"
            )

            self.regen_details.delete("1.0", tk.END)
            self.regen_details.insert("1.0", txt)
        except Exception:
            pass


    def _regen_get_config(self) -> dict:
        """
        Return the (currently in-memory) regen config. For Milestone 3 we use sane defaults
        embedded in code; a later milestone can load/save a JSON file + expose UI controls.
        """
        if getattr(self, "regen_config", None) is None:
            self.regen_config = {
                "retirement": {
                    "start_age": 34,
                    "forced_age": 42,
                    "base_p": {34: 0.02, 35: 0.04, 36: 0.07, 37: 0.11, 38: 0.16, 39: 0.22, 40: 0.30, 41: 0.45},
                    "neg_weights": {"inj": 0.55, "beh": 0.25, "wild": 0.20},
                    "neg_strength": 0.90,
                    "perf_protect": True,
                    "perf_top_pct": 85,
                    "perf_bot_pct": 20,
                    "perf_top_mult": 0.75,
                    "perf_bot_mult": 1.10,
                },
                "participation": {
                    "sub_weight": 0.35,
                    "starter_min_starts": 15,
                    "starter_min_share": 0.60,
                    "bench_min_subs": 10,
                    "bench_max_starts": 14,
                    "mult": {"starter": 1.00, "bench": 1.10, "reserve": 0.85}
                },
                "performance": {
                    "w_goals": 1.00,
                    "w_mom": 0.60,
                    "w_pens": 0.20,
                    "role_scale": {
                        "FWD": {"goals": 1.00, "mom": 1.00, "pens": 1.00},
                        "MID": {"goals": 0.90, "mom": 1.00, "pens": 1.00},
                        "DEF": {"goals": 0.50, "mom": 1.10, "pens": 0.80},
                        "GK":  {"goals": 0.00, "mom": 1.20, "pens": 0.00},
                        "UNK": {"goals": 1.00, "mom": 1.00, "pens": 1.00},
                    }
                },
                "regen": {
                    "age_min": 16,
                    "age_max": 21,
                    "reset_caps": True
                },
                "tiering": {
                    "blend_perf": 0.35,  # 0..1
                    "tiers": {"A": 85, "B": 60, "C": 20, "D": 0}
                },
                "role_profiles": {
                    "key_weight": 1.50,
                    "core_weight": 1.00,
                    "non_core_weight": 0.70,
                    "key_attrs": {
                        "GK":  ["Control", "Speed", "Vision"],
                        "DEF": ["Tackling", "Marking", "Heading"],
                        "MID": ["Passing", "Control", "Tackling"],
                        "FWD": ["Shooting", "Speed", "Heading"]
                    }
                },
"stat_model": {
    "tier_caps": {"A": 15, "B": 15, "C": 15, "D": 15},
    "highlight_over": 10,
},
"assignment": {
                    "policy": "DIV1_THEN_PREM_THEN_PARENT",
                    "kaggle_club_preference": "off"
                }
            }
        # --- UI override sync (Config pack 1) ---
        try:
            if hasattr(self, 'regen_ret_start_age_var'):
                self.regen_config['retirement']['start_age'] = int(self.regen_ret_start_age_var.get())
            if hasattr(self, 'regen_ret_forced_age_var'):
                self.regen_config['retirement']['forced_age'] = int(self.regen_ret_forced_age_var.get())
            if hasattr(self, 'regen_perf_protect_var'):
                self.regen_config['retirement']['perf_protect'] = bool(self.regen_perf_protect_var.get())
            if hasattr(self, 'regen_age_min_var') and hasattr(self, 'regen_age_max_var'):
                amin = int(self.regen_age_min_var.get())
                amax = int(self.regen_age_max_var.get())
                if amin > amax:
                    amin, amax = amax, amin
                self.regen_config.setdefault('regen', {})
                self.regen_config['regen']['age_min'] = max(16, min(21, amin))
                self.regen_config['regen']['age_max'] = max(16, min(21, amax))
            if hasattr(self, 'regen_reset_caps_var'):
                self.regen_config.setdefault('regen', {})
                self.regen_config['regen']['reset_caps'] = bool(self.regen_reset_caps_var.get())
            if hasattr(self, 'regen_kaggle_club_pref_var'):
                self.regen_config.setdefault('assignment', {})
                v = str(self.regen_kaggle_club_pref_var.get() or 'off').strip().lower()
                if v not in ('off','hybrid','strong','all'):
                    v = 'off'
                self.regen_config['assignment']['kaggle_club_preference'] = v
                if hasattr(self, 'regen_kaggle_all_allow_fallback_var'):
                    self.regen_config.setdefault('assignment', {})
                    self.regen_config['assignment']['kaggle_all_allow_fallback'] = bool(self.regen_kaggle_all_allow_fallback_var.get())
            if hasattr(self, 'regen_wonderkids_per_season_var'):
                self.regen_config.setdefault('wonderkids', {})
                self.regen_config['wonderkids']['per_season'] = max(0, min(100, int(self.regen_wonderkids_per_season_var.get())))
                self.regen_config['wonderkids']['scope'] = str(getattr(self, 'regen_wk_scope_var', tk.StringVar(value='academy')).get() or 'academy').strip().lower()
                self.regen_config['wonderkids']['rep_scaling'] = bool(getattr(self, 'regen_wk_rep_scaling_var', tk.BooleanVar(value=True)).get())
        except Exception:
            pass

        # --- Stat model UI override sync (Config pack 2) ---
        try:
            rp = self.regen_config.setdefault('role_profiles', {})
            if hasattr(self, 'regen_key_weight_var'):
                rp['key_weight'] = float(self.regen_key_weight_var.get())
            if hasattr(self, 'regen_core_weight_var'):
                rp['core_weight'] = float(self.regen_core_weight_var.get())
            if hasattr(self, 'regen_noncore_weight_var'):
                rp['non_core_weight'] = float(self.regen_noncore_weight_var.get())

            def _parse_keys(s: str):
                out = []
                for part in (s or "").split(','):
                    t = part.strip()
                    if t:
                        out.append(t[0].upper() + t[1:])
                return out

            ka = rp.setdefault('key_attrs', {})
            if hasattr(self, 'regen_keyattrs_gk_var'):
                ka['GK'] = _parse_keys(self.regen_keyattrs_gk_var.get())
            if hasattr(self, 'regen_keyattrs_def_var'):
                ka['DEF'] = _parse_keys(self.regen_keyattrs_def_var.get())
            if hasattr(self, 'regen_keyattrs_mid_var'):
                ka['MID'] = _parse_keys(self.regen_keyattrs_mid_var.get())
            if hasattr(self, 'regen_keyattrs_fwd_var'):
                ka['FWD'] = _parse_keys(self.regen_keyattrs_fwd_var.get())

            sm = self.regen_config.setdefault('stat_model', {})
            tc = sm.setdefault('tier_caps', {"A":15,"B":15,"C":15,"D":15})
            if hasattr(self, 'regen_tier_cap_a_var'):
                tc['A'] = int(self.regen_tier_cap_a_var.get())
            if hasattr(self, 'regen_tier_cap_b_var'):
                tc['B'] = int(self.regen_tier_cap_b_var.get())
            if hasattr(self, 'regen_tier_cap_c_var'):
                tc['C'] = int(self.regen_tier_cap_c_var.get())
            if hasattr(self, 'regen_tier_cap_d_var'):
                tc['D'] = int(self.regen_tier_cap_d_var.get())
            if hasattr(self, 'regen_highlight_over_var'):
                sm['highlight_over'] = int(self.regen_highlight_over_var.get())
        except Exception:
            pass

        return self.regen_config

    def _regen_role_bucket(self, pos_code: int) -> str:
        if pos_code == 0x01:
            return "GK"
        if pos_code in (0x02, 0x03):
            return "DEF"
        if pos_code in (0x04, 0x05):
            return "MID"
        if pos_code == 0x06:
            return "FWD"
        return "UNK"

    def _regen_extract_core_stats(self, rec: bytes) -> dict:
        """Extract the same core stats the editor uses (do not rely on external maps)."""
        passing = hi_nib(rec[0x20]); shooting = lo_nib(rec[0x20])
        control = int(rec[0x22] & 0x0F)
        fitness = int(rec[0x23] & 0x0F)
        stamina = hi_nib(rec[0x24]); heading = lo_nib(rec[0x24])
        vision = hi_nib(rec[0x26]); tackling = lo_nib(rec[0x26])
        reliability = hi_nib(rec[0x28]); influence = lo_nib(rec[0x28])
        attitude = hi_nib(rec[0x2B]); experience = lo_nib(rec[0x2B])
        speed = hi_nib(rec[0x2D]); marking = lo_nib(rec[0x2D])
        freshness_raw = int(rec[0x2A] & 0xFF)
        freshness = min(20, freshness_raw)  # keep AQS stable; file can be 0â255

        return {
            "Speed": speed, "Control": control, "Tackling": tackling, "Passing": passing,
            "Heading": heading, "Shooting": shooting, "Marking": marking, "Vision": vision,
            "Experience": experience, "Stamina": stamina, "Fitness": fitness, "Freshness": freshness,
            "Influence": influence, "Attitude": attitude, "Reliability": reliability
        }


    def _regen_di_band(self, di: int) -> str:
        """Classify Discipline Index (DI = yellows + 3*reds) into a simple band label."""
        try:
            di = int(di)
        except Exception:
            return ""
        if di <= 2:
            return "Good"
        if di <= 5:
            return "Avg"
        if di <= 8:
            return "Poor"
        return "V.Poor"

    def _regen_percentile_rank(self, sorted_vals, v: float) -> float:
        """Return percentile rank (0..100) for v within sorted_vals (ascending)."""
        import bisect
        n = len(sorted_vals)
        if n == 0:
            return 0.0
        i = bisect.bisect_right(sorted_vals, v)
        return (i / n) * 100.0
    def _regen_key_stat_summary(self, role: str, core: dict, cfg: dict) -> str:
        """Short summary of role key stats for preview display."""
        key_attrs = cfg.get("role_profiles", {}).get("key_attrs", {}).get(role, [])
        parts = []
        hv = int(cfg.get("stat_model", {}).get("highlight_over", 10))
        for k in key_attrs[:3]:
            if k in core:
                val = int(core[k])
                star = "*" if val > hv else ""
                parts.append(f"{k[:3]} {val}{star}")
        return " / ".join(parts)


    def _regen_role_weighted_aqs(self, role: str, core: dict, cfg: dict) -> float:
        key_w = cfg["role_profiles"]["key_weight"]
        core_w = cfg["role_profiles"]["core_weight"]
        non_w = cfg["role_profiles"]["non_core_weight"]
        key_attrs = set(cfg["role_profiles"]["key_attrs"].get(role, []))

        # Define which are "core attributes" vs "supporting"
        core_set = {"Speed","Control","Tackling","Passing","Heading","Shooting","Marking","Vision"}
        # Everything else in core dict counts as supporting (Experience/Stamina/Fitness/Freshness/Influence/Attitude/Reliability)
        num = 0.0
        den = 0.0
        for k, v in core.items():
            if k in key_attrs:
                w = key_w
            elif k in core_set:
                w = core_w
            else:
                # supporting / meta stats
                # keep Vision as core_set already; others here get non-core weight
                w = non_w
            num += w * float(v)
            den += w
        return (num / den) if den else 0.0

    @staticmethod
    def _pct_threshold(values_sorted, pct: int) -> float:
        """Return the value at percentile pct (0..100) using nearest-rank method."""
        if not values_sorted:
            return 0.0
        pct = max(0, min(100, int(pct)))
        if pct <= 0:
            return values_sorted[0]
        if pct >= 100:
            return values_sorted[-1]
        # nearest-rank: rank = ceil(p/100 * N)
        import math
        n = len(values_sorted)
        r = int(math.ceil((pct / 100.0) * n))
        idx = max(0, min(n - 1, r - 1))
        return values_sorted[idx]

    def _regen_generate_name(self, rng: random.Random) -> str:
        # Deterministic, TM94-ish short names (kept within UI display limits; actual write rules later)
        first = ["Alex","Ben","Chris","Dan","Eli","Frank","Glen","Hugh","Ian","Jack","Karl","Lee","Mark","Neil","Owen","Paul","Rob","Sam","Tom","Will"]
        last = ["Adams","Baker","Clark","Davies","Evans","Foster","Green","Harris","Irwin","Jones","Kelly","Lewis","Mason","Nolan","OBrien","Parker","Quinn","Reed","Smith","Turner","Wright"]
        return f"{rng.choice(first)} {rng.choice(last)}"


    # --- Kaggle regen pool integration (Patch 7) ---

    def _regen_select_kaggle_root(self):
        """Select the Realism data folder containing Season_YYYY subfolders."""
        try:
            folder = filedialog.askdirectory(title="Select Realism data root folder")
            if folder:
                if not hasattr(self, "kaggle_root_var"):
                    self.kaggle_root_var = tk.StringVar(value="")
                self.kaggle_root_var.set(folder)
                # reset caches
                self._kaggle_cache = {}
                self._kaggle_used = {}
                self._kaggle_team_cache = {}
                self._kaggle_teamindex_year = {}
                self._kaggle_root_sig = None
                self._kaggle_root_sig_root = None
        except Exception as e:
            try:
                messagebox.showerror("Realism Folder", f"Failed to select folder:\n{e}")
            except Exception:
                pass

    # ---------------------------
    # Kaggle disk cache (index)
    # ---------------------------
    def _kaggle_cache_dir(self) -> str:
        """Return on-disk cache directory for realism-derived indexes."""
        try:
            base = os.path.dirname(os.path.abspath(__file__))
        except Exception:
            base = os.getcwd()
        d = os.path.join(base, "_tm94_cache")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
        return d

    def _kaggle_root_path(self) -> str:
        """Current realism CSV root folder (normalized)."""
        try:
            raw = (self.kaggle_root_var.get() or "").strip() if hasattr(self, "kaggle_root_var") else ""
        except Exception:
            raw = ""
        if not raw:
            return ""
        try:
            raw = os.path.normcase(os.path.normpath(os.path.abspath(raw)))
        except Exception:
            raw = raw.strip()
        return raw

    def _kaggle_compute_signature(self, root: str) -> str:
        """Compute a stable signature of the realism CSV tree (relative path + file size).

        Intentionally ignores mtimes to keep cache stable across sessions.
        """
        root = (root or "").strip()
        try:
            root = os.path.normcase(os.path.normpath(os.path.abspath(root)))
        except Exception:
            root = root
        if not root or not os.path.isdir(root):
            return "no_root"
        try:
            cached = getattr(self, "_kaggle_root_sig", None)
            cached_root = getattr(self, "_kaggle_root_sig_root", None)
            try:
                cached_root = os.path.normcase(os.path.normpath(os.path.abspath(cached_root))) if cached_root else cached_root
            except Exception:
                pass
            if cached and cached_root == root:
                return cached
        except Exception:
            pass

        items = []
        try:
            for dp, _, fns in os.walk(root):
                for fn in fns:
                    if not fn.lower().endswith(".csv"):
                        continue
                    fp = os.path.join(dp, fn)
                    try:
                        st = os.stat(fp)
                        rel = os.path.relpath(fp, root).replace("\\", "/")
                        items.append((rel, int(st.st_size)))
                    except Exception:
                        continue
        except Exception:
            items = []

        items.sort()
        payload = json.dumps(items, separators=(",", ":"), ensure_ascii=False).encode("utf-8", errors="ignore")
        sig = hashlib.sha1(payload).hexdigest()[:16]
        try:
            self._kaggle_root_sig = sig
            self._kaggle_root_sig_root = root
        except Exception:
            pass
        return sig

    def _kaggle_cache_key(self, year: int) -> str:
        root = self._kaggle_root_path()
        sig = self._kaggle_compute_signature(root)
        return f"kaggle_{sig}_season_{int(year)}.pkl"

    def _kaggle_disk_cache_load(self, year: int):
        """Load cached season pool from disk (if present)."""
        try:
            cache_path = os.path.join(self._kaggle_cache_dir(), self._kaggle_cache_key(int(year)))
            if os.path.isfile(cache_path):
                with open(cache_path, "rb") as f:
                    return pickle.load(f)
        except Exception:
            return None
        return None

    def _kaggle_disk_cache_save(self, year: int, pool) -> None:
        """Persist season pool to disk."""
        try:
            cache_path = os.path.join(self._kaggle_cache_dir(), self._kaggle_cache_key(int(year)))
            with open(cache_path, "wb") as f:
                pickle.dump(pool, f, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception:
            pass

    def _kaggle_clear_disk_cache(self, current_root_only: bool = True) -> int:
        """Delete cached realism index files. Returns count deleted."""
        deleted = 0
        try:
            d = self._kaggle_cache_dir()
            if not os.path.isdir(d):
                return 0
            prefix = "kaggle_"
            if current_root_only:
                sig = self._kaggle_compute_signature(self._kaggle_root_path())
                prefix = f"kaggle_{sig}_"
            for fn in os.listdir(d):
                if not fn.lower().endswith(".pkl"):
                    continue
                if not fn.startswith(prefix):
                    continue
                try:
                    os.remove(os.path.join(d, fn))
                    deleted += 1
                except Exception:
                    pass
        except Exception:
            pass
        return deleted

    def _regen_kaggle_rebuild_cache(self):
        """User-triggered: clear in-memory + disk cache for current Kaggle root."""
        try:
            self._kaggle_cache = {}
            self._kaggle_used = {}
            self._kaggle_team_cache = {}
        except Exception:
            pass
        deleted = self._kaggle_clear_disk_cache(current_root_only=True)
        try:
            messagebox.showinfo("Realism Cache", f"Cleared realism cache for this folder. Files deleted: {deleted}")
        except Exception:
            pass

    def _regen_kaggle_clear_all_cache(self):
        """User-triggered: clear ALL Kaggle disk cache files for any folder signature."""
        try:
            self._kaggle_cache = {}
            self._kaggle_used = {}
            self._kaggle_team_cache = {}
        except Exception:
            pass
        deleted = self._kaggle_clear_disk_cache(current_root_only=False)
        try:
            messagebox.showinfo("Realism Cache", f"Cleared ALL realism cache files. Files deleted: {deleted}")
        except Exception:
            pass


    
    # ---------------------------
    # Kaggle disk cache (team index)
    # ---------------------------
    def _kaggle_teamindex_cache_key(self, year: int) -> str:
        root = self._kaggle_root_path()
        sig = self._kaggle_compute_signature(root)
        return f"kaggle_{sig}_teamindex_{int(year)}.pkl"

    def _kaggle_teamindex_disk_load_year(self, year: int):
        """Load cached per-year team index from disk (if present)."""
        try:
            cache_path = os.path.join(self._kaggle_cache_dir(), self._kaggle_teamindex_cache_key(int(year)))
            if os.path.isfile(cache_path):
                with open(cache_path, "rb") as f:
                    return pickle.load(f)
        except Exception:
            return None
        return None

    def _kaggle_teamindex_disk_save_year(self, year: int, index_obj) -> None:
        """Persist per-year team index to disk."""
        try:
            cache_path = os.path.join(self._kaggle_cache_dir(), self._kaggle_teamindex_cache_key(int(year)))
            with open(cache_path, "wb") as f:
                pickle.dump(index_obj, f, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception:
            pass

    def _kaggle_teamindex_is_ready(self, year: int) -> bool:
        try:
            cache_path = os.path.join(self._kaggle_cache_dir(), self._kaggle_teamindex_cache_key(int(year)))
            return os.path.isfile(cache_path)
        except Exception:
            return False

    def _regen_kaggle_build_index(self):
        """User-triggered: build Kaggle club->bucket index to disk. Generate Preview will only READ this cache."""
        root = self._kaggle_root_path()
        if not root or not os.path.isdir(root):
            try:
                messagebox.showwarning("Realism Index", "Please select a valid realism data folder first.")
            except Exception:
                pass
            return

        try:
            start_year = int(self.kaggle_season_year_var.get())
        except Exception:
            start_year = 1993

        # In-memory year index cache
        if not hasattr(self, "_kaggle_teamindex_year"):
            self._kaggle_teamindex_year = {}

        # Build for a bounded window (start_year..start_year+40)
        years = list(range(start_year, start_year + 41))
        built_years = 0
        total_players = 0
        clubs_seen = set()

        try:
            self.regen_db_status_var.set("Building realism index…")
            self.root.update_idletasks()
        except Exception:
            pass

        for yi, year in enumerate(years, start=1):
            # Load season pool (ALLOW reading CSVs during explicit index build)
            pool = self._regen_kaggle_load_season(int(year), allow_build=True) or []
            if not pool:
                continue

            year_index = {}  # team_slot -> bucket -> list[candidate]
            # Build bucket lists per team slot
            for p in pool:
                try:
                    team_slot = self._regen_team_slot_from_club_name(p.get("club", ""))
                    if team_slot is None:
                        continue
                    team_slot = int(team_slot)
                    bucket = str(p.get("bucket") or "")
                    if not bucket:
                        continue

                    # Add primary bucket
                    year_index.setdefault(team_slot, {}).setdefault(bucket, []).append(p)

                    # Hybrid positions: include in adjacent buckets for selection flexibility
                    pos_code = p.get("pos_code")
                    if pos_code == 0x03:  # M/D
                        for b in ("DEF", "MID"):
                            year_index.setdefault(team_slot, {}).setdefault(b, []).append(p)
                    elif pos_code == 0x05:  # M/A
                        for b in ("MID", "FWD"):
                            year_index.setdefault(team_slot, {}).setdefault(b, []).append(p)

                    clubs_seen.add(team_slot)
                    total_players += 1
                except Exception:
                    continue

            # Deterministic ordering to keep cache stable; per-preview shuffling happens later
            try:
                for ts in year_index:
                    for b in year_index[ts]:
                        year_index[ts][b].sort(key=lambda x: str(x.get("kaggle_id") or ""))
            except Exception:
                pass

            # Save + memoize
            self._kaggle_teamindex_disk_save_year(int(year), year_index)
            self._kaggle_teamindex_year[int(year)] = year_index
            built_years += 1

            try:
                self.regen_db_status_var.set(f"Building realism index… {year} ({yi}/{len(years)})")
                self.root.update_idletasks()
            except Exception:
                pass

        try:
            self.regen_db_status_var.set("Realism index built.")
        except Exception:
            pass

        self._regen_style_update_realism_guard()

        try:
            messagebox.showinfo(
                "Realism Index",
                f"Index built and cached to disk.\nYears indexed: {built_years}\nClubs covered: {len(clubs_seen)}\nPlayers scanned: {total_players}"
            )
        except Exception:
            pass

    def _regen_kaggle_rebuild_index(self):
        """User-triggered: clear Kaggle caches for current folder, then rebuild index."""
        try:
            # Clear in-memory
            self._kaggle_cache = {}
            self._kaggle_used = {}
            self._kaggle_team_cache = {}
            self._kaggle_team_cache_pos = {}
            self._kaggle_teamindex_year = {}
        except Exception:
            pass

        # Clear disk caches for this root (season pools + team index)
        deleted = self._kaggle_clear_disk_cache(current_root_only=True)
        try:
            # Also remove teamindex files for this signature
            d = self._kaggle_cache_dir()
            sig = self._kaggle_compute_signature(self._kaggle_root_path())
            prefix = f"kaggle_{sig}_teamindex_"
            if os.path.isdir(d):
                for fn in os.listdir(d):
                    if fn.startswith(prefix) and fn.lower().endswith(".pkl"):
                        try:
                            os.remove(os.path.join(d, fn))
                            deleted += 1
                        except Exception:
                            pass
        except Exception:
            pass

        try:
            messagebox.showinfo("Realism Index", f"Cleared realism cache for this folder. Files deleted: {deleted}")
        except Exception:
            pass

        self._regen_kaggle_build_index()


    def _kaggle_season_dir(self, year: int) -> str:
        root = getattr(self, "kaggle_root_var", None)
        root_path = root.get() if root else ""
        if not root_path:
            return ""

        root_path = os.path.abspath(root_path)

        # Allow selecting either the Kaggle root (containing Season_YYYY folders)
        # OR selecting a specific Season_YYYY folder directly.
        base = os.path.basename(root_path).lower()
        if re.match(r"season_\d{4}$", base):
            return root_path

        # Preferred: root/Season_YYYY
        candidate = os.path.join(root_path, f"Season_{int(year)}")
        if os.path.isdir(candidate):
            return candidate

        # Fallback: if user selected a folder that contains the CSVs directly.
        try:
            has_csv = any(fn.lower().endswith(".csv") for fn in os.listdir(root_path))
        except Exception:
            has_csv = False
        if has_csv:
            return root_path

        return candidate

    def _regen_kaggle_pos_to_tm_pos(self, pos_str: str):
        """Map Kaggle position string to TM94 position code (0x1C) + bucket role."""
        s = (pos_str or "").strip().lower()

        # Primary overrides requested by user
        if "defensive midfield" in s or "holding midfield" in s or re.search(r"\bdm\b", s):
            return 0x03, self._regen_role_bucket(0x03)  # M/D => DEF bucket
        if "winger" in s or "wide forward" in s or "inside forward" in s:
            return 0x05, self._regen_role_bucket(0x05)  # M/A => MID bucket

        # Defaults
        if "goalkeeper" in s or "keeper" in s:
            return 0x01, self._regen_role_bucket(0x01)
        if "sweeper" in s:
            return 0x03, self._regen_role_bucket(0x03)
        if "back" in s or "defender" in s or "centre-back" in s or "center-back" in s or "full-back" in s or "wing-back" in s:
            return 0x02, self._regen_role_bucket(0x02)
        if "midfield" in s:
            return 0x04, self._regen_role_bucket(0x04)
        if "forward" in s or "striker" in s or "attacker" in s:
            return 0x06, self._regen_role_bucket(0x06)

        # Fallback to MID
        return 0x04, self._regen_role_bucket(0x04)

    def _regen_kaggle_load_season(self, year: int, allow_build: bool = False):
        """Load all team CSVs for a given Season_YYYY folder into an in-memory pool."""
        if not hasattr(self, "_kaggle_cache"):
            self._kaggle_cache = {}
        if year in self._kaggle_cache:
            return self._kaggle_cache[year]

        # Disk cache: season pool (persisted across runs)
        try:
            cached_pool = self._kaggle_disk_cache_load(int(year))
            if cached_pool is not None:
                self._kaggle_cache[year] = cached_pool
                return cached_pool
        except Exception:
            pass

        # IMPORTANT: Generate Preview must not build the season pool by scanning CSVs.
        # If cache is missing and allow_build is False, return empty.
        if not allow_build:
            self._kaggle_cache[year] = []
            return []

        season_dir = self._kaggle_season_dir(year)
        if not season_dir or not os.path.isdir(season_dir):
            self._kaggle_cache[year] = []
            return []

        pool = []
        # If the selected folder isn't a Season_YYYY folder, it may still contain files for multiple years.
        # Prefer files that end with _<year>.csv when present.
        year_suffix = f"_{int(year)}.csv"
        csv_files = [fn for fn in sorted(os.listdir(season_dir)) if fn.lower().endswith(".csv")]
        if csv_files:
            filtered = [fn for fn in csv_files if fn.lower().endswith(year_suffix)]
            files_to_load = filtered or csv_files
        else:
            files_to_load = []
        for fn in files_to_load:
            if not fn.lower().endswith(".csv"):
                continue
            fpath = os.path.join(season_dir, fn)
            # Team name: prefer currentClub column, else parse from filename
            team_from_filename = os.path.splitext(fn)[0]
            # strip trailing _<id>_<year>
            team_from_filename = re.sub(r"_\d+_\d{4}$", "", team_from_filename).replace("_", " ").strip()

            try:
                with open(fpath, "r", encoding="utf-8-sig", newline="") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        name = (row.get("name") or "").strip()
                        if not name:
                            continue
                        age_raw = row.get("age")
                        try:
                            age = int(float(age_raw))
                        except Exception:
                            age = None
                        pos_raw = (row.get("position") or "").strip()
                        pos_code, bucket = self._regen_kaggle_pos_to_tm_pos(pos_raw)
                        club_raw = (row.get("currentClub") or "").strip()
                        if (not club_raw) or club_raw.strip() in ("---",) or club_raw.strip().lower() in ("retired","free agent","without club","no club","n/a","na"):
                            club = team_from_filename
                        else:
                            club = club_raw
                        pool.append({
                            "name": name,
                            "age": age,
                            "pos_raw": pos_raw,
                            "pos_code": pos_code,
                            "bucket": bucket,
                            "club": club,
                            "signedFrom": (row.get("signedFrom") or "").strip(),
                            "kaggle_id": (row.get("id") or "").strip() or f"{name}|{club}|{age}|{pos_raw}",
                            "source_csv": fn,
                        })
            except Exception:
                continue

        # Save to disk for future sessions (best-effort)
        try:
            self._kaggle_disk_cache_save(int(year), pool)
        except Exception:
            pass
        self._kaggle_cache[year] = pool
        return pool

    def _regen_normalize_team_name(self, name: str) -> str:
        s = (name or "").upper().strip()
        s = re.sub(r"[^A-Z0-9 ]+", "", s)
        s = re.sub(r"\s+", " ", s)
        # common suffix cleanup
        for suf in [" FC", " AFC", " F.C", " A.F.C"]:
            if s.endswith(suf):
                s = s[: -len(suf)].strip()
        return s

    def _regen_team_slot_from_club_name(self, club_name: str):
        """Best-effort map a Kaggle club name to the TM94 canonical club index (0..45).

        IMPORTANT:
        - We match against CLUBS.DAT canonical names (self.all_clubs), not UI labels.
        - Return value is canonical CLUBS index (same coordinate system as dropdown slots).
        - This mapper is intentionally tolerant: Kaggle uses modern/expanded names ("Man United"),
          while TM94 often uses shortened names ("Man Utd", "Nott Forest", etc.).
        """

        def norm_club(s: str) -> str:
            s = (s or "").strip().upper()
            if not s:
                return ""
            # Common punctuation/whitespace normalization
            s = s.replace("&", " AND ")
            s = re.sub(r"[\(\)\[\]\{\}\.\,\'\-\_]", " ", s)
            s = re.sub(r"\s+", " ", s).strip()
            # Strip trailing numeric tags (years/ids) and standalone FC/AFC tokens that appear in some Kaggle club strings
            toks = [t for t in s.split() if t and not t.isdigit()]
            toks = [t for t in toks if t not in ("FC", "AFC", "F", "C")]
            s = " ".join(toks).strip()

            # Explicit alias map for common Kaggle vs TM94 club naming differences Kaggle Teams
            _ALIASES = {
                "BLACKBURN ROVERS": "BLACKBURN R",
                "BLACKBURN": "BLACKBURN R",
                "OLDHAM ATHLETIC": "OLDHAM",
                "OLDHAM ATH": "OLDHAM",
                # Sheffield United is abbreviated in TM94 as "SHEFFIELD U" (not "SHEFF UTD")
                "SHEFFIELD UNITED": "SHEFFIELD U",
                "SHEFFIELD UTD": "SHEFFIELD U",
                "SHEFF UTD": "SHEFFIELD U",
                "SHEFFIELD UFC": "SHEFFIELD U",
                "WIMBLEDON FC": "WIMBLEDON",
                "WIMBLEDON": "WIMBLEDON",
                "AFC WIMBLEDON": "WIMBLEDON",
                "CHARLTON ATHLETIC": "CHARLTON",
                "CHARLTON ATHLETIC": "CHARLTON ATH",
                "QPR": "QPR",
                "QUEENS PARK RANGERS": "QPR",
                "Q P R": "QPR",
                "QPR FC": "QPR",
            }
            s = _ALIASES.get(s, s)


            # Remove common suffixes anywhere at end
            for suf in [" FC", " F C", " F.C", " F.C.", " AFC", " A F C", " A.F.C", " A.F.C."]:
                if s.endswith(suf):
                    s = s[: -len(suf)].strip()

            # Expand/normalize common abbreviations (tokens)
            tokens = s.split()
            out = []
            i = 0
            while i < len(tokens):
                t = tokens[i]
                nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
                pair = f"{t} {nxt}".strip()

                # Manchester shorthand
                if t in ("MAN", "MANCH") and nxt in ("UNITED", "UTD"):
                    out += ["MANCHESTER", "UNITED"]
                    i += 2
                    continue
                if t in ("MAN", "MANCH") and nxt in ("CITY",):
                    out += ["MANCHESTER", "CITY"]
                    i += 2
                    continue

                # United shorthand
                if t == "UTD":
                    out.append("UNITED")
                    i += 1
                    continue

                # Spurs
                if pair == "TOTTENHAM HOTSPUR":
                    out += ["TOTTENHAM"]
                    i += 2
                    continue
                if t == "SPURS":
                    out += ["TOTTENHAM"]
                    i += 1
                    continue

                # Wolves
                if t in ("WOLVES", "WOLVERHAMPTON"):
                    out += ["WOLVERHAMPTON"]
                    i += 1
                    continue

                # QPR
                if t in ("QPR",):
                    out += ["QPR"]
                    i += 1
                    continue

                # Nott / Notts
                if t in ("NOTT", "NOTTS"):
                    out += ["NOTT"]
                    i += 1
                    continue

                # Sheff
                if t in ("SHEFF", "SHEFFIELD"):
                    out += ["SHEFFIELD"]
                    i += 1
                    continue

                out.append(t)
                i += 1

            s = " ".join(out).strip()

            # Final cleanup
            s = re.sub(r"\s+", " ", s).strip()
            return s

        target = norm_club(club_name)
        if not target:
            return None

        # Build lookup from TM94 clubs list (canonical identity)
        all_clubs = getattr(self, "all_clubs", None) or []
        club_map = {}
        for (nm, _rep, idx) in all_clubs:
            nm = nm or ""
            key = norm_club(nm)
            if key and key not in club_map:
                club_map[key] = int(idx)

        # Alias bridge (normalized Kaggle -> normalized TM94)
        alias = {
            "MAN UNITED": "MANCHESTER UNITED",
            "MANCHESTER UTD": "MANCHESTER UNITED",
            "MAN UTD": "MANCHESTER UNITED",
            "MAN CITY": "MANCHESTER CITY",
            "NEWCASTLE UTD": "NEWCASTLE UNITED",
            "NOTTINGHAM FOREST": "NOTT FOREST",
            "NOTTS FOREST": "NOTT FOREST",
            "SHEFF WED": "SHEFFIELD WED",
            "SHEFFIELD WEDNESDAY": "SHEFFIELD WED",
            "WOLVES": "WOLVERHAMPTON",
            "WOLVERHAMPTON WANDERERS": "WOLVERHAMPTON",
            "QUEENS PARK RANGERS": "QPR",
            "TOTTENHAM HOTSPUR": "TOTTENHAM",
            "LEEDS UNITED": "LEEDS UTD",
            "BRADFORD CITY": "BRADFORD",
            "BLACKBURN ROVERS": "BLACKBURN R",
            "BLACKBURN": "BLACKBURN R",
            "OLDHAM ATHLETIC": "OLDHAM",
            "SHEFFIELD UNITED": "SHEFF UTD",
            "SHEFFIELD UTD": "SHEFF UTD",
            "AFC WIMBLEDON": "WIMBLEDON",
            "WIMBLEDON FC": "WIMBLEDON",
            "WIMBLEDON F C": "WIMBLEDON",
            "WIMBLEDON F.C.": "WIMBLEDON",
            "WIMBLEDON F.C": "WIMBLEDON",
            "OLDHAM ATH": "OLDHAM",
            "OLDHAM ATHLETIC FC": "OLDHAM",

        }

        # Direct hit
        if target in club_map:
            return club_map[target]

        # Alias hit
        if target in alias:
            ali = norm_club(alias[target])
            if ali in club_map:
                return club_map[ali]

        # Token-overlap fuzzy match (deterministic)
        tset = set(target.split())
        best_idx = None
        best_score = 0.0
        for k, idx in club_map.items():
            kset = set(k.split())
            if not kset:
                continue
            inter = len(tset & kset)
            if inter == 0:
                continue
            score = inter / max(1, len(tset | kset))
            # prefer stronger overlap; tie-break by longer key (more specific)
            if score > best_score + 1e-9 or (abs(score - best_score) < 1e-9 and best_idx is not None and len(k) > len([kk for kk, ii in club_map.items() if ii==best_idx][0])):
                best_score = score
                best_idx = idx

        # Require some minimum similarity to avoid bad matches
        if best_idx is not None and best_score >= 0.34:
            return int(best_idx)

        return None

    def _regen_kaggle_pick_candidate(self, rng: random.Random, desired_bucket: str, year: int):
        """Pick an unused Kaggle candidate for the given season/year and desired role bucket."""
        if not getattr(self, "kaggle_use_var", None) or not self.kaggle_use_var.get():
            return None

        pool = self._regen_kaggle_load_season(year)
        if not pool:
            return None

        # Diagnostics: pool size
        try:
            diag = getattr(self, "_regen_diag", None)
            if isinstance(diag, dict):
                diag["kaggle_pool_size"] = max(int(diag.get("kaggle_pool_size", 0)), len(pool))
        except Exception:
            pass

        if not hasattr(self, "_kaggle_used"):
            self._kaggle_used = {}
        used = self._kaggle_used.setdefault(year, set())

        # Dedupe by name against existing DB and against picks already used in this preview.
        def _norm_name(n: str) -> str:
            n = (n or "").strip().upper()
            n = re.sub(r"\s+", " ", n)
            n = re.sub(r"[^A-Z0-9 ]+", "", n)
            return n

        existing_names = getattr(self, "_regen_existing_names", set()) or set()
        used_new_names = getattr(self, "_regen_used_new_names", set())
        if used_new_names is None:
            used_new_names = set()
            self._regen_used_new_names = used_new_names

        def _name_ok(p: dict) -> bool:
            nm = p.get("name") or ""
            nn = _norm_name(nm)
            return bool(nn) and (nn not in existing_names) and (nn not in used_new_names)

        # Filter by bucket first
        def _kaggle_bucket_match(p: dict, desired: str) -> bool:
            # Exact bucket match
            if p.get("bucket") == desired:
                return True
            # TM94 hybrid positions: M/D should satisfy both DEF and MID
            if p.get("pos_code") == 0x03 and desired in ("DEF", "MID"):
                return True
            # TM94 hybrid positions: M/A should satisfy both MID and FWD
            if p.get("pos_code") == 0x05 and desired in ("MID", "FWD"):
                return True
            return False

        # Filter by desired role bucket (with hybrid-position flexibility)
        base_candidates = [p for p in pool if p["kaggle_id"] not in used and _kaggle_bucket_match(p, desired_bucket)]
        candidates = [p for p in base_candidates if _name_ok(p)]
        # Diagnostics: duplicates skipped due to existing/used names
        try:
            diag = getattr(self, "_regen_diag", None)
            if isinstance(diag, dict):
                diag["kaggle_dupes_skipped"] = int(diag.get("kaggle_dupes_skipped", 0)) + max(0, (len(base_candidates) - len(candidates)))
        except Exception:
            pass
        # Prefer 16-21 ages
        young = [p for p in candidates if isinstance(p.get("age"), int) and 16 <= p["age"] <= 21]
        pick_from = young or candidates
        if not pick_from:
            # fallback: any unused player (even if bucket mismatch), still prefer 16-21
            candidates2 = [p for p in pool if p["kaggle_id"] not in used and _name_ok(p)]
            young2 = [p for p in candidates2 if isinstance(p.get("age"), int) and 16 <= p["age"] <= 21]
            pick_from = young2 or candidates2
        if not pick_from:
            return None

        cand = rng.choice(pick_from)
        used.add(cand["kaggle_id"])
        # Diagnostics: Realism picks used
        try:
            diag = getattr(self, "_regen_diag", None)
            if isinstance(diag, dict):
                diag["kaggle_picks_used"] = int(diag.get("kaggle_picks_used", 0)) + 1
        except Exception:
            pass
        return cand

    def _regen_kaggle_pick_candidate_anyyear(self, rng: random.Random, desired_bucket: str, start_year: int, max_year_span: int = 40):
        """Full Realism-mode picker: always return a Kaggle candidate by walking years upward when a season is exhausted."""
        y0 = int(start_year)
        for year in range(y0, y0 + max(1, int(max_year_span)) + 1):
            cand = self._regen_kaggle_pick_candidate(rng, desired_bucket, year)
            if cand is not None:
                try:
                    cand["_kaggle_year"] = int(year)
                except Exception:
                    pass
                return cand
        return None

    def _regen_kaggle_pick_candidate_anyyear_for_team(self, rng: random.Random, desired_bucket: str, start_year: int, team_slot: int, max_tries: int = 800):
        """Pick a Kaggle candidate whose club resolves to the given TM team_slot (ALL-mode helper).

        IMPORTANT: this picker must be *repeatable* across repeated Preview runs.
        We therefore cache the *filtered candidate lists* (immutable) in memory, but we do NOT
        permanently consume candidates across previews. Per-preview consumption is tracked via
        a separate cursor map that is reset at the start of Generate Preview.
        """
        y0 = int(start_year)

        # Cache: (year, desired_bucket, team_slot) -> list[candidate] (immutable, shuffled once)
        if not hasattr(self, "_kaggle_team_cache"):
            self._kaggle_team_cache = {}

        # Per-preview cursor: (year, desired_bucket, team_slot) -> next index
        if not hasattr(self, "_kaggle_team_cache_pos"):
            self._kaggle_team_cache_pos = {}

        # Per-preview used tracker (cleared at start of preview)
        if not hasattr(self, "_kaggle_used"):
            self._kaggle_used = {}
        def _get_used(y: int):
            return self._kaggle_used.setdefault(int(y), set())

        # Bucket matcher copied from _regen_kaggle_pick_candidate for consistency
        def _bucket_match(p: dict, desired: str) -> bool:
            if p.get("bucket") == desired:
                return True
            if p.get("pos_code") == 0x03 and desired in ("DEF", "MID"):
                return True
            if p.get("pos_code") == 0x05 and desired in ("MID", "FWD"):
                return True
            return False

        def _get_list(year: int):
            key = (int(year), str(desired_bucket), int(team_slot))
            lst = self._kaggle_team_cache.get(key)
            if lst is not None:
                return lst

            # Load prebuilt team index for this year (cache-only; no CSV scans in Generate Preview)
            if not hasattr(self, "_kaggle_teamindex_year"):
                self._kaggle_teamindex_year = {}

            year_index = self._kaggle_teamindex_year.get(int(year))
            if year_index is None:
                year_index = self._kaggle_teamindex_disk_load_year(int(year))
                if year_index is None:
                    # Cache missing: require explicit Build Index
                    try:
                        diag = getattr(self, "_regen_diag", None)
                        if isinstance(diag, dict):
                            diag["kaggle_index_missing"] = True
                    except Exception:
                        pass
                    self._kaggle_teamindex_year[int(year)] = {}
                    return []
                self._kaggle_teamindex_year[int(year)] = year_index

            candidates = []
            try:
                candidates = list((year_index.get(int(team_slot), {}) or {}).get(str(desired_bucket), []) or [])
            except Exception:
                candidates = []

            # Deterministic cached ordering; per-preview mode can shuffle a copy (cheap)
            if getattr(self, "regen_spread_mode_var", None) and str(self.regen_spread_mode_var.get()).lower() == "shuffled":
                try:
                    tmp = list(candidates)
                    rng.shuffle(tmp)
                    candidates = tmp
                except Exception:
                    pass

            self._kaggle_team_cache[key] = candidates
            try:
                self._kaggle_team_cache_pos.setdefault(key, 0)
            except Exception:
                pass
            return candidates

        tries = 0
        for year in range(y0, y0 + 41):
            key = (int(year), str(desired_bucket), int(team_slot))
            lst = _get_list(year)
            used = _get_used(year)
            pos = int(self._kaggle_team_cache_pos.get(key, 0) or 0)

            while pos < len(lst) and tries < max(1, int(max_tries)):
                tries += 1
                cand = lst[pos]
                pos += 1
                self._kaggle_team_cache_pos[key] = pos

                try:
                    kid = cand.get("kaggle_id")
                    if kid in used:
                        continue
                    used.add(kid)
                    # Diagnostics: Realism picks used
                    try:
                        diag = getattr(self, "_regen_diag", None)
                        if isinstance(diag, dict):
                            diag["kaggle_picks_used"] = int(diag.get("kaggle_picks_used", 0)) + 1
                    except Exception:
                        pass
                    try:
                        cand["_kaggle_year"] = int(year)
                    except Exception:
                        pass
                    return cand
                except Exception:
                    continue

        return None


    def _regen_compute_sps(self, role: str, apps: int, subs: int, goals: int, mom: int, pens: int, cfg: dict) -> float:
        part = cfg["participation"]
        perf = cfg["performance"]

        starts = max(0, int(apps) - int(subs))
        minutes_proxy = float(starts) + float(part["sub_weight"]) * float(subs)
        if minutes_proxy <= 0.0:
            minutes_proxy = 1.0

        # Participation class multipliers
        starts_share = (starts / max(1, int(apps))) if apps else 0.0
        if starts_share >= part["starter_min_share"] and starts >= part["starter_min_starts"]:
            part_mult = part["mult"]["starter"]
            part_class = "starter"
        elif subs >= part["bench_min_subs"] and starts <= part["bench_max_starts"]:
            part_mult = part["mult"]["bench"]
            part_class = "bench"
        else:
            part_mult = part["mult"]["reserve"]
            part_class = "reserve"

        # Rates
        g_rate = float(goals) / minutes_proxy
        m_rate = float(mom) / minutes_proxy
        p_rate = float(pens) / minutes_proxy

        # Role scaling
        rs = perf["role_scale"].get(role, perf["role_scale"]["UNK"])
        sps_raw = (
            perf["w_goals"] * rs["goals"] * g_rate +
            perf["w_mom"]   * rs["mom"]   * m_rate +
            perf["w_pens"]  * rs["pens"]  * p_rate
        )
        cap = float(perf.get("cap", 0.50))
        sps = min(cap, max(0.0, part_mult * sps_raw))
        return sps, part_class
    def _regen_reset_staging_to_disk(self, *, clear_preview: bool = True, disable_buttons: bool = True, status_msg: str | None = None):
        """
        Reset regen-related staging state back to on-disk PLAYER1/PLAYER2 and optionally clear preview surfaces.
        Used to ensure Generate Preview always starts from a clean base (prevents repeated Preview/Apply drift).
        """
        p1_path = getattr(self, "db_player1_path", None)
        p2_path = getattr(self, "db_player2_path", None)
        if not p1_path or not p2_path:
            raise RuntimeError("PLAYER1/PLAYER2 paths are not set.")

        # Reload from disk (base state for the loaded DB slot)
        self.db_player1_data = bytearray(Path(p1_path).read_bytes())
        self.db_player2_data = bytearray(Path(p2_path).read_bytes())

        # Clear in-memory preview plan
        self.regen_plan = None

        if clear_preview:
            # Clear preview UI trees
            for tv_name in ("regen_ret_tree", "regen_new_tree", "regen_assign_tree"):
                tv = getattr(self, tv_name, None)
                if tv is not None:
                    try:
                        for iid in tv.get_children():
                            tv.delete(iid)
                    except Exception:
                        pass

            # Reset preview/diag labels
            try:
                if hasattr(self, "regen_diag_var"):
                    self.regen_diag_var.set("No preview yet.")
            except Exception:
                pass

        # Disable buttons until a new preview is generated
        if disable_buttons:
            try:
                if hasattr(self, "regen_apply_btn"):
                    self.regen_apply_btn.configure()
            except Exception:
                pass
            try:
                if hasattr(self, "regen_revert_btn"):
                    self.regen_revert_btn.configure()
            except Exception:
                pass

        # Reset staging dirty flag
        try:
            self._db_dirty = False
        except Exception:
            pass

        # Status line
        try:
            if status_msg and hasattr(self, "regen_db_status_var"):
                self.regen_db_status_var.set(status_msg)
        except Exception:
            pass

        # Refresh regen index
        try:
            self._regen_refresh_player_index(auto=False)
        except Exception:
            pass



    def _regen_generate_preview(self):
        """
        Milestone 3: Generate a PREVIEW of retirements and regenerated replacements.
        This does NOT write to staging or disk. Apply comes in the next milestone.
        """
        try:
            if not getattr(self, "db_mode", False):
                messagebox.showwarning("Player Regeneration", "Not in DB mode. Load a DB (TEAM/PLAYER files) first.")
                return

            p1 = getattr(self, "db_player1_data", None)
            p2 = getattr(self, "db_player2_data", None)
            if p1 is None or p2 is None:
                messagebox.showwarning("Player Regeneration", "PLAYER1/PLAYER2 buffers are not loaded.")
                return

            # Ensure index exists
            if not getattr(self, "regen_index", None):
                self._regen_refresh_player_index(auto=True)
            if not getattr(self, "regen_index", None):
                return

            
            # Always start Preview from on-disk base state to avoid drift across repeated Preview/Apply cycles
            try:
                self._regen_reset_staging_to_disk(
                    clear_preview=False,
                    disable_buttons=True,
                    status_msg="Staging reset to disk state for new Preview."
                )
            except Exception as e:
                messagebox.showerror("Player Regeneration", f"Cannot reset staging for Preview:\n{e}")
                return

            cfg = self._regen_get_config()
            r_cfg = cfg["retirement"]

            # Diagnostics accumulator for this Preview run
            self._regen_diag = {
                "kaggle_pool_size": 0,
                "kaggle_picks_used": 0,
                "kaggle_dupes_skipped": 0,
                "procedural_used": 0,
            }

            # Reset per-preview Kaggle consumption state (do NOT clear the season pools / disk cache).
            # This prevents repeated Preview runs from "exhausting" a team/year and walking forward
            # through years unnecessarily.
            try:
                self._kaggle_used = {}
            except Exception:
                pass
            try:
                self._kaggle_team_cache_pos = {}
            except Exception:
                pass


            
            # Full Realism now requires a prebuilt on-disk index (Build Index button).
            try:
                pref_mode = str(cfg.get('assignment', {}).get('kaggle_club_preference', 'off')).lower()
            except Exception:
                pref_mode = 'off'
            if pref_mode == 'all' and getattr(self, "kaggle_use_var", None) and self.kaggle_use_var.get():
                try:
                    season_year = int(self.kaggle_season_year_var.get())
                except Exception:
                    season_year = 1993
                if not self._kaggle_teamindex_is_ready(int(season_year)):
                    messagebox.showwarning(
                        "Full Realism",
                        "Full Realism mode requires a built index cache.\n\nClick 'Build Index' in the Realism Player Pool section first."
                    )
                    return

# Dedupe support (Kaggle + procedural): avoid creating players who already exist in the DB (e.g. Giggs),
            # and avoid duplicates within the same preview run.
            def _regen_norm_name(_n: str) -> str:
                _n = (_n or "").strip().upper()
                _n = re.sub(r"\s+", " ", _n)
                _n = re.sub(r"[^A-Z0-9 ]+", "", _n)
                return _n

            existing_names = set()
            for _r0 in self.regen_index:
                if _r0.get("is_vacant"):
                    continue
                nm0 = (_r0.get("name") or "").strip()
                if nm0 and nm0 != "(Vacant)":
                    existing_names.add(_regen_norm_name(nm0))

            # Store on self so Kaggle pick helper can consult it
            self._regen_existing_names = existing_names
            self._regen_used_new_names = set()

            # --- Compute SPS for all non-vacant players (for percentile banding) ---
            sps_vals = []
            tmp = []  # hold per-row computed values for reuse
            for r in self.regen_index:
                if r.get("is_vacant"):
                    continue
                data = p1 if r["file"] == 1 else p2
                rec = bytes(data[r["rec_off"]:r["rec_off"] + REC_SIZE])

                pos = int(rec[0x1C])
                role = self._regen_role_bucket(pos)

                apps = int(rec[0x18])
                subs = int(rec[0x27])
                goals = int(rec[0x1A])
                mom = int(rec[0x25])
                _ht, pens = get_packed_pair(rec[0x2C])

                sps, part_class = self._regen_compute_sps(role, apps, subs, goals, mom, pens, cfg)
                sps_vals.append(sps)

                tmp.append((r, rec, role, sps, part_class, apps, subs, goals, mom, pens))

            sps_vals_sorted = sorted(sps_vals)
            top_thr = self._pct_threshold(sps_vals_sorted, int(r_cfg["perf_top_pct"])) if sps_vals_sorted else 0.0
            bot_thr = self._pct_threshold(sps_vals_sorted, int(r_cfg["perf_bot_pct"])) if sps_vals_sorted else 0.0

            # --- Compute role-weighted AQS + blended quality Q for tiering ---
            blend = float(cfg["tiering"]["blend_perf"])
            aqs_vals = []
            q_rows = []
            # For PQS normalization, use percentile rank based on sps distribution
            def sps_rank01(v):
                if not sps_vals_sorted:
                    return 0.0
                # position using bisect
                import bisect
                i = bisect.bisect_left(sps_vals_sorted, v)
                return 0.0 if len(sps_vals_sorted) == 1 else (i / (len(sps_vals_sorted) - 1))

            for (r, rec, role, sps, part_class, apps, subs, goals, mom, pens) in tmp:
                core = self._regen_extract_core_stats(rec)
                aqs = self._regen_role_weighted_aqs(role, core, cfg)
                # Normalize AQS to 0..1 on 0..20 scale
                aqs_n = max(0.0, min(1.0, aqs / 20.0))
                pqs_n = sps_rank01(sps)
                q = (1.0 - blend) * aqs_n + blend * pqs_n
                aqs_vals.append(aqs_n)
                q_rows.append((r, rec, role, sps, part_class, apps, subs, goals, mom, pens, q))

            q_sorted = sorted([q for *rest, q in q_rows])
            tiers = cfg["tiering"]["tiers"]
            thr_A = self._pct_threshold(q_sorted, tiers["A"])
            thr_B = self._pct_threshold(q_sorted, tiers["B"])
            thr_C = self._pct_threshold(q_sorted, tiers["C"])

            def tier_for_q(qv):
                if qv >= thr_A:
                    return "A"
                if qv >= thr_B:
                    return "B"
                if qv >= thr_C:
                    return "C"
                return "D"

            # --- Vacancies for assignment (Div1 then Prem) ---
            # Vacancies for assignment (current Div1 then Prem) using TEAM_ID roster location
            div1_vacs = []
            prem_vacs = []
            used_dest_slots = set()  # (file, team_base, phys_slot) reserved this preview

            def _dest_key(_t):
                try:
                    return (int(_t.get('file',0)), int(_t.get('team_base',0)), int(_t.get('phys_slot', _t.get('slot', -1))))
                except Exception:
                    return None

            for r in self.regen_index:
                if not r.get("is_vacant"):
                    continue
                team_slot = int(r.get("team_slot", -1))
                _tid, file_key, _roster_slot = self._resolve_team_context_from_slot(team_slot)
                if file_key == "team2":
                    div1_vacs.append(r)
                elif file_key == "team1":
                    prem_vacs.append(r)
                else:
                    # fallback: legacy
                    (prem_vacs if team_slot < 22 else div1_vacs).append(r)
            # Use stable order by team/slot
            div1_vacs.sort(key=lambda x: (x["team_slot"], x["slot"]))
            prem_vacs.sort(key=lambda x: (x["team_slot"], x["slot"]))

            rng = random.Random()
            # Deterministic preview: prefer configured seed if present; else stable seed derived from buffers length
            seed = None
            if cfg.get("random", {}).get("seed_mode") == "fixed":
                seed = int(cfg.get("random", {}).get("seed", 0))
            else:
                seed = int(len(p1) + 31 * len(p2))
            rng.seed(seed)

            # Spread mode controls *destination selection only* (retirements/regens unchanged)
            spread_mode = getattr(self, "regen_spread_mode_var", tk.StringVar(value="round_robin")).get().strip() or "round_robin"
            rng_assign = random.Random(seed + 1337)

            # Prepare vacancy allocators per league bucket
            if spread_mode == "shuffled":
                rng_assign.shuffle(div1_vacs)
                rng_assign.shuffle(prem_vacs)

            def _pop_clustered(vlist):
                return vlist.pop(0) if vlist else None

            # Round-robin allocator: cycle teams, pop one vacancy each pass
            def _make_round_robin(vlist):
                from collections import deque, defaultdict
                by_team = defaultdict(deque)
                team_order = []
                for v in vlist:
                    t = v.get("team_slot")
                    if t not in by_team:
                        team_order.append(t)
                    by_team[t].append(v)
                rng_assign.shuffle(team_order)
                teams = deque(team_order)

                def take(preferred=None):
                    if preferred is not None:
                        t = preferred.get("team_slot")
                        q = by_team.get(t)
                        removed = False
                        if q:
                            # remove matching vacancy (if still available)
                            key = (preferred.get("team_slot"), preferred.get("slot"), preferred.get("file"))
                            for _ in range(len(q)):
                                vv = q.popleft()
                                if (vv.get("team_slot"), vv.get("slot"), vv.get("file")) == key:
                                    removed = True
                                    break
                                q.append(vv)
                            if not q:
                                try:
                                    teams.remove(t)
                                except ValueError:
                                    pass
                        if removed:
                            return preferred
                        # Preferred vacancy already consumed; fall through to next available.


                    if not teams:
                        return None
                    for _ in range(len(teams)):
                        t = teams[0]
                        q = by_team.get(t)
                        if q and len(q) > 0:
                            vv = q.popleft()
                            teams.rotate(-1)
                            if not q:
                                try:
                                    teams.remove(t)
                                except ValueError:
                                    pass
                            return vv
                        else:
                            teams.popleft()
                    return None

                return take

            rr_take_div1 = _make_round_robin(div1_vacs) if spread_mode == "round_robin" else None
            rr_take_prem = _make_round_robin(prem_vacs) if spread_mode == "round_robin" else None

            # --- Build SPS percentile distribution (global) ---
            sps_map = {}
            all_sps = []
            for r0 in self.regen_index:
                if r0.get("is_vacant"):
                    continue
                try:
                    rec0 = r0.get("rec")
                    if rec0 is None:
                        continue
                    sps0, part0 = self._regen_calc_sps(r0, rec0, cfg)
                    key0 = (r0.get("file"), r0.get("rec_off"))
                    sps_map[key0] = {"sps": float(sps0), "part": part0}
                    all_sps.append(float(sps0))
                except Exception:
                    continue
            all_sps_sorted = sorted(all_sps)

            retirees = []
            regens = []

            start_age = int(r_cfg["start_age"])
            forced_age = int(r_cfg["forced_age"])

            # --- GK safety: protect last goalkeeper from retirement ---
            # Build a per-team remaining GK count from the current staging roster (before retirements).
            gk_remaining = {}
            try:
                for _r0 in self.regen_index:
                    if _r0.get("is_vacant"):
                        continue
                    ts = int(_r0.get("team_slot", -1))
                    if ts < 0:
                        continue
                    try:
                        _rec0 = _r0.get("rec")
                        if _rec0 is None:
                            # regen_index rows don't carry rec bytes; re-read from staging using file/offset
                            f = int(_r0.get("file", 0))
                            off = int(_r0.get("rec_off", 0))
                            buf = p1 if f == 1 else p2
                            _rec0 = bytes(buf[off:off+REC_SIZE])
                        _role0 = self._regen_role_bucket(int(_rec0[0x1C]))
                    except Exception:
                        _role0 = None
                    if _role0 == "GK":
                        gk_remaining[ts] = gk_remaining.get(ts, 0) + 1
            except Exception:
                gk_remaining = {}
            gk_protected = 0

            # --- Evaluate retirements ---
            for (r, rec, role, sps, part_class, apps, subs, goals, mom, pens, q) in q_rows:
                # compute age after aging (+1) before retirement check
                try:
                    age0 = int(AGE_BASE - int(rec[0x1E]))
                except Exception:
                    age0 = int(r.get("age", 0))
                age1 = age0 + 1

                if age1 < start_age:
                    continue

                # Base probability
                if age1 >= forced_age:
                    base_p = 1.0
                else:
                    base_p = float(r_cfg["base_p"].get(age1, 0.0))

                # Negatives (ignore hidden penalty 0x35 per user request)
                b31 = int(rec[0x31])
                inj = b31 & 0x0F           # 0..15
                beh = (b31 >> 4) & 0x0F    # 0..15
                wild = int(rec[0x34]) & 0xFF  # 0..255
                inj_n = inj / 15.0
                beh_n = beh / 15.0
                wild_n = wild / 255.0

                neg_w = r_cfg["neg_weights"]
                neg_factor = (neg_w["inj"] * inj_n) + (neg_w["beh"] * beh_n) + (neg_w["wild"] * wild_n)
                p = base_p * (1.0 + float(r_cfg["neg_strength"]) * neg_factor)

                # Performance protection
                if r_cfg.get("perf_protect", True):
                    if sps >= top_thr and top_thr > 0:
                        p *= float(r_cfg["perf_top_mult"])
                    elif sps <= bot_thr and bot_thr > 0:
                        p *= float(r_cfg["perf_bot_mult"])

                p = max(0.0, min(1.0, p))
                roll = rng.random()
                will_retire = (roll < p)

                red, yellow = get_packed_pair(rec[0x21])
                di = int(yellow) + 3 * int(red)

                if will_retire:
                    # GK protection: never allow a team to drop to 0 goalkeepers after retirements.
                    try:
                        ts0 = int(r.get("team_slot", -1))
                    except Exception:
                        ts0 = -1
                    if role == "GK" and ts0 >= 0 and gk_remaining.get(ts0, 0) <= 1:
                        # veto this retirement; keep last GK
                        gk_protected += 1
                        will_retire = False
                    else:
                        if role == "GK" and ts0 >= 0:
                            gk_remaining[ts0] = max(0, gk_remaining.get(ts0, 0) - 1)

                if will_retire:
                    retirees.append({
                        "row": r, "rec": rec, "role": role, "tier": tier_for_q(q),
                        "age0": age0, "age1": age1, "apps": apps, "subs": subs,
                        "goals": goals, "mom": mom, "pens": pens,
                        "di": di,
                        "di_band": self._regen_di_band(di),
                        "part": part_class,
                        "sps": float(sps),
                        "sps_pct": float(self._regen_percentile_rank(all_sps_sorted, float(sps))),
                        "base_p": float(base_p),
                        "p": float(p),
                        "roll": float(roll)
                    })


            # --- Patch: Treat retiree slots as effective vacancies for this preview run ---
            # Planning must account for slots that will become vacant during Apply (retirements are applied first).
            try:
                initial_vac_count = int(len(div1_vacs) + len(prem_vacs))
            except Exception:
                initial_vac_count = 0

            # Add retiree source slots into vacancy pools (if not already vacant).
            try:
                def _vac_key(_vv: dict):
                    try:
                        _ts = int(_vv.get("team_slot", -1))
                    except Exception:
                        _ts = -1
                    # Vacancies in this tool use phys_slot; some legacy paths used 'slot'
                    try:
                        _ps = int(_vv.get("phys_slot", _vv.get("slot", -1)))
                    except Exception:
                        _ps = -1
                    return (_ts, _ps)

                _vac_keys = set()
                for _v in (div1_vacs + prem_vacs):
                    _vac_keys.add(_vac_key(_v))

                for _ret in retirees:
                    _src = _ret.get("row") or {}
                    _k = _vac_key(_src)
                    if _k in _vac_keys:
                        continue

                    # Clone source row as a 'will be vacant' target slot for planning.
                    _vr = dict(_src)
                    _vr["is_vacant"] = True
                    _vr["will_be_vacant"] = True
                    # Ensure phys_slot is present for consistent dedupe/offset math
                    if "phys_slot" not in _vr and "slot" in _vr:
                        _vr["phys_slot"] = _vr.get("slot")

                    _tid, _fk, _rs = self._resolve_team_context_from_slot(int(_vr.get("team_slot", -1)))
                    if _fk == "team2":
                        div1_vacs.append(_vr)
                    elif _fk == "team1":
                        prem_vacs.append(_vr)
                    _vac_keys.add(_k)

                # Final dedupe pass: prevent the same physical slot being available twice
                def _dedupe(_lst):
                    out = []
                    seen = set()
                    for _vv in _lst:
                        k = _vac_key(_vv)
                        if k in seen:
                            continue
                        seen.add(k)
                        out.append(_vv)
                    return out

                div1_vacs = _dedupe(div1_vacs)
                prem_vacs = _dedupe(prem_vacs)
            except Exception:
                pass

            # Re-prepare vacancy allocators now that we've expanded pools with retiree slots.
            # (Earlier allocators were built from pre-retirement vacancies.)
            if spread_mode == "shuffled":
                rng_assign.shuffle(div1_vacs)
                rng_assign.shuffle(prem_vacs)

            if spread_mode == "round_robin":
                div1_take = _make_round_robin(div1_vacs)
                prem_take = _make_round_robin(prem_vacs)
            else:
                # clustered/shuffled: lists are already ordered, take from front
                def div1_take(preferred=None):
                    if preferred is not None:
                        for i, v in enumerate(div1_vacs):
                            if int(v.get("team_slot", -1)) == int(preferred):
                                return div1_vacs.pop(i)
                    return div1_vacs.pop(0) if div1_vacs else None

                def prem_take(preferred=None):
                    if preferred is not None:
                        for i, v in enumerate(prem_vacs):
                            if int(v.get("team_slot", -1)) == int(preferred):
                                return prem_vacs.pop(i)
                    return prem_vacs.pop(0) if prem_vacs else None

            # Hard guard: total new players requested must fit into effective vacancies for this run.
            try:
                wk_cfg = (cfg.get("wonderkids") or {})
                wk_n_guard = int(wk_cfg.get("per_season", 0) or 0)
            except Exception:
                wk_n_guard = 0

            effective_vacancies = initial_vac_count + int(len(retirees))
            requested_total = int(len(retirees)) + int(wk_n_guard)
            if requested_total > effective_vacancies:
                messagebox.showerror(
                    "Player Regeneration",
                    f"Not enough slots for this preview.\n"
                    f"Requested: {requested_total} (Regens {len(retirees)} + Wonderkids {wk_n_guard})\n"
                    f"Available: {initial_vac_count} current vacancies + {len(retirees)} retirements = {effective_vacancies}"
                )
                return
                        # Step 1 (Wonderkids): cap wonderkids to remaining capacity after regens.
            # By definition here, regens_count == len(retirees) (1:1 retiree replacement).
            # Wonderkids can only occupy existing vacancies (not retiree slots), so the maximum
            # is effective_vacancies - regens_count, which equals initial_vac_count.
            wk_n_effective = max(0, min(int(wk_n_guard), int(effective_vacancies) - int(len(retirees))))

            if wk_n_effective < int(wk_n_guard):
                try:
                    self.regen_diag.setdefault('wonderkids', {})
                    self.regen_diag['wonderkids']['requested'] = int(wk_n_guard)
                    self.regen_diag['wonderkids']['capped_to'] = int(wk_n_effective)
                    self.regen_diag['wonderkids']['cap_reason'] = 'capacity_after_regens'
                except Exception:
                    pass

# --- Build regen assignments ---
            for idx_ret, ret in enumerate(retirees, start=1):
                if idx_ret % 10 == 1:
                    try:
                        if hasattr(self, 'regen_db_status_var'):
                            self.regen_db_status_var.set(f"Generating preview... {idx_ret}/{len(retirees)}")
                    except Exception:
                        pass
                    try:
                        self.root.update_idletasks()
                    except Exception:
                        pass
                src = ret["row"]
                src_team = src["team_name"]
                src_slot = src["slot"]
                src_name = src["name"]
                role = ret["role"]
                tier = ret["tier"]

                # Patch 7: Optional Kaggle-driven identity per regen (used for name/age/club preference)
                season_year = int(getattr(self, 'kaggle_season_year_var', tk.IntVar(value=1993)).get())
                pref_mode = str(cfg.get('assignment', {}).get('kaggle_club_preference', 'off')).lower()

                kaggle_pick = None
                preferred_tgt = None
                kaggle_pref_team_slot = None

                def _consume_team_vacancy(team_slot: int):
                    """Consume one physical vacancy for a given team_slot, respecting spread allocators."""
                    nonlocal div1_vacs, prem_vacs
                    if team_slot is None:
                        return None
                    team_slot = int(team_slot)

                    def _consume_from(lst):
                        for j, v in enumerate(list(lst)):
                            if int(v.get("team_slot", -1)) == team_slot:
                                picked = lst.pop(j)
                                return picked
                        return None

                    if spread_mode == "round_robin":
                        picked = _consume_from(div1_vacs) or _consume_from(prem_vacs)
                        # keep RR cycling behaviour consistent
                        if div1_vacs:
                            div1_vacs.append(div1_vacs.pop(0))
                        if prem_vacs:
                            prem_vacs.append(prem_vacs.pop(0))
                        return picked

                    # clustered/shuffled: lists are already ordered appropriately; take the first matching vacancy
                    return _consume_from(div1_vacs) or _consume_from(prem_vacs)

                if pref_mode == "all":
                    # Full Realism mode:
                    #   - Always attempt to source a Kaggle player
                    #   - Only place into a vacancy of THIS retiree's TM parent club (no cross-team fallback)
                    #   - If no vacancy for the club: skip this regen (try another Kaggle player for a different retiree)
                    #   - If the club has no Kaggle coverage: skip and report (unless ALL fallback is explicitly enabled)
                    try:
                        team_slot_for_all = int(src.get("team_slot", -1))
                    except Exception:
                        team_slot_for_all = -1
                    if team_slot_for_all < 0:
                        team_slot_for_all = self._regen_team_slot_from_club_name(src_team)  # fallback via team name
                        if team_slot_for_all is None:
                            team_slot_for_all = -1
                        else:
                            team_slot_for_all = int(team_slot_for_all)

                    # Peek vacancy existence without consuming it (do not "lose" slots on skips)
                    def _peek_team_vacancy_exists(team_slot: int) -> bool:
                        try:
                            ts = int(team_slot)
                        except Exception:
                            return False
                        for v in div1_vacs:
                            if int(v.get("team_slot", -1)) == ts:
                                return True
                        for v in prem_vacs:
                            if int(v.get("team_slot", -1)) == ts:
                                return True
                        return False

                    def _consume_first_team_vacancy(team_slot: int):
                        # Consume the first matching vacancy in the current spread ordering.
                        try:
                            ts = int(team_slot)
                        except Exception:
                            return None
                        for j, v in enumerate(list(div1_vacs)):
                            if int(v.get("team_slot", -1)) == ts:
                                return div1_vacs.pop(j)
                        for j, v in enumerate(list(prem_vacs)):
                            if int(v.get("team_slot", -1)) == ts:
                                return prem_vacs.pop(j)
                        return None

                    if team_slot_for_all < 0 or (not _peek_team_vacancy_exists(team_slot_for_all)):
                        # No vacancy to place into for this team in this preview plan.
                        try:
                            diag = getattr(self, "_regen_diag", None)
                            if isinstance(diag, dict):
                                diag["kaggle_all_skipped_no_vacancy"] = int(diag.get("kaggle_all_skipped_no_vacancy", 0)) + 1
                        except Exception:
                            pass
                        continue

                    # Pick a Kaggle candidate for this team slot (walk years upward if needed)
                    kaggle_pick = None
                    tries = 0
                    _skip_this_regen = False
                    while True:
                        tries += 1
                        if tries % 2000 == 0:
                            try:
                                if hasattr(self, 'regen_db_status_var'):
                                    self.regen_db_status_var.set(f"Full Realism: searching {src_team}... (tries {tries})")
                                self.root.update_idletasks()
                            except Exception:
                                pass
                        cand = self._regen_kaggle_pick_candidate_anyyear_for_team(rng, role, season_year, team_slot_for_all, max_tries=20000)
                        if not cand:
                            # No Kaggle coverage (or exhausted) for this team slot across available years
                            try:
                                diag = getattr(self, "_regen_diag", None)
                                if isinstance(diag, dict):
                                    diag.setdefault("kaggle_all_missing_coverage", {})
                                    diag["kaggle_all_missing_coverage"][src_team] = int(diag["kaggle_all_missing_coverage"].get(src_team, 0)) + 1
                            except Exception:
                                pass

                            # Optional escape hatch: allow non-Kaggle fallback in ALL mode (default OFF)
                            allow_fb = False
                            try:
                                cfg_a = cfg.get("assignment", {}) if isinstance(cfg, dict) else {}
                                allow_fb = bool(cfg_a.get("kaggle_all_allow_fallback", False))
                            except Exception:
                                allow_fb = False

                            if allow_fb:
                                kaggle_pick = None
                                break  # proceed using non-Kaggle generator path
                            else:
                                # Skip this regen and leave the vacancy unfilled (ALL mode remains Kaggle-pure)
                                # IMPORTANT: do NOT loop forever re-trying the same team/year when coverage is missing.
                                kaggle_pick = None
                                preferred_tgt = None
                                _skip_this_regen = True
                                break

                        # Enforce unique name before accepting
                        nn_c = _regen_norm_name(cand.get("name", ""))
                        if (not nn_c) or (nn_c in self._regen_existing_names) or (nn_c in self._regen_used_new_names):
                            try:
                                diag = getattr(self, "_regen_diag", None)
                                if isinstance(diag, dict):
                                    diag["kaggle_dupes_skipped"] = int(diag.get("kaggle_dupes_skipped", 0)) + 1
                            except Exception:
                                pass
                            if tries >= 20000:
                                raise RuntimeError(f"Full Realism: too many duplicate-name rejects for {src_team}.")
                            continue

                        kaggle_pick = cand
                        kaggle_pref_team_slot = int(team_slot_for_all)
                        try:
                            diag = getattr(self, "_regen_diag", None)
                            if isinstance(diag, dict):
                                diag["kaggle_pref_resolved"] = int(diag.get("kaggle_pref_resolved", 0)) + 1
                        except Exception:
                            pass
                        break

                    # If we skipped due to missing Kaggle coverage (and fallback disabled), move on without consuming a slot.
                    if _skip_this_regen:
                        continue

                    # Only now consume a real vacancy slot for placement (after we have a candidate or allowed fallback)
                    preferred_tgt = _consume_first_team_vacancy(team_slot_for_all)
                    if preferred_tgt is None:
                        # Shouldn't happen because we peeked, but keep safe
                        try:
                            diag = getattr(self, "_regen_diag", None)
                            if isinstance(diag, dict):
                                diag["kaggle_all_skipped_no_vacancy"] = int(diag.get("kaggle_all_skipped_no_vacancy", 0)) + 1
                        except Exception:
                            pass
                        continue
                else:
                    # Legacy Hybrid/Strong behaviour: optional preferred-club targeting, otherwise fallback to league vacancies.: optional preferred-club targeting, otherwise fallback to league vacancies.
                    kaggle_pick = self._regen_kaggle_pick_candidate(rng, role, season_year)

                    # choose vacancy by policy:
                    #   Option B immersion: if Kaggle pick has a mappable club AND that club has a vacancy, prefer it.
                    #   Otherwise fallback to Div1 vacancies, then Prem vacancies, then parent club.
                    preferred_tgt = None
                    if kaggle_pick and pref_mode in ('hybrid','strong') and (pref_mode == 'strong' or (rng_assign.random() < 0.5)):
                        pref_slot = self._regen_team_slot_from_club_name(kaggle_pick.get("club", ""))
                        if pref_slot is not None:
                            try:
                                diag = getattr(self, "_regen_diag", None)
                                if isinstance(diag, dict):
                                    diag["kaggle_pref_resolved"] = int(diag.get("kaggle_pref_resolved", 0)) + 1
                            except Exception:
                                pass
                            preferred_tgt = _consume_team_vacancy(pref_slot)
                            if preferred_tgt is not None:
                                kaggle_pref_team_slot = int(pref_slot)
                # Choose destination vacancy now that preferred_tgt (if any) is known.
                if preferred_tgt is not None:
                    try:
                        diag = getattr(self, "_regen_diag", None)
                        if isinstance(diag, dict):
                            diag["kaggle_pref_applied"] = int(diag.get("kaggle_pref_applied", 0)) + 1
                    except Exception:
                        pass
                    tgt = preferred_tgt
                else:
                    if spread_mode == "round_robin":
                        tgt = rr_take_div1() if div1_vacs else None
                        if tgt is None:
                            tgt = rr_take_prem() if prem_vacs else None
                    else:
                        # clustered or shuffled (lists may already be shuffled)
                        tgt = _pop_clustered(div1_vacs) if div1_vacs else None
                        if tgt is None:
                            tgt = _pop_clustered(prem_vacs) if prem_vacs else None

                    # Ensure destination physical slots are unique within the preview plan.
                    # This prevents 'Destination slot changed since Preview' caused by duplicate planning.
                    if tgt is not None:
                        _k = _dest_key(tgt)
                        if _k is not None and _k in used_dest_slots:
                            # If preferred target duplicates an existing reservation, ignore preference and fall back.
                            if preferred_tgt is not None:
                                preferred_tgt = None
                                tgt = None
                            else:
                                tgt = None

                    _guard = 0
                    while tgt is None and _guard < 200:
                        _guard += 1
                        if spread_mode == "round_robin":
                            _cand = rr_take_div1() if div1_vacs else None
                            if _cand is None:
                                _cand = rr_take_prem() if prem_vacs else None
                        else:
                            _cand = _pop_clustered(div1_vacs) if div1_vacs else None
                            if _cand is None:
                                _cand = _pop_clustered(prem_vacs) if prem_vacs else None
                        if _cand is None:
                            break
                        _k = _dest_key(_cand)
                        if _k is None or _k in used_dest_slots:
                            continue
                        tgt = _cand
                        break

                    if tgt is not None:
                        _k = _dest_key(tgt)
                        if _k is not None:
                            used_dest_slots.add(_k)


                    if tgt is None:
                        tgt = src  # parent fallback


                if kaggle_pick:
                    new_name = kaggle_pick['name']
                else:
                    # Diagnostics: procedural identity used (Kaggle unavailable or exhausted)
                    try:
                        diag = getattr(self, "_regen_diag", None)
                        if isinstance(diag, dict):
                            diag["procedural_used"] = int(diag.get("procedural_used", 0)) + 1
                    except Exception:
                        pass
                    new_name = self._regen_generate_name(rng)
                # Ensure name is unique vs DB and vs other preview picks
                try:
                    nn = _regen_norm_name(new_name)
                    tries = 0
                    while (not nn) or (nn in self._regen_existing_names) or (nn in self._regen_used_new_names):
                        tries += 1
                        if kaggle_pick:
                            # If Kaggle pick collides, discard and pull another candidate for this role/year
                            if pref_mode == 'all' and kaggle_pref_team_slot is not None:
                                kaggle_pick = self._regen_kaggle_pick_candidate_anyyear_for_team(rng, role, season_year, kaggle_pref_team_slot)
                            else:
                                kaggle_pick = self._regen_kaggle_pick_candidate(rng, role, season_year)
                            new_name = (kaggle_pick['name'] if kaggle_pick else self._regen_generate_name(rng))
                        else:
                            new_name = self._regen_generate_name(rng)
                        nn = _regen_norm_name(new_name)

                        if tries >= 200:

                            # Give up on collisions; fall back to a fresh procedural name

                            kaggle_pick = None

                            new_name = self._regen_generate_name(rng)

                            nn = _regen_norm_name(new_name)

                            break

                        self._regen_used_new_names.add(nn)
                except Exception:
                    pass

                # Patch 5: synthesize regen record bytes during Preview (snapshot drives Apply)
                try:
                    regen_rec = self._regen_build_regen_record_synth(ret['rec'], new_name, role, tier, rng, cfg, ret.get('part'))
                except Exception:
                    regen_rec = self._regen_build_regen_record(ret['rec'], new_name, rng)
                # Patch 7: If Kaggle identity was used, optionally apply Kaggle age/position (within the same role bucket)
                if kaggle_pick:

                    try:
                        b = bytearray(regen_rec)
                        amin = int(cfg.get('regen', {}).get('age_min', 16))
                        amax = int(cfg.get('regen', {}).get('age_max', 21))
                        if amin > amax:
                            amin, amax = amax, amin
                        new_age = int(rng.randint(amin, amax))
                        b[0x1E] = max(0, min(255, int(AGE_BASE - new_age)))
                        # reset international caps if configured
                        if bool(cfg.get('regen', {}).get('reset_caps', True)):
                            b[0x1F] = 0
                        regen_rec = bytes(b)
                    except Exception:
                        pass
                else:
                    # Apply configured regen age spread (16â21 default)


                    try:
                        b = bytearray(regen_rec)
                        # ensure international caps reset (if configured)
                        if bool(cfg.get("regen", {}).get("reset_caps", True)):
                            b[0x1F] = 0
                        kag_age = kaggle_pick.get("age")
                        amin = int(cfg.get("regen", {}).get("age_min", 16))
                        amax = int(cfg.get("regen", {}).get("age_max", 21))
                        if amin > amax: amin, amax = amax, amin
                        if isinstance(kag_age, int) and amin <= kag_age <= amax:
                            b[0x1E] = max(0, min(255, int(AGE_BASE - kag_age)))
                        kag_pos = kaggle_pick.get("pos_code")
                        if isinstance(kag_pos, int) and kag_pos in POS_LABELS:
                            if self._regen_role_bucket(kag_pos) == role:
                                b[0x1C] = int(kag_pos)
                        regen_rec = bytes(b)
                    except Exception:
                        pass
                regen_core = self._regen_extract_core_stats(regen_rec)
                regen_key = self._regen_key_stat_summary(role, regen_core, cfg)

                regens.append({
                    "new_team": tgt["team_name"],
                    "new_team_slot": tgt["team_slot"],
                    "new_slot": tgt["slot"],
                    "new_rec_off": tgt["rec_off"],
                    "new_team_base": int(tgt.get("team_base", 0)),
                    "new_phys_slot": int(tgt.get("phys_slot", tgt.get("slot", 0))),
                    "new_file_key": str(tgt.get("file_key") or ""),
                    "new_file": tgt["file"],

                    "new_name": new_name,
                    "kaggle_club": (kaggle_pick.get("club") if kaggle_pick else ""),
                    "kaggle_pos_raw": (kaggle_pick.get("pos_raw") if kaggle_pick else ""),
                    "kaggle_age": (kaggle_pick.get("age") if kaggle_pick else None),
                        "kaggle_source_csv": (kaggle_pick.get("source_csv") if kaggle_pick else ""),
                    "pos_code": int(ret["rec"][0x1C]),
                    "pos": POS_LABELS.get(int(ret["rec"][0x1C]), f"0x{int(ret['rec'][0x1C]):02X}"),
                    "tier": tier,
                    "wk_scope": "",
                    "dest_rep": "",
                    "regen_rec": bytes(regen_rec),
                    "key": regen_key,

                    "src_team": src_team,
                    "src_team_slot": src["team_slot"],
                    "src_slot": src_slot,
                    "src_rec_off": src["rec_off"],
                    "src_file": src["file"],
                    "src_name": src_name,

                    # Keep full row dicts as a stable snapshot for Apply
                    "_tgt_row": tgt,
                    "_src_row": src,
                })

            # --- Extra spawns: Wonderkids (milestone patch 2) ---
            wk_cfg = (cfg.get("wonderkids") or {})
            wk_scope = str(wk_cfg.get("scope", "academy") or "academy").strip().lower()
            wk_rep_scaling = bool(wk_cfg.get("rep_scaling", True))
            if wk_scope not in ("academy", "global"):
                wk_scope = "academy"
            if wk_scope == "global":
                wk_rep_scaling = False

            wk_n = int(locals().get('wk_n_effective', int(wk_cfg.get("per_season", 0) or 0)))
            if wk_n > 0:
                # Use remaining vacancies after normal 1:1 retiree regens.
                # Wonderkids do NOT vacate any existing player; they simply populate additional vacant slots.
                season_year = int(getattr(self, 'kaggle_season_year_var', tk.IntVar(value=1993)).get())
                # Step 2 (Wonderkids): club reputation (TEAM*.DAT @ 0x9B) weighting for destination spread.
                # Read rep once per team_slot (CLUBS order) and weight selection by rep^2.
                _wk_rep_cache = {}
                def _wk_team_rep(team_slot_id: int) -> int:
                    """Return destination club reputation (2..9) for a CLUBS index via the canonical resolver.

                    IMPORTANT:
                    - team_slot_id is the canonical CLUBS index (0..45), *not* a TEAM*.DAT block index.
                    - We must route through _resolve_team_context_from_slot() to get (file_key, roster_slot).
                    - TEAM record size is TEAM_REC_SIZE (0x200) and reputation byte is at +0x9B.
                    """
                    try:
                        team_slot_id = int(team_slot_id)
                        if team_slot_id in _wk_rep_cache:
                            return int(_wk_rep_cache[team_slot_id])

                        # Ensure routing maps are available (DB/save modes)
                        try:
                            if not getattr(self, 'clubs_index_to_teamid', None) or not getattr(self, 'teamid_to_rosterloc', None):
                                self._ensure_clubs_teamid_identity_map()
                                self._rebuild_teamid_to_rosterloc()
                        except Exception:
                            pass

                        _team_id, _fk, _roster_slot = self._resolve_team_context_from_slot(team_slot_id)
                        fk = str(_fk) if _fk is not None else ""

                        # Prefer DB buffers if present; fall back to standalone TEAM buffers; fall back to disk paths.
                        buf = None
                        path = None
                        if fk == "team1":
                            buf = getattr(self, "db_team1_data", None) or getattr(self, "team1_data", None)
                            path = getattr(self, "db_team1_path", None) or getattr(self, "team1_path", None)
                        elif fk == "team2":
                            buf = getattr(self, "db_team2_data", None) or getattr(self, "team2_data", None)
                            path = getattr(self, "db_team2_path", None) or getattr(self, "team2_path", None)
                        else:
                            # Resolver failed; treat as unknown
                            buf = None
                            path = None

                        if buf is None and path:
                            try:
                                raw = Path(path).read_bytes()
                                if len(raw) % TEAM_REC_SIZE == 0:
                                    buf = bytearray(raw)
                                    # Cache into db_team* if that's the slot we used
                                    if fk == "team1" and getattr(self, "db_team1_data", None) is None:
                                        self.db_team1_data = buf
                                    if fk == "team2" and getattr(self, "db_team2_data", None) is None:
                                        self.db_team2_data = buf
                            except Exception:
                                buf = None

                        if not buf:
                            rep = 2
                        else:
                            base = int(_roster_slot) * TEAM_REC_SIZE
                            if base < 0 or (base + 0x9B) >= len(buf):
                                rep = 2
                            else:
                                rep = int(buf[base + 0x9B])

                        if rep < 2:
                            rep = 2
                        if rep > 9:
                            rep = 9

                        _wk_rep_cache[team_slot_id] = rep
                        return rep
                    except Exception:
                        return 2

                def _wk_take_weighted(vacs_list):
                    """Pick a vacancy from vacs_list by choosing a team_slot weighted by rep^2, then consume one slot."""
                    if not vacs_list:
                        return None
                    # group vacancies by team_slot
                    groups = {}
                    for v in vacs_list:
                        ts = int(v.get("team_slot", -1))
                        if ts < 0:
                            continue
                        groups.setdefault(ts, []).append(v)
                    if not groups:
                        return vacs_list.pop(0)
                    team_slots = list(groups.keys())
                    weights = []
                    for ts in team_slots:
                        rep = _wk_team_rep(ts)
                        weights.append(float((rep * rep) if wk_rep_scaling else 1.0))
                    # weighted pick
                    try:
                        import random as _r
                        pick_ts = _r.choices(team_slots, weights=weights, k=1)[0]
                    except Exception:
                        pick_ts = team_slots[0]
                    # consume first vacancy matching pick_ts
                    for j, v in enumerate(vacs_list):
                        if int(v.get("team_slot", -1)) == int(pick_ts):
                            return vacs_list.pop(j)
                    # fallback
                    return vacs_list.pop(0)
                for _wki in range(wk_n):
                                        # Pick destination vacancy later (after we know Kaggle club for preference logic)
                    tgt = None



                    # Try to pull a 16â18 identity from Kaggle (any role bucket). Fall back to procedural.
                    kaggle_pick = None
                    if getattr(self, "kaggle_use_var", None) and self.kaggle_use_var.get():
                        pool = self._regen_kaggle_load_season(season_year) or []
                        # Diagnostics: pool size
                        try:
                            diag = getattr(self, "_regen_diag", None)
                            if isinstance(diag, dict):
                                diag["kaggle_pool_size"] = max(int(diag.get("kaggle_pool_size", 0)), len(pool))
                        except Exception:
                            pass
                        # init used-tracker consistent with normal picks
                        if not hasattr(self, "_kaggle_used"):
                            self._kaggle_used = {}
                        used = self._kaggle_used.setdefault(season_year, set())
                        cands = [p for p in pool if p.get("kaggle_id") not in used and isinstance(p.get("age"), int) and 16 <= int(p.get("age")) <= 18 and (lambda _nn: _nn and _nn not in getattr(self, "_regen_existing_names", set()) and _nn not in getattr(self, "_regen_used_new_names", set()))(re.sub(r"[^A-Z0-9 ]+", "", re.sub(r"\s+", " ", str((p.get("name") or "")).strip().upper())))]
                        if cands:
                            kaggle_pick = rng.choice(cands)
                            used.add(kaggle_pick.get("kaggle_id"))
                            # Diagnostics: Realism picks used
                            try:
                                diag = getattr(self, "_regen_diag", None)
                                if isinstance(diag, dict):
                                    diag["kaggle_picks_used"] = int(diag.get("kaggle_picks_used", 0)) + 1
                            except Exception:
                                pass

                                        # Choose destination vacancy.
                    # If Realism modeerence is enabled (hybrid/strong) and we can map the Kaggle club to a TM club,
                    # we will try to place the wonderkid into that club first (if it has a vacancy). Otherwise we fall back
                    # to the normal policy: Div1 vacancies, then Prem vacancies.
                    preferred_tgt = None
                    pref_mode = str(cfg.get('assignment', {}).get('kaggle_club_preference', 'off')).lower()
                    if kaggle_pick and pref_mode in ('hybrid','strong') and (pref_mode == 'strong' or (rng_assign.random() < 0.5)):
                        pref_slot = self._regen_team_slot_from_club_name(kaggle_pick.get('club', '') or '')
                        if pref_slot is not None:
                            try:
                                diag = getattr(self, "_regen_diag", None)
                                if isinstance(diag, dict):
                                    diag["kaggle_pref_resolved"] = int(diag.get("kaggle_pref_resolved", 0)) + 1
                            except Exception:
                                pass
                            if spread_mode == "round_robin":
                                for v in div1_vacs:
                                    if v.get("team_slot") == pref_slot:
                                        preferred_tgt = v
                                        break
                                if preferred_tgt is None:
                                    for v in prem_vacs:
                                        if v.get("team_slot") == pref_slot:
                                            preferred_tgt = v
                                            break
                                if preferred_tgt is not None:
                                    try:
                                        diag = getattr(self, "_regen_diag", None)
                                        if isinstance(diag, dict):
                                            diag["kaggle_pref_vacancy_hit"] = int(diag.get("kaggle_pref_vacancy_hit", 0)) + 1
                                    except Exception:
                                        pass
                                    if preferred_tgt in div1_vacs and rr_take_div1 is not None:
                                        taken = rr_take_div1(preferred_tgt)
                                        # Only accept preferred vacancy if it was actually consumed from the RR allocator.
                                        preferred_tgt = preferred_tgt if taken is preferred_tgt else None
                                elif preferred_tgt in prem_vacs and rr_take_prem is not None:
                                        taken = rr_take_prem(preferred_tgt)
                                        preferred_tgt = preferred_tgt if taken is preferred_tgt else None
                            else:
                                for i, v in enumerate(div1_vacs):
                                    if v.get("team_slot") == pref_slot:
                                        preferred_tgt = div1_vacs.pop(i)
                                        break
                                if preferred_tgt is None:
                                    for i, v in enumerate(prem_vacs):
                                        if v.get("team_slot") == pref_slot:
                                            preferred_tgt = prem_vacs.pop(i)
                                            break
                    if preferred_tgt is not None:
                        try:
                            diag = getattr(self, "_regen_diag", None)
                            if isinstance(diag, dict):
                                diag["kaggle_pref_applied"] = int(diag.get("kaggle_pref_applied", 0)) + 1
                        except Exception:
                            pass
                        tgt = preferred_tgt
                    else:
                        if spread_mode == "round_robin":
                            tgt = rr_take_div1() if div1_vacs else None
                            if tgt is None:
                                tgt = rr_take_prem() if prem_vacs else None
                        else:
                            # Clustered / Shuffled: choose destination club weighted by reputation (rep^2)
                            tgt = _wk_take_weighted(div1_vacs) if div1_vacs else None
                            if tgt is None:
                                tgt = _wk_take_weighted(prem_vacs) if prem_vacs else None
                    if tgt is None:
                        break  # no vacancies left anywhere
                    
# Determine role/position
                    if kaggle_pick and isinstance(kaggle_pick.get("pos_code"), int) and kaggle_pick["pos_code"] in POS_LABELS:
                        pos_code = int(kaggle_pick["pos_code"])
                        role = self._regen_role_bucket(pos_code)
                    else:
                        # Weighted random roles: GK rarer
                        role = rng.choices(["GK", "DEF", "MID", "FWD"], weights=[1, 3, 4, 3], k=1)[0]
                        # Pick a representative TM94 position code for the role
                        if role == "GK":
                            pos_code = 0x00
                        elif role == "DEF":
                            pos_code = 0x01
                        elif role == "MID":
                            pos_code = 0x04
                        else:
                            pos_code = 0x06

                    # Force top tier for wonderkids (generational talents)
                    tier = "A"
                    if kaggle_pick:
                        new_name = kaggle_pick.get("name")
                    else:
                        try:
                            diag = getattr(self, "_regen_diag", None)
                            if isinstance(diag, dict):
                                diag["procedural_used"] = int(diag.get("procedural_used", 0)) + 1
                        except Exception:
                            pass
                        new_name = self._regen_generate_name(rng)
                    # Ensure name is unique vs DB and vs other preview picks
                    try:
                        nn = _regen_norm_name(new_name)
                        tries = 0
                        while (not nn) or (nn in self._regen_existing_names) or (nn in self._regen_used_new_names):
                            tries += 1
                            if kaggle_pick:
                                # Discard colliding Kaggle identity and try again
                                pool = self._regen_kaggle_load_season(season_year) or []
                                if not hasattr(self, "_kaggle_used"):
                                    self._kaggle_used = {}
                                used = self._kaggle_used.setdefault(season_year, set())
                                cands = [p for p in pool if p.get("kaggle_id") not in used and isinstance(p.get("age"), int) and 16 <= int(p.get("age")) <= 18]
                                # filter duplicates by name
                                cands = [p for p in cands if (lambda _nn2: _nn2 and _nn2 not in self._regen_existing_names and _nn2 not in self._regen_used_new_names)(_regen_norm_name(p.get("name") or ""))]
                                if cands:
                                    kaggle_pick = rng.choice(cands)
                                    used.add(kaggle_pick.get("kaggle_id"))
                                    new_name = kaggle_pick.get("name") or new_name
                                else:
                                    kaggle_pick = None
                                    new_name = self._regen_generate_name(rng)
                            else:
                                new_name = self._regen_generate_name(rng)
                            nn = _regen_norm_name(new_name)

                            if tries >= 200:

                                # Give up on collisions; fall back to a fresh procedural name

                                kaggle_pick = None

                                new_name = self._regen_generate_name(rng)

                                nn = _regen_norm_name(new_name)

                                break

                            self._regen_used_new_names.add(nn)
                    except Exception:
                        pass

                    # Build regen record (seeded). Use retiree template as a neutral base if possible, else blank from target.
                    # Prefer target record bytes as a template because it's guaranteed the right file/record size.
                    data_tgt = p1 if tgt["file"] == 1 else p2
                    tgt_rec = bytes(data_tgt[tgt["rec_off"]:tgt["rec_off"] + REC_SIZE])
                    try:
                        regen_rec = self._regen_build_regen_record_synth(tgt_rec, new_name, role, tier, rng, cfg, "bench")
                    except Exception:
                        regen_rec = self._regen_build_regen_record(tgt_rec, new_name, rng)

                    # Apply age 16â18 (bounded by configured regen age range, if narrower)
                    try:
                        b = bytearray(regen_rec)
                        amin = int(cfg.get("regen", {}).get("age_min", 16))
                        amax = int(cfg.get("regen", {}).get("age_max", 21))
                        if amin > amax:
                            amin, amax = amax, amin
                        lo = max(16, amin)
                        hi = min(18, amax)
                        if lo > hi:
                            lo, hi = 16, 18
                        new_age = int(rng.randint(lo, hi))
                        b[0x1E] = max(0, min(255, int(AGE_BASE - new_age)))
                        # enforce chosen position code if valid
                        b[0x1C] = int(pos_code) & 0xFF
                        # reset international caps if configured
                        if bool(cfg.get("regen", {}).get("reset_caps", True)):
                            b[0x1F] = 0
                        regen_rec = bytes(b)
                    except Exception:
                        pass
                    # Step 3A: destination rep visibility + optional rep scaling for wonderkids
                    dest_rep_val = ""
                    try:
                        dest_rep_val = int(_wk_team_rep(int(tgt.get("team_slot", -1))))
                    except Exception:
                        dest_rep_val = ""
                    if wk_rep_scaling:
                        # Quality scaling by club reputation (TEAM rep 2..9 => factor 0.90..1.10)
                        try:
                            rep = int(dest_rep_val) if dest_rep_val != "" else int(_wk_team_rep(int(tgt.get("team_slot", -1))))
                            t_rep = (float(rep) - 2.0) / 7.0
                            factor = 0.90 + (t_rep * 0.20)
                            bb = bytearray(regen_rec)
                            core_stats = self._regen_extract_core_stats(bytes(bb))
                            for k, v in list(core_stats.items()):
                                if k == "Freshness":
                                    continue  # don't scale freshness
                                nv = int(round(float(v) * factor))
                                core_stats[k] = max(0, min(15, nv))
                            # Write scaled stats back into the packed record
                            self._regen_write_core_stats_into_rec(bb, core_stats)
                            regen_rec = bytes(bb)
                        except Exception:
                            pass


                    regen_core = self._regen_extract_core_stats(regen_rec)
                    regen_key = self._regen_key_stat_summary(role, regen_core, cfg)

                    regens.append({
                        "new_team": tgt["team_name"],
                        "new_team_slot": tgt["team_slot"],
                        "new_slot": tgt["slot"],
                        "new_rec_off": tgt["rec_off"],
                        "new_file": tgt["file"],

                        "new_name": new_name,
                        "kaggle_club": (kaggle_pick.get("club") if kaggle_pick else ""),
                        "kaggle_pos_raw": (kaggle_pick.get("pos_raw") if kaggle_pick else ""),
                        "kaggle_age": (kaggle_pick.get("age") if kaggle_pick else None),
                        "kaggle_source_csv": (kaggle_pick.get("source_csv") if kaggle_pick else ""),
                        "pos_code": int(pos_code),
                        "pos": POS_LABELS.get(int(pos_code), f"0x{int(pos_code):02X}"),
                        "tier": tier,
                        "wk_scope": wk_scope,
                        "dest_rep": dest_rep_val,
                        "regen_rec": bytes(regen_rec),
                        "key": regen_key,

                        # No retiree source for wonderkids
                        "src_team": "",
                        "src_team_slot": None,
                        "src_slot": None,
                        "src_rec_off": None,
                        "src_file": None,
                        "src_name": "(WONDERKID)",

                        "_tgt_row": tgt,
                        "_src_row": None,
                        "_is_wonderkid": True,
                    })


            # FIX24: store a pure preview plan snapshot for later Apply (no writes in preview)
            self.regen_plan = {
                'retirees': retirees,
                'regens': regens,
                'meta': {
                    'seed': seed,
                    'retirement_cfg': r_cfg,
                }
            }

            # --- Populate preview UI ---
            # Clear preview UI trees ONLY once we have a valid plan, so the previous preview remains visible
            # while generating. Preserve scroll position to stop the preview "jumping" between refreshes.
            _tv_views: dict[str, tuple[float, float]] = {}
            for tv_name in ("regen_ret_tree", "regen_new_tree", "regen_assign_tree"):
                tv = getattr(self, tv_name, None)
                if tv is None:
                    continue
                try:
                    y0 = (tv.yview() or (0.0, 1.0))[0]
                except Exception:
                    y0 = 0.0
                try:
                    x0 = (tv.xview() or (0.0, 1.0))[0]
                except Exception:
                    x0 = 0.0
                _tv_views[tv_name] = (float(y0), float(x0))
                try:
                    for iid in tv.get_children():
                        tv.delete(iid)
                except Exception:
                    pass

            ret_tv = getattr(self, "regen_ret_tree", None)
            new_tv = getattr(self, "regen_new_tree", None)

            for i, ret in enumerate(retirees):
                rr = ret["row"]
                if ret_tv is not None:
                    ret_tv.insert(
                        "", "end", iid=f"ret{i}",
                        values=(
                            rr["team_name"], rr["slot"], rr["name"],
                            ret["age0"], ret["age1"], POS_LABELS.get(int(ret["rec"][0x1C]), ""),
                            ret["apps"], ret["subs"], ret["goals"], ret["mom"], ret["pens"],
                            ret["di"], ret.get("di_band",""),
                            f"{ret.get('sps_pct',0.0):.0f}", ret.get("part",""),
                            f"{ret.get('base_p',0.0):.2f}", f"{ret.get('p',0.0):.2f}", f"{ret.get('roll',0.0):.2f}",
                            "RETIRE"
                        )
                    )

            for i, rg in enumerate(regens):
                if new_tv is not None:
                    new_tv.insert(
                        "", "end", iid=f"new{i}",
                        values=(i+1, rg["new_team"], rg["new_slot"], rg["new_name"], rg["pos"], rg["tier"], rg.get("wk_scope",""), rg.get("dest_rep",""), rg.get("key",""),
                                rg["src_team"], rg["src_slot"], rg["src_name"], rg.get("kaggle_source_csv",""))
                    )

            # Restore preserved scroll positions (best-effort)
            for tv_name, (y0, x0) in _tv_views.items():
                tv = getattr(self, tv_name, None)
                if tv is None:
                    continue
                try:
                    tv.yview_moveto(y0)
                except Exception:
                    pass
                try:
                    tv.xview_moveto(x0)
                except Exception:
                    pass

            # Summary text
            vac_total = sum(1 for r in self.regen_index if r.get("is_vacant"))
            # Vacancy diagnostics (use routed file field, not legacy slot ranges)
            div1_vac = [r for r in self.regen_index if r.get("is_vacant") and int(r.get("file", 0)) == 2]
            prem_vac = [r for r in self.regen_index if r.get("is_vacant") and int(r.get("file", 0)) == 1]
            div1_total = len(div1_vac)
            prem_total = len(prem_vac)
            div1_teams = len({r.get("team_name","") for r in div1_vac})
            prem_teams = len({r.get("team_name","") for r in prem_vac})

            self.regen_preview_summary_var.set(
                f"Preview seed: {seed} | Retirements: {len(retirees)} | Regens: {len(regens)} | "
                f"Vacancies: {vac_total} (Div1 {div1_total} across {div1_teams} teams, Prem {prem_total} across {prem_teams} teams)\n"
                f"Preview only. Click Apply to write these changes to staging buffers (Save Commit writes disk)."
            )

            # Diagnostics panel
            diag = getattr(self, "_regen_diag", {}) or {}
            kaggle_on = bool(getattr(self, "kaggle_use_var", None) and self.kaggle_use_var.get())
            kaggle_pool = int(diag.get("kaggle_pool_size", 0) or 0)
            kaggle_used = int(diag.get("kaggle_picks_used", 0) or 0)
            kaggle_dupes = int(diag.get("kaggle_dupes_skipped", 0) or 0)
            proc_used = int(diag.get("procedural_used", 0) or 0)

            diag_lines = [
                f"Realism: {'ON' if kaggle_on else 'OFF'} | Season: {int(getattr(self, 'kaggle_season_year_var', tk.IntVar(value=1993)).get()) if kaggle_on else '-'}",
                f"Realism pool size: {kaggle_pool} | Realism picks used: {kaggle_used} | Realism dupes skipped: {kaggle_dupes}",
                f"Realism mode: resolved {int(diag.get('kaggle_pref_resolved', 0))} | vacancy hits {int(diag.get('kaggle_pref_vacancy_hit', 0))} | applied {int(diag.get('kaggle_pref_applied', 0))}",
                f"Procedural fallbacks used: {proc_used}",
                f"Vacancies: Div1 {div1_total} across {div1_teams} teams | Prem {prem_total} across {prem_teams} teams",
                f"Assignments: total {len(regens)} (includes wonderkids if enabled)",
            ]

            # Full Realism diagnostics: missing coverage / skipped
            try:
                if str(cfg.get('assignment', {}).get('kaggle_club_preference', 'off')).lower() == 'all':
                    mc = diag.get('kaggle_all_missing_coverage', {}) if isinstance(diag, dict) else {}
                    if isinstance(mc, dict) and mc:
                        miss_total = sum(int(v or 0) for v in mc.values())
                        top = ", ".join([f"{k}: {int(v)}" for k, v in sorted(mc.items(), key=lambda kv: int(kv[1]), reverse=True)[:6]])
                        diag_lines.append(f"Full Realism missing coverage: {miss_total} ({top})")
                    skipped_nv = int(diag.get('kaggle_all_skipped_no_vacancy', 0) or 0) if isinstance(diag, dict) else 0
                    if skipped_nv:
                        diag_lines.append(f"Full Realism skipped (no vacancy): {skipped_nv}")
            except Exception:
                pass
            if hasattr(self, "regen_diag_var"):
                self.regen_diag_var.set("\n".join(diag_lines))

            # Assignments-by-team table
            tv = getattr(self, "regen_assign_tree", None)
            if tv is not None:
                # Already cleared above (once the plan is valid). Keep scroll stable.
                counts = {}
                for g in regens:
                    tname = g.get("new_team") or ""
                    counts[tname] = counts.get(tname, 0) + 1
                items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
                for tname, cnt in items:
                    tv.insert("", "end", values=(tname, cnt))

            # Restore prior scroll position (prevents the preview panes from jumping on refresh).
            try:
                for tv_name, (y0, x0) in (_tv_views or {}).items():
                    _tv = getattr(self, tv_name, None)
                    if _tv is None:
                        continue
                    try:
                        _tv.yview_moveto(float(y0))
                    except Exception:
                        pass
                    try:
                        _tv.xview_moveto(float(x0))
                    except Exception:
                        pass
            except Exception:
                pass

            # Store preview in-memory for next milestone (Apply)
            self.regen_preview = {
                "seed": seed,
                "retirees": retirees,
                "regens": regens
            }
            # Enable Apply now that we have a snapshot plan
            try:
                if getattr(self, "regen_apply_btn", None) is not None:
                    self.regen_apply_btn.config(state="normal")
                    if getattr(self, "regen_revert_btn", None) is not None:
                        self.regen_revert_btn.config(state="normal")
            except Exception:
                pass


            # Enable Apply button in next milestone only; keep disabled for now.
            # Enable Apply button in next milestone only; keep disabled for now.
            try:
                if str(cfg.get('assignment', {}).get('kaggle_club_preference', 'off')).lower() == 'all':
                    diag = getattr(self, "_regen_diag", {}) or {}
                    mc = diag.get('kaggle_all_missing_coverage', {}) if isinstance(diag, dict) else {}
                    miss_parts = []
                    if isinstance(mc, dict) and mc:
                        for k, v in sorted(mc.items(), key=lambda kv: int(kv[1]), reverse=True):
                            if int(v) > 0:
                                miss_parts.append(f"{k}: {int(v)}")
                    miss_txt = (", ".join(miss_parts[:6]) + ("..." if len(miss_parts) > 6 else "")) if miss_parts else ""
                    # "requested" is the number we attempted to fill (retirements + wonderkids requested)
                    try:
                        wk_req = int(cfg.get('wonderkids', {}).get('per_season', 0) or 0)
                    except Exception:
                        wk_req = 0
                    requested = int(len(retirees) + max(0, wk_req))
                    filled = int(len(regens))
                    left = max(0, requested - filled)
                    if miss_txt:
                        messagebox.showinfo("Player Regeneration", f"Preview generated. Filled {filled}/{requested} requested slots; {left} left unfilled ({miss_txt}).\n\nReview Retirements/Regens/Diagnostics tabs below.")
                    else:
                        messagebox.showinfo("Player Regeneration", f"Preview generated. Filled {filled}/{requested} requested slots; {left} left unfilled.\n\nReview Retirements/Regens/Diagnostics tabs below.")
                else:
                    messagebox.showinfo("Player Regeneration", "Preview generated. Review Retirements/Regens tabs below.")
            except Exception:
                messagebox.showinfo("Player Regeneration", "Preview generated. Review Retirements/Regens tabs below.")

        except Exception as e:
            messagebox.showerror("Player Regeneration", f"Preview generation failed:\n{e}")


    def _regen_revert(self):
        """
        Revert regen staging back to on-disk base state and clear preview surfaces.
        - Reload PLAYER1/PLAYER2 buffers from their DB paths
        - Clear preview trees + diagnostics
        - Clear regen_plan and disable Apply/Revert
        - Clear staging dirty flag
        """
        try:
            self._regen_reset_staging_to_disk(
                clear_preview=True,
                disable_buttons=True,
                status_msg="Reverted regen staging to disk state. Generate Preview to continue."
            )


        except Exception as e:
            messagebox.showerror("Player Regeneration", f"Revert failed: {e}")


    def _regen_apply(self):
        """
        APPLY the preview snapshot (regen_plan) to staging buffers only (no disk writes).
        Authoritative: destination assignment uses *physical* team_base + phys_slot*0x40 only.
        """
        try:
            if not getattr(self, "db_mode", False):
                messagebox.showwarning("Player Regeneration", "Not in DB mode. Load a DB first.")
                return

            plan = getattr(self, "regen_plan", None) or getattr(self, "regen_preview", None)
            if not plan or not isinstance(plan, dict):
                messagebox.showinfo("Player Regeneration", "No preview plan found. Generate Preview first.")
                return

            p1 = getattr(self, "db_player1_data", None)
            p2 = getattr(self, "db_player2_data", None)
            if p1 is None or p2 is None:
                messagebox.showwarning("Player Regeneration", "PLAYER1/PLAYER2 buffers are not loaded.")
                return

            regens = list(plan.get("regens") or [])
            if not regens:
                messagebox.showinfo("Player Regeneration", "Preview produced no regen actions.")
                return

            touched_files = set()

            def _age_plus_one(buf: bytearray) -> bool:
                changed = False
                nrecs = len(buf) // REC_SIZE
                for r in range(nrecs):
                    off = r * REC_SIZE
                    rec = buf[off:off + REC_SIZE]
                    # Vacant detection consistent with index build
                    try:
                        fn = get_ascii(rec, 0x0C, 6).strip()
                        sn = get_ascii(rec, 0x00, 12).strip()
                        pos = rec[0x1C]
                        st = rec[0x1D]
                        is_blank = (fn == "" and sn == "")
                        is_vac = (pos == 0x07) or (st == 0x0C) or is_blank
                    except Exception:
                        is_vac = True
                    if is_vac:
                        continue
                    try:
                        enc = int(buf[off + 0x1E])
                        # age += 1 => (AGE_BASE - age) decreases by 1
                        if enc > 0:
                            buf[off + 0x1E] = max(0, enc - 1)
                            changed = True
                    except Exception:
                        continue
                return changed

            try:
                if _age_plus_one(p1):
                    touched_files.add(1)
                if _age_plus_one(p2):
                    touched_files.add(2)
            except Exception:
                # Aging is non-critical; regen will still apply even if aging fails unexpectedly.
                pass


            # Patch 4: Aging evolution deltas (bands + role key-stat bias + DI limiter + negatives evolution)
            # Applies immediately after age+1, before retirements/regens are written.
            seed = int(plan.get("seed") or 0)
            cfg = getattr(self, "regen_config", {})
            key_attrs_by_role = ((cfg.get("role_profiles") or {}).get("key_attrs") or {})

            def _di_and_band(rec_bytes: bytes):
                try:
                    red, yellow = get_packed_pair(rec_bytes[0x21])
                except Exception:
                    red, yellow = (0, 0)
                di = int(yellow) + 3 * int(red)
                if di <= 2:
                    band = "Good"
                elif di <= 5:
                    band = "Avg"
                elif di <= 8:
                    band = "Poor"
                else:
                    band = "V.Poor"
                return di, band

            # Season Progression Model config (from Advanced UI)
            spm_enabled = True
            try:
                spm_enabled = bool(getattr(self, 'spm_enable_var').get())
            except Exception:
                spm_enabled = True
            try:
                spm_di_limiter = bool(getattr(self, 'spm_di_limiter_var').get())
            except Exception:
                spm_di_limiter = True
            try:
                spm_neg_evolve = bool(getattr(self, 'spm_neg_evolve_var').get())
            except Exception:
                spm_neg_evolve = True

            def _spm_band_vals():
                # returns dict band_key -> (phys, tech, ment)
                def _gv(name, default):
                    try:
                        return int(getattr(self, name).get())
                    except Exception:
                        return int(default)
                return {
                    (31, 34): (_gv('spm_band_31_34_phys', -1), _gv('spm_band_31_34_tech', +1), _gv('spm_band_31_34_ment', +1)),
                    (35, 39): (_gv('spm_band_35_39_phys', -2), _gv('spm_band_35_39_tech', 0), _gv('spm_band_35_39_ment', +1)),
                    (40, 41): (_gv('spm_band_40_41_phys', -2), _gv('spm_band_40_41_tech', -1), _gv('spm_band_40_41_ment', 0)),
                }

            _SPM_BANDS = _spm_band_vals()
            def _band_deltas(age_val: int):
                # Return (physical_steps, technical_steps, mental_steps) for the configured age band.
                for (a0, a1), steps in _SPM_BANDS.items():
                    if a0 <= age_val <= a1:
                        return steps
                return (0, 0, 0)

            # Attribute groups for aging evolution
            PHYS = ["Speed", "Fitness", "Stamina", "Freshness"]
            TECH = ["Passing", "Shooting", "Control", "Heading", "Tackling", "Marking", "Vision"]
            MENT = ["Reliability", "Influence", "Attitude", "Experience"]

            # Max values by stat (TM94 core are 0..15 except Freshness 0..20)
            STAT_MAX = {k: 15 for k in (PHYS + TECH + MENT)}
            STAT_MAX["Freshness"] = 20

            def _clamp_stat(name: str, v: int) -> int:
                lo = 0
                hi = int(STAT_MAX.get(name, 15))
                return int(max(lo, min(hi, v)))

            def _apply_steps(stats: dict, role: str, group: list, steps: int, rnd):
                if steps == 0:
                    return
                keyset = set(key_attrs_by_role.get(role, []))
                direction = 1 if steps > 0 else -1
                for _ in range(abs(int(steps))):
                    # Eligible candidates based on bounds
                    cand = []
                    weights = []
                    for a in group:
                        cur = int(stats.get(a, 0))
                        if direction > 0 and cur >= STAT_MAX.get(a, 15):
                            continue
                        if direction < 0 and cur <= 0:
                            continue
                        cand.append(a)
                        weights.append(2 if a in keyset else 1)
                    if not cand:
                        return
                    chosen = rnd.choices(cand, weights=weights, k=1)[0]
                    stats[chosen] = _clamp_stat(chosen, int(stats.get(chosen, 0)) + direction)

            def _write_core_stats(buf: bytearray, base_off: int, stats: dict):
                # packed pairs
                set_packed_pair(buf, base_off + 0x20, _clamp_stat("Passing", stats.get("Passing", 0)), _clamp_stat("Shooting", stats.get("Shooting", 0)))
                set_packed_pair(buf, base_off + 0x24, _clamp_stat("Stamina", stats.get("Stamina", 0)), _clamp_stat("Heading", stats.get("Heading", 0)))
                set_packed_pair(buf, base_off + 0x26, _clamp_stat("Vision", stats.get("Vision", 0)), _clamp_stat("Tackling", stats.get("Tackling", 0)))
                set_packed_pair(buf, base_off + 0x28, _clamp_stat("Reliability", stats.get("Reliability", 0)), _clamp_stat("Influence", stats.get("Influence", 0)))
                set_packed_pair(buf, base_off + 0x2B, _clamp_stat("Attitude", stats.get("Attitude", 0)), _clamp_stat("Experience", stats.get("Experience", 0)))
                set_packed_pair(buf, base_off + 0x2D, _clamp_stat("Speed", stats.get("Speed", 0)), _clamp_stat("Marking", stats.get("Marking", 0)))
                # control/fitness low nibble
                buf[base_off + 0x22] = (buf[base_off + 0x22] & 0xF0) | (_clamp_stat("Control", stats.get("Control", 0)) & 0x0F)
                buf[base_off + 0x23] = (buf[base_off + 0x23] & 0xF0) | (_clamp_stat("Fitness", stats.get("Fitness", 0)) & 0x0F)
                # freshness
                buf[base_off + 0x2A] = int(_clamp_stat("Freshness", stats.get("Freshness", 0))) & 0xFF

            def _evolve_negatives(buf: bytearray, base_off: int, age_val: int):
                # 0x31 low nibble = prone injury, high nibble = bad behaviour; 0x34 = wild tackling (byte)
                b31 = int(buf[base_off + 0x31]) & 0xFF
                inj = int(b31 & 0x0F)
                bad = int((b31 >> 4) & 0x0F)
                wild = int(buf[base_off + 0x34]) & 0xFF
                # Treat wild in same 0..15 scale for evolution and clamp back to 0..15 (conservative)
                wild = int(max(0, min(15, wild)))

                if 30 <= age_val <= 35:
                    inj = min(15, inj + 1)
                    bad = max(0, bad - 1)
                    wild = max(0, wild - 1)
                elif age_val >= 36:
                    inj = min(15, inj + 2)
                    bad = max(0, bad - 2)
                    wild = max(0, wild - 2)

                buf[base_off + 0x31] = ((bad & 0x0F) << 4) | (inj & 0x0F)
                buf[base_off + 0x34] = wild & 0xFF

            def _aging_evolution(buf: bytearray, file_id: int) -> bool:
                changed = False
                rnd = random.Random(seed + (1009 * int(file_id)))
                nrecs = len(buf) // REC_SIZE
                for r in range(nrecs):
                    off = r * REC_SIZE
                    rec = buf[off:off + REC_SIZE]
                    # vacant detection
                    try:
                        fn = get_ascii(rec, 0x0C, 6).strip()
                        sn = get_ascii(rec, 0x00, 12).strip()
                        pos = rec[0x1C]
                        st = rec[0x1D]
                        is_blank = (fn == "" and sn == "")
                        is_vac = (pos == 0x07) or (st == 0x0C) or is_blank
                    except Exception:
                        is_vac = True
                    if is_vac:
                        continue

                    try:
                        enc = int(buf[off + 0x1E])
                        age_val = int(AGE_BASE - enc)
                    except Exception:
                        continue

                    phys_steps, tech_steps, ment_steps = _band_deltas(age_val)
                    if phys_steps == 0 and tech_steps == 0 and ment_steps == 0:
                        # Still evolve negatives according to age policy
                        spm_neg_evolve and _evolve_negatives(buf, off, age_val)
                        changed = True
                        continue

                    # Role and DI
                    try:
                        pos_code = int(buf[off + 0x1C]) & 0xFF
                    except Exception:
                        pos_code = 0
                    role = self._regen_role_bucket(pos_code)
                    di, di_band = _di_and_band(bytes(rec))

                    # Discipline option 1: poor/very poor reduces mental gains by 1 (never negative)
                    if spm_di_limiter and ment_steps > 0 and di_band in ("Poor", "V.Poor"):
                        ment_steps = max(0, int(ment_steps) - 1)

                    stats = self._regen_extract_core_stats(bytes(rec))

                    _apply_steps(stats, role, PHYS, phys_steps, rnd)
                    _apply_steps(stats, role, TECH, tech_steps, rnd)
                    _apply_steps(stats, role, MENT, ment_steps, rnd)

                    _write_core_stats(buf, off, stats)
                    spm_neg_evolve and _evolve_negatives(buf, off, age_val)
                    changed = True
                return changed

            try:
                if _aging_evolution(p1, 1):
                    touched_files.add(1)
                if _aging_evolution(p2, 2):
                    touched_files.add(2)
            except Exception:
                # Evolution is non-critical; regen will still apply even if evolution fails unexpectedly.
                pass


            # PASS 1: vacate all retiree source slots first so retiree-backed target slots
            # are truly vacant before we validate/write regen destinations.
            for _rg in regens:
                if not isinstance(_rg, dict):
                    continue
                if _rg.get("_is_wonderkid"):
                    continue
                _src_row = _rg.get("_src_row") or {}
                _src_file = int(_src_row.get("file", _rg.get("src_file", 1)) or 1)
                _src_off  = int(_src_row.get("rec_off", _rg.get("src_rec_off", 0)) or 0)
                if _src_off:
                    _src_buf = p1 if _src_file == 1 else p2
                    try:
                        _src_buf[_src_off:_src_off + REC_SIZE] = self._regen_make_vacant_record()
                        touched_files.add(_src_file)
                    except Exception:
                        pass

            for rg in regens:
                if not isinstance(rg, dict):
                    continue

                tgt_row = rg.get("_tgt_row") or {}
                src_row = rg.get("_src_row") or {}

                # Source (retiree) location
                src_file = int(src_row.get("file", rg.get("src_file", 1)) or 1)
                src_off = int(src_row.get("rec_off", rg.get("src_rec_off", 0)) or 0)
                src_buf = p1 if src_file == 1 else p2

                # Destination (authoritative: physical base + phys_slot)
                tgt_file = int(rg.get("new_file", tgt_row.get("file", 1)) or 1)
                tgt_buf = p1 if tgt_file == 1 else p2

                team_base = rg.get("new_team_base")
                if team_base is None:
                    team_base = rg.get("team_base")
                if team_base is None:
                    team_base = tgt_row.get("team_base")

                phys_slot = rg.get("new_phys_slot")
                if phys_slot is None:
                    phys_slot = rg.get("phys_slot")
                if phys_slot is None:
                    phys_slot = tgt_row.get("phys_slot")

                
                if phys_slot is None:
                    raise ValueError("Preview plan missing physical slot (phys_slot). Regenerate Preview.")
                if team_base is not None and phys_slot is not None:
                    tgt_off = int(team_base) + (int(phys_slot) * REC_SIZE)
                else:
                    # Legacy fallback (should not be used once preview stores physical fields)
                    tgt_off = int(rg.get("new_rec_off", tgt_row.get("rec_off", 0)) or 0)

                # Validate vacancy (physical)
                if not is_vacant_record(tgt_buf, tgt_off):
                    raise ValueError(
                        f"Destination slot changed since Preview: {tgt_row.get('team_name','?')} phys {int(phys_slot or 0)+1:02d}.\n"
                        "Regenerate Preview."
                    )

                # Write regen record bytes
                regen_rec = rg.get("regen_rec")
                if not regen_rec:
                    continue
                tgt_buf[tgt_off:tgt_off + REC_SIZE] = bytes(regen_rec[:REC_SIZE])
                touched_files.add(tgt_file)

                # Vacate source slot unless this is a wonderkid extra spawn
                if not rg.get("_is_wonderkid"):
                    if src_off and ((src_file != tgt_file) or (src_off != tgt_off)):
                        vac = self._regen_make_vacant_record()
                        src_buf[src_off:src_off + REC_SIZE] = vac
                        touched_files.add(src_file)

            # Mark staging dirty
            try:
                self._db_dirty = True
            except Exception:
                pass

            # Refresh regen index view
            try:
                self._regen_refresh_player_index(auto=False)
            except Exception:
                pass

            self.status_var.set(f"Regen Apply staged ({len(regens)} actions). Save Commit to write to disk.")
        except Exception as e:
            try:
                messagebox.showerror("Player Regeneration", str(e))
            except Exception:
                pass


    def _regen_make_vacant_record(self, template_rec: bytes = None) -> bytes:
        """Create a canonical in-save VACANT player record (0x40 bytes).

        We use the same signature the game writes after transfers:
        - ASCII 'VACANT' at 0x00
        - pos = 0x07 at 0x1C
        - role/status = 0x0C at 0x1D
        - freshness = 0x14 at 0x2A (kept for consistency)
        All other bytes are 0x00.
        """
        base = bytearray(b"\x00" * REC_SIZE)
        # 'VACANT' signature
        base[0x00:0x06] = b"VACANT"
        # Position + role/status
        base[0x1C] = 0x07
        base[0x1D] = 0x0C
        # Freshness (observed in-game vacant template)
        if 0x2A < len(base):
            base[0x2A] = 0x14
        return bytes(base)


    def _regen_build_regen_record(self, src_rec: bytes, full_name: str, rng: 'random.Random' = None) -> bytes:
        """
        Minimal regen record synthesis for Patch 1.
        - Copy retiree record to preserve unknown bytes and core attributes
        - Set new name, age=16â21
        - Reset season counters + discipline + suspensions
        """
        rec = bytearray(src_rec)

        # Name split: "First Last" (keep TM94 field sizes)
        parts = (full_name or "").strip().split()
        first = parts[0] if parts else "New"
        last = parts[-1] if len(parts) >= 2 else "Player"

        set_ascii(rec, 0x00, 12, last.upper() if last.isalpha() else last)
        set_ascii(rec, 0x0C, 6, first[:6])

        # Age stored as AGE_BASE - age
        try:
            regen_age = int(rng.randint(16, 21)) if rng is not None else 18
            rec[0x1E] = max(0, min(255, int(AGE_BASE - regen_age)))
        except Exception:
            pass

        # Reset international caps
        try:
            if 0x1F < len(rec):
                rec[0x1F] = 0
        except Exception:
            pass

        # Reset season stats (known offsets)
        for off in (0x18, 0x1A, 0x25, 0x27):
            if 0 <= off < len(rec):
                rec[off] = 0

        # Reset packed penalties / hat tricks byte (nibbles)
        try:
            if 0x2C < len(rec):
                rec[0x2C] = 0
        except Exception:
            pass

        # Reset discipline (packed reds/yellows)
        try:
            if 0x21 < len(rec):
                rec[0x21] = 0
        except Exception:
            pass

        # Reset suspension weeks (known)
        try:
            if 0x3D < len(rec):
                rec[0x3D] = 0
        except Exception:
            pass

        # Ensure not vacant
        try:
            if 0x1D < len(rec) and rec[0x1D] == 0x0C:
                # set to something sane based on position code (0x1C)
                pos = int(rec[0x1C])
                rec[0x1D] = pos if pos in (0x01,0x02,0x03,0x04,0x05,0x06) else 0x09
            if 0x1C < len(rec) and rec[0x1C] == 0x07:
                rec[0x1C] = 0x04  # MID fallback
        except Exception:
            pass


        return bytes(rec)

    def _regen_build_regen_record_synth(self, src_rec: bytes, full_name: str, role: str, tier: str,
                                        rng: random.Random, cfg: dict, part_class: str = None) -> bytes:
        """
        Patch 5: Regen stat synthesis.
        Strategy:
        - Start from retiree record to preserve unknown bytes.
        - Overwrite: name, age=16â21, season counters, discipline/suspension counters.
        - Overwrite: core stats using tier baseline + small variance + role key boosts.
        """
        rec = bytearray(src_rec)

        # --- Name split: "First Last" (keep TM94 field sizes) ---
        parts = (full_name or "").strip().split()
        first = parts[0] if parts else "New"
        last = " ".join(parts[1:]) if len(parts) > 1 else "Player"
        # TM uses 12-byte surname and 6-byte forename fields
        set_ascii(rec, 0x00, 12, (last[:12]).upper())
        set_ascii(rec, 0x0C, 6, first[:6])

        # --- Age stored as AGE_BASE - age ---
        try:
            regen_age = int(rng.randint(16, 21))
            rec[0x1E] = max(0, min(255, int(AGE_BASE - regen_age)))
        except Exception:
            pass

        # Reset international caps
        if 0x1F < len(rec):
            rec[0x1F] = 0

        # --- Reset season counters / discipline / suspensions ---
        for off in (0x18, 0x1A, 0x25, 0x27):  # apps, goals, MoM, subs
            if 0 <= off < len(rec):
                rec[off] = 0
        if 0x2C < len(rec):
            rec[0x2C] = 0  # packed hat tricks / pens
        if 0x21 < len(rec):
            rec[0x21] = 0  # packed reds/yellows
        if 0x3D < len(rec):
            rec[0x3D] = 0  # weeks suspended

        # Ensure not vacant
        try:
            if 0x1D < len(rec) and rec[0x1D] == 0x0C:
                pos = int(rec[0x1C])
                rec[0x1D] = pos if pos in (0x01, 0x02, 0x03, 0x04, 0x05, 0x06) else 0x09
            if 0x1C < len(rec) and rec[0x1C] == 0x07:
                rec[0x1C] = 0x04  # MID fallback
        except Exception:
            pass

        # --- Tier baselines (0..15) ---
        tier = (tier or "C").upper()
        base_mean = {"A": 12, "B": 10, "C": 8, "D": 6}.get(tier, 8)
        support_mean = max(3, base_mean - 2)

        # variance: base 1.0, with optional bench-gem bonus (+0.5)
        var = 1.0
        try:
            if (part_class or "").lower() == "bench" and cfg.get("regen", {}).get("bench_gem_bonus", True):
                var = 1.5
        except Exception:
            pass

        # Core stat keys we can write back safely
        core_keys = [
            "Speed", "Control", "Tackling", "Passing", "Heading", "Shooting", "Marking", "Vision",
            "Experience", "Stamina", "Fitness", "Freshness", "Influence", "Attitude", "Reliability"
        ]
        core_set = {"Speed", "Control", "Tackling", "Passing", "Heading", "Shooting", "Marking", "Vision"}

        # Build baseline stats
        stats = {}
        for k in core_keys:
            mean = base_mean if k in core_set else support_mean
            # Freshness has wider cap; keep reasonable
            jitter = int(round(rng.uniform(-var, var)))
            v = int(mean + jitter)
            if k == "Freshness":
                v = max(0, min(20, v + 4))  # keep regens fairly fresh
            else:
                cap = int((cfg.get('stat_model', {}).get('tier_caps', {}) or {}).get(tier, 15))
                cap = max(0, min(15, cap))
                v = max(0, min(cap, v))
            stats[k] = v

        # Soft cap for this tier (0..15)
        cap_tier = int((cfg.get('stat_model', {}).get('tier_caps', {}) or {}).get(tier, 15))
        cap_tier = max(0, min(15, cap_tier))

        # Role key boosts
        key_attrs = (cfg.get("role_profiles", {}).get("key_attrs", {}) or {}).get(role, [])
        for k in key_attrs:
            if k in stats:
                if k == "Freshness":
                    stats[k] = min(20, stats[k] + 1)
                else:
                    stats[k] = min(cap_tier, stats[k] + 1)

        # Write stats into record (preserving unrelated bits)
        self._regen_write_core_stats_into_rec(rec, stats)

        return bytes(rec)

    def _regen_write_core_stats_into_rec(self, rec: bytearray, stats: dict) -> None:
        """Write core stats back into the packed TM94 player record."""
        def clamp(v, lo, hi):
            try:
                v = int(v)
            except Exception:
                v = lo
            return max(lo, min(hi, v))

        # 0x20: Passing (hi) / Shooting (lo)
        p = clamp(stats.get("Passing", 0), 0, 15)
        sh = clamp(stats.get("Shooting", 0), 0, 15)
        rec[0x20] = ((p & 0x0F) << 4) | (sh & 0x0F)

        # 0x22: Control in low nibble
        c = clamp(stats.get("Control", 0), 0, 15)
        rec[0x22] = (rec[0x22] & 0xF0) | (c & 0x0F)

        # 0x23: Fitness in low nibble
        f = clamp(stats.get("Fitness", 0), 0, 15)
        rec[0x23] = (rec[0x23] & 0xF0) | (f & 0x0F)

        # 0x24: Stamina (hi) / Heading (lo)
        st = clamp(stats.get("Stamina", 0), 0, 15)
        hd = clamp(stats.get("Heading", 0), 0, 15)
        rec[0x24] = ((st & 0x0F) << 4) | (hd & 0x0F)

        # 0x26: Vision (hi) / Tackling (lo)
        vi = clamp(stats.get("Vision", 0), 0, 15)
        ta = clamp(stats.get("Tackling", 0), 0, 15)
        rec[0x26] = ((vi & 0x0F) << 4) | (ta & 0x0F)

        # 0x28: Reliability (hi) / Influence (lo)
        re = clamp(stats.get("Reliability", 0), 0, 15)
        inf = clamp(stats.get("Influence", 0), 0, 15)
        rec[0x28] = ((re & 0x0F) << 4) | (inf & 0x0F)

        # 0x2B: Attitude (hi) / Experience (lo)
        at = clamp(stats.get("Attitude", 0), 0, 15)
        ex = clamp(stats.get("Experience", 0), 0, 15)
        rec[0x2B] = ((at & 0x0F) << 4) | (ex & 0x0F)

        # 0x2D: Speed (hi) / Marking (lo)
        sp = clamp(stats.get("Speed", 0), 0, 15)
        mk = clamp(stats.get("Marking", 0), 0, 15)
        rec[0x2D] = ((sp & 0x0F) << 4) | (mk & 0x0F)

        # 0x2A: Freshness (byte, 0..20 used)
        fr = clamp(stats.get("Freshness", 0), 0, 20)
        rec[0x2A] = fr & 0xFF



    def open_map_file(self):
        p = filedialog.askopenfilename(
            title="Open .MAP / .CHR file",
            filetypes=[("TM image files", "*.MAP;*.map;*.CHR;*.chr;*.DAT;*.dat"), ("All files", "*.*")]
        )
        if not p:
            return
        self.map_path = Path(p)
        self.map_bytes = self.map_path.read_bytes()
        # Keep a pristine copy for "Before" preview.
        self.map_bytes_original = bytes(self.map_bytes)
        n = len(self.map_bytes)

        self.map_info.set(f"Loaded: {self.map_path.name} ({n} bytes)")

        guesses = self._guess_map_sizes(n)
        vals = [f"skip={sk}  {w}x{h}  (pixels={w*h})" for (sk, w, h) in guesses]
        self.map_guess_combo["values"] = vals
        if vals:
            self.map_guess_combo.current(0)
            self.map_guess_var.set(vals[0])

        if self.map_auto_apply.get() and guesses:
            sk, w, h = guesses[0]
            self.map_skip.set(str(sk))
            self.map_w.set(str(w))
            self.map_h.set(str(h))
            self.map_stride.set("0")
            self.render_map_preview()
            self.render_map_before_preview()

        self._update_tileset_limits()


    def save_map_as(self):
        """Save the currently loaded .MAP/.CHR bytes to disk."""
        from tkinter import filedialog
        if not getattr(self, "map_bytes", None):
            messagebox.showinfo("Nothing to save", "No image file is loaded.")
            return
        suggested = "output.map"
        if getattr(self, "map_path", None):
            suggested = self.map_path.name
        p = filedialog.asksaveasfilename(
            title="Save image file as",
            initialfile=suggested,
            defaultextension=".map",
            filetypes=[("TM image files", "*.MAP;*.map;*.CHR;*.chr;*.DAT;*.dat"), ("All files", "*.*")]
        )
        if not p:
            return
        try:
            Path(p).write_bytes(bytes(self.map_bytes))
            messagebox.showinfo("Saved", f"Saved {len(self.map_bytes)} bytes to:\n{p}")
        except Exception as e:
            messagebox.showerror("Save failed", str(e))

    def _update_tileset_limits(self):
        """Recompute tileset count and update spinbox bounds."""
        if not hasattr(self, "map_tile_spin"):
            return
        if not self.map_bytes:
            self.map_tiles_info.set("Tileset: off")
            try:
                self.map_tile_spin.config(from_=0, to=0)
            except Exception:
                pass
            return

        try:
            base_skip = int(self.map_skip.get() or 0)
        except Exception:
            base_skip = 0

        try:
            tw = int(self.map_tile_w.get() or 0)
            th = int(self.map_tile_h.get() or 0)
        except Exception:
            tw = th = 0

        if not self.map_tileset_mode.get():
            self.map_tiles_info.set("Tileset: off")
            try:
                self.map_tile_spin.config(from_=0, to=0)
            except Exception:
                pass
            return

        if tw <= 0 or th <= 0:
            self.map_tiles_info.set("Tileset: invalid tile size")
            try:
                self.map_tile_spin.config(from_=0, to=0)
            except Exception:
                pass
            return

        tile_bytes = tw * th
        usable = max(0, len(self.map_bytes) - max(0, base_skip))
        total = usable // tile_bytes if tile_bytes else 0
        total = max(0, total)

        try:
            self.map_tile_spin.config(from_=0, to=max(0, total - 1))
        except Exception:
            pass

        # Clamp current tile index
        try:
            idx = int(self.map_tile_index.get() or 0)
        except Exception:
            idx = 0
        if total <= 0:
            idx = 0
        else:
            idx = max(0, min(idx, total - 1))
        self.map_tile_index.set(str(idx))

        self.map_tiles_info.set(f"Tileset: {total} tiles (tile={tw}x{th}, bytes/tile={tile_bytes}, base skip={base_skip})")

    def _step_tile(self, delta: int):
        try:
            idx = int(self.map_tile_index.get() or 0)
        except Exception:
            idx = 0
        try:
            maxv = int(self.map_tile_spin.cget("to"))
        except Exception:
            maxv = idx
        idx = max(0, min(idx + delta, maxv))
        self.map_tile_index.set(str(idx))
        self.render_map_preview()


    def load_map_palette(self):
        p = filedialog.askopenfilename(
            title="Load palette (.pal / .gpl / .json)",
            filetypes=[("Palette files", "*.pal;*.gpl;*.json"), ("All files", "*.*")]
        )
        if not p:
            return
        self.map_palette = self._load_palette_any(Path(p))
        if self.map_palette_vga6.get():
            self.map_palette = self._palette_quantize_vga6(self.map_palette)
        self.map_info.set((self.map_info.get() or "") + f"\nPalette: {Path(p).name}")
        if self.map_bytes:
            self.render_map_preview()


    def load_flag_palette(self):
        """Load an approximate 256-colour palette for team flags (auto-detected from local files).

        This looks for team_flags_palette_256.(pal|gpl|json) next to the editor script first,
        then falls back to the normal palette picker.
        """
        try:
            here = Path(__file__).resolve().parent
        except Exception:
            here = Path.cwd()

        candidates = [
            here / "team_flags_palette_256.pal",
            here / "team_flags_palette_256.gpl",
            here / "team_flags_palette_256.json",
        ]
        for c in candidates:
            if c.exists():
                try:
                    self.map_palette = self._load_palette_any(c)
                    if self.map_palette_vga6.get():
                        self.map_palette = self._palette_quantize_vga6(self.map_palette)
                    self.map_info.set((self.map_info.get() or "") + f"\nPalette: {c.name}")
                    if self.map_bytes:
                        self.render_map_preview()
                    return
                except Exception as e:
                    messagebox.showerror("Palette", f"Failed to load {c.name}: {e}")
                    return

        # fallback
        self.load_map_palette()

    def apply_map_preset(self, kind):
        """Convenience presets for common .map layouts."""
        kind = (kind or "").strip().lower()
        self.map_preset_kind = kind

        if kind == "flags32":
            self.map_w.set("32"); self.map_h.set("32")
            self.map_stride.set("0")
            self.map_tileset_mode.set(True)
            self.map_tile_w.set("32"); self.map_tile_h.set("32")
            self.map_record_stride.set("")
            self.map_record_header.set("")
            self.map_tile_index.set("0")

        elif kind == "flags48":
            self.map_w.set("48"); self.map_h.set("48")
            self.map_stride.set("0")
            self.map_tileset_mode.set(True)
            self.map_tile_w.set("48"); self.map_tile_h.set("48")
            self.map_record_stride.set("")
            self.map_record_header.set("")
            self.map_tile_index.set("0")

        elif kind == "tiles16":
            self.map_w.set("16"); self.map_h.set("16")
            self.map_stride.set("0")
            self.map_tileset_mode.set(True)
            self.map_tile_w.set("16"); self.map_tile_h.set("16")
            self.map_record_stride.set("")
            self.map_record_header.set("")
            self.map_tile_index.set("0")

        elif kind == "bitmap":
            self.map_tileset_mode.set(False)
            self.map_w.set("96"); self.map_h.set("115")
            self.map_stride.set("0")
            self.map_tile_index.set("0")

        elif kind == "crests78x64":
            # ICONS.CHR / Crests: treat as sequential 78Ã64 tiles for preview.
            # (Each crest is 78*64 = 4992 bytes of indexed pixels. Some ICONS.CHR builds
            #  include per-record headers/trailers; those are ignored here by using
            #  sequential tiles + manual tile index stepping.)
            self.map_tileset_mode.set(True)
            self.map_w.set("78"); self.map_h.set("64")
            self.map_skip.set("0")
            self.map_stride.set("0")
            self.map_tile_w.set("78"); self.map_tile_h.set("64")
            # ICONS.CHR crest records are 0x141A (5146) bytes with a 4-byte header before 4992 pixel bytes.
            self.map_record_stride.set("5146")
            self.map_record_header.set("4")
            self.map_tile_index.set("0")

            # Defaults when entering Crests mode
            # 1) Turn on crest palette override by default
            try:
                self.crest_palette_on.set(True)
            except Exception:
                pass

            # 2) Ensure tileset mode is ON and refresh its derived UI state
            try:
                self.map_tileset_mode.set(True)
                self._update_tileset_limits()  # updates 'Tileset: ...' and spinbox bounds
            except Exception:
                pass

            # 3) Auto-load master crest palette when entering Crests mode (if MasterPalette.json is present)
            self._autoload_master_palette_for_crests()

        # Refresh preview if we have data
        if getattr(self, "map_bytes", None):
            self.render_map_preview()
    # --- Crest palette helpers ------------------------------------------------
    def _with_crest_palette(self, base_palette):
        """Return a copy of base_palette with indices 0..63 overridden by self.crest_palette_64."""
        pal = list(base_palette) if base_palette else list(self._palette256())
        # ensure length 256
        if len(pal) < 256:
            pal += [(0, 0, 0)] * (256 - len(pal))
        c64 = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
        if len(c64) < 64:
            c64 += [(0, 0, 0)] * (64 - len(c64))
        pal[:64] = c64[:64]
        return pal

    def apply_crest_preset(self):
        name = (self.crest_palette_name.get() or "Template")
        if name not in CREST_PRESETS_16:
            name = "Template"
        p16 = CREST_PRESETS_16.get(name) or CREST_PRESETS_16["Template"]
        # Apply the preset into indices 0..63 only; keep 16..63 as-is.
        c64 = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
        if len(c64) < 64:
            c64 += [(0, 0, 0)] * (64 - len(c64))
        p16 = list(p16)
        if len(p16) < 16:
            p16 += [(0, 0, 0)] * (16 - len(p16))
        c64[:16] = p16[:16]
        self.crest_palette_64 = c64
        self.render_map_preview()


    def edit_crest_palette(self):
        """Edit the 64-colour crest palette (indices 0..63)."""
        win = tk.Toplevel(self.root)
        win.title("Edit crest palette (0â63)")
        win.transient(self.root)
        win.grab_set()

        cols = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
        if len(cols) < 64:
            cols += [(0, 0, 0)] * (64 - len(cols))

        def rgb_to_hex(c):
            r, g, b = c
            return f"#{r:02x}{g:02x}{b:02x}"

        top = ttk.Frame(win)
        top.pack(fill="x", padx=10, pady=10)

        info = ttk.Label(
            top,
            text=("Index 0 is typically treated as transparent in-game.\n"
                  "You can edit all 64 entries; PNG export/import will use this palette."),
            justify="left"
        )
        info.pack(anchor="w")

        grid = ttk.Frame(win)
        grid.pack(padx=10, pady=(0, 10))

        buttons = []
        for i in range(64):
            btn = tk.Button(
                grid,
                width=4,
                relief="solid",
                borderwidth=1,
                background=rgb_to_hex(cols[i]),
                command=lambda ii=i: pick(ii)
            )
            r = i // 8
            c = i % 8
            btn.grid(row=r, column=c, padx=2, pady=2, sticky="nsew")
            if i == 0:
                btn.configure(text="0")
            buttons.append(btn)

        def refresh():
            for i, btn in enumerate(buttons):
                btn.configure(background=rgb_to_hex(cols[i]))
            self.crest_palette_64 = list(cols)
            if getattr(self, "map_bytes", None):
                self.render_map_preview()

        def pick(i):
            from tkinter import colorchooser
            initial = rgb_to_hex(cols[i])
            c = colorchooser.askcolor(color=initial, parent=win, title=f"Pick colour {i}")
            if c and c[0]:
                r, g, b = [int(max(0, min(255, v))) for v in c[0]]
                cols[i] = (r, g, b)
                refresh()

        btns = ttk.Frame(win)
        btns.pack(fill="x", padx=10, pady=(0, 10))

        def reset_from_preview():
            # Reset from current effective preview palette (first 64 entries).
            pal = self._effective_preview_palette_256()
            base = list(pal[:64]) if pal else list(CREST_TEMPLATE_64)
            if len(base) < 64:
                base += [(0, 0, 0)] * (64 - len(base))
            cols[:] = base[:64]
            refresh()

        ttk.Button(btns, text="Reset from current preview palette", command=reset_from_preview).pack(side="left")
        ttk.Button(btns, text="Close", command=win.destroy).pack(side="right")

        refresh()


    def _autoload_master_palette_for_crests(self):
        """
        Attempt to load MasterPalette.json (64-colour crest palette) automatically when switching
        to Crests 78Ã64 mode. This is non-fatal: if the file isn't found or can't be read,
        we keep the existing crest palette.
        """
        try:
            # Prefer a MasterPalette.json next to the script; fall back to CWD.
            here = Path(__file__).resolve().parent
            candidates = [
                here / "MasterPalette.json",
                here / "masterpalette.json",
                Path.cwd() / "MasterPalette.json",
                Path.cwd() / "masterpalette.json",
            ]
            # Also check next to loaded TEAM*.DAT and ICONS.CHR (common install layout)
            try:
                if getattr(self, "team_path", None):
                    td = Path(self.team_path).resolve().parent
                    candidates += [td / "MasterPalette.json", td / "masterpalette.json"]
                if getattr(self, "icons_path", None):
                    idd = Path(self.icons_path).resolve().parent
                    candidates += [idd / "MasterPalette.json", idd / "masterpalette.json"]
            except Exception:
                pass
            path = next((p for p in candidates if p.exists()), None)
            if not path:
                try:
                    self.status_var.set("MasterPalette.json not found (using current crest palette)")
                except Exception:
                    pass
                return False

            import json as _json
            data = _json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, dict) and "colors" in data:
                data = data["colors"]
            if not isinstance(data, (list, tuple)):
                return False

            cols = []
            for c in data[:64]:
                if (isinstance(c, (list, tuple)) and len(c) >= 3):
                    r, g, b = int(c[0]), int(c[1]), int(c[2])
                    cols.append((max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))))
            if len(cols) < 64:
                cols += [(0, 0, 0)] * (64 - len(cols))

            self.crest_palette_64 = cols[:64]
            try:
                self.status_var.set("Loaded master palette: " + str(path.name))
            except Exception:
                pass

            # Update preview if we're currently in crest mode and have data
            if getattr(self, "map_preset_kind", "") == "crests78x64" and getattr(self, "map_bytes", None):
                try:
                    self.render_map_preview()
                except Exception:
                    pass
            return True
        except Exception:
            return False

    def load_crest_palette(self):
        from tkinter import filedialog
        p = filedialog.askopenfilename(
            title="Load crest palette (JSON or PAL)",
            filetypes=[("Palette files", "*.json *.pal *.gpl"), ("All files", "*.*")]
        )
        if not p:
            return
        try:
            path = Path(p)
            if path.suffix.lower() == ".json":
                import json
                data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                # accept either {"colors":[[r,g,b]...]} or direct list
                if isinstance(data, dict) and "colors" in data:
                    data = data["colors"]
                cols = []
                for row in data:
                    if isinstance(row, (list, tuple)) and len(row) >= 3:
                        cols.append((int(row[0]), int(row[1]), int(row[2])))
                if not cols:
                    raise ValueError("No colours found in JSON.")
                cols = cols[:64]
                if len(cols) < 64:
                    cols += [(0,0,0)] * (64 - len(cols))
                self.crest_palette_64 = cols
                self.crest_palette_name.set("Custom")
            else:
                # basic .pal: 768 bytes (256*3) or text-like; we use first 64 entries if possible
                raw = path.read_bytes()
                cols = []
                if len(raw) >= 64*3:
                    # try binary first
                    for i in range(64):
                        cols.append((raw[i*3], raw[i*3+1], raw[i*3+2]))
                if not cols:
                    raise ValueError("Unsupported palette format (expected binary .pal or JSON).")
                self.crest_palette_64 = cols
                self.crest_palette_name.set("Custom")
        except Exception as e:
            messagebox.showerror("Crest palette", f"Failed to load palette:\n{e}")
            return
        if getattr(self, "map_bytes", None):
            self.render_map_preview()

    def save_crest_palette(self):
        from tkinter import filedialog
        p = filedialog.asksaveasfilename(
            title="Save crest palette",
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("Binary PAL", "*.pal")]
        )
        if not p:
            return
        try:
            path = Path(p)
            cols = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
            if len(cols) < 16:
                cols += [(0,0,0)] * (16 - len(cols))
            if path.suffix.lower() == ".pal":
                # write 64*3 bytes (RGB) binary
                b = bytearray()
                for r,g,bv in cols[:64]:
                    b += bytes([r & 0xFF, g & 0xFF, bv & 0xFF])
                path.write_bytes(bytes(b))
            else:
                import json
                data = {"name": (self.crest_palette_name.get() or "Custom"), "colors": [[r,g,b] for r,g,b in cols[:64]]}
                path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception as e:
            messagebox.showerror("Crest palette", f"Failed to save palette:\n{e}")
            return


    # --- Crest PNG import/export --------------------------------------------

    def extract_crest_palette_from_screenshot(self):
        """Derive a 64-colour crest palette from a user-cropped screenshot region.

        Important: this uses the *currently selected crest tile's indexed pixels* to map screenshot RGBs
        back onto indices 0..63. This avoids 'random' palette ordering from generic quantization.
        """
        from tkinter import filedialog, messagebox
        if not getattr(self, "map_bytes", None):
            messagebox.showinfo("Extract palette", "Open ICONS.CHR (or a crest tileset) first.")
            return
        if getattr(self, "map_preset_kind", "") != "crests78x64":
            messagebox.showinfo("Extract palette", "Select the Crests preset first.")
            return

        try:
            from PIL import Image
        except Exception:
            messagebox.showerror(
                "Pillow required",
                "Screenshot palette extraction requires Pillow.\n\nInstall with:\n  pip install pillow"
            )
            return

        path = filedialog.askopenfilename(
            title="Select screenshot",
            filetypes=[("Images", "*.png *.bmp *.jpg *.jpeg")]
        )
        if not path:
            return

        try:
            img = Image.open(path).convert("RGB")
        except Exception as e:
            messagebox.showerror("Open failed", f"Could not open image:\n{e}")
            return

        crop = self._screenshot_crop_dialog(img)
        if crop is None:
            return

        # --- Get the currently selected crest's indexed pixels (w*h bytes) ---
        try:
            tw = int(self.map_tile_w.get() or 0)
            th = int(self.map_tile_h.get() or 0)
            tidx = int(self.map_tile_index.get() or 0)
            base_skip = int(self.map_skip.get() or 0)
            rec_stride = int(self.map_record_stride.get() or 0)
            rec_header = int(self.map_record_header.get() or 0)
        except Exception:
            messagebox.showerror("Extract palette", "Crest preset parameters are invalid.")
            return

        if tw <= 0 or th <= 0:
            messagebox.showerror("Extract palette", "Tile W/Tile H must be > 0.")
            return
        tile_bytes = tw * th
        if rec_stride <= 0:
            rec_stride = tile_bytes
        if rec_header < 0:
            rec_header = 0

        skip = base_skip + (tidx * rec_stride) + rec_header
        if skip < 0 or (skip + tile_bytes) > len(self.map_bytes):
            messagebox.showerror("Extract palette", "Selected crest tile is out of range in the file.")
            return

        idx_pixels = self.map_bytes[skip:skip + tile_bytes]

        # --- Normalize the crop to exactly w*h so we can map (x,y) -> index ---
        try:
            crop2 = crop.resize((tw, th), resample=Image.NEAREST)
        except Exception:
            crop2 = crop.resize((tw, th))

        rgb = crop2.load()

        # Current 64 palette as fallback for unused indices
        current = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
        if len(current) < 64:
            current += [(0, 0, 0)] * (64 - len(current))

        # Accumulate per-index RGB from the screenshot where that index appears in the crest pixels
        sums = [(0, 0, 0, 0) for _ in range(64)]  # r,g,b,count
        # Iterate once; idx_pixels is row-major tw*th
        for y in range(th):
            row_off = y * tw
            for x in range(tw):
                idx = idx_pixels[row_off + x]
                if idx >= 64:
                    continue
                r, g, b = rgb[x, y]
                sr, sg, sb, c = sums[idx]
                sums[idx] = (sr + int(r), sg + int(g), sb + int(b), c + 1)

        newpal = list(current)
        for i in range(64):
            sr, sg, sb, c = sums[i]
            if c > 0:
                newpal[i] = (sr // c, sg // c, sb // c)

        # Apply
        self.crest_palette_64 = newpal
        self.crest_palette_on.set(True)
        try:
            self._refresh_crest_palette_ui()
        except Exception:
            pass
        try:
            self.render_map_preview()
        except Exception:
            pass

    def _screenshot_crop_dialog(self, pil_image):
        """Manual rectangle crop UI. Returns a PIL Image crop or None."""
        import tkinter as tk
        from tkinter import messagebox
        try:
            from PIL import ImageTk
        except Exception:
            messagebox.showerror(
                "Pillow required",
                "Screenshot palette extraction requires Pillow (ImageTk).\n\n"
                "Install with:\n  pip install pillow"
            )
            return None

        top = tk.Toplevel(self.root)
        top.title("Select crest area")
        top.transient(self.root)
        top.grab_set()

        # Fit image to a reasonable size for selection
        max_w, max_h = 900, 650
        w, h = pil_image.size
        scale = min(max_w / max(w, 1), max_h / max(h, 1), 1.0)
        disp = pil_image
        if scale < 1.0:
            disp = pil_image.resize((int(w * scale), int(h * scale)))

        tk_img = ImageTk.PhotoImage(disp)
        canvas = tk.Canvas(top, width=tk_img.width(), height=tk_img.height(), highlightthickness=0)
        canvas.grid(row=0, column=0, columnspan=3, padx=8, pady=8)
        canvas.create_image(0, 0, image=tk_img, anchor="nw")

        info = tk.Label(top, text="Drag a rectangle around the crest, then click Apply.")
        info.grid(row=1, column=0, columnspan=3, padx=8, pady=(0, 8), sticky="w")

        rect_id = None
        start_xy = [0, 0]
        sel = {"x0": None, "y0": None, "x1": None, "y1": None}

        def on_down(e):
            nonlocal rect_id
            start_xy[0], start_xy[1] = e.x, e.y
            if rect_id is not None:
                canvas.delete(rect_id)
            rect_id = canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="#ff0")
            sel.update(x0=e.x, y0=e.y, x1=e.x, y1=e.y)

        def on_drag(e):
            if rect_id is None:
                return
            canvas.coords(rect_id, start_xy[0], start_xy[1], e.x, e.y)
            sel.update(x1=e.x, y1=e.y)

        canvas.bind("<Button-1>", on_down)
        canvas.bind("<B1-Motion>", on_drag)

        result = {"crop": None}

        def apply():
            if sel["x0"] is None:
                return
            x0, y0, x1, y1 = sel["x0"], sel["y0"], sel["x1"], sel["y1"]
            x0, x1 = sorted((int(x0), int(x1)))
            y0, y1 = sorted((int(y0), int(y1)))
            if x1 - x0 < 2 or y1 - y0 < 2:
                messagebox.showerror("Select area", "Selection too small.")
                return
            # Convert back to original coords
            if scale != 1.0:
                x0 = int(x0 / scale)
                x1 = int(x1 / scale)
                y0 = int(y0 / scale)
                y1 = int(y1 / scale)
            try:
                result["crop"] = pil_image.crop((x0, y0, x1, y1))
            except Exception as e:
                messagebox.showerror("Crop failed", str(e))
                result["crop"] = None
            top.destroy()

        def cancel():
            result["crop"] = None
            top.destroy()

        tk.Button(top, text="Apply", command=apply).grid(row=2, column=1, padx=8, pady=(0, 8))
        tk.Button(top, text="Cancel", command=cancel).grid(row=2, column=2, padx=(0, 8), pady=(0, 8))

        top.wait_window()
        return result["crop"]

    def _current_crest_record_bounds(self):
        """Return (record_start, pixel_start, pixel_len) for the current crest preset.

        Requires the "Crests 78Ã64" preset (ICONS.CHR style records).
        """
        if not getattr(self, "map_bytes", None):
            raise ValueError("No image file loaded.")
        if getattr(self, "map_preset_kind", "") != "crests78x64":
            raise ValueError("Select the 'Crests 78Ã64 (ICONS)' preset first.")

        try:
            idx = int(self.map_tile_index.get() or 0)
            rec_stride = int(self.map_record_stride.get() or 0)
            rec_header = int(self.map_record_header.get() or 0)
            tw = int(self.map_tile_w.get() or 0)
            th = int(self.map_tile_h.get() or 0)
        except Exception:
            raise ValueError("Invalid crest preset configuration.")

        if rec_stride <= 0 or tw <= 0 or th <= 0:
            raise ValueError("Invalid crest preset configuration.")

        rec_start = idx * rec_stride
        pixel_len = tw * th
        pixel_start = rec_start + max(0, rec_header)
        if pixel_start + pixel_len > len(self.map_bytes):
            raise ValueError("Crest index is out of range for this file.")
        return rec_start, pixel_start, pixel_len


    def _effective_preview_palette_256(self):
        """Palette currently used for preview, as List[(r,g,b)] length 256."""
        base = self.map_palette if getattr(self, "map_palette", None) else list(self._palette256())
        if getattr(self, "map_palette_vga6", None) is not None and self.map_palette_vga6.get():
            # If the palette loaded is already VGA6 decoded, this is a no-op; if it's raw DAC values,
            # this matches the preview behaviour.
            base = [tuple(int(max(0, min(255, c))) for c in rgb) for rgb in base]
        if getattr(self, "map_preset_kind", "") == "crests78x64" and self.crest_palette_on.get():
            base = self._with_crest_palette(base)
        # Ensure exactly 256
        if len(base) < 256:
            base = list(base) + [(0, 0, 0)] * (256 - len(base))
        return list(base[:256])


    def export_current_crest_png(self):
        """Export the currently selected crest as a paletted PNG."""
        from tkinter import filedialog
        try:
            _rec_start, pixel_start, pixel_len = self._current_crest_record_bounds()
        except Exception as e:
            messagebox.showerror("Export crest", str(e))
            return

        try:
            tw = int(self.map_tile_w.get() or 0)
            th = int(self.map_tile_h.get() or 0)
            idx = int(self.map_tile_index.get() or 0)
        except Exception:
            messagebox.showerror("Export crest", "Invalid crest size/index.")
            return

        p = filedialog.asksaveasfilename(
            title="Export crest as PNG",
            defaultextension=".png",
            initialfile=f"crest_{idx:02d}_{tw}x{th}.png",
            filetypes=[("PNG", "*.png")],
        )
        if not p:
            return

        try:
            px = bytes(self.map_bytes[pixel_start:pixel_start + pixel_len])
            img = Image.frombytes("P", (tw, th), px)
            pal64 = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
            if len(pal64) < 64:
                pal64 += [(0,0,0)] * (64 - len(pal64))
            # Build a full 256-entry palette where 0..63 are crest colours.
            pal = pal64[:64] + [(0,0,0)] * (256 - 64)
            flat = []
            for r, g, b in pal:
                flat.extend([int(r) & 255, int(g) & 255, int(b) & 255])
            img.putpalette(flat)
            img.save(p, format="PNG")
        except Exception as e:
            messagebox.showerror("Export crest", f"Failed to export PNG:\n{e}")
            return




    def _ai_generate_crest_indices_from_rgb(self, img_rgb):
        """Run the AI import pipeline (background/layout + master-index mapping) on an RGB PIL.Image.

        NOTE: Simplify colours / Clean speckles are *post-import refinement* tools (Panel 3) and are intentionally
        NOT applied during import at this stage of the Teams-tab Crest UI.
        """
        if not PIL_AVAILABLE or Image is None:
            raise RuntimeError("Pillow required (pip install pillow)")

        # Background handling for AI import (edge-connected flood + optional replacement)
        bg_sentinel = (255, 0, 255)  # magenta (unlikely in normal crests)

        # Determine selected background replacement index (None = no replacement)
        # Panel 2 dropdown selects the *replacement* colour for detected background pixels.
        bg_choice = None
        try:
            if getattr(self, "ai_bg_detect_var", None) is not None:
                bg_choice = str(self.ai_bg_detect_var.get())
            elif getattr(self, "ai_bg_colour_var", None) is not None:
                bg_choice = str(self.ai_bg_colour_var.get())
        except Exception:
            bg_choice = None

        bg_index = None
        try:
            if bg_choice is not None:
                sel = str(bg_choice)
                for lab, idx in CREST_BG_OPTIONS:
                    if lab == sel:
                        bg_index = None if idx is None else int(idx)
                        break
        except Exception:
            pass
        try:
            if getattr(self, "ai_bg_colour_var", None) is not None:
                sel = str(self.ai_bg_colour_var.get() or "").strip()
                for name, idx in CREST_BG_OPTIONS:
                    if name == sel:
                        bg_index = None if idx is None else int(idx)
                        break
        except Exception:
            bg_index = None

        # Tolerance for background detection (used for trimming and (if selected) replacement)
            try:
                if hasattr(self, "_ai_bg_tol") and self._ai_bg_tol is not None:
                    tol = int(float(self._ai_bg_tol.get()))
                else:
                    tol = int(self.ai_bg_tol_var.get()) if getattr(self, "ai_bg_tol_var", None) is not None else 30
            except Exception:
                tol = 30
            tol = max(0, min(100, tol))

        # Layout mode (Badge/Shield vs Header/Footer)
        try:
            layout_mode = str(self.ai_layout_var.get() or "").strip() if getattr(self, "ai_layout_var", None) is not None else "Auto"
        except Exception:
            layout_mode = "Auto"
        if not layout_mode:
            layout_mode = "Auto"

        # Post-import refinement tools are deferred (Panel 3).
        do_simplify = False
        n_col = 12
        do_despeckle = False
        despeckle_strength = "Low"

        # --- helpers ---
        def _dist(a, b):
            return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])

        def is_bg(px, bg_rgb):
            # Manhattan distance threshold scaled from tol (0..100)
            thr = int(3 * tol)
            return _dist(px, bg_rgb) <= thr

        def edge_connected_mask(img, bg_rgb):
            w, h = img.size
            px = img.load()
            seen = bytearray(w * h)
            from collections import deque
            q = deque()
            # seed borders
            for x in range(w):
                if is_bg(px[x, 0], bg_rgb):
                    q.append((x, 0)); seen[0 * w + x] = 1
                if h > 1 and is_bg(px[x, h - 1], bg_rgb):
                    q.append((x, h - 1)); seen[(h - 1) * w + x] = 1
            for y in range(h):
                if is_bg(px[0, y], bg_rgb):
                    q.append((0, y)); seen[y * w + 0] = 1
                if w > 1 and is_bg(px[w - 1, y], bg_rgb):
                    q.append((w - 1, y)); seen[y * w + (w - 1)] = 1

            while q:
                x, y = q.popleft()
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        idx = ny * w + nx
                        if not seen[idx] and is_bg(px[nx, ny], bg_rgb):
                            seen[idx] = 1
                            q.append((nx, ny))
            return seen, w, h

        # Sample corner patches to determine likely background colour
        w0, h0 = img_rgb.size
        patch = 6
        px0 = img_rgb.load()
        sample_pts = []
        for y in range(min(patch, h0)):
            for x in range(min(patch, w0)):
                sample_pts.append(px0[x, y])
                sample_pts.append(px0[w0 - 1 - x, y])
                sample_pts.append(px0[x, h0 - 1 - y])
                sample_pts.append(px0[w0 - 1 - x, h0 - 1 - y])
        bg_rgb = Counter(sample_pts).most_common(1)[0][0]

        # 1) Auto-trim edge-connected background margins (safe)
        try:
            seen, w1, h1 = edge_connected_mask(img_rgb, bg_rgb)
            # find bounding box of NON-bg (i.e., not edge-connected)
            minx, miny, maxx, maxy = w1, h1, -1, -1
            for y in range(h1):
                row = y * w1
                for x in range(w1):
                    if not seen[row + x]:
                        if x < minx: minx = x
                        if y < miny: miny = y
                        if x > maxx: maxx = x
                        if y > maxy: maxy = y
            if maxx >= 0 and maxy >= 0:
                # Only crop if it actually reduces size
                if (maxx - minx + 1) < w1 or (maxy - miny + 1) < h1:
                    img_rgb = img_rgb.crop((minx, miny, maxx + 1, maxy + 1))
        except Exception:
            pass

        # 2) If background replacement selected, tag edge-connected bg pixels with sentinel
        if bg_index is not None:
            try:
                w1, h1 = img_rgb.size
                # re-sample bg after crop for stability
                px = img_rgb.load()
                sample_pts = []
                for y in range(min(patch, h1)):
                    for x in range(min(patch, w1)):
                        sample_pts.append(px[x, y])
                        sample_pts.append(px[w1 - 1 - x, y])
                        sample_pts.append(px[x, h1 - 1 - y])
                        sample_pts.append(px[w1 - 1 - x, h1 - 1 - y])
                bg_rgb = Counter(sample_pts).most_common(1)[0][0]

                seen, w1, h1 = edge_connected_mask(img_rgb, bg_rgb)
                img_rgb = img_rgb.copy()
                px2 = img_rgb.load()
                for y in range(h1):
                    row = y * w1
                    for x in range(w1):
                        if seen[row + x]:
                            px2[x, y] = bg_sentinel
            except Exception:
                pass

        # Step 3 (deferred): simplify colours

        tw, th = 78, 64
        w, h = img_rgb.size
        # Resize to fit within target without cropping
        if layout_mode == "Header/Footer":
            scale = (th / h) if h else 1.0
            if int(round(w * scale)) > tw:
                scale = (tw / w) if w else 1.0
        else:
            scale = min(tw / w, th / h) if (w and h) else 1.0
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        img_resized = img_rgb.resize((new_w, new_h), resample=Image.NEAREST)

        # Pad/canvas to 78x64
        # Choose pad colour: if bg override selected use that master colour else use corner
        master = getattr(self, "crest_palette_64", None) or [(0, 0, 0)] * 64
        master = list(master[:64]) + [(0, 0, 0)] * (64 - len(master[:64]))
        if bg_index is not None and 0 <= int(bg_index) < 64:
            pad_rgb = master[int(bg_index)]
        else:
            pad_rgb = img_resized.getpixel((0, 0))

        canvas = Image.new("RGB", (tw, th), pad_rgb)
        x_off = (tw - new_w) // 2
        y_off = (th - new_h) // 2
        canvas.paste(img_resized, (x_off, y_off))

        # Map RGB -> nearest master index (avoid 63 unless exact)
        exact_map = {rgb: i for i, rgb in enumerate(master[:64])}

        def nearest_master_index(rgb):
            if rgb in exact_map:
                return exact_map[rgb]
            # Avoid 63 unless it's the best by a lot (but we generally don't want it)
            best_i, best_d = 0, 10**9
            for i in range(64):
                d = _dist(rgb, master[i])
                if d < best_d:
                    best_d = d
                    best_i = i
            if best_i == 63:
                # choose next best
                best2_i, best2_d = 0, 10**9
                for i in range(63):
                    d = _dist(rgb, master[i])
                    if d < best2_d:
                        best2_d = d
                        best2_i = i
                best_i = best2_i
            return best_i

        px = canvas.load()
        indices = bytearray(tw * th)
        for y in range(th):
            for x in range(tw):
                rgb = px[x, y]
                if rgb == bg_sentinel and bg_index is not None:
                    indices[y * tw + x] = int(bg_index)
                else:
                    indices[y * tw + x] = nearest_master_index(rgb)

        # Step 4 (deferred): despeckle

        return tw, th, bytes(indices)


    def _ai_generate_crest_indices_from_existing_indices(self, crest_px: bytes, *, bg_choice=None, simplify_on=None, simplify_n=None, despeckle_on=None, despeckle_strength=None, tol_override=None):
        """Re-run the AI pipeline options (bg override/simplify/despeckle) on an *existing* 78Ã64 crest.

        This is used when the user presses 'Preview changes' in Crests mode without having imported an AI source image.
        We do NOT auto-fit/crop/resize; geometry stays 78Ã64.
        Returns (tw, th, indices_bytes).
        """
        if not PIL_AVAILABLE or Image is None:
            raise RuntimeError("Pillow required (pip install pillow)")

        tw, th = 78, 64
        if len(crest_px) < tw * th:
            crest_px = crest_px.ljust(tw * th, b"\x00")
        else:
            crest_px = crest_px[: tw * th]

        # Build RGB canvas from current crest indices using current crest palette (0..63).
        pal64 = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
        if len(pal64) < 64:
            pal64 += [(0, 0, 0)] * (64 - len(pal64))
        pal = pal64[:64] + [(0, 0, 0)] * (256 - 64)
        flat = []
        for r, g, b in pal:
            flat.extend([int(r) & 255, int(g) & 255, int(b) & 255])

        imgP = Image.frombytes("P", (tw, th), crest_px)
        imgP.putpalette(flat)
        img_rgb = imgP.convert("RGB")

        # Read options
        # Optional overrides are used by the Teams-tab async Preview Changes worker (avoid Tk var access in threads).
        # Background replacement selection (None = no replacement)
        bg_index = None
        try:
            if bg_choice is not None:
                sel = str(bg_choice)
            elif getattr(self, "ai_bg_colour_var", None) is not None:
                sel = str(self.ai_bg_colour_var.get() or "")
            else:
                sel = ""
            if sel:
                for lab, idx in CREST_BG_OPTIONS:
                    if lab == sel:
                        bg_index = None if idx is None else int(idx)
                        break
        except Exception:
            bg_index = None

        try:
            if tol_override is not None:
                tol = int(tol_override)
            else:
                tol = int(self.ai_bg_tol_var.get()) if getattr(self, "ai_bg_tol_var", None) is not None else 30
        except Exception:
            tol = 30
        tol = max(0, min(100, tol))

        try:
            if simplify_on is not None:
                do_simplify = bool(simplify_on)
            else:
                do_simplify = bool(self.ai_simplify_colours_var.get()) if getattr(self, "ai_simplify_colours_var", None) is not None else False
        except Exception:
            do_simplify = False
        try:
            if simplify_n is not None:
                n_col = int(simplify_n)
            else:
                n_col = int(self.ai_simplify_n_var.get()) if getattr(self, "ai_simplify_n_var", None) is not None else 12
        except Exception:
            n_col = 12
        n_col = max(2, min(64, n_col))
        try:
            if despeckle_on is not None:
                do_clean = bool(despeckle_on)
            else:
                do_clean = bool(self.ai_despeckle_var.get()) if getattr(self, "ai_despeckle_var", None) is not None else False
        except Exception:
            do_clean = False
        try:
            if despeckle_strength is not None:
                strength = str(despeckle_strength or "Low")
            else:
                strength = str(self.ai_despeckle_strength_var.get() or "Low") if getattr(self, "ai_despeckle_strength_var", None) is not None else "Low"
        except Exception:
            strength = "Low"
        strength = strength if strength in ("Low", "Medium", "High") else "Low"
        iters = 1 if strength == "Low" else (2 if strength == "Medium" else 3)

        master = list(getattr(self, "crest_palette_64", None) or [(0, 0, 0)] * 64)
        master = master[:64] + [(0, 0, 0)] * (64 - len(master[:64]))

        def _dist(a, b):
            return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1])) + abs(int(a[2]) - int(b[2]))

        # Background override via edge-connected mask on current image (only if user selected a bg colour)
        if bg_index is not None and 0 <= int(bg_index) < 64:
            bg_rgb = img_rgb.getpixel((0, 0))
            thr = int(3 * tol)
            w, h = img_rgb.size
            px = img_rgb.load()
            seen = bytearray(w * h)
            from collections import deque
            q = deque()
            def is_bg(p):
                return _dist(p, bg_rgb) <= thr
            # seed borders
            for x in range(w):
                if is_bg(px[x, 0]): q.append((x, 0))
                if is_bg(px[x, h - 1]): q.append((x, h - 1))
            for y in range(h):
                if is_bg(px[0, y]): q.append((0, y))
                if is_bg(px[w - 1, y]): q.append((w - 1, y))
            while q:
                x, y = q.popleft()
                i = y * w + x
                if seen[i]:
                    continue
                if not is_bg(px[x, y]):
                    continue
                seen[i] = 1
                if x > 0: q.append((x - 1, y))
                if x + 1 < w: q.append((x + 1, y))
                if y > 0: q.append((x, y - 1))
                if y + 1 < h: q.append((x, y + 1))
            fill_rgb = master[int(bg_index)]
            for y in range(h):
                row = y * w
                for x in range(w):
                    if seen[row + x]:
                        px[x, y] = fill_rgb

        # Step 3: Simplify colours (quantize/posterize BEFORE mapping), dithering OFF.
        # Pillow's quantize API differs slightly across versions, so we try a few safe variants.
        if do_simplify:
            def _quantize_rgb(im, colors):
                # Always work from RGB
                im = im.convert("RGB")
                # Prefer explicit dither NONE if available
                dither_none = getattr(getattr(Image, "Dither", None), "NONE", 0)
                # Prefer explicit quantize method if available
                q_method = None
                if hasattr(Image, "Quantize") and hasattr(Image.Quantize, "MEDIANCUT"):
                    q_method = Image.Quantize.MEDIANCUT
                elif hasattr(Image, "MEDIANCUT"):
                    q_method = Image.MEDIANCUT
                # Try with method + dither, then without method, then fallback convert('P')
                try:
                    if q_method is not None:
                        return im.quantize(colors=colors, method=q_method, dither=dither_none).convert("RGB")
                except Exception:
                    pass
                try:
                    return im.quantize(colors=colors, dither=dither_none).convert("RGB")
                except Exception:
                    pass
                try:
                    return im.convert("P", palette=Image.Palette.ADAPTIVE, colors=colors).convert("RGB")
                except Exception:
                    return im

            img_rgb = _quantize_rgb(img_rgb, n_col)

        # Map RGB -> nearest master index (avoid 63 unless exact)
        exact_map = {rgb: i for i, rgb in enumerate(master[:64])}

        def nearest_master_index(rgb):
            if rgb in exact_map:
                return exact_map[rgb]
            best_i, best_d = 0, 10**9
            for i in range(64):
                d = _dist(rgb, master[i])
                if d < best_d:
                    best_d = d
                    best_i = i
            # Avoid 63 if possible
            if best_i == 63:
                alt_i, alt_d = 0, 10**9
                for i in range(63):
                    d = _dist(rgb, master[i])
                    if d < alt_d:
                        alt_d = d
                        alt_i = i
                if alt_d <= best_d + 6:
                    best_i = alt_i
            return best_i

        px = img_rgb.load()
        out = bytearray(tw * th)
        for y in range(th):
            row = y * tw
            for x in range(tw):
                out[row + x] = nearest_master_index(px[x, y])

        # Step 4: Clean small speckles (majority filter)
        if do_clean:
            w, h = tw, th
            for _ in range(iters):
                src = out[:]
                for y in range(1, h - 1):
                    for x in range(1, w - 1):
                        c = src[y * w + x]
                        neigh = [
                            src[(y - 1) * w + (x - 1)], src[(y - 1) * w + x], src[(y - 1) * w + (x + 1)],
                            src[y * w + (x - 1)],                         src[y * w + (x + 1)],
                            src[(y + 1) * w + (x - 1)], src[(y + 1) * w + x], src[(y + 1) * w + (x + 1)],
                        ]
                        from collections import Counter
                        cnt = Counter(neigh)
                        best_val, best_n = cnt.most_common(1)[0]
                        if best_val != c and best_n >= 6:
                            out[y * w + x] = best_val

        return (tw, th, bytes(out))


    def import_ai_crest_image(self):
        """Smart import for AI / large images.

        Step 1 implementation:
        - Accept any PNG (RGB/RGBA/Indexed) at any size.
        - Center-crop to the crest aspect ratio, resize to the preset size using NEAREST.
        - Map RGB -> nearest master palette index (0..63), avoiding index 63 unless exact.
        - Write the resulting 78Ã64 indices into the current crest slot.

        This is intentionally forgiving: users can feed 1024Ã1024 AI art directly.
        """
        from tkinter import filedialog, messagebox

        try:
            rec_start, pixel_start, pixel_len = self._current_crest_record_bounds()
        except Exception as e:
            messagebox.showerror("Import AI crest", str(e))
            return

        try:
            tw = int(self.map_tile_w.get() or 0)
            th = int(self.map_tile_h.get() or 0)
            rec_header = int(self.map_record_header.get() or 0)
        except Exception:
            messagebox.showerror("Import AI crest", "Invalid crest preset configuration.")
            return

        if not PIL_AVAILABLE or Image is None:
            messagebox.showerror(
                "Pillow required",
                "AI crest import requires Pillow.\n\nInstall with:\n  pip install pillow"
            )
            return

        p = filedialog.askopenfilename(
            title="Import AI crest image (any size)",
            filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp"), ("All files", "*.*")]
        )
        if not p:
            return

        try:
            img = Image.open(p)

            # Work in RGBA for reliable compositing if the source has transparency
            if img.mode in ("RGBA", "LA") or ("transparency" in img.info):
                rgba = img.convert("RGBA")
                # Composite on white (safe default for crests)
                bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                img_rgb = Image.alpha_composite(bg, rgba).convert("RGB")
            else:
                img_rgb = img.convert("RGB")

            # Cache original (pre-processing) RGB so users can tweak options and re-preview without re-importing
            try:
                self._ai_last_original_rgb = img_rgb.copy()
                self._ai_last_source_path = p
            except Exception:
                pass

                        # Background handling for AI import
            # --------------------------------
            # Tactical Manager crests are opaque (no transparency). Some AI images include large solid backdrops
            # or unwanted margins. We:
            #   1) Detect the dominant corner/background colour (with tolerance).
            #   2) Build an EDGE-CONNECTED mask (flood fill from borders) of background-like pixels.
            #   3) Auto-trim ONLY edge-connected background margins (safe: never trims enclosed interior).
            #   4) Optionally replace edge-connected background with a selected palette index (dropdown).
            #
            # The dropdown options include "None" (no replacement). Even when replacement is None,
            # trimming still runs to help header/footer designs fill the 78Ã64 area.

            bg_sentinel = (255, 0, 255)  # magenta (unlikely in normal crests)
            # Determine selected background replacement index (None = no replacement)
            bg_index = None
            try:
                if getattr(self, "ai_bg_detect_var", None) is not None:
                    sel = str(self.ai_bg_detect_var.get() or "").strip()
                elif getattr(self, "ai_bg_colour_var", None) is not None:
                    sel = str(self.ai_bg_colour_var.get() or "").strip()
                else:
                    sel = ""
                for name, idx in CREST_BG_OPTIONS:
                    if name == sel:
                        bg_index = None if idx is None else int(idx)
                        break
            except Exception:
                bg_index = None

            # Tolerance for background detection (used for trimming and (if selected) replacement)
            try:
                if hasattr(self, "_ai_bg_tol") and self._ai_bg_tol is not None:
                    tol = int(float(self._ai_bg_tol.get()))
                else:
                    tol = int(self.ai_bg_tol_var.get()) if getattr(self, "ai_bg_tol_var", None) is not None else 30
            except Exception:
                tol = 30
            tol = max(0, min(100, tol))

            # Sample corner patches to determine likely background colour
            w0, h0 = img_rgb.size
            patch = 6  # 6x6 corner sample
            px0 = img_rgb.load()
            sample_pts = []
            for y in range(min(patch, h0)):
                for x in range(min(patch, w0)):
                    sample_pts.append(px0[x, y])  # TL
                    sample_pts.append(px0[w0 - 1 - x, y])  # TR
                    sample_pts.append(px0[x, h0 - 1 - y])  # BL
                    sample_pts.append(px0[w0 - 1 - x, h0 - 1 - y])  # BR
            bg_rgb, _ = Counter(sample_pts).most_common(1)[0]

            def is_bg(c):
                r, g, b = c
                br, bg, bb = bg_rgb
                dr = r - br
                dg = g - bg
                db = b - bb
                return (dr * dr + dg * dg + db * db) <= (tol * tol * 3)

            def edge_connected_mask(img):
                w1, h1 = img.size
                px = img.load()
                seen = bytearray(w1 * h1)
                stack = []

                def mark(x, y):
                    seen[y * w1 + x] = 1

                def is_marked(x, y):
                    return seen[y * w1 + x] != 0

                # Seed border pixels
                for x in range(w1):
                    if is_bg(px[x, 0]):
                        stack.append((x, 0))
                    if h1 > 1 and is_bg(px[x, h1 - 1]):
                        stack.append((x, h1 - 1))
                for y in range(h1):
                    if is_bg(px[0, y]):
                        stack.append((0, y))
                    if w1 > 1 and is_bg(px[w1 - 1, y]):
                        stack.append((w1 - 1, y))

                # Flood fill (4-connected)
                while stack:
                    x, y = stack.pop()
                    if x < 0 or y < 0 or x >= w1 or y >= h1:
                        continue
                    if is_marked(x, y):
                        continue
                    if not is_bg(px[x, y]):
                        continue
                    mark(x, y)
                    stack.append((x - 1, y))
                    stack.append((x + 1, y))
                    stack.append((x, y - 1))
                    stack.append((x, y + 1))
                return seen, w1, h1

            # 1) Trim edge-connected background margins (always)
            try:
                seen, w1, h1 = edge_connected_mask(img_rgb)
                minx, miny = w1, h1
                maxx, maxy = -1, -1
                # bbox of non-edge-bg pixels
                for y in range(h1):
                    row_off = y * w1
                    for x in range(w1):
                        if seen[row_off + x] == 0:
                            if x < minx: minx = x
                            if y < miny: miny = y
                            if x > maxx: maxx = x
                            if y > maxy: maxy = y
                if maxx >= minx and maxy >= miny:
                    # Expand by 1px to avoid trimming too tight
                    minx = max(0, minx - 1)
                    miny = max(0, miny - 1)
                    maxx = min(w1 - 1, maxx + 1)
                    maxy = min(h1 - 1, maxy + 1)
                    # Only crop if it actually reduces size
                    if (maxx - minx + 1) < w1 or (maxy - miny + 1) < h1:
                        img_rgb = img_rgb.crop((minx, miny, maxx + 1, maxy + 1))
            except Exception:
                pass

            # 2) If a background replacement colour is selected, tag edge-connected background pixels
            #    with a sentinel (so later palette mapping can force them to the chosen index).
            if bg_index is not None:
                try:
                    # recompute mask after potential crop
                    seen, w1, h1 = edge_connected_mask(img_rgb)
                    img_rgb = img_rgb.copy()
                    px2 = img_rgb.load()
                    for y in range(h1):
                        row_off = y * w1
                        for x in range(w1):
                            if seen[row_off + x]:
                                px2[x, y] = bg_sentinel
                except Exception:
                    bg_sentinel = None
            else:
                bg_sentinel = None

# Target crest size
            # Step 3: Simplify colours (posterize/quantize) BEFORE resize (no dithering).
            # This reduces micro-gradients and anti-aliasing that create unstable palette mappings at 78Ã64.
            try:
                do_simplify = bool(getattr(self, "ai_simplify_colours_var", None).get()) if getattr(self, "ai_simplify_colours_var", None) is not None else False
            except Exception:
                do_simplify = False

            if do_simplify:
                try:
                    n_col = int(getattr(self, "ai_simplify_n_var", None).get()) if getattr(self, "ai_simplify_n_var", None) is not None else 12
                except Exception:
                    n_col = 12
                if n_col < 2:
                    n_col = 2
                if n_col > 64:
                    n_col = 64

                try:
                    dither_none = 0
                    if hasattr(Image, "Dither") and hasattr(Image.Dither, "NONE"):
                        dither_none = Image.Dither.NONE
                    method_mc = getattr(Image, "MEDIANCUT", 0)
                    img_rgb = img_rgb.quantize(colors=n_col, method=method_mc, dither=dither_none).convert("RGB")
                except Exception:
                    pass

            tw, th = 78, 64
            w, h = img_rgb.size

            # Fit entire image into crest size (no cropping) to avoid losing lettering.
            # Important: Tactical Manager crests are opaque; top/bottom ~4px can be visually clipped by the game UI.
            # We therefore try to keep "detail" (e.g., lettering) out of the top/bottom margins by adjusting vertical
            # placement and, only if necessary, slightly reducing scale (never distorting).
            layout_mode_var = getattr(self, "ai_layout_var", None)
            if layout_mode_var is None:
                layout_mode_var = getattr(self, "ai_layout_mode_var", None)
            try:
                layout_mode = str(layout_mode_var.get()) if layout_mode_var is not None else "Auto"
            except Exception:
                layout_mode = "Auto"

            # Header/Footer wordmark layouts (e.g., CHARLTON-style) are authored to use the full 64px height.
            # In this mode we do NOT apply the 4px 'safe band' shrink/offset logic.
            safe_margin = 0 if layout_mode == "Header/Footer" else 4  # px

            # Resize to fit within (tw, th) preserving the entire image (no crop)
            if layout_mode == "Header/Footer":
                # Prefer filling height first (to avoid a letterboxed look), then clamp by width if needed.
                scale = (th / h) if h else 1.0
                if int(round(w * scale)) > tw:
                    scale = (tw / w) if w else 1.0
            else:
                scale = min(tw / w, th / h)
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            img_resized = img_rgb.resize((new_w, new_h), resample=Image.NEAREST)

            # Map RGB -> nearest master index (avoid 63 unless exact)
            master = getattr(self, "crest_palette_64", None) or [(0, 0, 0)] * 64
            master = list(master[:64]) + [(0, 0, 0)] * (64 - len(master[:64]))
            exact_map = {rgb: i for i, rgb in enumerate(master[:64])}

            # Choose padding colour:
            # - If a background override is selected, pad with that exact master palette colour.
            # - Otherwise, pad using the resized image corner colour (keeps AI background intent).
            try:
                if bg_index is not None and 0 <= int(bg_index) < 64:
                    pad_rgb = master[int(bg_index)]
                else:
                    pad_rgb = img_resized.getpixel((0, 0))
            except Exception:
                pad_rgb = img_resized.getpixel((0, 0))

            def _row_dominant_colour(img, y):
                # Most common RGB in a row (fast enough at 78px wide)
                row = [img.getpixel((x, y)) for x in range(img.size[0])]
                return max(set(row), key=row.count)

            def _detail_extents_top_bottom(img, margin):
                # Identify "detail" pixels in top/bottom margin bands as pixels that differ from the
                # dominant bar/background colour in that row. This protects header/footer lettering
                # while allowing solid bar colours to touch the edges.
                w2, h2 = img.size
                # Top band
                min_detail_y = margin  # if no detail, pretend it's safely below margin
                for y in range(min(margin, h2)):
                    dom = _row_dominant_colour(img, y)
                    for x in range(w2):
                        if img.getpixel((x, y)) != dom:
                            min_detail_y = min(min_detail_y, y)
                            break
                # Bottom band
                max_detail_y = h2 - margin - 1  # if no detail, pretend it's safely above bottom margin
                for y in range(max(0, h2 - margin), h2):
                    dom = _row_dominant_colour(img, y)
                    for x in range(w2):
                        if img.getpixel((x, y)) != dom:
                            max_detail_y = max(max_detail_y, y)
                            break
                return min_detail_y, max_detail_y

            # If the resized content is tall and has lettering/detail in the top/bottom safe margins,
            # adjust placement; if impossible, slightly reduce scale until it fits.
            for _attempt in range(12):
                min_dy, max_dy = _detail_extents_top_bottom(img_resized, safe_margin)

                # Required y offset to push top detail below safe margin
                y_min = max(0, safe_margin - min_dy)

                # Maximum y offset allowed to keep bottom detail above safe margin
                y_max = min(th - new_h, (th - safe_margin - 1) - max_dy)

                if y_min <= y_max:
                    # Choose a reasonable offset within allowed range (prefer centering)
                    y_off = (th - new_h) // 2
                    if y_off < y_min:
                        y_off = y_min
                    elif y_off > y_max:
                        y_off = y_max
                    break

                # Not enough room: reduce height slightly (uniform scale) and retry
                if new_h <= (th - 2 * safe_margin):
                    # Already at/below the theoretical safe limit; stop adjusting
                    y_off = max(0, min((th - new_h) // 2, th - new_h))
                    break

                new_h = max(th - 2 * safe_margin, new_h - 1)
                scale = min(tw / w, new_h / h)
                new_w = max(1, int(round(w * scale)))
                new_h = max(1, int(round(h * scale)))
                img_resized = img_rgb.resize((new_w, new_h), resample=Image.NEAREST)
            else:
                y_off = max(0, min((th - new_h) // 2, th - new_h))

            # Letterbox to full crest size
            img_small = Image.new("RGB", (tw, th), pad_rgb)
            x_off = (tw - new_w) // 2
            img_small.paste(img_resized, (x_off, y_off))

            # If we had to offset vertically to protect header/footer lettering from the
            # top/bottom safe bands, we may have created padding rows. For header/footer
            # style designs, we want the colour bars to visually reach the top/bottom of
            # the 64px area (like the original Charlton-style assets), while NEVER moving
            # lettering into the outer safe margin.
            #
            # We 'bleed' the dominant colour of the first/last content rows into any
            # padding rows. This removes black letterboxing and uses the intended bar
            # colours, without touching enclosed interior detail.
            def _row_dominant_colour_and_frac(im, yy):
                w_im, h_im = im.size
                if yy < 0: yy = 0
                if yy >= h_im: yy = h_im - 1
                row = [im.getpixel((xx, yy)) for xx in range(w_im)]
                c = Counter(row)
                (col, cnt) = c.most_common(1)[0]
                return col, (cnt / max(1, w_im))

            # Only do this when we actually have padding.
            top_pad = y_off
            bot_pad = th - (y_off + new_h)
            if top_pad > 0 or bot_pad > 0:
                # Sample colours from the pasted content rows.
                top_col, top_frac = _row_dominant_colour_and_frac(img_small, y_off)
                bot_col, bot_frac = _row_dominant_colour_and_frac(img_small, y_off + new_h - 1)

                # Heuristic: only bleed if the row is mostly one colour (likely a bar/background)
                # so we don't accidentally smear detailed crest edges.
                if top_frac >= 0.70:
                    for yy in range(0, y_off):
                        for xx in range(tw):
                            img_small.putpixel((xx, yy), top_col)
                if bot_frac >= 0.70:
                    for yy in range(y_off + new_h, th):
                        for xx in range(tw):
                            img_small.putpixel((xx, yy), bot_col)

            def nearest_master_index(r, g, b):
                if (r, g, b) in exact_map:
                    return exact_map[(r, g, b)]
                best_i, best_d = 0, 1e18
                for mi, (mr, mg, mb) in enumerate(master[:64]):
                    if mi == 63:
                        continue
                    dr = r - mr
                    dg = g - mg
                    db = b - mb
                    d = dr * dr + dg * dg + db * db
                    if d < best_d:
                        best_d = d
                        best_i = mi
                return best_i

            data = list(img_small.getdata())
            if len(data) != pixel_len:
                # Safety: should always match tw*th
                raise ValueError(f"Unexpected resized data size: {len(data)} vs {pixel_len}")

            px = bytearray(pixel_len)
            for i, (r, g, b) in enumerate(data):
                if bg_sentinel is not None and (r, g, b) == bg_sentinel:
                    px[i] = bg_index  # background colour (crests are opaque)
                else:
                    px[i] = nearest_master_index(r, g, b)
            # Step 4: Despeckle (remove isolated 1px noise) AFTER resize + master-index mapping.
            # This operates on the indexed pixel buffer to keep palette semantics stable.
            try:
                do_despeckle = bool(getattr(self, "ai_despeckle_var", None).get()) if getattr(self, "ai_despeckle_var", None) is not None else False
            except Exception:
                do_despeckle = False

            if do_despeckle:
                try:
                    strength = str(getattr(self, "ai_despeckle_strength_var", None).get()) if getattr(self, "ai_despeckle_strength_var", None) is not None else "Low"
                except Exception:
                    strength = "Low"

                iters = 1
                if strength.lower().startswith("med"):
                    iters = 2
                elif strength.lower().startswith("high"):
                    iters = 3

                W, H = tw, th

                def _despeckle_once(buf: bytearray) -> bytearray:
                    out = bytearray(buf)
                    # Conservative majority filter: only replace a pixel if >=6 of 8 neighbors agree
                    # on a different index. This removes isolated noise while preserving edges.
                    for y in range(1, H - 1):
                        row = y * W
                        for x in range(1, W - 1):
                            i = row + x
                            c = buf[i]
                            n = [
                                buf[i - W - 1], buf[i - W], buf[i - W + 1],
                                buf[i - 1],                buf[i + 1],
                                buf[i + W - 1], buf[i + W], buf[i + W + 1],
                            ]
                            counts = {}
                            for v in n:
                                counts[v] = counts.get(v, 0) + 1
                            maj_v = None
                            maj_c = 0
                            for v, cnt in counts.items():
                                if cnt > maj_c:
                                    maj_c = cnt
                                    maj_v = v
                            if maj_v is not None and maj_v != c and maj_c >= 6:
                                out[i] = maj_v
                    return out

                for _ in range(iters):
                    px = _despeckle_once(px)



            # Write into file buffer
            b = bytearray(self.map_bytes)
            b[pixel_start:pixel_start + pixel_len] = bytes(px)
            self.map_bytes = bytes(b)

            # Keep record header sane if present (w,h)
            if rec_header >= 4 and rec_start + 4 <= len(self.map_bytes):
                b2 = bytearray(self.map_bytes)
                b2[rec_start:rec_start + 4] = bytes([tw & 0xFF, (tw >> 8) & 0xFF, th & 0xFF, (th >> 8) & 0xFF])
                self.map_bytes = bytes(b2)

            self.map_info.set(
                f"Imported AI crest image into slot {int(self.map_tile_index.get() or 0)} "
                f"(auto-fit, {tw}Ã{th}, forced master indices)"
            )
            self.render_map_preview()

        except Exception as e:
            messagebox.showerror("Import AI crest", f"Failed to import image:\n{e}")
            return


    def import_current_crest_png(self):
        """Import a PNG into the currently selected crest slot.

        **Important (engine-accurate):**
        - For crests, palette *indices* are semantic. The game uses the pixel value (0..63) as the index.
        - Therefore, importing must be **index-preserving**: we do **not** quantize RGB/RGBA into indices.

        Supported input:
        - Paletted PNGs (mode 'P') with the correct size (78Ã64 for crests) where pixel values are already indices.

        Safety rules:
        - Index 0 (transparent/background) should not be used for visible pixels.
        - Index 63 is engine-reserved and renders black in-game.

        If indices 0/63 are present, the editor will offer to auto-remap them to safe indices.
        """
        from tkinter import filedialog, messagebox
        try:
            rec_start, pixel_start, pixel_len = self._current_crest_record_bounds()
        except Exception as e:
            messagebox.showerror("Import crest", str(e))
            return

        try:
            tw = int(self.map_tile_w.get() or 0)
            th = int(self.map_tile_h.get() or 0)
            rec_stride = int(self.map_record_stride.get() or 0)
            rec_header = int(self.map_record_header.get() or 0)
        except Exception:
            messagebox.showerror("Import crest", "Invalid crest preset configuration.")
            return

        if not PIL_AVAILABLE or Image is None:
            messagebox.showerror(
                "Pillow required",
                "PNG import requires Pillow.\n\nInstall with:\n  pip install pillow"
            )
            return

        p = filedialog.askopenfilename(
            title="Import crest from PNG (indexed)",
            filetypes=[("PNG", "*.png"), ("All files", "*.*")],
        )
        if not p:
            return

        def _build_safe_map(pal_list):
            """Build a remap table for indices 0 and/or 63 if needed.
            Returns dict old_idx->new_idx.
            """
            # Default safe target for 0 is 1 (usually black/outline). This is better than leaving transparency.
            remap = {0: 1}

            # For 63, pick the closest colour in the CURRENT crest palette excluding {0,63}.
            # This keeps things stable even if the user's palette is custom.
            try:
                c64 = list(getattr(self, "crest_palette_64", None) or CREST_TEMPLATE_64)
                if len(c64) < 64:
                    c64 += [(0, 0, 0)] * (64 - len(c64))
            except Exception:
                c64 = list(CREST_TEMPLATE_64)

            # Source RGB for index 63 from the PNG palette if available, else from current crest palette.
            src_rgb_63 = None
            if pal_list and len(pal_list) >= (64 * 3):
                try:
                    src_rgb_63 = (pal_list[63*3], pal_list[63*3+1], pal_list[63*3+2])
                except Exception:
                    src_rgb_63 = None
            if src_rgb_63 is None:
                src_rgb_63 = c64[63]

            best_i, best_d = 1, 10**18
            for i in range(1, 63):  # exclude 0 and 63
                r, g, b = c64[i]
                dr = int(r) - int(src_rgb_63[0])
                dg = int(g) - int(src_rgb_63[1])
                db = int(b) - int(src_rgb_63[2])
                d = dr*dr + dg*dg + db*db
                if d < best_d:
                    best_d = d
                    best_i = i
            remap[63] = best_i
            return remap

        try:
            with Image.open(p) as img:
                # Size must match exactly.
                if img.size != (tw, th):
                    raise ValueError(f"PNG must be exactly {tw}Ã{th} pixels.")

                pixel_len = tw * th
                master = getattr(self, "crest_palette_64", None) or [(0, 0, 0)] * 64
                exact_map = {rgb: i for i, rgb in enumerate(master[:64])}

                if img.mode != "P":
                    # If not paletted, we can still import by mapping RGB -> nearest master index.
                    if not self.crest_force_master_on_import.get():
                        raise ValueError(
                            "PNG must be indexed (mode P) to preserve palette indices.\\n\\n"
                            "Tip: export from the editor (safe indices), edit in GIMP without changing mode, then import.\\n"
                            "Or enable 'Force master indices on import' to map RGB colours onto the master palette."
                        )

                    img_rgb = img.convert("RGB")
                    data = list(img_rgb.getdata())
                    px = bytearray(pixel_len)

                    # Nearest-colour helper (avoid 63 unless exact)
                    def nearest_master_index(r, g, b):
                        if (r, g, b) in exact_map:
                            return exact_map[(r, g, b)]
                        best_i, best_d = 0, 1e18
                        for mi, (mr, mg, mb) in enumerate(master[:64]):
                            if mi == 63:
                                continue
                            dr = r - mr; dg = g - mg; db = b - mb
                            d = dr*dr + dg*dg + db*db
                            if d < best_d:
                                best_d = d
                                best_i = mi
                        return best_i

                    for i, (r, g, b) in enumerate(data):
                        px[i] = nearest_master_index(r, g, b)

                else:
                    # Indexed image: read pixel indices directly (no quantization!)
                    px = bytearray(img.tobytes())

            if len(px) != pixel_len:
                raise ValueError("Unexpected pixel data length in PNG.")

            max_idx = max(px) if px else 0
            if max_idx >= 64 and not self.crest_force_master_on_import.get():
                # Hard fail: ICONS.CHR crests are 0..63 indices.
                raise ValueError(
                    f"PNG uses palette index {max_idx}, but crests only support indices 0..63.\n\n"
                    "Either re-export as 64-colour indexed PNG, or enable 'Force master indices on import'."
                )

            # Optional: force pixels onto the current 0..63 master palette by RGB matching.
            if self.crest_force_master_on_import.get():
                src_pal = img.getpalette() or []
                # Build a fast map: source index -> (r,g,b)
                src_rgb = []
                for i in range(256):
                    o = i * 3
                    if o + 2 < len(src_pal):
                        src_rgb.append((src_pal[o], src_pal[o+1], src_pal[o+2]))
                    else:
                        src_rgb.append((0, 0, 0))

                master = getattr(self, "crest_palette_64", None) or [(0,0,0)]*64
                # Precompute nearest master index for each source index actually used.
                used = set(px)
                map_idx = {}
                for si in used:
                    r, g, b = src_rgb[si]
                    # Exact match first (important for stable indices)
                    exact = None
                    for mi, (mr, mg, mb) in enumerate(master[:64]):
                        if (r, g, b) == (mr, mg, mb):
                            exact = mi
                            break
                    if exact is not None:
                        map_idx[si] = exact
                        continue

                    best_i, best_d = 0, 1e18
                    for mi, (mr, mg, mb) in enumerate(master[:64]):
                        if mi == 63:
                            continue  # avoid reserved index unless exact
                        dr = r - mr; dg = g - mg; db = b - mb
                        d = dr*dr + dg*dg + db*db
                        if d < best_d:
                            best_d = d
                            best_i = mi
                    map_idx[si] = best_i

                for k in range(len(px)):
                    px[k] = map_idx.get(px[k], 0)

            used = set(px)
            bad = []
            if 0 in used:
                bad.append("0")
            if 63 in used:
                bad.append("63")

            if bad:
                msg = (
                    "Your PNG uses forbidden crest indices: " + ", ".join(bad) + ".\n\n"
                    "â¢ Index 0 is background/transparent (should not be used for visible pixels).\n"
                    "â¢ Index 63 is engine-reserved and renders black in-game.\n\n"
                    "Auto-remap these indices to safe ones?"
                )
                if messagebox.askyesno("Remap forbidden indices?", msg):
                    pal_list = img.getpalette()
                    remap = _build_safe_map(pal_list)
                    for i, v in enumerate(px):
                        if v in remap:
                            px[i] = remap[v]
                else:
                    raise ValueError("Import cancelled (forbidden indices present).")

            # Patch bytes in-place (keep header + trailing bytes untouched)
            b = bytearray(self.map_bytes)
            b[pixel_start:pixel_start + pixel_len] = bytes(px)
            self.map_bytes = bytes(b)

            # If this record has the standard 4-byte (w,h) header, keep it sane.
            if rec_header >= 4 and rec_start + 4 <= len(self.map_bytes):
                b2 = bytearray(self.map_bytes)
                b2[rec_start:rec_start + 4] = bytes([tw & 0xFF, (tw >> 8) & 0xFF, th & 0xFF, (th >> 8) & 0xFF])
                self.map_bytes = bytes(b2)

            self.map_info.set(f"Imported crest PNG (index-preserving) into slot {int(self.map_tile_index.get() or 0)}")
            self.render_map_preview()

        except Exception as e:
            messagebox.showerror("Import crest", f"Failed to import PNG:\n{e}")
            return


    def apply_selected_map_guess(self):
        s = (self.map_guess_var.get() or "").strip()
        if not s:
            return
        try:
            parts = s.split()
            sk = int(parts[0].split("=")[1])
            w, h = parts[1].split("x")
            self.map_skip.set(str(sk))
            self.map_w.set(str(int(w)))
            self.map_h.set(str(int(h)))
            self.map_stride.set("0")
            self.render_map_preview()
        except Exception:
            return

    def render_map_preview(self):
        """Render the "After" preview from the current in-memory bytes."""
        if not self.map_bytes:
            messagebox.showinfo("MAP preview", "Open a .map file first.")
            return

        self._render_map_preview_from_bytes(self.map_bytes, target="after")

    def render_map_before_preview(self):
        """Render the "Before" preview from the last loaded on-disk bytes."""
        if not getattr(self, "map_bytes_original", None):
            # Nothing loaded yet.
            return
        self._render_map_preview_from_bytes(self.map_bytes_original, target="before")

    def preview_map_changes(self):
        """Reload the file from disk for the Before view, then refresh both previews."""
        if not getattr(self, "map_path", None):
            # Allow in-memory preview for the Team-tab crest workflow (no on-disk .map/.chr opened).
            if getattr(self, "map_preset_kind", "") == "crests78x64" and getattr(self, "map_bytes", None):
                if not getattr(self, "map_bytes_original", None):
                    self.map_bytes_original = bytes(self.map_bytes)
            else:
                messagebox.showinfo("Preview changes", "Open a .map/.chr file first.")
                return
        else:
            try:
                self.map_bytes_original = self.map_path.read_bytes()
            except Exception as e:
                messagebox.showerror("Preview changes", f"Failed to reload file:\n{e}")
                return

        # Refresh both panes.
        # NOTE: use the internal renderer directly so we *always* re-render even if
        # render_map_preview() would early-return with a message box.
        if getattr(self, "map_bytes_original", None):
            self._render_map_preview_from_bytes(self.map_bytes_original, target="before")

        # If we're in Crests mode and the user has previously imported an AI source image,
        # re-run the AI pipeline using the CURRENT option settings and update the in-memory crest
        # so the After (current) preview reflects those option changes without re-importing.
        try:
            mode = str(self.map_mode_var.get() or "") if getattr(self, "map_mode_var", None) is not None else ""
        except Exception:
            mode = ""

        if getattr(self, "map_preset_kind", "") == "crests78x64" and getattr(self, "map_bytes", None):
            try:
                rec_start, pixel_start, pixel_len = self._current_crest_record_bounds()

                if getattr(self, "_ai_last_original_rgb", None) is not None:
                    tw, th, new_pixels = self._ai_generate_crest_indices_from_rgb(self._ai_last_original_rgb.copy())
                else:
                    # No AI source image yet: re-run the option pipeline on the current in-memory crest
                    # (geometry stays 78Ã64; no auto-fit/crop/resize).
                    crest_px = bytes(self.map_bytes[pixel_start:pixel_start + pixel_len])
                    tw, th, new_pixels = self._ai_generate_crest_indices_from_existing_indices(crest_px)

                b = bytearray(self.map_bytes)
                b[pixel_start:pixel_start + pixel_len] = new_pixels[:pixel_len]

                # If record header stores w/h, keep it updated
                try:
                    rec_header = int(self.map_record_header.get() or 0)
                except Exception:
                    rec_header = 0
                if rec_header >= 4:
                    b[rec_start:rec_start + 4] = bytes([tw & 0xFF, (tw >> 8) & 0xFF, th & 0xFF, (th >> 8) & 0xFF])

                self.map_bytes = bytes(b)

            except Exception as e:
                import traceback
                tb = traceback.format_exc()
                try:
                    messagebox.showerror("Preview changes", f"Preview pipeline failed:\n{e}\n\n{tb}")
                except Exception:
                    print(tb)

        if getattr(self, "map_bytes", None):
            self._render_map_preview_from_bytes(self.map_bytes, target="after")


    def revert_map_changes(self):
        """Discard in-memory map/crest edits by reloading the file from disk and re-rendering After/Before."""
        if not getattr(self, "map_path", None):
            messagebox.showinfo("Revert changes", "Open a .map/.chr file first.")
            return
        try:
            data = self.map_path.read_bytes()
        except Exception as e:
            messagebox.showerror("Revert changes", f"Failed to reload file:\n{e}")
            return

        # Reset both disk reference and current in-memory bytes
        self.map_bytes_original = data
        self.map_bytes = data

        # Clear any cached AI source so preview pipeline doesn't unexpectedly re-apply.
        try:
            self._ai_last_original_rgb = None
        except Exception:
            pass

        # Re-render both panes at the current tile index
        try:
            self._render_map_preview_from_bytes(self.map_bytes_original, target="before")
        except Exception:
            pass
        try:
            self._render_map_preview_from_bytes(self.map_bytes, target="after")
        except Exception:
            pass



    def _on_map_tile_index_change(self, *_args):
        """When stepping tiles (e.g. crests), keep both Before/After previews in sync."""
        # Only act if we have current bytes loaded.
        if not getattr(self, "map_bytes", None):
            return
        # Re-render both panes from their respective byte sources.
        try:
            self._render_map_preview_from_bytes(self.map_bytes, target="after")
            if getattr(self, "map_bytes_original", None):
                self._render_map_preview_from_bytes(self.map_bytes_original, target="before")
        except Exception:
            # Never crash on preview refresh; any errors will surface via the renderer.
            return
    def _render_map_preview_from_bytes(self, src_bytes, target="after"):
        """Internal renderer used for both the After and Before preview panes."""

        try:
            w = int(self.map_w.get() or 0)
            h = int(self.map_h.get() or 0)
            skip = int(self.map_skip.get() or 0)
            stride = int(self.map_stride.get() or 0)
        except Exception:
            messagebox.showerror("MAP preview", "Width/Height/Skip/Stride must be integers.")
            return

        # Tileset mode overrides width/height/stride and computes skip from tile index
        if getattr(self, "map_tileset_mode", None) is not None and self.map_tileset_mode.get():
            try:
                tw = int(self.map_tile_w.get() or 0)
                th = int(self.map_tile_h.get() or 0)
                tidx = int(self.map_tile_index.get() or 0)
            except Exception:
                messagebox.showerror("MAP preview", "Tile W/Tile H/Tile index must be integers.")
                return

            if tw <= 0 or th <= 0:
                messagebox.showerror("MAP preview", "Tile W and Tile H must be > 0.")
                return

            tile_bytes = tw * th
            # base skip comes from Skip bytes field
            base_skip = skip
            try:
                rec_stride = int(self.map_record_stride.get() or 0)
                rec_header = int(self.map_record_header.get() or 0)
            except Exception:
                messagebox.showerror("MAP preview", "Record stride/header must be integers.")
                return
            if rec_stride <= 0:
                rec_stride = tile_bytes
            if rec_header < 0:
                rec_header = 0
            w, h = tw, th
            stride = w
            skip = base_skip + (tidx * rec_stride) + rec_header

        if w <= 0 or h <= 0:
            messagebox.showerror("MAP preview", "Width and Height must be > 0.")
            return

        if skip < 0 or skip >= len(src_bytes):
            messagebox.showerror("MAP preview", "Skip is out of range.")
            return

        if stride <= 0:
            stride = w

        need = skip + (h * stride)
        if need > len(src_bytes):
            messagebox.showerror(
                "MAP preview",
                f"Not enough bytes for {w}x{h} with stride={stride} and skip={skip}.\n"
                f"Need {need} bytes, file has {len(src_bytes)}."
            )
            return

        # Extract pixels row-by-row (handles stride > width)
        pixels = bytearray(w * h)
        src = src_bytes
        di = 0
        si = skip
        for _y in range(h):
            pixels[di:di + w] = src[si:si + w]
            di += w
            si += stride

        palette = self.map_palette
        if self.map_preset_kind == "crests78x64" and self.crest_palette_on.get():
            palette = self._with_crest_palette(palette)
        # If we're previewing a crest (78Ã64), scale it up for readability (pixel-perfect).
        if self.map_preset_kind == "crests78x64":
            scale = 4  # 4Ã: 312Ã256, keeps pixels crisp for inspection
            w2, h2 = w * scale, h * scale
            scaled = bytearray(w2 * h2)
            # Nearest-neighbour upscale on indexed pixels
            for y in range(h):
                row = pixels[y * w:(y + 1) * w]
                # expand horizontally
                exp_row = bytearray()
                for px in row:
                    exp_row.extend([px] * scale)
                # write vertically 'scale' times
                for sy in range(scale):
                    dst_y = y * scale + sy
                    di2 = dst_y * w2
                    scaled[di2:di2 + w2] = exp_row
            pixels_to_show = bytes(scaled)
            ppm = self._ppm_from_indexed(pixels_to_show, w2, h2, palette)
        else:
            ppm = self._ppm_from_indexed(bytes(pixels), w, h, palette)
        img = tk.PhotoImage(data=ppm)

        # Keep a reference or Tk will garbage-collect it
        if target == "before":
            self._map_before_photo_ref = img
            self.map_before_label.config(image=img, text="")
        else:
            self._map_photo_ref = img
            self.map_preview_label.config(image=img, text="")
    # ---- Help dialogs ----
    def show_about_dialog(self):
        messagebox.showinfo(
            "About",
            "{}\n\nVersion: {}\n\nEditor for Tactical Manager (1994)\nTeam, player, and crest editing".format(
                EDITOR_NAME, EDITOR_VERSION
            ),
        )

    def show_crest_workflow(self):
        text = "\n".join([
            "There are two supported ways to import crests:",
            "",
            "1) Quick AI Import (Recommended)",
            "- Use 'Import AI Crestâ¦'",
            "- The editor automatically resizes the image, fixes colours, and prevents engine issues",
            "- Safe, fast, and suitable for most players",
            "",
            "2) Enhanced Quality (Optional)",
            "- Import using AI Import first",
            "- Export the crest PNG",
            "- Touch up pixels in GIMP (indexed mode)",
            "- Re-import for best visual match to original game crests",
            "",
            "Manual editing is optional.",
            "Full Crest Documentation is available in the Readme file (Help -> Open Readme).",
            "If you're happy with the AI result, import and play!",
        ])
        messagebox.showinfo("Crest Import Workflow", text)

    def open_readme(self):
        # Try a few common readme filenames in the same folder as this script.
        base_dir = Path(__file__).resolve().parent
        candidates = [
            base_dir / "README.md",
            base_dir / "README_CRESTS.md",
            base_dir / "README.txt",
        ]
        readme_path = next((p for p in candidates if p.exists()), None)

        if readme_path is None:
            messagebox.showinfo(
                "Open Readme",
                "No Readme file was found next to the editor.\n\n"
                "Create one of these files in the same folder as the editor:\n"
                "- README.md\n- README_CRESTS.md\n- README.txt",
            )
            return

        try:
            if hasattr(os, "startfile"):
                os.startfile(str(readme_path))
            else:
                webbrowser.open(readme_path.as_uri())
        except Exception as e:
            messagebox.showerror("Open Readme", f"Could not open Readme:\n{e}")

    # --- Team Name (writable) ------------------------------------------------
    def _teamname_all_keys(self) -> List[str]:
        # Canonical order for displaying/writing team-name targets.
        return ["exe_list_1", "exe_list_2", "exe_list_3", "sides", "clubs"]

    def _teamname_configured_keys(self) -> List[str]:
        cfg = self.teamname_config
        if cfg is None:
            return []
        return [k for k in self._teamname_all_keys() if k in cfg.targets]

    def _teamname_is_configured(self) -> Tuple[bool, str]:
        cfg = self.teamname_config
        if cfg is None:
            # Distinguish "missing file" from "present but invalid/unreadable".
            if self.teamname_config_path.exists():

                err = TeamNameConfig.last_error or ""

                extra = f"\n\nDetails: {err}" if err else ""

                return False, (

                    f"Config file found but could not be loaded (invalid JSON or unsupported fields).\n\n"

                    f"Path: {self.teamname_config_path}{extra}\n\n"

                    f"Tip: Use File â Team Names â Export TeamName config templateâ¦ then copy your values into it."

                )
            return False, (
                f"No config loaded. Expected: {self.teamname_config_path.name} next to the editor.\n\n"
                f"Path: {self.teamname_config_path}"
            )
        keys = self._teamname_configured_keys()
        if not keys:
            return False, (
                "Config has no targets configured. Add at least one target under 'targets', e.g. exe_list_1."
            )
        # Basic sanity: each configured target must have a non-zero layout.
        for k in keys:
            t = cfg.targets[k]
            if not t.file_path:
                return False, f"Target {k}: file_path is empty."
            if str(getattr(t, "mode", "fixed")).lower().strip() == "list3_stream":
                # List 3 is a UI token stream, not a fixed table.
                if int(getattr(t, "base_offset", 0) or 0) <= 0:
                    return False, f"Target {k}: base_offset not set for list3_stream."
                if int(getattr(t, "token_count", 0) or 0) <= 0:
                    return False, f"Target {k}: token_count not set for list3_stream."
                eff_count = int(getattr(t, "token_count", 0) or 0)
            else:
                if t.count <= 0 or t.stride <= 0 or t.max_len <= 0:
                    return False, f"Target {k}: count/stride/max_len not set."
                eff_count = int(t.count)
            if t.mapping is not None and len(t.mapping) != 0 and len(t.mapping) != eff_count:
                return False, f"Target {k}: mapping length {len(t.mapping)} must be 0 (identity) or equal to count {eff_count}."
        return True, "OK"

    def _sync_teamname_widgets(self):
        # Team names are always editable. Staging happens via the Team tab's Apply Changes button.
        try:
            self.teamname_entry.configure(state="normal")
        except Exception:
            pass

    def _backup_once(self, file_path: Path, backups: Dict[Path, Path]) -> Path:
        try:
            if hasattr(self, 'backup_on_commit_var') and self.backup_on_commit_var is not None and not bool(self.backup_on_commit_var.get()):
                return file_path
        except Exception:
            pass
        if file_path in backups:
            return backups[file_path]
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        bak = file_path.with_suffix(file_path.suffix + f".bak_{stamp}")
        shutil.copy2(file_path, bak)
        backups[file_path] = bak
        return bak

    def _apply_team_name_from_team_tab(self):
        new_name = (self.t_teamname.get() or "").strip()
        self._apply_team_name_change(new_name)

    def _apply_team_name_change(self, new_name: str):
        ok, msg = self._teamname_is_configured()
        if not ok:
            messagebox.showerror("Team Names", f"Team Name writing is not enabled.\n\n{msg}")
            return

        team_slot_id = self._current_team_index()
        if team_slot_id is None:
            messagebox.showerror("Team Names", "No current team selected.")
            return

        cfg = self.teamname_config
        assert cfg is not None

        # Resolve absolute file paths (relative paths are resolved relative to config dir)
        def resolve_path(p: str) -> Path:
            pp = Path(p)
            if pp.is_absolute():
                return pp
            return (self._teamname_cfg_dir / pp).resolve()

        # Pre-validate all targets first (abort on first failure)
        plan: List[Tuple[TeamNameTargetSpec, Path, int, bytes]] = []
        for key in self._teamname_configured_keys():
            spec = cfg.targets[key]
            fp = resolve_path(spec.file_path)
            if not fp.exists():
                raise_box = f"Missing file for target {key}:\n{fp}"
                messagebox.showerror("Team Names", raise_box)
                return

            # Guard check (optional)
            if spec.guard_offset is not None and spec.guard_hex:
                try:
                    want = bytes.fromhex(spec.guard_hex.replace(" ", ""))
                    got = fp.read_bytes()[int(spec.guard_offset):int(spec.guard_offset) + len(want)]
                    if got != want:
                        messagebox.showerror(
                            "Team Names",
                            f"Guard check failed for {key}.\n\nExpected bytes at 0x{int(spec.guard_offset):X} do not match.\nThis likely isn't the EXE/DAT variant the config was built for."
                        )
                        return
                except Exception as e:
                    messagebox.showerror("Team Names", f"Guard check error for {key}:\n{e}")
                    return

            # Entry index mapping + byte formatting (fixed table vs List3 stream)
            try:
                entry_idx = int(spec.map_team_slot_to_index(team_slot_id))
            except Exception as e:
                messagebox.showerror("Team Names", f"{key}: {e}")
                return

            # List 3 UI stream: fixed-width slots discovered from the EXE stream.
            if str(getattr(spec, "mode", "fixed")).lower().strip() == "list3_stream":
                try:
                    tok_n = int(getattr(spec, "token_count", 0) or 0)
                    if tok_n <= 0:
                        raise ValueError("token_count not set.")
                    if entry_idx < 0 or entry_idx >= tok_n:
                        raise ValueError(f"team index {entry_idx} out of range (0..{tok_n-1}).")
                    raw = fp.read_bytes()
                    slots = parse_list3_slots(raw, int(spec.base_offset), tok_n)
                    slot_off, slot_w = slots[entry_idx]
                    b = format_list3_slot_bytes(spec, new_name, slot_w)
                    off = slot_off
                    # Bounds check
                    size = len(raw)
                    if off < 0 or off + slot_w > size:
                        raise ValueError(f"write out of bounds. Offset=0x{off:X} width={slot_w} size={size}")
                    # Store width in spec.stride temporarily for verification slice length
                    plan.append((spec, fp, off, b))
                    # Stash width on spec for verify step (safe: dynamic attribute)
                    setattr(spec, "_list3_width", slot_w)
                except Exception as e:
                    messagebox.showerror("Team Names", f"{spec.key}: List 3 integrity check failed:\n{e}")
                    return
            else:
                # Fixed-size table target
                try:
                    spec.validate_entry_index(entry_idx)
                except Exception as e:
                    messagebox.showerror("Team Names", f"{key}: {e}")
                    return
                try:
                    b = spec.format_bytes(new_name)
                except Exception as e:
                    messagebox.showerror("Team Names", str(e))
                    return

                # CLUBS.DAT preservation: keep trailing metadata byte (16th byte) intact.
                # CLUBS records are 16 bytes: first 15 are name/pad, last byte is non-name metadata.
                if str(getattr(spec, "key", "")).lower().strip() in ("clubs", "clubs.dat", "clubs_dat"):
                    try:
                        # Structural guard: ensure file is large enough for the configured CLUBS.DAT window.
                        # CLUBS.DAT may contain additional blocks beyond the 46 playable-name records, so do not require an exact size.
                        try:
                            size = int(fp.stat().st_size)
                            need = int(getattr(spec, "base_offset", 0) or 0) + int(getattr(spec, "count", 0) or 0) * int(getattr(spec, "stride", 0) or 0)
                            if size < need:
                                messagebox.showerror("Team Names", f"{key}: CLUBS.DAT too small for configured layout (got {size} bytes, need at least {need}). Aborting write.")
                                return
                        except Exception:

                            pass
                        if int(getattr(spec, "stride", 0) or 0) == 16 and int(getattr(spec, "max_len", 0) or 0) == 15:
                            raw0 = fp.read_bytes()
                            off0 = int(spec.entry_offset(entry_idx))
                            if 0 <= off0 and (off0 + 16) <= len(raw0):
                                tail = raw0[off0 + 15: off0 + 16]
                                b = bytes(b[:15]) + tail
                    except Exception:
                        pass


                off = spec.entry_offset(entry_idx)
                # Hard guard: CLUBS.DAT records are 16 bytes; byte 15 appears to be non-name metadata.
                # Preserve it even when renaming so we don't clobber seeding/strength/flags.
                if str(getattr(spec, 'key', '')).lower() == 'clubs' or Path(str(fp)).name.upper() == 'CLUBS.DAT':
                    try:
                        raw0 = fp.read_bytes()
                        if int(off) + 16 <= len(raw0) and len(b) >= 16:
                            b = bytes(b[:15]) + bytes(raw0[int(off)+15:int(off)+16])
                    except Exception:
                        pass
                # Bounds check
                try:
                    size = fp.stat().st_size
                    if off < 0 or off + spec.stride > size:
                        messagebox.showerror("Team Names", f"{key}: write out of bounds.\nOffset=0x{off:X} stride={spec.stride} size={size}")
                        return
                except Exception as e:
                    messagebox.showerror("Team Names", f"{key}: could not stat file:\n{e}")
                    return

                plan.append((spec, fp, off, b))
        # Stage only: store write plan for FileâSave commit, and update UI labels immediately.
        try:
            # Store the plan (resolved offsets/bytes) keyed by TeamSlotID
            simple_plan = []
            for spec, fp, off, b in plan:
                width = int(getattr(spec, '_list3_width', 0) or 0)
                if str(getattr(spec, 'mode', 'fixed')).lower().strip() == 'list3_stream':
                    sl = width if width > 0 else len(b)
                else:
                    sl = int(getattr(spec, 'stride', len(b)) or len(b))
                simple_plan.append((str(fp), int(off), bytes(b), int(sl)))
            self.pending_teamname_plans[int(team_slot_id)] = simple_plan
            # Update in-memory label (dropdown uses CLUBS.DAT order as canonical)
            eff = (new_name or '').strip()
            if eff:
                # Normalize like UI display (upper + collapse spaces)
                eff = re.sub(r'\s+', ' ', eff).strip().upper()
                self.pending_teamname_labels[int(team_slot_id)] = eff
                # Also patch the loaded clubs list in-memory so dropdown refresh doesn't lose it
                try:
                    if getattr(self, 'all_clubs', None) is not None and 0 <= int(team_slot_id) < len(self.all_clubs):
                        _nm, _rp, _idx = self.all_clubs[int(team_slot_id)]
                        self.all_clubs[int(team_slot_id)] = (eff, _rp, _idx)
                except Exception:
                    pass

            # Rebind dropdown labels from in-memory clubs (full 46), preserving selected index
            try:
                cur_team_idx = int(self.team_combo.current()) if getattr(self, 'team_combo', None) else -1
            except Exception:
                cur_team_idx = -1

            try:
                if getattr(self, 'team_combo', None) and getattr(self, 'all_clubs', None):
                    names = [n for (n, _rep, i) in self.all_clubs if 0 <= i <= 45 and n]
                    self.team_combo['values'] = names
                    if getattr(self, 'player_team_combo', None):
                        self.player_team_combo['values'] = names
                    if 0 <= cur_team_idx < len(names):
                        self.team_combo.current(cur_team_idx)
                        try:
                            self.player_team_combo.current(cur_team_idx)
                        except Exception:
                            pass
                        try:
                            self.t_teamname.set(names[cur_team_idx])
                        except Exception:
                            pass
            except Exception:
                pass

            try:
                self.status_var.set('Team Name staged (remember to Save).')
            except Exception:
                pass
        except Exception as e:
            try:
                messagebox.showerror('Team Names', f'Failed to stage Team Name change:\n{e}')
            except Exception:
                pass
        return




    # ------------------------------
    # Treeview sorting helpers
    # ------------------------------
    def _tv_parse_number(self, s):
        """Best-effort numeric parse for treeview sorting."""
        if s is None:
            return None
        s = str(s).strip()
        if not s:
            return None
        # common display adornments
        s = s.replace(',', '')
        if s.endswith('%'):
            s = s[:-1]
        try:
            return float(s)
        except Exception:
            return None

    def _make_treeview_sortable(self, tv, cols, numeric_cols=None):
        """Attach click-to-sort handlers to a ttk.Treeview."""
        if not hasattr(self, '_tv_sort_dirs'):
            self._tv_sort_dirs = {}
        if not hasattr(self, '_tv_numeric_cols'):
            self._tv_numeric_cols = {}
        self._tv_sort_dirs.setdefault(id(tv), {})
        self._tv_numeric_cols[id(tv)] = set(numeric_cols or [])

        for c in cols:
            # keep existing heading text, only add command
            tv.heading(c, command=lambda _c=c, _tv=tv: self._treeview_sort(_tv, _c))

    def _treeview_sort(self, tv, col):
        """Sort a treeview by column, toggling ascending/descending."""
        dirs = getattr(self, '_tv_sort_dirs', {}).setdefault(id(tv), {})
        numeric_cols = getattr(self, '_tv_numeric_cols', {}).get(id(tv), set())
        descending = bool(dirs.get(col, False))

        items = []
        for k in tv.get_children(''):
            v = tv.set(k, col)
            items.append((v, k))

        if col in numeric_cols:
            def keyfn(t):
                n = self._tv_parse_number(t[0])
                # None sorts last in ascending
                return (n is None, n if n is not None else 0.0)
        else:
            def keyfn(t):
                return str(t[0]).lower()

        items.sort(key=keyfn, reverse=descending)

        for i, (_v, k) in enumerate(items):
            tv.move(k, '', i)

        # toggle for next click
        dirs[col] = not descending


    # --- Advanced: Save Repository ------------------------------------------------

    # Patch 3 (read-only): snapshot-derived fields (week + managed club) ---------

    def _sr__read_bytes(self, path: Path) -> bytes:
        try:
            return path.read_bytes()
        except Exception:
            return b""

    def _sr__read_u16le(self, data: bytes, off: int) -> int:
        if off < 0 or off + 2 > len(data):
            return 0
        return int.from_bytes(data[off:off+2], byteorder='little', signed=False)



    def _sr__read_human_manager_name(self, root: Path, suffix: str) -> str:
        """Best-effort: read human manager name from the *slot* manager file.

        Important naming rule (confirmed):
          - Base game file is MANAGER.DAT (no suffix)
          - Slot managers are MANAGER{X}.DAT where X is S/T/U/V
            * Slot S specifically is MANAGERS.DAT (MANAGER + 'S')

        Returns '' if not present.
        """
        try:
            p = self._sr__find_slot_file(root, 'MANAGER', suffix)
            if p and p.exists():
                b = self._sr__read_bytes(p)
                if len(b) >= 20:
                    name = b[0:20].decode('ascii', errors='ignore')
                    name = name.replace('\x00', '').strip()
                    return name
        except Exception:
            return ''
        return ''

    def _sr__read_u16be(self, data: bytes, off: int) -> int:
        if off < 0 or off + 2 > len(data):
            return 0
        return int.from_bytes(data[off:off+2], byteorder='big', signed=False)

    def _sr__read_ascii_fixed(self, data: bytes, off: int, size: int) -> str:
        if off < 0 or off + size > len(data):
            return ""
        raw = data[off:off+size]
        try:
            s = raw.decode('ascii', errors='ignore')
        except Exception:
            s = ""
        # strip NULLs and trailing spaces
        s = s.replace('\x00', '').rstrip(' ')
        return s.strip()

    def _sr__snapshot_root(self, snap_dir: Path) -> Path:
        """Return folder that holds snapshot DATs (either snap_dir/files or snap_dir)."""
        try:
            fr = snap_dir / 'files'
            if fr.exists() and fr.is_dir():
                return fr
        except Exception:
            pass
        return snap_dir


    def _sr__parse_misc_scheduler(self, misc: bytes) -> dict:
        """Parse small scheduler fields we currently understand from MISC*.DAT.

        Known/used offsets:
          0x0000 u16le  calendar week
          0x0002 u16le  calendar/event cursor
          0x0006..0x0007  euro competition selector code
          0x0009         domestic cup ladder index
          0x000A         domestic cup phase (FA round counter once FA begins)
        """
        try:
            week = self._sr__read_u16le(misc, 0x0000)
            event_ctr = self._sr__read_u16le(misc, 0x0002)
            euro_code = (misc[0x0006], misc[0x0007]) if len(misc) > 0x0007 else (0, 0)
            dom_stage = misc[0x0009] if len(misc) > 0x0009 else 0
            dom_phase = misc[0x000A] if len(misc) > 0x000A else 0
            return {
                'week': int(week),
                'event': int(event_ctr),
                'euro_code': (int(euro_code[0]), int(euro_code[1])),
                'dom_stage': int(dom_stage),
                'dom_phase': int(dom_phase),
            }
        except Exception:
            return {'week': 0, 'event': 0, 'euro_code': (0, 0), 'dom_stage': 0, 'dom_phase': 0}

    def _sr__classify_competition(self, sched: dict, label_hint: str = '') -> dict:
        """Classify the current calendar event for UI (league vs cups/europe/playoffs).

        This is for *display only* and intentionally conservative.
        """
        hint = (label_hint or '').upper()
        euro_map = {
            (2, 2): ('UEFA Cup', ''),
            (2, 3): ('Cup Winners Cup', ''),
            (3, 3): ('EC Cup', ''),
        }
        try:
            if 'PLAYOFF' in hint:
                return {'kind': 'playoff', 'competition': 'Playoffs', 'stage': '', 'is_league': False}
            euro_code = tuple(sched.get('euro_code') or (0, 0))
            if euro_code in euro_map and ('UEFA' in hint or 'cwc' in hint or 'EC' in hint or 'EURO' in hint):
                comp, stage = euro_map[euro_code]
                return {'kind': 'euro', 'competition': comp, 'stage': stage, 'is_league': False}

            dom_phase = int(sched.get('dom_phase') or 0)
            dom_stage = int(sched.get('dom_stage') or 0)
            if dom_phase > 0:
                # FA Cup rounds: phase increments as the FA progresses.
                # We only have strong anchors for late phases.
                stage_map = {7: 'Semi-Final', 8: 'Final'}
                st = stage_map.get(dom_phase) or f"Round {dom_phase}"
                return {'kind': 'domestic', 'competition': 'FA Cup', 'stage': st, 'is_league': False}
            if dom_stage > 0:
                # League Cup phase. Stage values are still being fully mapped.
                stage_map = {1: 'Round 1', 3: 'Round 3', 6: 'Quarter-Final'}
                st = stage_map.get(dom_stage) or f"Stage {dom_stage}"
                return {'kind': 'domestic', 'competition': 'League Cup', 'stage': st, 'is_league': False}

            week = int(sched.get('week') or 0)
            st = f"Week {week}" if week else ''
            return {'kind': 'league', 'competition': 'League', 'stage': st, 'is_league': True}
        except Exception:
            return {'kind': 'league', 'competition': 'League', 'stage': '', 'is_league': True}


    def _sr__find_slot_file(self, root: Path, stem: str, suffix: str) -> Optional[Path]:
        """Return the path for a slot file in snapshot root.

        Supports naming variants seen in the wild:
          - STEMS.DAT where stem already ends with the suffix letter (e.g., MANAGERS.DAT)
          - STEM_S.DAT underscore form (e.g., MISC_S.DAT)
          - normal STEMS.DAT (e.g., TEAM1S.DAT)
        """
        try:
            if not root or not root.exists() or not suffix:
                return None
            suf = str(suffix).upper()
            st = str(stem).upper().rstrip('.DAT')
            # Preference order matters when both naming styles exist.
            # In the wild, MISC commonly appears as both MISCS.DAT and MISC_S.DAT;
            # the underscore form is the authoritative slot file.
            if st == 'MISC':
                candidates = [
                    f"{st}_{suf}.DAT",
                    f"{st}{suf}.DAT",
                ]
            else:
                candidates = [
                    f"{st}{suf}.DAT",
                    f"{st}_{suf}.DAT",
                ]
            # Some installs use plural MANAGERS.DAT, but that still matches MANAGER+S
            # so it is already covered by MANAGER{suf}.DAT.

            # Case-insensitive lookup
            name_to_path = {p.name.upper(): p for p in root.iterdir() if p.is_file()}
            for nm in candidates:
                p = name_to_path.get(nm.upper())
                if p is not None:
                    return p
        except Exception:
            return None
        return None

    def _sr__live_root(self) -> Path:
        """Return the live DATA folder path (folder containing this script)."""
        try:
            return Path(__file__).resolve().parent
        except Exception:
            return Path.cwd()

    def _sr__find_live_slot_file(self, stem: str, suffix: str) -> Optional[Path]:
        """Find a slot file in the live DATA folder using the same rules as snapshots."""
        try:
            return self._sr__find_slot_file(self._sr__live_root(), stem, suffix)
        except Exception:
            return None

    def _sr__detect_slot_suffix(self, root: Path) -> str:
        """Detect S/T/U/V present in snapshot by inspecting filenames."""
        try:
            if not root or not root.exists():
                return ""
            for suf in ("S","T","U","V"):
                # strong signals
                if self._sr__find_slot_file(root, 'MANAGER', suf) or self._sr__find_slot_file(root, 'MISC', suf):
                    return suf
                for stem in ('TEAM1','TEAM2','PLAYER1','PLAYER2','FIXT1','FIXT2','FIX_EUR'):
                    if self._sr__find_slot_file(root, stem, suf):
                        return suf
        except Exception:
            pass
        return ""

    

    def _sr__validate_bundle(self, root: Path, suf: str, is_live: bool = False) -> dict:
        """Validate required/optional files for suffix under root."""
        try:
            suf=(suf or '').strip().upper()[:1]
            if suf not in ('S','T','U','V'):
                return {'ok_required': False, 'missing_required': ['<invalid suffix>'], 'missing_optional': []}

            required=['TEAM1','TEAM2','PLAYER1','PLAYER2','FIXT1','FIXT2','MISC','MANAGER']
            optional=['FIX_EUR']

            missing_req=[]
            missing_opt=[]

            def find(stem):
                if is_live:
                    return self._sr__find_live_slot_file(stem, suf)
                return self._sr__find_slot_file(root, stem, suf)

            for stem in required:
                p=find(stem)
                if not (p and p.exists()):
                    if stem=='MISC':
                        missing_req.append(f'MISC_{suf}.DAT')
                    elif stem=='MANAGER':
                        missing_req.append('MANAGERS.DAT' if suf=='S' else f'MANAGER{suf}.DAT')
                    else:
                        missing_req.append(f'{stem}{suf}.DAT')

            for stem in optional:
                p=find(stem)
                if not (p and p.exists()):
                    missing_opt.append(f'{stem}{suf}.DAT')

            return {
                'ok_required': len(missing_req)==0,
                'missing_required': missing_req,
                'missing_optional': missing_opt,
            }
        except Exception:
            return {'ok_required': False, 'missing_required': ['<validation error>'], 'missing_optional': []}

    def _sr__status_prefix(self, v: dict) -> str:
        """Return prefix symbol based on validator output."""
        try:
            ok=bool(v.get('ok_required')) if isinstance(v, dict) else True
            if not ok:
                return '\u2717 '
            if isinstance(v, dict) and v.get('missing_optional'):
                return '\u26A0 '
            return '\u2713 '
        except Exception:
            return '\u2022 '

    def _sr__parse_team_record(self, block: bytes) -> dict:
        """Parse confirmed TEAM record fields (0x200 block)."""
        try:
            takeover = self._sr__read_u16le(block, 0x14)
            human_mgr = self._sr__read_ascii_fixed(block, 0x16, 20)
            npc_mgr = self._sr__read_ascii_fixed(block, 0x00, 20)
            stadium = self._sr__read_ascii_fixed(block, 0x2A, 16)
            city = self._sr__read_ascii_fixed(block, 0x3A, 16)
            nick = self._sr__read_ascii_fixed(block, 0x4A, 16)
            rep = block[0x9B] if 0x9B < len(block) else 0
            budget_k = self._sr__read_u16be(block, 0xDC)
            teamid = block[0x99] if 0x99 < len(block) else 0
            return {
                'takeover': takeover,
                'human_mgr': human_mgr,
                'npc_mgr': npc_mgr,
                'stadium': stadium,
                'city': city,
                'nick': nick,
                'rep': int(rep),
                'budget_k': int(budget_k),
                'teamid': int(teamid),
            }
        except Exception:
            return {}

    def _sr__identify_managed_club(self, root: Path, suffix: str) -> Tuple[dict, str]:
        """Return (club_info, division) derived from MANAGER + TEAM files.

        club_info includes stadium/city/nick/rep/budget and manager fields.
        division is 'Premier' if in TEAM1, else 'First Division'.
        """
        club_info: dict = {}
        division = ''
        if not suffix:
            return club_info, division

        mgr_path = self._sr__find_slot_file(root, 'MANAGER', suffix) or (root / f'MANAGER{suffix}.DAT')
        team1_path = self._sr__find_slot_file(root, 'TEAM1', suffix) or (root / f'TEAM1{suffix}.DAT')
        team2_path = self._sr__find_slot_file(root, 'TEAM2', suffix) or (root / f'TEAM2{suffix}.DAT')
        if not mgr_path.exists() or (not team1_path.exists() and not team2_path.exists()):
            return club_info, division

        mgr_data = self._sr__read_bytes(mgr_path)
        manager_name = self._sr__read_ascii_fixed(mgr_data, 0x00, 20)

        def scan_teamfile(path: Path, count: int, div_label: str) -> Optional[dict]:
            data = self._sr__read_bytes(path)
            if not data:
                return None
            rec_size = 0x200
            first_takeover = None
            for i in range(count):
                off = i * rec_size
                if off + rec_size > len(data):
                    break
                rec = data[off:off+rec_size]
                info = self._sr__parse_team_record(rec)
                if not info:
                    continue
                # Record ordinal within TEAM1/TEAM2 for UI reference only.
                # Do NOT assume this equals a FIXT team reference.
                info['team_slot'] = i
                info['division'] = div_label
                if first_takeover is None and info.get('takeover', 0) != 0:
                    first_takeover = info
                if manager_name and info.get('human_mgr', '') and info.get('human_mgr', '').upper() == manager_name.upper():
                    return info
            return first_takeover

        found = None
        if team1_path.exists():
            found = scan_teamfile(team1_path, 22, 'Premier')
        if found is None and team2_path.exists():
            found = scan_teamfile(team2_path, 24, 'First Division')

        if found:
            club_info = dict(found)
            division = str(found.get('division') or '')
            club_info['manager_name'] = manager_name
        return club_info, division

    # Patch 4 (read-only): FIXT parsing + table + last/next --------------------

    def _sr__derive_table_from_team_counters(self, root: Path, suf: str, div: str):
        """Derive league table directly from TEAM*.DAT season counters.

        Observed in TEAM records (0x200):
          0xA0 PLY
          0xA1-0xA5 Home (W,D,L,FOR,AGT)
          0xA6-0xAA Away (W,D,L,FOR,AGT)
          0xAC PTS
        This matches the in-game league table and is immune to cup-week scheduling.

        Returns: list of rows [{'teamid', 'Ply','Pts','GD','GF','GA','Pos'}, ...]
        """
        try:
            if not suf:
                return None
            if div == 'Premier':
                team_path = self._sr__find_slot_file(root, 'TEAM1', suf)
                teams_expected = 22
            else:
                team_path = self._sr__find_slot_file(root, 'TEAM2', suf)
                teams_expected = 24
            if not (team_path and team_path.exists()):
                return None
            data = self._sr__read_bytes(team_path)
            rec_size = 0x200
            n = len(data) // rec_size
            if n < 1:
                return None

            rows = []
            for i in range(n):
                rec = data[i*rec_size:(i+1)*rec_size]
                # TeamID at 0x99 (confirmed unique)
                teamid = rec[0x99]
                ply = rec[0xA0]
                hw, hd, hl, hgf, hga = rec[0xA1], rec[0xA2], rec[0xA3], rec[0xA4], rec[0xA5]
                aw, ad, al, agf, aga = rec[0xA6], rec[0xA7], rec[0xA8], rec[0xA9], rec[0xAA]
                pts = rec[0xAC]
                gf = int(hgf) + int(agf)
                ga = int(hga) + int(aga)
                gd = gf - ga
                # Only include plausible league rows (avoid empty padding records)
                if ply == 0 and pts == 0 and gf == 0 and ga == 0:
                    continue
                rows.append({
                    'teamid': int(teamid),
                    'Ply': int(ply),
                    'W': int(hw) + int(aw),
                    'D': int(hd) + int(ad),
                    'L': int(hl) + int(al),
                    'Pts': int(pts),
                    'GF': gf,
                    'GA': ga,
                    'GD': gd,
                })

            # Sort like typical TM table: points desc, GD desc, GF desc, then teamid asc for stability
            rows.sort(key=lambda r: (-r.get('Pts',0), -r.get('GD',0), -r.get('GF',0), r.get('teamid',0)))
            for j, r in enumerate(rows, start=1):
                r['Pos'] = j
            return rows
        except Exception:
            return None


    def _sr__teamid_to_clubname(self, teamid: int) -> str:
        """Resolve TeamID (TEAM record 0x99) to a display club name.

        Uses the editor's existing routing maps (TeamID -> CLUBS index -> name).
        Falls back to a stable placeholder if unavailable.
        """
        try:
            # Ensure identity maps exist if available in this build
            if hasattr(self, '_ensure_clubs_teamid_identity_map'):
                try:
                    self._ensure_clubs_teamid_identity_map()
                except Exception:
                    pass

            tid_to_clubs = getattr(self, 'teamid_to_clubs_index', None)
            all_clubs = getattr(self, 'all_clubs', None)
            if isinstance(tid_to_clubs, dict) and isinstance(all_clubs, list):
                ci = tid_to_clubs.get(int(teamid))
                if ci is not None and 0 <= int(ci) < len(all_clubs):
                    nm = all_clubs[int(ci)][0]
                    nm = str(nm or '').strip()
                    if nm:
                        return nm
        except Exception:
            pass
        return f"TeamID {int(teamid)}"

    # WARNING: Uses division-local indices. MUST NOT be used by Fixtures Tab.
    def _sr__load_div_teamids(self, root: Path, suffix: str, division: str) -> List[int]:
        """Return list mapping division-local team index -> TeamID.

        IMPORTANT: FIXT home/away bytes are division-local indices.
        This MUST use the slot-specific TEAM file (TEAM1{suffix}.DAT / TEAM2{suffix}.DAT),
        never the base TEAM*.DAT.
        """
        try:
            if not suffix:
                return []
            suf = str(suffix).upper()[:1]
            if division == 'Premier':
                stem = 'TEAM1'
                count = 22
            else:
                stem = 'TEAM2'
                count = 24

            # Live DATA vs snapshot root
            try:
                live_root = self._sr__live_root()
            except Exception:
                live_root = None

            if live_root is not None and Path(root) == Path(live_root):
                path = self._sr__find_live_slot_file(stem, suf)
            else:
                path = self._sr__find_slot_file(Path(root), stem, suf)

            if not (path and path.exists()):
                path = Path(root) / f"{stem}{suf}.DAT"

            data = self._sr__read_bytes(path)
            if not data:
                return []
            rec_size = 0x200
            out: List[int] = []
            for i in range(int(count)):
                off = i * rec_size
                if off + rec_size > len(data):
                    break
                rec = data[off:off+rec_size]
                tid = rec[0x99] if 0x99 < len(rec) else 0
                out.append(int(tid))
            return out
        except Exception:
            return []

    def _sr__parse_fixt_rounds(self, fixt_path: Path, matches_per_round: int, played_guess: int = 0) -> List[List[Tuple[int,int,int,int,int]]]:
        """Parse league FIXT into 42 rounds deterministically.

        Canonical (proven) layout for league FIXT1/FIXT2 in saves:
          - match record = 4 bytes: home_idx, away_idx, home_goals, away_goals
          - ordered strictly by rounds: 42 rounds * matches_per_round
        No autodetection, no heuristics. The season/progress comes from MISC.

        Returns rounds[round_idx] = list of (home_idx, away_idx, hg, ag, flags)
        where flags is always 0 for league FIXT records.
        """
        data = self._sr__read_bytes(fixt_path)
        if not data:
            return []
        rec_len = 4
        total_matches = 42 * int(matches_per_round)
        need = total_matches * rec_len
        if len(data) < need:
            return []
        # Some installs may append extra blocks; the canonical league block is the first packed season segment.
        data = data[:need]

        rounds: List[List[Tuple[int,int,int,int,int]]] = []
        idx = 0
        for _round in range(42):
            matches: List[Tuple[int,int,int,int,int]] = []
            for _m in range(int(matches_per_round)):
                h = data[idx]
                a = data[idx+1]
                hg = data[idx+2]
                ag = data[idx+3]
                matches.append((int(h), int(a), int(hg), int(ag), 0))
                idx += rec_len
            rounds.append(matches)
        return rounds

    def _sr__played_round_count(self, rounds: List[List[Tuple[int,int,int,int,int]]]) -> int:
        """Legacy/diagnostic: count "dirty" rounds in FIXT.

        A dirty round is any round where at least one match has a non-zero score byte.
        This can overcount if the FIXT stream contains extra result-bearing blocks or
        garbage beyond the true league schedule.

        Kept for debug visibility.
        """
        last_played = -1
        for r, matches in enumerate(rounds):
            if any((hg != 0 or ag != 0) for (_h,_a,hg,ag,_f) in matches):
                last_played = r
        return max(0, last_played + 1)


    
    def _sr__load_calendar_mapping(self) -> dict:
        """Load TM calendar mapping CSV.

        Expected format:
          Column A: league week number (1..46)
          Columns B/C/D: optional post-league events (LC/FA/UEFA/cwc/EC/PLAYOFFS) for that week.

        Returns dict with:
          weeks: {week:int -> [event1,event2,event3] (strings, may be empty)}
          events_per_week: {week:int -> int}  # 1 + number of non-empty events
          week_start_event: {week:int -> int} # inclusive, 0-based
          week_end_event: {week:int -> int}   # inclusive, 0-based
          total_events: int
        """
        if hasattr(self, "_sr_calendar_cache") and isinstance(getattr(self, "_sr_calendar_cache"), dict):
            return getattr(self, "_sr_calendar_cache")

        # Candidate filenames (user-provided + normalized)
        candidates = [
            "TM Calender Mapping - Sheet1.csv",
            "TM Calendar Mapping - Sheet1.csv",
            "TM_Calendar_Mapping.csv",
            "TM_Calender_Mapping.csv",
        ]

        base_dir = None
        try:
            base_dir = Path(self.data_dir)  # type: ignore[attr-defined]
        except Exception:
            try:
                base_dir = self._sr__live_root()
            except Exception:
                base_dir = None

        csv_path = None
        for name in candidates:
            try:
                p = (base_dir / name) if base_dir else Path(name)
                if p.exists():
                    csv_path = p
                    break
            except Exception:
                continue

        weeks: dict[int, list[str]] = {}
        events_per_week: dict[int, int] = {}
        week_start_event: dict[int, int] = {}
        week_end_event: dict[int, int] = {}
        total_events = 0

        if csv_path is None:
            self._sr_calendar_cache = {
                "csv_path": None,
                "weeks": weeks,
                "events_per_week": events_per_week,
                "week_start_event": week_start_event,
                "week_end_event": week_end_event,
                "total_events": total_events,
            }
            return self._sr_calendar_cache

        try:
            import csv as _csv
            with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
                reader = _csv.reader(f)
                rows = list(reader)
        except Exception:
            rows = []

        # Detect header row: if first cell is non-numeric, skip it
        def _to_int(s: str) -> Optional[int]:
            """Parse week number from CSV cell.

            Accepts values like "39", "Week39", "Week 39", "WEEK_39".
            Returns the first integer found, else None.
            """
            try:
                s2 = (s or "").strip()
                if not s2:
                    return None
                # Fast path: pure int
                try:
                    return int(s2)
                except Exception:
                    pass
                m = re.search(r"(\d+)", s2)
                if not m:
                    return None
                return int(m.group(1))
            except Exception:
                return None

        start_row = 0
        if rows:
            if _to_int(rows[0][0] if rows[0] else "") is None:
                start_row = 1

        for r in rows[start_row:]:
            if not r:
                continue
            w = _to_int(r[0] if len(r) > 0 else "")
            if w is None:
                continue
            evs = []
            for ci in (1, 2, 3):
                if len(r) > ci:
                    v = (r[ci] or "").strip()
                    if v:
                        evs.append(v)
            weeks[int(w)] = evs

        # Build cumulative event ranges (0-based event_ctr)
        # One league event per week + len(evs) post-league events.
        cur = 0
        for w in sorted(weeks.keys()):
            cnt = 1 + len(weeks[w])
            events_per_week[w] = cnt
            week_start_event[w] = cur
            week_end_event[w] = cur + cnt - 1
            cur += cnt
        total_events = cur

        self._sr_calendar_cache = {
            "csv_path": str(csv_path),
            "weeks": weeks,
            "events_per_week": events_per_week,
            "week_start_event": week_start_event,
            "week_end_event": week_end_event,
            "total_events": total_events,
        }
        return self._sr_calendar_cache


    def _sr__calendar_subevent(self, week: int, event_ctr: int) -> Tuple[int, Optional[int], Optional[int], Optional[int]]:
        """Return (subevent_index, week_start, week_end, events_in_week) using the calendar mapping.

        subevent_index:
          0 => league event for that week
          1.. => post-league cup/euro/playoff events that occur after the league match in that week
        """
        try:
            w = int(week)
        except Exception:
            w = 0
        try:
            e = int(event_ctr)
        except Exception:
            e = 0

        cal = self._sr__load_calendar_mapping()
        ws = cal.get("week_start_event", {}).get(w)
        we = cal.get("week_end_event", {}).get(w)
        cnt = cal.get("events_per_week", {}).get(w)

        if ws is None or we is None or cnt is None:
            return 0, None, None, None

        sub = e - int(ws)
        # Clamp into range so weird counters don't explode selection
        if sub < 0:
            sub = 0
        if sub >= int(cnt):
            sub = int(cnt) - 1 if int(cnt) > 0 else 0

        return int(sub), int(ws), int(we), int(cnt)


    def _sr__select_fixt_block_offset(self, data: bytes, mpr: int,
                                     expected_pts: List[int],
                                     expected_gf: List[int],
                                     expected_ga: List[int],
                                     ply: int) -> int:
        """Select correct season-sized FIXT block by matching TEAM counters."""
        if not data or mpr not in (11, 12):
            return 0

        nteams = 22 if mpr == 11 else 24
        rounds_count = 42 if mpr == 11 else 46
        rec_len = 4
        block_size = rounds_count * mpr * rec_len

        if len(data) < block_size:
            return 0

        try:
            ply = int(ply)
        except Exception:
            ply = 0
        ply = max(0, min(ply, rounds_count))

        candidates: List[int] = []

        if 0 + block_size <= len(data):
            candidates.append(0)
        if 4 + block_size <= len(data):
            candidates.append(4)

        off = 0
        while off + block_size <= len(data):
            if off not in candidates:
                candidates.append(off)
            off += block_size

        for off in range(0, min(256, len(data) - block_size + 1), 4):
            if off not in candidates:
                candidates.append(off)

        best_off = 0
        best_score: Optional[int] = None

        for off in candidates:
            block = data[off:off + block_size]
            h0 = block[0]
            a0 = block[1]
            if h0 >= nteams or a0 >= nteams or h0 == a0:
                continue

            pts = [0] * nteams
            gf = [0] * nteams
            ga = [0] * nteams

            idx = 0
            ok = True

            for _r in range(ply):
                for _m in range(mpr):
                    h = block[idx]
                    a = block[idx + 1]
                    hg = block[idx + 2]
                    ag = block[idx + 3]
                    idx += 4

                    if h >= nteams or a >= nteams or h == a:
                        ok = False
                        break

                    gf[h] += hg; ga[h] += ag
                    gf[a] += ag; ga[a] += hg

                    if hg > ag:
                        pts[h] += 3
                    elif ag > hg:
                        pts[a] += 3
                    else:
                        pts[h] += 1
                        pts[a] += 1
                if not ok:
                    break

            if not ok:
                continue

            score = 0
            for i in range(nteams):
                ep = expected_pts[i] if i < len(expected_pts) else 0
                egf = expected_gf[i] if i < len(expected_gf) else 0
                ega = expected_ga[i] if i < len(expected_ga) else 0
                score += abs(pts[i] - ep) * 10
                score += abs((gf[i] - ga[i]) - (egf - ega)) * 2

            if best_score is None or score < best_score:
                best_score = score
                best_off = off

            if score == 0:
                return off

        return best_off

    def _sr__parse_fixt_rounds_aligned(self, fixt_path: Path, mpr: int,
                                      expected_pts: List[int],
                                      expected_gf: List[int],
                                      expected_ga: List[int],
                                      ply: int,
                                      dbg_lines: Optional[List[str]] = None) -> List[List[Tuple[int,int,int,int,int]]]:
        """Parse FIXT rounds using the best-matching season block."""
        data = self._sr__read_bytes(fixt_path)
        if not data:
            return []

        rounds_count = 42 if mpr == 11 else 46
        block_size = rounds_count * mpr * 4

        off = self._sr__select_fixt_block_offset(data, mpr, expected_pts, expected_gf, expected_ga, ply)
        if dbg_lines is not None:
            try:
                dbg_lines.append(f'fixt_block_offset: 0x{off:04X}')
            except Exception:
                pass

        if off + block_size > len(data):
            off = 0
        block = data[off:off + block_size]

        rounds: List[List[Tuple[int,int,int,int,int]]] = []
        idx = 0
        for _r in range(rounds_count):
            matches: List[Tuple[int,int,int,int,int]] = []
            for _m in range(mpr):
                h = block[idx]
                a = block[idx + 1]
                hg = block[idx + 2]
                ag = block[idx + 3]
                matches.append((int(h), int(a), int(hg), int(ag), 0))
                idx += 4
            rounds.append(matches)

        return rounds


    def _sr__played_league_round_count_validated(self, rounds: List[List[Tuple[int,int,int,int,int]]], nteams: int) -> int:
        """Count played *league* rounds using structural validation.

        A round counts as a league round if the set of team indices appearing across the
        round is exactly {0..nteams-1} (each team plays exactly once).

        A validated league round counts as *played* if any match has a non-zero score.

        Returns: number of validated played league rounds (0..42).
        """
        want = set(range(int(nteams)))
        last_played = -1
        for r, matches in enumerate(rounds):
            seen = []
            ok = True
            for h,a,hg,ag,_f in matches:
                if h < 0 or a < 0 or h >= nteams or a >= nteams:
                    ok = False
                    break
                seen.append(int(h)); seen.append(int(a))
            if not ok:
                continue
            if set(seen) != want:
                continue
            # each appears exactly once
            if any(seen.count(t) != 1 for t in want):
                continue
            if any((hg != 0 or ag != 0) for (_h,_a,hg,ag,_f) in matches):
                last_played = r
        return max(0, last_played + 1)

    def _sr__round_is_plausible_league(self, matches: List[Tuple[int,int,int,int,int]], nteams: int) -> bool:
        """Relaxed league-round classifier.

        The strict validator (each team appears exactly once) fails late-season when
        league fixtures are shifted around cup/euro weeks. For repository display we
        need a looser filter that still rejects obvious non-league garbage.

        A round is considered *plausible league* if:
        - all indices are within 0..nteams-1
        - the chunk contains "enough" unique teams (>= nteams-2)
        - no team appears more than twice within the chunk
        - no pairing repeats within the chunk
        """
        nteams = int(nteams)
        if nteams <= 0:
            return False

        seen = []
        pairings = set()
        for h, a, _hg, _ag, _f in matches:
            if h < 0 or a < 0 or h >= nteams or a >= nteams:
                return False
            seen.append(int(h))
            seen.append(int(a))
            p = (int(h), int(a))
            if p in pairings:
                return False
            pairings.add(p)

        uniq = set(seen)
        if len(uniq) < max(1, nteams - 2):
            return False
        # reject extreme duplicates
        for t in uniq:
            if seen.count(t) > 2:
                return False
        return True

    def _sr__filter_plausible_league_rounds(self, rounds: List[List[Tuple[int,int,int,int,int]]], nteams: int) -> List[List[Tuple[int,int,int,int,int]]]:
        """Return only rounds that look like league rounds (relaxed)."""
        out = []
        for matches in rounds:
            if self._sr__round_is_plausible_league(matches, nteams):
                out.append(matches)
        return out

    def _sr__rechunk_league_rounds_from_stream(self, rounds: List[List[Tuple[int,int,int,int,int]]], nteams: int, matches_per_round: int) -> List[List[Tuple[int,int,int,int,int]]]:
        """Re-chunk the FIXT match stream into league rounds.

        The file is stored as 42 * matches_per_round * 4 bytes, but late-season the
        implicit "round" boundaries can drift when fixtures are shifted around cup/euro
        weeks. A strict "each team appears exactly once" validator can undercount.

        This routine flattens the match stream and re-forms rounds by accumulating matches
        until either:
          - we have `matches_per_round` matches, or
          - adding a match would cause a team to appear twice in the current round.

        Matches with out-of-range indices are ignored.
        """
        nteams = int(nteams)
        mpr = int(matches_per_round)
        if nteams <= 0 or mpr <= 0:
            return []

        flat: List[Tuple[int,int,int,int,int]] = []
        for rm in rounds:
            flat.extend(rm)

        out: List[List[Tuple[int,int,int,int,int]]] = []
        cur: List[Tuple[int,int,int,int,int]] = []
        used = set()

        for h,a,hg,ag,f in flat:
            if h < 0 or a < 0 or h >= nteams or a >= nteams:
                continue
            # if this pairing would collide, start a new round
            if h in used or a in used:
                if len(cur) == mpr:
                    out.append(cur)
                cur = []
                used = set()
            cur.append((h,a,hg,ag,f))
            used.add(h); used.add(a)
            if len(cur) == mpr:
                out.append(cur)
                cur = []
                used = set()

        return out

    def _sr__derive_table(self, rounds: List[List[Tuple[int,int,int,int,int]]], played_rounds: int, division_teamids: List[int]) -> List[dict]:
        """Compute WDL/GF/GA/Pts for a division from played rounds.

        - `rounds` contains (home_idx, away_idx, hg, ag, flags)
        - `division_teamids` maps division-local index -> TeamID (0x99)

        Stats are keyed by TeamID to comply with the One Resolver rule.
        """
        idx_to_tid = [int(t) for t in (division_teamids or [])]
        div_set = set(idx_to_tid)
        stats_by_tid = {int(t): {'P':0,'W':0,'D':0,'L':0,'GF':0,'GA':0,'Pts':0} for t in div_set}

        for r in range(min(played_rounds, len(rounds))):
            for home_idx, away_idx, hg, ag, _fl in rounds[r]:
                if home_idx < 0 or away_idx < 0:
                    continue
                if home_idx >= len(idx_to_tid) or away_idx >= len(idx_to_tid):
                    continue
                h = idx_to_tid[home_idx]
                a = idx_to_tid[away_idx]
                if h not in div_set or a not in div_set:
                    continue
                stats_by_tid[h]['P'] += 1
                stats_by_tid[a]['P'] += 1
                stats_by_tid[h]['GF'] += hg
                stats_by_tid[h]['GA'] += ag
                stats_by_tid[a]['GF'] += ag
                stats_by_tid[a]['GA'] += hg
                if hg > ag:
                    stats_by_tid[h]['W'] += 1
                    stats_by_tid[a]['L'] += 1
                    stats_by_tid[h]['Pts'] += 3
                elif hg < ag:
                    stats_by_tid[a]['W'] += 1
                    stats_by_tid[h]['L'] += 1
                    stats_by_tid[a]['Pts'] += 3
                else:
                    stats_by_tid[h]['D'] += 1
                    stats_by_tid[a]['D'] += 1
                    stats_by_tid[h]['Pts'] += 1
                    stats_by_tid[a]['Pts'] += 1

        table: List[dict] = []
        for tid in div_set:
            st = stats_by_tid.get(int(tid)) or {'P':0,'W':0,'D':0,'L':0,'GF':0,'GA':0,'Pts':0}
            row = dict(st)
            row['GD'] = row['GF'] - row['GA']
            row['teamid'] = int(tid)
            table.append(row)

        table.sort(key=lambda r: (r['Pts'], r['GD'], r['GF']), reverse=True)
        for pos, row in enumerate(table, start=1):
            row['Pos'] = pos
        return table

    def _sr__fixture_str(self, home_tid: int, away_tid: int, hg: int, ag: int, is_played: bool) -> str:
        hname = self._sr__teamid_to_clubname(int(home_tid))
        aname = self._sr__teamid_to_clubname(int(away_tid))
        if is_played:
            return f"{hname} {hg}–{ag} {aname}"
        # unplayed
        return f"{hname} vs {aname}"

    def _sr__parse_fixt_league_stream_hhaa_hgag(self, fixt: bytes, block_offset: int) -> List[Tuple[int,int,int,int,int]]:
        """Parse league fixtures/results as a linear stream of 4-byte entries: HH, AA, HG, AG.

        User-verified structure:
          - Stream begins after a 00 00 00 00 header pad (often at file start).
          - For each 4-byte entry:
              HH at +0, AA at +1, HG at +2, AG at +3
          - Entries are contiguous in file order. (League only; cups/euro handled elsewhere.)
        Returns list of tuples: (entry_index, hh, aa, hg, ag).
        """
        if fixt is None:
            return []
        off = max(0, int(block_offset or 0))

        # If caller passed 0 but file begins with 4 zeros, skip that header.
        if off == 0 and len(fixt) >= 4 and fixt[0:4] == b'\x00\x00\x00\x00':
            off = 4

        # Also tolerate a header at the requested offset.
        if off + 4 <= len(fixt) and fixt[off:off+4] == b'\x00\x00\x00\x00':
            off += 4

        out: List[Tuple[int,int,int,int,int]] = []
        i = 0
        # read to end, 4-byte stride
        n = len(fixt) - ((len(fixt) - off) % 4)
        for pos in range(off, n, 4):
            hh = fixt[pos]
            aa = fixt[pos+1]
            hg = fixt[pos+2]
            ag = fixt[pos+3]
            out.append((i, int(hh), int(aa), int(hg), int(ag)))
            i += 1
        return out

    # WARNING: Uses division-local indices and TEAM.Ply logic. NOT FIXTURES-SAFE.
    def _sr__last_next_league_by_team_ply(self, fixt: bytes, block_offset: int, managed_tid: int, division_teamids: List[int], team_ply: int) -> Tuple[str, str]:
        """Derive league last/next fixture for managed team using TEAM.Ply + linear FIXT stream.

        Key idea:
          - TEAM.Ply is authoritative number of league games completed.
          - FIXT league stream is ordered; the Nth occurrence of the managed division-index corresponds to the Nth league match.
        This avoids calendar/event drift and does not require any cup/euro resolution.
        """
        last_s = ''
        next_s = ''
        self._sr__lastnext_last_r = None
        self._sr__lastnext_next_r = None
        self._sr__lastnext_last_dbg = ''
        self._sr__lastnext_next_dbg = ''

        tid = int(managed_tid)
        idx_to_tid = [int(t) for t in (division_teamids or [])]
        # managed division index (0..len-1)
        managed_idx = -1
        try:
            managed_idx = idx_to_tid.index(tid)
        except Exception:
            managed_idx = -1

        if managed_idx < 0:
            return '', ''

        stream = self._sr__parse_fixt_league_stream_hhaa_hgag(fixt, block_offset)
        club_matches: List[Tuple[int,int,int,int,int]] = []
        for entry_idx, hh, aa, hg, ag in stream:
            if hh == managed_idx or aa == managed_idx:
                club_matches.append((entry_idx, hh, aa, hg, ag))

        ply = max(0, int(team_ply or 0))

        def idx_to_teamid(idx: int) -> int:
            if idx < 0 or idx >= len(idx_to_tid):
                return -1
            return int(idx_to_tid[idx])

        # Last played league match: index ply-1
        if ply > 0 and (ply - 1) < len(club_matches):
            entry_idx, hh, aa, hg, ag = club_matches[ply - 1]
            h_tid = idx_to_teamid(hh)
            a_tid = idx_to_teamid(aa)
            if h_tid != -1 and a_tid != -1:
                last_s = self._sr__fixture_str(h_tid, a_tid, hg, ag, True)
                try:
                    self._sr__lastnext_last_r = int(ply - 1)
                    hname = self._sr__teamid_to_clubname(int(h_tid))
                    aname = self._sr__teamid_to_clubname(int(a_tid))
                    self._sr__lastnext_last_dbg = f"{hh}->{h_tid} {hname} {hg}-{ag} {aa}->{a_tid} {aname} (entry={entry_idx})"
                except Exception:
                    pass

        # Next league match: index ply
        if ply < len(club_matches):
            entry_idx, hh, aa, hg, ag = club_matches[ply]
            h_tid = idx_to_teamid(hh)
            a_tid = idx_to_teamid(aa)
            if h_tid != -1 and a_tid != -1:
                next_s = self._sr__fixture_str(h_tid, a_tid, hg, ag, False)
                try:
                    self._sr__lastnext_next_r = int(ply)
                    hname = self._sr__teamid_to_clubname(int(h_tid))
                    aname = self._sr__teamid_to_clubname(int(a_tid))
                    self._sr__lastnext_next_dbg = f"{hh}->{h_tid} {hname} v {aa}->{a_tid} {aname} (entry={entry_idx})"
                except Exception:
                    pass

        return last_s, next_s

    def _sr__last_next_for_team(self, rounds: List[List[Tuple[int,int,int,int,int]]], played_rounds: int, teamid: int, division_teamids: List[int]) -> Tuple[str, str]:
        last_s = ''
        next_s = ''
        # debug tracking for callers
        self._sr__lastnext_last_r = None
        self._sr__lastnext_next_r = None
        self._sr__lastnext_last_dbg = ''
        self._sr__lastnext_next_dbg = ''
        tid = int(teamid)
        idx_to_tid = [int(t) for t in (division_teamids or [])]
        div_set = set(idx_to_tid)

        def idx_to_teamid(idx: int) -> int:
            if idx < 0 or idx >= len(idx_to_tid):
                return -1
            return int(idx_to_tid[idx])

        # Last played: scan backwards through played rounds
        for r in range(min(played_rounds, len(rounds)) - 1, -1, -1):
            for home_idx, away_idx, hg, ag, _fl in rounds[r]:
                h = idx_to_teamid(int(home_idx))
                a = idx_to_teamid(int(away_idx))
                if h == -1 or a == -1:
                    continue
                if h not in div_set or a not in div_set:
                    continue
                if h == tid or a == tid:
                    last_s = self._sr__fixture_str(h, a, hg, ag, True)
                    try:
                        self._sr__lastnext_last_r = int(r)
                        hname = self._sr__teamid_to_clubname(int(h))
                        aname = self._sr__teamid_to_clubname(int(a))
                        self._sr__lastnext_last_dbg = f"{home_idx}->{h} {hname} {hg}-{ag} {away_idx}->{a} {aname}"
                    except Exception:
                        pass
                    break
            if last_s:
                break

        # Next fixture: scan forward from first unplayed round
        for r in range(played_rounds, len(rounds)):
            for home_idx, away_idx, _hg, _ag, _fl in rounds[r]:
                h = idx_to_teamid(int(home_idx))
                a = idx_to_teamid(int(away_idx))
                if h == -1 or a == -1:
                    continue
                if h not in div_set or a not in div_set:
                    continue
                if h == tid or a == tid:
                    opp_tid = a if h == tid else h
                    opp_name = self._sr__teamid_to_clubname(int(opp_tid))
                    my_name = self._sr__teamid_to_clubname(int(tid))
                    if h == tid:
                        next_s = f"{my_name} v {opp_name}"
                    else:
                        next_s = f"{opp_name} v {my_name}"
                    try:
                        self._sr__lastnext_next_r = int(r)
                        hname = self._sr__teamid_to_clubname(int(h))
                        aname = self._sr__teamid_to_clubname(int(a))
                        self._sr__lastnext_next_dbg = f"{home_idx}->{h} {hname} v {aname} <-{away_idx}->{a}"
                    except Exception:
                        pass
                    break
            if next_s:
                break
        return last_s, next_s

    def _build_save_repo_tab(self):
        """Advanced tab: Save Repository (Patch 2 scaffolding).

        v1: UI only plus read-only listing of repository snapshot folders.
        Exports/imports will be implemented in later patches.
        """
        f = self.tab_save_repo
        # clear
        for w in list(f.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass

        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=2)
        # Default repo folder: <DATA>\snapshot (e.g. C:\Games\TacManag\DATA\snapshot)
        default_repo = self._sr__live_root() / 'snapshot'
        try:
            default_repo.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        self.save_repo_dir_var = tk.StringVar(value=str(default_repo))
        self._save_repo_items = []

        top = ttk.Frame(f)
        top.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(0, 8))
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text='Repository:').grid(row=0, column=0, sticky='w')
        ttk.Entry(top, textvariable=self.save_repo_dir_var).grid(row=0, column=1, sticky='ew', padx=(8, 8))
        ttk.Button(top, text='Browse...', command=self._save_repo_browse_dir).grid(row=0, column=2, sticky='e')
        ttk.Button(top, text='Refresh', command=self._save_repo_refresh_list).grid(row=0, column=3, sticky='e', padx=(8, 0))

        # Staged changes banner (Import/Wipe pending Save Commit)
        self.save_repo_staged_var = tk.StringVar(value='')
        staged = ttk.Frame(f)
        staged.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(0, 8))
        staged.columnconfigure(0, weight=1)
        self.lbl_repo_staged = ttk.Label(staged, textvariable=self.save_repo_staged_var)
        self.lbl_repo_staged.grid(row=0, column=0, sticky='w')


        # Left column: Save Slots + Snapshots
        left_col = ttk.Frame(f)
        left_col.grid(row=2, column=0, rowspan=2, sticky='nsew', padx=(0, 8))
        left_col.columnconfigure(0, weight=1)
        left_col.rowconfigure(1, weight=1)

        # --- Save Slots panel (live DATA)
        slots = ttk.LabelFrame(left_col, text='Save Slots (DATA)', padding=6)
        slots.grid(row=0, column=0, sticky='ew', pady=(0, 8))
        slots.columnconfigure(0, weight=1)

        self.save_slots_list = tk.Listbox(slots, height=4, exportselection=0, activestyle='none')
        self.save_slots_list.grid(row=0, column=0, sticky='ew')
        slots_sb = ttk.Scrollbar(slots, orient='vertical', command=self.save_slots_list.yview)
        slots_sb.grid(row=0, column=1, sticky='ns')
        self.save_slots_list.configure(yscrollcommand=slots_sb.set)
        self.save_slots_list.bind('<<ListboxSelect>>', lambda e: self._save_repo_on_slot_select())

        slot_btns = ttk.Frame(slots)
        slot_btns.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(8, 0))
        ttk.Button(slot_btns, text='Refresh Slots', command=self._save_repo_refresh_slots).pack(side='left')
        self.btn_slot_export = ttk.Button(slot_btns, text='Export → Repo', command=self._save_repo_export_selected_slot)
        self.btn_slot_export.pack(side='left', padx=(8, 0))
        self.btn_slot_import = ttk.Button(slot_btns, text='Import → Slot', command=self._save_repo_import_selected_snapshot_into_selected_slot)
        self.btn_slot_import.pack(side='left', padx=(8, 0))
        try:
            self.btn_slot_export.configure(state='disabled')
            self.btn_slot_import.configure(state='disabled')
        except Exception:
            pass

        # --- Snapshots panel (repository)
        left = ttk.LabelFrame(left_col, text='Snapshots', padding=6)
        left.grid(row=1, column=0, sticky='nsew')
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)

        self.save_repo_list = tk.Listbox(left, height=18, exportselection=0, activestyle='none')
        self.save_repo_list.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(left, orient='vertical', command=self.save_repo_list.yview)
        sb.grid(row=0, column=1, sticky='ns')
        self.save_repo_list.configure(yscrollcommand=sb.set)
        self.save_repo_list.bind('<<ListboxSelect>>', lambda e: self._save_repo_on_select())

        right = ttk.LabelFrame(f, text='Details', padding=6)
        right.grid(row=2, column=1, rowspan=2, sticky='nsew')
        right.columnconfigure(1, weight=1)

        self.save_repo_detail_vars = {
            # --- Details (minimal) ---
            'label': tk.StringVar(value=''),
            'exported': tk.StringVar(value=''),
            'week': tk.StringVar(value=''),
            'club': tk.StringVar(value=''),
            'manager': tk.StringVar(value=''),
            'budget': tk.StringVar(value=''),

            # --- League panel ---
            'division': tk.StringVar(value=''),
            'position': tk.StringVar(value=''),
            'points': tk.StringVar(value=''),
            'last': tk.StringVar(value=''),
            'next': tk.StringVar(value=''),

            # --- Advanced bundle validation (hidden behind Advanced toggle) ---
            'files_status': tk.StringVar(value=''),
            'missing_req': tk.StringVar(value=''),
            'missing_opt': tk.StringVar(value=''),

            # --- Cup panel (FA Cup) ---
            'fa_stage': tk.StringVar(value=''),
            'fa_status': tk.StringVar(value=''),
            'fa_prev': tk.StringVar(value=''),
            'fa_next': tk.StringVar(value=''),
            'fa_winner': tk.StringVar(value=''),

            # --- Cup panel (League Cup) ---
            'lc_stage': tk.StringVar(value=''),
            'lc_status': tk.StringVar(value=''),
            'lc_prev': tk.StringVar(value=''),
            'lc_next': tk.StringVar(value=''),
            'lc_final': tk.StringVar(value=''),
            'lc_winner': tk.StringVar(value=''),
            # --- Cup panel (UEFA Cup) ---
            'uefa_stage': tk.StringVar(value=''),
            'uefa_status': tk.StringVar(value=''),
            'uefa_prev': tk.StringVar(value=''),
            'uefa_next': tk.StringVar(value=''),
            'uefa_winner': tk.StringVar(value=''),
            # --- Cup panel (Cup Winners' Cup) ---
            'cwc_stage': tk.StringVar(value=''),
            'cwc_status': tk.StringVar(value=''),
            'cwc_prev': tk.StringVar(value=''),
            'cwc_next': tk.StringVar(value=''),
            'cwc_winner': tk.StringVar(value=''),
            # --- Cup panel (European Cup) ---
            'ec_stage': tk.StringVar(value=''),
            'ec_status': tk.StringVar(value=''),
            'ec_prev': tk.StringVar(value=''),
            'ec_next': tk.StringVar(value=''),
            'ec_winner': tk.StringVar(value=''),
        }

        row = 0

        # --- Details (minimal) ---
        details_fields = [
            ('label', 'Label'),
            ('exported', 'Exported'),
            ('week', 'Week'),
            ('club', 'Managed Club'),
            ('manager', 'Manager Name'),
            ('budget', 'Budget'),
        ]
        for key, title in details_fields:
            ttk.Label(right, text=title + ':').grid(row=row, column=0, sticky='w', padx=(0, 8), pady=2)
            ttk.Label(right, textvariable=self.save_repo_detail_vars[key]).grid(row=row, column=1, sticky='w', pady=2)
            row += 1

        # --- League Panel ---
        league = ttk.LabelFrame(right, text='League', padding=6)
        league.grid(row=row, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        league.columnconfigure(1, weight=1)

        league_fields = [
            ('division', 'Division'),
            ('position', 'Position'),
            ('points', 'Points'),
            ('last', 'Last result'),
            ('next', 'Next fixture'),
        ]
        lrow = 0
        for key, title in league_fields:
            ttk.Label(league, text=title + ':').grid(row=lrow, column=0, sticky='w', padx=(0, 8), pady=1)
            ttk.Label(league, textvariable=self.save_repo_detail_vars[key]).grid(row=lrow, column=1, sticky='w', pady=1)
            lrow += 1

        # League Table toggle + expandable table view (auto-detected division)
        try:
            btn_row = lrow
            self._league_table_visible = False
            self.btn_league_table_toggle = ttk.Button(league, text='Show League Table', command=self._sr_league_table_toggle)
            self.btn_league_table_toggle.grid(row=btn_row, column=0, sticky='w', pady=(6, 0))
            lrow += 1

            self.league_table_frame = tk.Frame(league, bd=0, highlightthickness=1, highlightbackground='#404040', highlightcolor='#404040')
            self.league_table_frame.grid(row=lrow, column=0, columnspan=2, sticky='nsew', pady=(6, 0))
            league.rowconfigure(lrow, weight=1)
            self.league_table_frame.columnconfigure(0, weight=1)
            self.league_table_frame.rowconfigure(1, weight=1)
            self.league_table_frame.rowconfigure(2, weight=0)
            # Title + boxed table (visible border)
            self.league_table_title = ttk.Label(self.league_table_frame, text='League Table', anchor='center')
            self.league_table_title.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(0, 2))

            self.league_table_box = tk.Frame(self.league_table_frame, bd=1, relief='solid')
            self.league_table_box.grid(row=1, column=0, columnspan=2, sticky='nsew')
            self.league_table_box.columnconfigure(0, weight=1)
            self.league_table_box.rowconfigure(0, weight=1)

            cols = ('Pos','Team','P','W','D','L','F','A','GD','Pts')
            self.league_table_tree = ttk.Treeview(self.league_table_box, columns=cols, show='headings', height=10)

            self.league_table_tree.heading('Pos', text='Pos')
            self.league_table_tree.heading('Team', text='Team')
            self.league_table_tree.heading('P', text='P')
            self.league_table_tree.heading('W', text='W')
            self.league_table_tree.heading('D', text='D')
            self.league_table_tree.heading('L', text='L')
            self.league_table_tree.heading('F', text='F')
            self.league_table_tree.heading('A', text='A')
            self.league_table_tree.heading('GD', text='GD')
            self.league_table_tree.heading('Pts', text='Pts')

            # Fixed-width columns for clean alignment
            self.league_table_tree.column('Pos', width=45, stretch=False, anchor='e')
            self.league_table_tree.column('Team', width=200, stretch=True, anchor='w')
            for c in ('P','W','D','L'):
                self.league_table_tree.column(c, width=40, stretch=False, anchor='e')
            for c in ('F','A','GD','Pts'):
                self.league_table_tree.column(c, width=55, stretch=False, anchor='e')

            self.league_table_tree.grid(row=0, column=0, sticky='nsew')

            self.league_table_vsb = ttk.Scrollbar(self.league_table_box, orient='vertical', command=self.league_table_tree.yview)
            self.league_table_vsb.grid(row=0, column=1, sticky='ns')
            self.league_table_hsb = ttk.Scrollbar(self.league_table_box, orient='horizontal', command=self.league_table_tree.xview)
            self.league_table_hsb.grid(row=1, column=0, sticky='ew')
            self.league_table_tree.configure(yscrollcommand=self.league_table_vsb.set, xscrollcommand=self.league_table_hsb.set)
# Footnote (legend / sanity) shown below the table, not inside it
            self.league_table_footnote = ttk.Label(self.league_table_frame, text='', anchor='w', justify='left')
            self.league_table_footnote.grid(row=2, column=0, columnspan=2, sticky='w', pady=(4, 0))

            try:
                self.league_table_frame.grid_remove()
            except Exception:
                pass
            lrow += 1
        except Exception:
            pass


        row += 1

        # --- Cup Panel (FA Cup) ---
        cup = ttk.LabelFrame(right, text='FA Cup', padding=6)
        cup.grid(row=row, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        cup.columnconfigure(1, weight=1)

        cup_fields = [
            ('fa_stage', 'Stage'),
            ('fa_status', 'Status'),
            ('fa_prev', 'Previous fixture'),
            ('fa_next', 'Next fixture'),
            ('fa_winner', 'Winner'),
        ]
        crow = 0
        for key, title in cup_fields:
            ttk.Label(cup, text=title + ':').grid(row=crow, column=0, sticky='w', padx=(0, 8), pady=1)
            ttk.Label(cup, textvariable=self.save_repo_detail_vars[key]).grid(row=crow, column=1, sticky='w', pady=1)
            crow += 1

        # FA Cup Map toggle + expandable round-blocks view
        try:
            btn_row = crow
            self._fa_map_visible = False
            self.btn_fa_map_toggle = ttk.Button(cup, text='Show FA Cup Map', command=self._sr_fa_map_toggle)
            self.btn_fa_map_toggle.grid(row=btn_row, column=0, sticky='w', pady=(6, 0))
            crow += 1

            self.fa_map_frame = ttk.Frame(cup)
            self.fa_map_frame.grid(row=crow, column=0, columnspan=2, sticky='nsew', pady=(6, 0))
            cup.rowconfigure(crow, weight=1)
            self.fa_map_frame.columnconfigure(0, weight=1)
            self.fa_map_frame.rowconfigure(0, weight=1)

            self.fa_map_tree = ttk.Treeview(self.fa_map_frame, columns=('tie',), show='tree headings', height=12)
            self.fa_map_tree.heading('#0', text='')
            self.fa_map_tree.column('#0', width=0, stretch=False)
            self.fa_map_tree.heading('tie', text='FA Cup')
            self.fa_map_tree.column('tie', width=700, stretch=True, anchor='w')
            self.fa_map_tree.grid(row=0, column=0, sticky='nsew')

            self.fa_map_vsb = ttk.Scrollbar(self.fa_map_frame, orient='vertical', command=self.fa_map_tree.yview)
            self.fa_map_vsb.grid(row=0, column=1, sticky='ns')
            self.fa_map_hsb = ttk.Scrollbar(self.fa_map_frame, orient='horizontal', command=self.fa_map_tree.xview)
            self.fa_map_hsb.grid(row=1, column=0, sticky='ew')
            self.fa_map_tree.configure(yscrollcommand=self.fa_map_vsb.set, xscrollcommand=self.fa_map_hsb.set)

            try:
                self.fa_map_frame.grid_remove()
            except Exception:
                pass
            crow += 1
        except Exception:
            pass

        row += 1

        # --- Cup Panel (League Cup) ---
        lc = ttk.LabelFrame(right, text='League Cup', padding=6)
        lc.grid(row=row, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        lc.columnconfigure(1, weight=1)

        lc_fields = [
            ('lc_stage', 'Stage'),
            ('lc_status', 'Status'),
            ('lc_prev', 'Previous fixture'),
            ('lc_next', 'Next fixture'),
            ('lc_final', 'Final'),
            ('lc_winner', 'Winner'),
        ]
        lcrow = 0
        for key, title in lc_fields:
            ttk.Label(lc, text=title + ':').grid(row=lcrow, column=0, sticky='w', padx=(0, 8), pady=1)
            ttk.Label(lc, textvariable=self.save_repo_detail_vars[key]).grid(row=lcrow, column=1, sticky='w', pady=1)
            lcrow += 1

        # League Cup Map toggle + expandable event-blocks view
        try:
            btn_row = lcrow
            self._lc_map_visible = False
            self.btn_lc_map_toggle = ttk.Button(lc, text='Show League Cup Map', command=self._sr_lc_map_toggle)
            self.btn_lc_map_toggle.grid(row=btn_row, column=0, sticky='w', pady=(6, 0))
            lcrow += 1

            self.lc_map_frame = ttk.Frame(lc)
            self.lc_map_frame.grid(row=lcrow, column=0, columnspan=2, sticky='nsew', pady=(6, 0))
            lc.rowconfigure(lcrow, weight=1)
            self.lc_map_frame.columnconfigure(0, weight=1)
            self.lc_map_frame.rowconfigure(0, weight=1)

            self.lc_map_tree = ttk.Treeview(self.lc_map_frame, columns=('tie',), show='tree headings', height=12)
            self.lc_map_tree.heading('#0', text='')
            self.lc_map_tree.column('#0', width=0, stretch=False)
            self.lc_map_tree.heading('tie', text='League Cup')
            self.lc_map_tree.column('tie', width=700, stretch=True, anchor='w')
            self.lc_map_tree.grid(row=0, column=0, sticky='nsew')

            self.lc_map_vsb = ttk.Scrollbar(self.lc_map_frame, orient='vertical', command=self.lc_map_tree.yview)
            self.lc_map_vsb.grid(row=0, column=1, sticky='ns')
            self.lc_map_hsb = ttk.Scrollbar(self.lc_map_frame, orient='horizontal', command=self.lc_map_tree.xview)
            self.lc_map_hsb.grid(row=1, column=0, sticky='ew')
            self.lc_map_tree.configure(yscrollcommand=self.lc_map_vsb.set, xscrollcommand=self.lc_map_hsb.set)

            try:
                self.lc_map_frame.grid_remove()
            except Exception:
                pass
            lcrow += 1
        except Exception:
            pass


        row += 1

        # --- Cup Panel (UEFA Cup) ---
        uefa = ttk.LabelFrame(right, text='UEFA Cup', padding=6)
        uefa.grid(row=row, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        row += 1
        uefa.columnconfigure(1, weight=1)

        uefa_fields = [
            ('uefa_stage', 'Stage'),
            ('uefa_status', 'Status'),
            ('uefa_prev', 'Previous fixture'),
            ('uefa_next', 'Next fixture'),
            ('uefa_winner', 'Winner'),
        ]
        urow = 0
        for key, title in uefa_fields:
            try:
                ttk.Label(uefa, text=f"{title}:").grid(row=urow, column=0, sticky='w', padx=(0, 6))
                ttk.Label(uefa, textvariable=self.save_repo_detail_vars[key], wraplength=680, justify='left').grid(row=urow, column=1, sticky='w')
            except Exception:
                pass
            urow += 1


        # UEFA Cup Map toggle + expandable round/ties view
        try:
            btn_row = urow
            self._uefa_map_visible = False
            self.btn_uefa_map_toggle = ttk.Button(uefa, text='Show UEFA Cup Map', command=self._sr_uefa_map_toggle)
            self.btn_uefa_map_toggle.grid(row=btn_row, column=0, sticky='w', pady=(6, 0))
            urow += 1

            self.uefa_map_frame = ttk.Frame(uefa)
            self.uefa_map_frame.grid(row=urow, column=0, columnspan=2, sticky='nsew', pady=(6, 0))
            uefa.rowconfigure(urow, weight=1)
            self.uefa_map_frame.columnconfigure(0, weight=1)
            self.uefa_map_frame.rowconfigure(0, weight=1)

            self.uefa_map_tree = ttk.Treeview(self.uefa_map_frame, columns=('tie',), show='tree headings', height=12)
            self.uefa_map_tree.heading('#0', text='Round')
            self.uefa_map_tree.heading('tie', text='Tie (Leg 1 / Leg 2 / Agg)')
            self.uefa_map_tree.column('#0', width=180, stretch=False)
            self.uefa_map_tree.column('tie', width=760, stretch=True)

            self.uefa_map_vsb = ttk.Scrollbar(self.uefa_map_frame, orient='vertical', command=self.uefa_map_tree.yview)
            self.uefa_map_hsb = ttk.Scrollbar(self.uefa_map_frame, orient='horizontal', command=self.uefa_map_tree.xview)

            self.uefa_map_tree.grid(row=0, column=0, sticky='nsew')
            self.uefa_map_vsb.grid(row=0, column=1, sticky='ns')
            self.uefa_map_hsb.grid(row=1, column=0, sticky='ew')

            self.uefa_map_tree.configure(yscrollcommand=self.uefa_map_vsb.set, xscrollcommand=self.uefa_map_hsb.set)

            try:
                self.uefa_map_frame.grid_remove()
            except Exception:
                pass
            urow += 1
        except Exception:
            pass

        # --- Cup Panel (cwc Cup) ---
        cwc = ttk.LabelFrame(right, text='Cup Winners Cup', padding=6)
        # Add placeholder button (no wiring yet)
        self.btn_cwc_map_toggle = ttk.Button(cwc, text='Show Cup Winners\' Cup Map', command=self._sr_cwc_map_toggle)
        self.btn_cwc_map_toggle.grid(row=5, column=0, sticky='w', pady=(6, 0))
        # Placeholder map frame (no parsing yet)
        self.cwc_map_frame = ttk.Frame(cwc)
        self.cwc_map_frame.grid(row=6, column=0, columnspan=2, sticky='nsew', pady=(6, 0))
        self.cwc_map_frame.grid_remove()
        # CWC map tree (shell)
        self.cwc_map_tree = ttk.Treeview(self.cwc_map_frame, columns=('tie',), show='tree headings', height=8)
        self.cwc_map_tree.heading('#0', text='Round')
        self.cwc_map_tree.heading('tie', text='Tie')
        self.cwc_map_tree.column('#0', width=180, stretch=False)
        self.cwc_map_tree.column('tie', width=760, stretch=True)

        # Scrollbars (parity with FA/LC/UEFA)
        self.cwc_map_vsb = ttk.Scrollbar(self.cwc_map_frame, orient='vertical', command=self.cwc_map_tree.yview)
        self.cwc_map_hsb = ttk.Scrollbar(self.cwc_map_frame, orient='horizontal', command=self.cwc_map_tree.xview)

        self.cwc_map_tree.grid(row=0, column=0, sticky='nsew')
        self.cwc_map_vsb.grid(row=0, column=1, sticky='ns')
        self.cwc_map_hsb.grid(row=1, column=0, sticky='ew')

        self.cwc_map_tree.configure(yscrollcommand=self.cwc_map_vsb.set, xscrollcommand=self.cwc_map_hsb.set)

        self.cwc_map_frame.columnconfigure(0, weight=1)
        self.cwc_map_frame.rowconfigure(0, weight=1)

        cwc.grid(row=row, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        row += 1
        cwc.columnconfigure(1, weight=1)

        cwc_fields = [
            ('cwc_stage', 'Stage'),
            ('cwc_status', 'Status'),
            ('cwc_prev', 'Previous fixture'),
            ('cwc_next', 'Next fixture'),
            ('cwc_winner', 'Winner'),
        ]
        urow = 0
        for key, title in cwc_fields:
            try:
                ttk.Label(cwc, text=f"{title}:").grid(row=urow, column=0, sticky='w', padx=(0, 6))
                ttk.Label(cwc, textvariable=self.save_repo_detail_vars[key], wraplength=680, justify='left').grid(row=urow, column=1, sticky='w')
            except Exception:
                pass
            urow += 1
            

        # --- Cup Panel (European Cup) ---
        ec = ttk.LabelFrame(right, text='European Cup', padding=6)

        self._ec_map_visible = False
        self.btn_ec_map_toggle = ttk.Button(ec, text='Show European Cup Map', command=self._sr_ec_map_toggle)
        self.btn_ec_map_toggle.grid(row=5, column=0, sticky='w', pady=(6, 0))

        self.ec_map_frame = ttk.Frame(ec)
        self.ec_map_frame.grid(row=6, column=0, columnspan=2, sticky='nsew', pady=(6, 0))
        self.ec_map_frame.grid_remove()

        self.ec_map_tree = ttk.Treeview(self.ec_map_frame, columns=('tie',), show='tree headings', height=8)
        self.ec_map_tree.heading('#0', text='Round')
        self.ec_map_tree.heading('tie', text='Tie')
        self.ec_map_tree.column('#0', width=180, stretch=False)
        self.ec_map_tree.column('tie', width=760, stretch=True)

        # Scrollbars (parity with FA/LC/UEFA/CWC)
        self.ec_map_vsb = ttk.Scrollbar(self.ec_map_frame, orient='vertical', command=self.ec_map_tree.yview)
        self.ec_map_hsb = ttk.Scrollbar(self.ec_map_frame, orient='horizontal', command=self.ec_map_tree.xview)

        self.ec_map_tree.grid(row=0, column=0, sticky='nsew')
        self.ec_map_vsb.grid(row=0, column=1, sticky='ns')
        self.ec_map_hsb.grid(row=1, column=0, sticky='ew')

        self.ec_map_tree.configure(yscrollcommand=self.ec_map_vsb.set, xscrollcommand=self.ec_map_hsb.set)

        self.ec_map_frame.columnconfigure(0, weight=1)
        self.ec_map_frame.rowconfigure(0, weight=1)

        ec.grid(row=row, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        row += 1
        ec.columnconfigure(1, weight=1)

        ec_fields = [
            ('ec_stage', 'Stage'),
            ('ec_status', 'Status'),
            ('ec_prev', 'Previous fixture'),
            ('ec_next', 'Next fixture'),
            ('ec_winner', 'Winner'),
        ]
        erow = 0
        for key, title in ec_fields:
            try:
                ttk.Label(ec, text=f"{title}:").grid(row=erow, column=0, sticky='w', padx=(0, 6))
                ttk.Label(ec, textvariable=self.save_repo_detail_vars[key], wraplength=680, justify='left').grid(row=erow, column=1, sticky='w')
            except Exception:
                pass
            erow += 1


        # --- Advanced file bundle validation (hidden behind Advanced toggle) ---
        adv = ttk.LabelFrame(right, text='Advanced', padding=6)
        adv.grid(row=row, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        adv.columnconfigure(1, weight=1)
        self._sr_advinfo_frame = adv

        adv_fields = [
            ('files_status', 'File set'),
            ('missing_req', 'Missing req'),
            ('missing_opt', 'Missing opt'),
        ]
        arow = 0
        for key, title in adv_fields:
            ttk.Label(adv, text=title + ':').grid(row=arow, column=0, sticky='w', padx=(0, 8), pady=1)
            ttk.Label(adv, textvariable=self.save_repo_detail_vars[key]).grid(row=arow, column=1, sticky='w', pady=1)
            arow += 1

        # hidden by default; use Advanced toggle to show
        try:
            adv.grid_remove()
        except Exception:
            pass

        row += 1

        btns = ttk.Frame(right)
        btns.grid(row=row, column=0, columnspan=2, sticky='ew', pady=(10, 0))
        # Reset/Wipe uses base templates (non-lettered .DAT) to restore a slot back to game-start state.
        self.btn_repo_wipe = ttk.Button(btns, text='Reset/Wipe slot...', command=self._save_repo_wipe_slot)
        self.btn_repo_wipe.pack(side='left', padx=(8, 0))
        self.btn_repo_revert = ttk.Button(btns, text='Revert', state='disabled', command=self._save_repo_clear_staged)
        self.btn_repo_revert.pack(side='left', padx=(8, 0))
        self.btn_repo_delete = ttk.Button(btns, text='Delete snapshot', state='disabled', command=self._save_repo_delete_snapshot)
        self.btn_repo_delete.pack(side='left', padx=(8, 0))

        # Advanced toggle: show/hide debug panel
        self.save_repo_show_debug_var = tk.BooleanVar(value=False)
        self.chk_repo_advanced = ttk.Checkbutton(btns, text='Advanced', variable=self.save_repo_show_debug_var, command=self._save_repo_toggle_debug)
        self.chk_repo_advanced.pack(side='right')

        # Debug (read-only): show which files/counters were used to derive details
        dbg = ttk.LabelFrame(right, text='Debug', padding=6)
        dbg.grid(row=row+1, column=0, columnspan=2, sticky='nsew', pady=(10, 0))
        dbg.columnconfigure(0, weight=1)
        right.rowconfigure(row+1, weight=1)
        self.save_repo_debug_text = tk.Text(dbg, height=7, wrap='none')
        self.save_repo_debug_text.grid(row=0, column=0, sticky='nsew')
        dbg_sb = ttk.Scrollbar(dbg, orient='vertical', command=self.save_repo_debug_text.yview)
        dbg_sb.grid(row=0, column=1, sticky='ns')
        self.save_repo_debug_text.configure(yscrollcommand=dbg_sb.set, state='disabled')
        self._sr_dbg_frame = dbg
        # hidden by default; use Advanced toggle to show
        try:
            dbg.grid_remove()
        except Exception:
            pass

        # Auto-refresh when opening tab
        try:
            self._save_repo_refresh_list()
        except Exception:
            pass

        try:
            self._save_repo_refresh_slots()
        except Exception:
            pass

        try:
            self._save_repo_update_staged_banner()
        except Exception:
            pass


    def _save_repo_toggle_debug(self):
        """Toggle Save Repo Debug + advanced info visibility (Advanced)."""
        try:
            show = bool(self.save_repo_show_debug_var.get())
        except Exception:
            show = False

        # Debug frame
        try:
            frm = getattr(self, '_sr_dbg_frame', None)
            if frm:
                if show:
                    frm.grid()
                else:
                    frm.grid_remove()
        except Exception:
            pass

        # Advanced bundle-validation frame
        try:
            adv = getattr(self, '_sr_advinfo_frame', None)
            if adv:
                if show:
                    adv.grid()
                else:
                    adv.grid_remove()
        except Exception:
            pass



    def _sr_league_table_toggle(self):
        """Expand/collapse the League Table inside the League panel (Save Repo)."""
        try:
            vis = bool(getattr(self, '_league_table_visible', False))
        except Exception:
            vis = False
        vis = not vis
        self._league_table_visible = vis
        try:
            if getattr(self, 'btn_league_table_toggle', None):
                self.btn_league_table_toggle.configure(text=('Hide League Table' if vis else 'Show League Table'))
        except Exception:
            pass
        try:
            frm = getattr(self, 'league_table_frame', None)
            if frm:
                if vis:
                    frm.grid()
                else:
                    frm.grid_remove()
        except Exception:
            pass
        if vis:
            try:
                self._sr_league_table_refresh()
            except Exception:
                pass


    def _sr_league_table_refresh(self):
        """Populate League Table (Patch L2).

        Uses TEAM*.DAT season counters (PLY/W/D/L/GF/GA/PTS) to mirror in-game table.
        Division is auto-detected from the managed club context (not user-selectable).
        """
        tree = getattr(self, 'league_table_tree', None)
        if not tree:
            return

        # Clear
        try:
            for iid in tree.get_children(''):
                tree.delete(iid)
        except Exception:
            pass

        # Detect division label from the League panel (already derived elsewhere)
        div_label = ''
        try:
            div_label = (self.save_repo_detail_vars.get('division').get() or '').strip()
        except Exception:
            div_label = ''
        title = 'League Table' if not div_label else f'League Table ({div_label})'
        # Title label updated later

        # Snapshot context
        sel = None
        try:
            sel = getattr(self, '_sr_selected_snapshot', None)
        except Exception:
            sel = None
        if not sel:
            try:
                tree.insert('', 'end', values=('(No snapshot selected)',))
            except Exception:
                pass
            return

        try:
            root = sel.get('root')
            suf = sel.get('source_suffix') or ''
        except Exception:
            root = None
            suf = ''
        if not (root and suf):
            try:
                tree.insert('', 'end', values=('(Missing root/suffix)',))
            except Exception:
                pass
            return

        # Normalize division string for TEAM file selection
        div = 'Premier'
        try:
            if 'First' in (div_label or '') or 'Div1' in (div_label or ''):
                div = 'First Division'
            elif 'Premier' in (div_label or ''):
                div = 'Premier'
        except Exception:
            div = 'Premier'

        # Managed club TeamID (for row highlight)
        managed_tid = None
        try:
            club_info, _ = self._sr__identify_managed_club(Path(root), suf)
            if club_info and 'teamid' in club_info:
                managed_tid = int(club_info.get('teamid'))
        except Exception:
            managed_tid = None

        # Derive table rows from TEAM counters
        rows = None
        try:
            rows = self._sr__derive_table_from_team_counters(Path(root), suf, div)
        except Exception:
            rows = None

        if not rows:
            try:
                tree.insert('', 'end', values=('(League table not available)',))
            except Exception:
                pass
            return

                # Insert rows (real grid columns)
        bad_count = 0

        # Update title label above table
        try:
            lbl = getattr(self, 'league_table_title', None)
            if lbl is not None:
                lbl.configure(text=title)
        except Exception:
            pass

        # Configure tag for managed club highlight (subtle)
        try:
            tree.tag_configure('managed', background='#dbe8ff')
        except Exception:
            pass

        for r in rows:
            try:
                pos = int(r.get('Pos', 0))
                tid = int(r.get('teamid', 0))
                ply = int(r.get('Ply', 0))
                pts = int(r.get('Pts', 0))
                gf = int(r.get('GF', 0))
                ga = int(r.get('GA', 0))
                gd = int(r.get('GD', gf - ga))
                w = int(r.get('W', 0))
                d = int(r.get('D', 0))
                l = int(r.get('L', 0))

                name = ''
                try:
                    name = (self._sr__teamid_to_clubname(tid) or '').strip()
                except Exception:
                    name = ''
                if not name:
                    name = f'TeamID {tid}'

                # Sanity count (reported in footnote only)
                try:
                    if ply != (w + d + l):
                        bad_count += 1
                except Exception:
                    pass

                tags = ()
                show_name = name
                if managed_tid is not None and tid == managed_tid:
                    show_name = f"★ {name}"
                    tags = ('managed',)

                tree.insert('', 'end', values=(pos, show_name, ply, w, d, l, gf, ga, gd, pts), tags=tags)
            except Exception:
                continue


        # Update footnote
        # Update footnote (outside the table grid)
        try:
            fn = getattr(self, 'league_table_footnote', None)
            if fn is not None:
                base = '★ = managed club'
                if bad_count > 0:
                    fn.configure(text=f"{base}   ({bad_count} row(s) where P != W+D+L)")
                else:
                    fn.configure(text=base)
        except Exception:
            pass





    def _sr_refresh_all_visible_maps(self):
        """Refresh any expanded 'Show ... Map' / League Table panels when switching snapshots."""
        # Cups
        try:
            if getattr(self, '_fa_map_visible', False):
                self._sr_fa_map_refresh()
        except Exception:
            pass
        try:
            if getattr(self, '_lc_map_visible', False):
                self._sr_lc_map_refresh()
        except Exception:
            pass
        try:
            if getattr(self, '_uefa_map_visible', False):
                self._sr_uefa_map_refresh()
        except Exception:
            pass
        try:
            if getattr(self, '_cwc_map_visible', False):
                self._sr_cwc_map_refresh()
        except Exception:
            pass
        try:
            if getattr(self, '_ec_map_visible', False):
                self._sr_ec_map_refresh()
        except Exception:
            pass

        # League table
        try:
            if getattr(self, '_league_table_visible', False):
                self._sr_league_table_refresh()
        except Exception:
            pass

    def _sr_fa_map_toggle(self):
        """Expand/collapse the FA Cup Map inside the Cup panel (Save Repo)."""
        try:
            vis = bool(getattr(self, '_fa_map_visible', False))
        except Exception:
            vis = False
        vis = not vis
        self._fa_map_visible = vis
        try:
            if getattr(self, 'btn_fa_map_toggle', None):
                self.btn_fa_map_toggle.configure(text=('Hide FA Cup Map' if vis else 'Show FA Cup Map'))
        except Exception:
            pass
        try:
            frm = getattr(self, 'fa_map_frame', None)
            if frm:
                if vis:
                    frm.grid()
                else:
                    frm.grid_remove()
        except Exception:
            pass
        if vis:
            try:
                self._sr_fa_map_refresh()
            except Exception:
                pass


    def _sr_fa_map_refresh(self):
        """Populate FA Cup map (Round Blocks) from current Save Repo selection."""
        tree = getattr(self, 'fa_map_tree', None)
        if not tree:
            return
        # Clear
        try:
            for iid in tree.get_children(''):
                tree.delete(iid)
        except Exception:
            pass

        # Identify current selection root/suffix
        sel = None
        try:
            sel = getattr(self, '_sr_selected_snapshot', None)
        except Exception:
            sel = None
        if not sel:
            return

        try:
            root = sel.get('root')
            suf = sel.get('source_suffix') or ''
        except Exception:
            return

        # Load MISC + FIX_EUR
        misc_data = b''
        eur_data = b''
        try:
            try:
                live_root = self._sr__live_root()
            except Exception:
                live_root = None
            is_live = (live_root is not None and Path(root) == Path(live_root))
            misc_path = (self._sr__find_live_slot_file('MISC', suf) if is_live else self._sr__find_slot_file(root, 'MISC', suf))
            eur_path  = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live else self._sr__find_slot_file(root, 'FIX_EUR', suf))
        except Exception:
            misc_path = None
            eur_path = None

        try:
            misc_data = self._sr__read_bytes(misc_path) if (misc_path and Path(misc_path).exists()) else b''
        except Exception:
            misc_data = b''
        try:
            eur_data = self._sr__read_bytes(eur_path) if (eur_path and Path(eur_path).exists()) else b''
        except Exception:
            eur_data = b''

        if not eur_data:
            tree.insert('', 'end', values=('(FIX_EUR missing)',))
            return

        # Round index: MISC[0x000A] u8 (1=R1 complete .. 8=Final complete)
        try:
            fa_round_idx = int(misc_data[0x000A]) if len(misc_data) > 0x000A else 0
        except Exception:
            fa_round_idx = 0

        def u16be_at(buf: bytes, off: int) -> int:
            try:
                if off + 2 > len(buf):
                    return 0
                return int.from_bytes(buf[off:off+2], 'big', signed=False)
            except Exception:
                return 0

        # Build global team index -> TeamID for this save (promo/relegation safe)
        global_teamids = []
        try:
            def load_teamids(stem: str, count: int) -> List[int]:
                p = None
                try:
                    try:
                        live_root2 = self._sr__live_root()
                    except Exception:
                        live_root2 = None
                    is_live2 = (live_root2 is not None and Path(root) == Path(live_root2))
                    p = (self._sr__find_live_slot_file(stem, suf) if is_live2 else self._sr__find_slot_file(root, stem, suf))
                except Exception:
                    p = None
                if not (p and Path(p).exists()):
                    p = Path(root) / f"{stem}{suf}.DAT"
                buf = self._sr__read_bytes(p) if (p and Path(p).exists()) else b''
                out = []
                for i in range(int(count)):
                    off = i * TEAM_REC_SIZE
                    if off + TEAM_REC_SIZE > len(buf):
                        break
                    rec = buf[off:off+TEAM_REC_SIZE]
                    tid = rec[TEAM_OFF_TEAMID] if len(rec) > TEAM_OFF_TEAMID else 0
                    out.append(int(tid))
                return out

            global_teamids = load_teamids('TEAM1', 22) + load_teamids('TEAM2', 24)
        except Exception:
            global_teamids = []

        def name_for_global_idx(gidx: int) -> str:
            """Resolve FIX_EUR team index to display name.

            One Resolver to Rule Them All:
            - 0..45: resolve via TEAM1/TEAM2 slot ordering -> TeamID -> CLUBS
            - 46+: treat as CLUBS.DAT index directly (lower-league / non-playable clubs)
            """
            gi = -1
            try:
                gi = int(gidx)
            except Exception:
                gi = -1

            # 0..45 playable teams (promo/relegation safe via TeamID)
            try:
                if global_teamids and 0 <= gi < len(global_teamids):
                    tid = int(global_teamids[gi])
                    return self._sr__teamid_to_clubname(tid)
            except Exception:
                pass

            # Lower-league / non-playable: direct CLUBS.DAT index
            try:
                all_clubs = getattr(self, 'all_clubs', None)
                if isinstance(all_clubs, list) and 0 <= gi < len(all_clubs):
                    nm = str(all_clubs[gi][0] or '').strip()
                    if nm:
                        return nm
            except Exception:
                pass

            return f"CLUBS[{gidx}]"

        stages = [
            ('R1', 36, 0x0668),
            ('R2', 18, 0x0788),
            ('R3', 32, 0x0818),
            ('R4', 16, 0x0918),
            ('R5', 8,  0x0998),
            ('QF', 4,  0x09D8),
            ('SF', 2,  0x09F8),
            ('Final', 1, 0x0A08),
        ]

        def stage_played(stage_i: int) -> bool:
            # Round is "played" only when the next round has been committed.
            # Align with MISC round index: 1=R1 complete, ..., 8=Final complete
            return int(fa_round_idx) >= (stage_i + 1)

        def fmt_tie(st: str, hh: int, aa: int, hg: int, ag: int, played: bool) -> str:
            if hh == 0 and aa == 0:
                return ''
            # R3 merge placeholder: HH=0 until R2 completes
            if st == 'R3' and hh == 0 and aa != 0:
                return f"TBD v {name_for_global_idx(aa)}"
            hnm = name_for_global_idx(hh)
            anm = name_for_global_idx(aa)
            if played:
                return f"{hnm} {hg}-{ag} {anm}"
            return f"{hnm} v {anm}"

        # Insert round blocks
        for si, (st, cnt, off0) in enumerate(stages):
            hdr = tree.insert('', 'end', values=(st,))
            any_rows = False
            played = stage_played(si)
            for j in range(int(cnt)):
                off = int(off0) + j * 8
                hh = u16be_at(eur_data, off + 0)
                aa = u16be_at(eur_data, off + 2)
                hg = u16be_at(eur_data, off + 4)
                ag = u16be_at(eur_data, off + 6)
                s = fmt_tie(st, hh, aa, hg, ag, played)
                if not s:
                    continue
                any_rows = True
                tree.insert(hdr, 'end', values=(s,))
            if not any_rows:
                tree.insert(hdr, 'end', values=('(no fixtures set)',))
            try:
                tree.item(hdr, open=True)
            except Exception:
                pass

        # Ensure first item visible
        try:
            ch = tree.get_children('')
            if ch:
                tree.see(ch[0])
        except Exception:
            pass



    def _sr_lc_map_toggle(self):
        """Expand/collapse the League Cup Map inside the League Cup panel (Save Repo)."""
        try:
            vis = bool(getattr(self, '_lc_map_visible', False))
        except Exception:
            vis = False
        vis = not vis
        self._lc_map_visible = vis
        try:
            if getattr(self, 'btn_lc_map_toggle', None):
                self.btn_lc_map_toggle.configure(text=('Hide League Cup Map' if vis else 'Show League Cup Map'))
        except Exception:
            pass
        try:
            frm = getattr(self, 'lc_map_frame', None)
            if frm:
                if vis:
                    frm.grid()
                else:
                    frm.grid_remove()
        except Exception:
            pass
        if vis:
            try:
                self._sr_lc_map_refresh()
            except Exception:
                pass


    def _sr_lc_map_refresh(self):
        """Populate League Cup map (Event Blocks) from current Save Repo selection."""
        tree = getattr(self, 'lc_map_tree', None)
        if not tree:
            return
        # Clear
        try:
            for iid in tree.get_children(''):
                tree.delete(iid)
        except Exception:
            pass

        # Identify current selection root/suffix
        sel = None
        try:
            sel = getattr(self, '_sr_selected_snapshot', None)
        except Exception:
            sel = None
        if not sel:
            return

        try:
            root = sel.get('root')
            suf = sel.get('source_suffix') or ''
        except Exception:
            return

        # Load MISC + FIX_EUR
        misc_data = b''
        eur_data = b''
        try:
            try:
                live_root = self._sr__live_root()
            except Exception:
                live_root = None
            is_live = (live_root is not None and Path(root) == Path(live_root))
            misc_path = (self._sr__find_live_slot_file('MISC', suf) if is_live else self._sr__find_slot_file(root, 'MISC', suf))
            eur_path  = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live else self._sr__find_slot_file(root, 'FIX_EUR', suf))
        except Exception:
            misc_path = None
            eur_path = None

        try:
            misc_data = self._sr__read_bytes(misc_path) if (misc_path and Path(misc_path).exists()) else b''
        except Exception:
            misc_data = b''
        try:
            eur_data = self._sr__read_bytes(eur_path) if (eur_path and Path(eur_path).exists()) else b''
        except Exception:
            eur_data = b''

        if not eur_data:
            tree.insert('', 'end', values=('(FIX_EUR missing)',))
            return

        # LC event index: MISC[0x0009] u8 (0..10)
        try:
            lc_evt_idx = int(misc_data[0x0009]) if len(misc_data) > 0x0009 else 0
        except Exception:
            lc_evt_idx = 0

        # Build global team index -> TeamID for this save (promo/relegation safe)
        global_teamids = []
        try:
            def load_teamids(stem: str, count: int) -> List[int]:
                p = None
                try:
                    try:
                        live_root2 = self._sr__live_root()
                    except Exception:
                        live_root2 = None
                    is_live2 = (live_root2 is not None and Path(root) == Path(live_root2))
                    p = (self._sr__find_live_slot_file(stem, suf) if is_live2 else self._sr__find_slot_file(root, stem, suf))
                except Exception:
                    p = None
                if not (p and Path(p).exists()):
                    p = Path(root) / f"{stem}{suf}.DAT"
                buf = self._sr__read_bytes(p) if (p and Path(p).exists()) else b''
                out = []
                for i in range(int(count)):
                    off = i * TEAM_REC_SIZE
                    if off + TEAM_REC_SIZE > len(buf):
                        break
                    rec = buf[off:off+TEAM_REC_SIZE]
                    tid = rec[TEAM_OFF_TEAMID] if len(rec) > TEAM_OFF_TEAMID else 0
                    out.append(int(tid))
                return out

            global_teamids = load_teamids('TEAM1', 22) + load_teamids('TEAM2', 24)
        except Exception:
            global_teamids = []

        def name_for_global_idx(gidx: int) -> str:
            """One Resolver to Rule Them All (FIX_EUR team idx -> TeamID -> CLUBS)."""
            gi = -1
            try:
                gi = int(gidx)
            except Exception:
                gi = -1

            try:
                if global_teamids and 0 <= gi < len(global_teamids):
                    tid = int(global_teamids[gi])
                    return self._sr__teamid_to_clubname(tid)
            except Exception:
                pass

            # Lower-league / non-playable: direct CLUBS.DAT index fallback
            try:
                all_clubs = getattr(self, 'all_clubs', None)
                if isinstance(all_clubs, list) and 0 <= gi < len(all_clubs):
                    nm = str(all_clubs[gi][0] or '').strip()
                    if nm:
                        return nm
            except Exception:
                pass

            return f"CLUBS[{gidx}]"

        def read_rec(off: int):
            try:
                import struct
                if off + 8 > len(eur_data):
                    return (0, 0, 0, 0)
                return struct.unpack_from('<HHHH', eur_data, int(off))
            except Exception:
                return (0, 0, 0, 0)

        # Events: (label, n_records, offset, event_number)
        events = [
            ('R1 L1', 18, 0x0A2B, 1),
            ('R1 L2', 18, 0x0ABB, 2),
            ('R2 L1', 32, 0x0B4B, 3),
            ('R2 L2', 32, 0x0C4B, 4),
            ('R3',    16, 0x0D4B, 5),
            ('R4',     8, 0x0DCB, 6),
            ('QF',     4, 0x0E0B, 7),
            ('SF L1',  2, 0x0E2B, 8),
            ('SF L2',  2, 0x0E3B, 9),
            ('Final',  1, 0x0E4B, 10),
        ]

        def fmt_name(idx: int, is_tbd: bool) -> str:
            if is_tbd:
                return "TBD"
            return name_for_global_idx(idx)

        def _is_prem(x: int) -> bool:
            try:
                return 0 <= int(x) <= 21
            except Exception:
                return False

        def _read_stage_rows(off0: int, cnt: int):
            rows = []
            for j in range(int(cnt)):
                hh, aa, hg, ag = read_rec(int(off0) + j * 8)
                rows.append((int(hh), int(aa), int(hg), int(ag)))
            return rows

        # Patch LC Save Repo: R2 L1 often unwritten at season start. If so, synth from reverse of R2 L2.
        r2_l2_rows = _read_stage_rows(0x0C4B, 32)  # R2 L2
        r2_l1_rows_raw = _read_stage_rows(0x0B4B, 32)  # R2 L1
        r2_l1_unwritten = all((hh == 0 and aa == 0 and hg == 0 and ag == 0) for (hh, aa, hg, ag) in r2_l1_rows_raw)
        if r2_l1_unwritten and isinstance(r2_l2_rows, list) and len(r2_l2_rows) >= 1:
            r2_l1_rows = [(aa2, hh2, ag2, hg2) for (hh2, aa2, hg2, ag2) in r2_l2_rows[:len(r2_l1_rows_raw)]]
        else:
            r2_l1_rows = r2_l1_rows_raw

        def _infer_prem_side(rows):
            prem_side = [None] * len(rows)  # 'H' or 'A'
            # infer from nonzero prem indices
            for i, (hh, aa, hg, ag) in enumerate(rows):
                played = (hg != 0 or ag != 0)
                if played:
                    continue
                if hh != 0 and _is_prem(hh) and (aa == 0 or not _is_prem(aa)):
                    prem_side[i] = "H"
                elif aa != 0 and _is_prem(aa) and (hh == 0 or not _is_prem(hh)):
                    prem_side[i] = "A"
                elif hh != 0 and aa != 0:
                    if _is_prem(hh) and (not _is_prem(aa)):
                        prem_side[i] = "H"
                    elif _is_prem(aa) and (not _is_prem(hh)):
                        prem_side[i] = "A"
            # fill by alternation
            for i in range(1, len(prem_side)):
                if prem_side[i] is None and prem_side[i-1] in ("H", "A"):
                    prem_side[i] = "A" if prem_side[i-1] == "H" else "H"
            for i in range(len(prem_side)-2, -1, -1):
                if prem_side[i] is None and prem_side[i+1] in ("H", "A"):
                    prem_side[i] = "A" if prem_side[i+1] == "H" else "H"
            return prem_side

        def _render_r2_row(i, st, hh, aa, hg, ag, show_score, prem_side, allocated):
            played = (hg != 0 or ag != 0)
            if hh == 0 and aa == 0 and played:
                return ""

            hh_is_tbd = False
            aa_is_tbd = False
            ps = prem_side[i] if i < len(prem_side) else None

            if not show_score and not played:
                # default: 0 is TBD
                if hh == 0:
                    hh_is_tbd = not (allocated and ps == "H")
                if aa == 0:
                    aa_is_tbd = not (allocated and ps == "A")

                # non-prem side 0 is always TBD
                if ps == "H" and aa == 0:
                    aa_is_tbd = True
                if ps == "A" and hh == 0:
                    hh_is_tbd = True

                # both 0: if prem side known, materialize Arsenal on prem side (idx 0), other TBD
                if hh == 0 and aa == 0:
                    if ps == "H":
                        hh_is_tbd = False
                        aa_is_tbd = True
                    elif ps == "A":
                        aa_is_tbd = False
                        hh_is_tbd = True
                    else:
                        hh_is_tbd = True
                        aa_is_tbd = True

            hnm = fmt_name(hh, hh_is_tbd)
            anm = fmt_name(aa, aa_is_tbd)
            if show_score:
                return f"{hnm} {int(hg)}-{int(ag)} {anm}"
            return f"{hnm} v {anm}"

        for (st, cnt, off0, evn) in events:
            hdr = tree.insert('', 'end', values=(st,))
            any_rows = False
            show_score = (int(lc_evt_idx) >= int(evn))

            # Read stage rows (use synthesized R2 L1)
            if st == "R2 L1":
                rows = r2_l1_rows
            elif st == "R2 L2":
                rows = r2_l2_rows
            else:
                rows = _read_stage_rows(int(off0), int(cnt))

            # Prem-side inference only needed for R2 merge rows
            prem_side = _infer_prem_side(rows) if st.startswith("R2") else []
            # Patch 4c8: determine if R2 fixtures have been allocated (few prem-side zeros remain)
            allocated = False
            if st.startswith("R2") and prem_side:
                prem_zero_count = 0
                for _i, (_hh, _aa, _hg, _ag) in enumerate(rows):
                    if (_hg != 0 or _ag != 0):
                        continue
                    _ps = prem_side[_i] if _i < len(prem_side) else None
                    if _ps == "H" and _hh == 0:
                        prem_zero_count += 1
                    if _ps == "A" and _aa == 0:
                        prem_zero_count += 1
                allocated = (prem_zero_count <= 2)

            for j, (hh, aa, hg, ag) in enumerate(rows[:int(cnt)]):
                if st.startswith("R2"):
                    s = _render_r2_row(j, st, hh, aa, hg, ag, show_score, prem_side, allocated)
                else:
                    # Original formatting for non-R2
                    if hh == 0 and aa == 0:
                        continue
                    hnm = name_for_global_idx(hh)
                    anm = name_for_global_idx(aa)
                    if show_score:
                        s = f"{hnm} {int(hg)}-{int(ag)} {anm}"
                    else:
                        s = f"{hnm} v {anm}"
                if not s:
                    continue
                any_rows = True
                tree.insert(hdr, 'end', values=(s,))
            if not any_rows:
                tree.insert(hdr, 'end', values=('—',))
            try:
                tree.item(hdr, open=True)
            except Exception:
                pass

        try:
            ch = tree.get_children('')
            if ch:
                tree.see(ch[0])
        except Exception:
            pass


    def _sr_uefa_map_toggle(self):
        '''Expand/collapse the UEFA Cup Map inside the UEFA Cup panel (Save Repo).'''
        try:
            vis = bool(getattr(self, '_uefa_map_visible', False))
        except Exception:
            vis = False
        vis = not vis
        self._uefa_map_visible = vis
        try:
            if getattr(self, 'btn_uefa_map_toggle', None):
                self.btn_uefa_map_toggle.configure(text=('Hide UEFA Cup Map' if vis else 'Show UEFA Cup Map'))
        except Exception:
            pass
        try:
            frm = getattr(self, 'uefa_map_frame', None)
            if frm:
                if vis:
                    frm.grid()
                else:
                    frm.grid_remove()
        except Exception:
            pass
        if vis:
            try:
                self._sr_uefa_map_refresh()
            except Exception:
                pass



    def _sr_uefa_map_refresh(self):


        '''Populate UEFA Cup map (Rounds/Ties) from current Save Repo selection.'''


        import struct


        tree = getattr(self, 'uefa_map_tree', None)


        if not tree:


            return


        try:


            for iid in tree.get_children(''):


                tree.delete(iid)


        except Exception:


            pass



        sel = None


        try:


            sel = getattr(self, '_sr_selected_snapshot', None)


        except Exception:


            sel = None


        if not sel:


            return



        try:


            root = sel.get('root')


            suf = sel.get('source_suffix') or ''


        except Exception:


            return



        eur_data = b''


        try:


            try:


                live_root = self._sr__live_root()


            except Exception:


                live_root = None


            is_live = (live_root is not None and Path(root) == Path(live_root))


            eur_path = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live else self._sr__find_slot_file(root, 'FIX_EUR', suf))


            if eur_path and os.path.exists(eur_path):


                eur_data = open(eur_path, 'rb').read()


        except Exception:


            eur_data = b''



        if not eur_data:


            tree.insert('', 'end', values=('(FIX_EUR not found)',))


            return



        # UEFA: mixed id spaces (TEAM idx for domestic sides; CLUBS idx for European sides)


        def canon_club_idx(raw_id: int) -> int:


            try:


                rid = int(raw_id)


                n_teams = len(getattr(self, 'teams_global', [])) or 46


                if 0 <= rid < int(n_teams):


                    teamid = self._resolve_team_idx_to_teamid(rid)


                    return int(self._resolve_teamid_to_clubs_idx(teamid))


                return rid


            except Exception:


                return int(raw_id) if raw_id is not None else 0



        def name_for_side(raw_id: int) -> str:
            # Patch 2b: One Resolver first; if it fails, fall back to CLUBS.DAT[raw_id].
            rid = int(raw_id) if raw_id is not None else 0
            nm = ''
            try:
                nm = self._sr__resolve_team_idx_to_name(rid, suf=suf, root=root)
            except Exception:
                nm = ''
            # Treat empty or '#<num>' as unresolved
            if not nm or (isinstance(nm, str) and nm.startswith('#')):
                try:
                    if hasattr(self, '_sr__clubs_name_by_index'):
                        return self._sr__clubs_name_by_index(rid)
                    all_clubs = getattr(self, 'all_clubs', None)
                    if isinstance(all_clubs, list) and 0 <= rid < len(all_clubs):
                        v = all_clubs[rid]
                        if isinstance(v, (list, tuple)) and v:
                            nn = str(v[0] or '').strip()
                            return nn if nn else ('#%d' % rid)
                        return str(v)
                except Exception:
                    pass
                return '#%d' % rid
            return nm


            try:


                rid = int(raw_id)


                n_teams = len(getattr(self, 'teams_global', [])) or 46


                if 0 <= rid < int(n_teams):


                    return self._sr__resolve_team_idx_to_name(rid, suf=suf, root=root)


                # CLUBS idx direct


                if hasattr(self, '_sr__clubs_name_by_index'):


                    return self._sr__clubs_name_by_index(rid)


                try:


                    v = self.all_clubs[rid]


                    return v[0] if isinstance(v, (list, tuple)) and v else str(v)


                except Exception:


                    return '#%d' % rid


            except Exception:


                return '#%s' % str(raw_id)



        # Canonical UEFA decode: big-endian words; semantic order HG,HH,AA,AG (goals are low byte)


        def read_fixture(off: int):
            # Patch A+B: UEFA has a 2-byte 00 00 prefix; fixtures are HH, AA, HG, AG (u16).
            # Team indices are typically big-endian; goals are small u16 values.
            if off + 8 > len(eur_data):
                return None
            hh = int.from_bytes(eur_data[off + 0:off + 2], 'big', signed=False)
            aa = int.from_bytes(eur_data[off + 2:off + 4], 'big', signed=False)
            hg = int.from_bytes(eur_data[off + 4:off + 6], 'big', signed=False)
            ag = int.from_bytes(eur_data[off + 6:off + 8], 'big', signed=False)
            return (int(hh), int(aa), int(hg), int(ag))


            if off + 8 > len(eur_data):


                return None


            hg16, hh, aa, ag16 = struct.unpack_from('>HHHH', eur_data, int(off))


            return (int(hh), int(aa), int(hg16 & 0xFF), int(ag16 & 0xFF))



        rounds = [


            ('R1', 0x0002, 32),


            ('R2', 0x0102, 16),


            ('R3', 0x0182, 8),


            ('SF', 0x01C2, 4),


            ('Final', 0x01E2, 2),


        ]



        for (rname, base, nfix) in rounds:


            hdr = tree.insert('', 'end', text=rname, values=('',))


            fixtures = []


            for i in range(int(nfix)):


                off = int(base) + i * 8


                rec = read_fixture(off)


                if rec is None:


                    break


                hh, aa, hg, ag = rec


                if hh == 0 and aa == 0:


                    continue


                fixtures.append((hh, aa, hg, ag))



            if not fixtures:


                tree.insert(hdr, 'end', values=('(no fixtures set)',))


                try:


                    tree.item(hdr, open=True)


                except Exception:


                    pass


                continue



            # Group into ties by canonical clubs (unordered pair)


            ties = {}


            order = []


            for (hh, aa, hg, ag) in fixtures:


                key = tuple(sorted((int(hh), int(aa))))


                if key not in ties:


                    ties[key] = []


                    order.append(key)


                ties[key].append((hh, aa, hg, ag))



            for key in order:


                legs = ties.get(key, [])


                leg_parts = []


                goals = {key[0]: 0, key[1]: 0} if len(key) == 2 else {}


                for (hh, aa, hg, ag) in legs:


                    leg_parts.append('%s %d–%d %s' % (name_for_side(hh), int(hg), int(ag), name_for_side(aa)))


                    if len(key) == 2:


                        ch = canon_club_idx(hh)


                        ca = canon_club_idx(aa)


                        goals[ch] = goals.get(ch, 0) + int(hg)


                        goals[ca] = goals.get(ca, 0) + int(ag)



                s = 'L1: ' + (' | '.join(leg_parts) if leg_parts else '(empty)')


                if len(key) == 2 and len(legs) >= 2:


                    a, b = key


                    s += ' | Agg: %s %d–%d %s' % (name_for_side(a), goals.get(a, 0), goals.get(b, 0), name_for_side(b))


                elif len(legs) < 2:


                    s += ' | (no mirrored leg found)'


                tree.insert(hdr, 'end', values=(s,))



            try:


                tree.item(hdr, open=True)


            except Exception:


                pass

    def _sr_cwc_map_toggle(self):



        """Toggle Cup Winners' Cup map visibility."""



        try:



            frm = getattr(self, 'cwc_map_frame', None)



            if frm is None:



                return



            if frm.winfo_ismapped():



                frm.grid_remove()



                try:



                    self.btn_cwc_map_toggle.configure(text='Show Cup Winners\' Cup Map')



                except Exception:



                    pass



            else:



                frm.grid()



                try:



                    self.btn_cwc_map_toggle.configure(text='Hide Cup Winners\' Cup Map')



                except Exception:



                    pass



                self._sr_cwc_map_refresh()



        except Exception:



            pass

    def _sr_cwc_map_refresh(self):
        tree = getattr(self, 'cwc_map_tree', None)
        if tree is None:
            return

        # Clear
        for iid in tree.get_children(''):
            tree.delete(iid)

        # Snapshot context
        sel = getattr(self, '_sr_selected_snapshot', None)
        if not sel:
            root_iid = tree.insert('', 'end', text="Cup Winners' Cup", values=('No snapshot selected',))
            tree.item(root_iid, open=True)
            return

        root = sel.get('root')
        suf = sel.get('source_suffix') or ''
        is_live = bool(sel.get('is_live'))

        # Read FIX_EUR
        try:
            if is_live:
                fx_path = self._sr__find_live_slot_file('FIX_EUR', suf)
            else:
                fx_path = self._sr__find_slot_file(root, 'FIX_EUR', suf)
            eur_data = self._sr__read_bytes(fx_path) if fx_path else b''
        except Exception:
            eur_data = b''

        if not eur_data:
            root_iid = tree.insert('', 'end', text="Cup Winners' Cup", values=('FIX_EUR not found',))
            tree.item(root_iid, open=True)
            return

        def read_fixture(off: int):
            if off + 8 > len(eur_data):
                return None
            hh = int.from_bytes(eur_data[off:off+2], 'big', signed=False)
            aa = int.from_bytes(eur_data[off+2:off+4], 'big', signed=False)
            hg = int.from_bytes(eur_data[off+4:off+6], 'big', signed=False)
            ag = int.from_bytes(eur_data[off+6:off+8], 'big', signed=False)
            return hh, aa, hg, ag

        def name_for_side(raw_id: int) -> str:
            # LOCKED: English (0..45) via One Resolver; European (>=46) via CLUBS.DAT.
            rid = int(raw_id) if raw_id is not None else 0
            try:
                n_teams = len(getattr(self, 'teams_global', [])) or 46
            except Exception:
                n_teams = 46

            # English / managed slots: One Resolver to Rule Them All
            if 0 <= rid < int(n_teams):
                try:
                    nm = self._sr__resolve_team_idx_to_name(rid, suf=suf, root=root)
                except Exception:
                    nm = ''
                # If resolver failed (returns '#<n>' or empty), fall back via TeamID -> CLUBS.
                try:
                    if nm and not (isinstance(nm, str) and nm.startswith('#')):
                        return nm
                    # team idx (0..45) -> TeamID (0x99) -> CLUBS name
                    prem = getattr(self, '_cwc__prem_teamids_cache', None)
                    div1 = getattr(self, '_cwc__div1_teamids_cache', None)
                    if not isinstance(prem, list) or not isinstance(div1, list):
                        prem = self._sr__load_div_teamids(Path(root), suf, 'Premier')
                        div1 = self._sr__load_div_teamids(Path(root), suf, 'First Division')
                        self._cwc__prem_teamids_cache = prem
                        self._cwc__div1_teamids_cache = div1
                    tid = None
                    if rid < 22 and rid < len(prem):
                        tid = prem[rid]
                    elif rid >= 22 and (rid-22) < len(div1):
                        tid = div1[rid-22]
                    if tid is not None:
                        nm2 = self._sr__teamid_to_clubname(int(tid))
                        if nm2:
                            return nm2
                except Exception:
                    pass
                return nm if nm else f'#{rid}'

            # Europe / rest: CLUBS direct
            try:
                if hasattr(self, '_sr__clubs_name_by_index'):
                    nm = self._sr__clubs_name_by_index(rid)
                    if nm:
                        return nm
            except Exception:
                pass
            try:
                all_clubs = getattr(self, 'all_clubs', None)
                if isinstance(all_clubs, list) and 0 <= rid < len(all_clubs):
                    v = all_clubs[rid]
                    if isinstance(v, (list, tuple)) and v:
                        nn = str(v[0] or '').strip()
                        return nn if nn else f'#{rid}'
                    return str(v)
            except Exception:
                pass
            return f'#{rid}'

        root_iid = tree.insert('', 'end', text="Cup Winners' Cup", values=(' ',))

        # Rounds: (name, leg1_offset, ties, leg2_offset)
        rounds = [
            ("R1", 0x0204, 16, 0x0284),
            ("R2", 0x0304, 8,  0x0344),
            ("QF", 0x0384, 4,  0x03A4),
            ("SF", 0x03C4, 2,  0x03D4),
        ]

        def any_authored_leg1(leg1_off: int, ties: int) -> bool:
            for j in range(int(ties)):
                fx = read_fixture(leg1_off + j * 8)
                if not fx:
                    continue
                hh, aa, _, _ = fx
                if hh != 0 or aa != 0:
                    return True
            return False

        # UEFA-style played inference: a round is "played" once the NEXT round has been committed (HH/AA written).
        played_by_round = {}
        for idx, (rname, leg1_off, ties, _leg2_off) in enumerate(rounds):
            if idx + 1 < len(rounds):
                n_name, n_leg1, n_ties, _ = rounds[idx + 1]
                played_by_round[rname] = any_authored_leg1(n_leg1, n_ties)
            else:
                # SF is "played" once the Final is authored (HH/AA non-zero)
                fin = read_fixture(0x03E4)
                played_by_round[rname] = bool(fin and (fin[0] != 0 or fin[1] != 0))

        for rname, leg1_off, ties, leg2_off in rounds:
            r_iid = tree.insert(root_iid, 'end', text=rname, values=(' ',))
            round_played = bool(played_by_round.get(rname, False))

            for i in range(int(ties)):
                a = read_fixture(leg1_off + i * 8)
                b = read_fixture(leg2_off + i * 8)
                if not a or not b:
                    continue

                hh1, aa1, hg1, ag1 = a
                hh2, aa2, hg2, ag2 = b

                # Skip unset placeholder records
                if (hh1 == 0 and aa1 == 0) and (hh2 == 0 and aa2 == 0):
                    continue

                home = name_for_side(hh1)
                away = name_for_side(aa1)

                if round_played:
                    # Show scores even if 0-0 (valid draw)
                    l1 = f"{home} {hg1}-{ag1} {away}"
                    l2 = f"{away} {hg2}-{ag2} {home}"
                    agg_h = int(hg1) + int(ag2)
                    agg_a = int(ag1) + int(hg2)
                    val = f"{l1} | {l2} | Agg {agg_h}-{agg_a}"
                else:
                    # Not yet committed/played: show as vs
                    l1 = f"{home} v {away}"
                    l2 = f"{away} v {home}"
                    val = f"{l1} | {l2}"

                tree.insert(
                    r_iid,
                    'end',
                    text=f"{home} vs {away}",
                    values=(val,),
                )

            tree.item(r_iid, open=True)

        # Final (single leg) - Patch 2: infer played like UEFA using stored-winner heuristic (no known MISC byte)
        fin = read_fixture(0x03E4)
        f_iid = tree.insert(root_iid, 'end', text="Final", values=(' ',))
        if fin:
            hh, aa, hg, ag = fin
            # If completely unset, don't show the Arsenal placeholder
            if hh != 0 or aa != 0:
                home = name_for_side(hh)
                away = name_for_side(aa)

                # Determine if Final has been played:
                # - If goals non-zero -> played
                # - Else (0-0 possible) -> treat as played if a plausible stored winner (u16le) in MISC matches a finalist
                final_played = bool((hg != 0) or (ag != 0))

                if not final_played:
                    # Try to read MISC and look for a stored winner matching one of the finalists (heuristic only).
                    try:
                        if is_live:
                            misc_path = self._sr__find_live_slot_file('MISC', suf)
                        else:
                            misc_path = self._sr__find_slot_file(root, 'MISC', suf)
                        misc_data = self._sr__read_bytes(misc_path) if misc_path else b''
                    except Exception:
                        misc_data = b''

                    def canon_to_clubs(raw_id: int) -> int:
                        try:
                            rid = int(raw_id)
                        except Exception:
                            return 0
                        try:
                            n_teams = len(getattr(self, 'teams_global', [])) or 46
                        except Exception:
                            n_teams = 46
                        # English team idx -> TeamID -> CLUBS idx
                        if 0 <= rid < int(n_teams):
                            try:
                                teamid = self._resolve_team_idx_to_teamid(rid)
                                return int(self._resolve_teamid_to_clubs_idx(teamid))
                            except Exception:
                                return rid
                        # European already CLUBS idx
                        return rid

                    hc = canon_to_clubs(hh)
                    ac = canon_to_clubs(aa)

                    if misc_data and len(misc_data) >= 0x001A:
                        try:
                            def u16le(off: int) -> int:
                                if off + 2 > len(misc_data):
                                    return -1
                                return int.from_bytes(misc_data[off:off+2], 'little', signed=False)

                            # Candidate winner slots (unknown for euro cups): probe a small window
                            cand_offs = (0x0010, 0x0012, 0x0014, 0x0016, 0x0018)
                            for off in cand_offs:
                                w = u16le(off)
                                if w < 0:
                                    continue
                                # match either finalist (allow 0 only if finalist is 0)
                                if (w == hc) or (w == ac):
                                    if w != 0 or (hc == 0 or ac == 0):
                                        final_played = True
                                        break
                        except Exception:
                            pass

                if final_played:
                    val = f"{home} {hg}-{ag} {away}"
                else:
                    val = f"{home} v {away}"

                tree.insert(
                    f_iid,
                    'end',
                    text=f"{home} vs {away}",
                    values=(val,),
                )
        tree.item(root_iid, open=True)

    def _save_repo_browse_dir(self):
        try:
            d = filedialog.askdirectory(title='Select Save Repository Folder')
            if d:
                self.save_repo_dir_var.set(d)
                self._save_repo_refresh_list()
        except Exception:
            pass

    def _save_repo_export_snapshot(self):
        """Export a live save slot (S/T/U/V) into the repository.

        Patch 5: This is the first repo-write operation.
        It never writes to the live DATA folder.
        """
        try:
            from tkinter import simpledialog
        except Exception:
            simpledialog = None

        try:
            repo = Path(self.save_repo_dir_var.get()).expanduser()
            repo.mkdir(parents=True, exist_ok=True)

            # Ask which slot
            suf = 'S'
            if simpledialog:
                s = simpledialog.askstring('Export snapshot', 'Which save slot? (S/T/U/V)', initialvalue='S')
                if not s:
                    return
                suf = s.strip().upper()[:1]
            if suf not in ('S','T','U','V'):
                messagebox.showerror('Export snapshot', 'Invalid slot. Use S, T, U, or V.')
                return

            # Derive a suggested label from live files
            live_root = self._sr__live_root()
            misc_path = self._sr__find_live_slot_file('MISC', suf)
            week = 0
            if misc_path and misc_path.exists():
                misc = self._sr__read_bytes(misc_path)
                week = self._sr__read_u16le(misc, 0x0000)
            suggested = f"{suf} Week {week}" if week else f"Slot {suf}"
            label = suggested
            if simpledialog:
                s = simpledialog.askstring('Export snapshot', 'Snapshot label', initialvalue=suggested)
                if s is None:
                    return
                label = s.strip() or suggested

            # Build snapshot folder name
            ts = datetime.datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            slug = re.sub(r'[^A-Za-z0-9._-]+', '_', label).strip('_')
            folder_name = f"{ts}_{slug}" if slug else ts
            snap_dir = repo / folder_name
            files_dir = snap_dir / 'files'
            files_dir.mkdir(parents=True, exist_ok=False)

            # Copy slot files
            stems = ['TEAM1','TEAM2','PLAYER1','PLAYER2','MANAGER','MISC','FIXT1','FIXT2','FIX_EUR']
            copied = []
            for stem in stems:
                src = self._sr__find_live_slot_file(stem, suf)
                if src and src.exists() and src.is_file():
                    dst = files_dir / src.name
                    shutil.copy2(str(src), str(dst))
                    copied.append(dst)

            if not copied:
                # Clean up empty snapshot
                try:
                    shutil.rmtree(str(snap_dir), ignore_errors=True)
                except Exception:
                    pass
                messagebox.showerror('Export snapshot', f"No slot files found for slot {suf} in {live_root}.")
                return

            # Build derived fields from the exported snapshot itself
            derived = {}
            try:
                root = files_dir
                club_info, div = self._sr__identify_managed_club(root, suf)
                if misc_path and misc_path.exists():
                    derived['week'] = int(week) if week else ''
                if club_info:
                    stadium = club_info.get('stadium','')
                    city = club_info.get('city','')
                    nick = club_info.get('nick','')
                    shown = stadium
                    if city:
                        shown = (shown + (', ' if shown else '') + city)
                    if nick:
                        shown = f"{shown} ({nick})"
                    derived['club'] = shown
                if div:
                    derived['division'] = div
                # position/points/last/next
                if club_info and div:
                    managed_tid = int(club_info.get('teamid', 0))
                    division_teamids = self._sr__load_div_teamids(root, suf, div)
                    if div == 'Premier':
                        fixt_path = self._sr__find_slot_file(root, 'FIXT1', suf)
                        mpr = 11
                    else:
                        fixt_path = self._sr__find_slot_file(root, 'FIXT2', suf)
                        mpr = 12
                    if fixt_path and fixt_path.exists() and division_teamids and managed_tid:
                        # Canonical (for now): derive league progress purely from FIXT.
                        # MISC is used only for display (calendar week) and is not trusted to advance league rounds
                        # because cup/euro weeks can occur.
                        rounds = self._sr__parse_fixt_rounds(fixt_path, mpr, 0)
                        played = self._sr__played_round_count(rounds)
                        table = self._sr__derive_table(rounds, played, division_teamids)
                        for r in table:
                            if int(r.get('teamid',0)) == managed_tid:
                                derived['position'] = int(r.get('pos',0))
                                derived['points'] = int(r.get('pts',0))
                                break
                        fixt_bytes = self._sr__read_bytes(fixt_path) if fixt_path else b''
                        last_s, next_s = self._sr__last_next_league_by_team_ply(fixt_bytes, 0, managed_tid, division_teamids, int(expected_ply or 0))
                        derived['last_result'] = last_s
                        derived['next_fixture'] = next_s
            except Exception:
                pass

            # Manifest
            manifest = []
            for p in copied:
                try:
                    b = p.read_bytes()
                    h = hashlib.sha256(b).hexdigest().upper()
                    manifest.append({'name': p.name, 'size': len(b), 'sha256': h})
                except Exception:
                    pass

            meta = {
                'user_label': label,
                'slot_suffix': suf,
                'exported_at_utc': datetime.datetime.utcnow().replace(microsecond=0).isoformat() + 'Z',
                'source_root': str(live_root),
                'files': manifest,
                'derived_fields': derived,
            }
            (snap_dir / 'save_meta.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')

            self._save_repo_refresh_list()
            # try select the new snapshot
            try:
                for i, (d, _l, _e) in enumerate(self._save_repo_items):
                    if d == snap_dir:
                        self.save_repo_list.selection_clear(0, tk.END)
                        self.save_repo_list.selection_set(i)
                        self.save_repo_list.see(i)
                        self._save_repo_on_select()
                        break
            except Exception:
                pass

            messagebox.showinfo('Export snapshot', f"Exported slot {suf} to repository as '{label}'.")
        except FileExistsError:
            messagebox.showerror('Export snapshot', 'Snapshot folder already exists. Please try again.')
        except Exception as e:
            messagebox.showerror('Export snapshot', f"Export failed: {e}")

    def _save_repo_refresh_list(self):
        try:
            repo = Path(self.save_repo_dir_var.get()).expanduser()
            self._save_repo_items = []
            self.save_repo_list.delete(0, tk.END)
            if not repo.exists():
                self.save_repo_list.insert(tk.END, '(Repository folder not found)')
                return

            # Normal mode: repo contains snapshot folders
            dirs = [d for d in repo.iterdir() if d.is_dir()]
            dirs.sort(key=lambda p: p.name.lower())

            # Convenience mode: user points directly at a snapshot folder or its /files subfolder
            if not dirs:
                # If repo itself looks like a snapshot, treat it as the only snapshot.
                looks_like_snapshot = False
                if (repo / 'files').is_dir():
                    looks_like_snapshot = True
                else:
                    try:
                        looks_like_snapshot = any(p.is_file() and p.suffix.upper() == '.DAT' for p in repo.iterdir())
                    except Exception:
                        looks_like_snapshot = False

                if looks_like_snapshot:
                    dirs = [repo]
                else:
                    self.save_repo_list.insert(tk.END, '(No snapshots found)')
                    return

            for d in dirs:
                label = d.name
                exported = ''
                meta = d / 'save_meta.json'
                if meta.exists():
                    try:
                        j = json.loads(meta.read_text(encoding='utf-8', errors='replace'))
                        label = j.get('user_label') or j.get('label') or label
                        exported = j.get('exported_at_utc') or j.get('exported_at') or ''
                    except Exception:
                        pass
                root = self._sr__snapshot_root(d)
                suf = self._sr__detect_slot_suffix(root)
                v = self._sr__validate_bundle(root, suf, is_live=False) if suf else {'ok_required': False, 'missing_required': ['<suffix not detected>'], 'missing_optional': []}
                prefix = self._sr__status_prefix(v)

                self._save_repo_items.append((d, label, exported, root, suf, v))
                disp = prefix + label + (('  [' + exported + ']') if exported else '')
                self.save_repo_list.insert(tk.END, disp)
        except Exception:
            try:
                self.save_repo_list.delete(0, tk.END)
                self.save_repo_list.insert(tk.END, '(Failed to read repository)')
            except Exception:
                pass


    def _save_repo_refresh_slots(self):
        """Populate Save Slots (DATA) list: Save 1–4 mapping to S/T/U/V."""
        try:
            self._save_slot_items = [
                ('S', 'Save 1 (Slot S)'),
                ('T', 'Save 2 (Slot T)'),
                ('U', 'Save 3 (Slot U)'),
                ('V', 'Save 4 (Slot V)'),
            ]
            if not getattr(self, 'save_slots_list', None):
                return
            self.save_slots_list.delete(0, 'end')
            for suf, label in self._save_slot_items:
                v = self._sr__validate_bundle(self._sr__live_root(), suf, is_live=True)
                self._sr_slot_validation = getattr(self, '_sr_slot_validation', {})
                self._sr_slot_validation[suf] = v
                prefix = self._sr__status_prefix(v)
                self.save_slots_list.insert('end', prefix + label)
        except Exception:
            pass

    def _sr_ec_map_toggle(self):
        """Expand/collapse the EC Map inside the EC panel (Save Repo)."""
        try:
            vis = bool(getattr(self, '_ec_map_visible', False))
        except Exception:
            vis = False
        vis = not vis
        self._ec_map_visible = vis
        try:
            if getattr(self, 'btn_ec_map_toggle', None):
                self.btn_ec_map_toggle.configure(text=('Hide European Cup Map' if vis else 'Show European Cup Map'))
        except Exception:
            pass
        try:
            frm = getattr(self, 'ec_map_frame', None)
            if frm:
                if vis:
                    frm.grid()
                else:
                    frm.grid_remove()
        except Exception:
            pass
        if vis:
            try:
                self._sr_ec_map_refresh()
            except Exception:
                pass

    def _sr_ec_map_refresh(self):
        """Populate European Cup (EC) map from FIX_EUR using the LOCKED event table."""
        tree = getattr(self, 'ec_map_tree', None)
        if not tree:
            return

        # Clear
        try:
            for iid in tree.get_children(''):
                tree.delete(iid)
        except Exception:
            pass

        sel = None
        try:
            sel = getattr(self, '_sr_selected_snapshot', None)
        except Exception:
            sel = None
        if not sel:
            tree.insert('', 'end', values=('(No snapshot selected)',))
            return

        try:
            root = sel.get('root')
            suf = sel.get('source_suffix') or ''
        except Exception:
            tree.insert('', 'end', values=('(Snapshot metadata missing)',))
            return

        # Load FIX_EUR
        eur_data = b''
        try:
            try:
                live_root = self._sr__live_root()
            except Exception:
                live_root = None
            is_live = (live_root is not None and Path(root) == Path(live_root))
            eur_path = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live else self._sr__find_slot_file(root, 'FIX_EUR', suf))
            eur_data = self._sr__read_bytes(eur_path) if (eur_path and Path(eur_path).exists()) else b''
        except Exception:
            eur_data = b''

        if not eur_data:
            tree.insert('', 'end', values=('(FIX_EUR missing)',))
            return

        def u16be_at(buf: bytes, off: int) -> int:
            if off + 2 > len(buf):
                return 0
            return int.from_bytes(buf[off:off+2], 'big', signed=False)

        def name_for_ec_idx(idx: int) -> str:
            """LOCKED: English (TEAM idx < 46) via One Resolver; European via CLUBS.DAT.

            IMPORTANT: Some builds return an unresolved sentinel like '#18' or '' from the resolver.
            For English TEAM idx, we fallback deterministically via TEAM record TeamID (0x99) -> CLUBS name.
            """
            try:
                i = int(idx)
            except Exception:
                return ''

            n_teams = len(getattr(self, 'teams_global', [])) or 46
            if 0 <= i < int(n_teams):
                # 1) Preferred: One Resolver to Rule Them All
                try:
                    nm = self._sr__resolve_team_idx_to_name(i, suf=suf, root=root)
                except Exception:
                    nm = ''
                nm = str(nm or '').strip()

                # Resolver sometimes yields '#<idx>' when it can't resolve in-context
                if nm and (not nm.startswith('#')) and (not nm.upper().startswith('IDX ')):
                    return nm

                # 2) Fallback: TEAM idx -> TeamID (TEAM* rec[0x99]) -> CLUBS name
                try:
                    prem_ids = self._sr__load_div_teamids(Path(root), suf, 'Premier')
                    div1_ids = self._sr__load_div_teamids(Path(root), suf, 'First Division')
                    if i < 22 and i < len(prem_ids):
                        tid = prem_ids[i]
                        return self._sr__teamid_to_clubname(int(tid))
                    if i >= 22:
                        j = i - 22
                        if 0 <= j < len(div1_ids):
                            tid = div1_ids[j]
                            return self._sr__teamid_to_clubname(int(tid))
                except Exception:
                    pass

                # Last resort: stable placeholder (but NOT 'IDX', which looks like a raw value leak)
                return f'#{i}'

            # European side: direct CLUBS lookup by index
            try:
                if hasattr(self, '_sr__clubs_name_by_index'):
                    nm = self._sr__clubs_name_by_index(i)
                    nm = str(nm or '').strip()
                    if nm:
                        return nm
            except Exception:
                pass
            try:
                all_clubs = getattr(self, 'all_clubs', None)
                if isinstance(all_clubs, list) and 0 <= i < len(all_clubs):
                    nm = (all_clubs[i][0] or '').strip()
                    if nm:
                        return nm
            except Exception:
                pass
            return f'CLUBS[{i}]'

        # LOCKED EC event table (fixture counts) — offsets are derived, not hard-coded
        start_offset = 0x0406
        events = [
            ('R1 Leg 1', 16),
            ('R1 Leg 2', 16),
            ('R2 Leg 1', 8),
            ('R2 Leg 2', 8),
            ('Group RRG1', 4),
            ('Group RRG2', 4),
            ('Group RRG3', 4),
            ('Group RRG4', 4),
            ('Group RRG5', 4),
            ('Group RRG6', 4),
            ('Semi-Final', 2),
            ('Final', 1),
        ]

        # Derive event offsets from start_offset + cumulative fixture counts (LOCKED: no hard-coded offsets)
        event_offsets = []
        cur = start_offset
        for _stage, _cnt in events:
            event_offsets.append(cur)
            cur += int(_cnt) * 8

        # EC Patch 4: "played" inference (UEFA-style) for KO + Group events 0..9
        # (0-0 must display as a valid played score; do not use HG/AG to infer played.)
        played = [False] * len(events)
        for i in range(0, 10):
            nxt = i + 1
            if nxt >= len(events):
                break
            nxt_off = event_offsets[nxt]
            nxt_cnt = int(events[nxt][1])
            any_committed = False
            for j in range(nxt_cnt):
                off = nxt_off + j * 8
                hh = u16be_at(eur_data, off + 0)
                aa = u16be_at(eur_data, off + 2)
                if hh != 0 or aa != 0:
                    any_committed = True
                    break
            played[i] = any_committed

        # EC Patch 5: Semi-Final is single-leg; treat as played when the Final pairing is committed.
        # Final has no "next round"; we only show a score when HG/AG are non-zero.
        try:
            final_idx = len(events) - 1
            final_off = event_offsets[final_idx]
            fh = u16be_at(eur_data, final_off + 0)
            fa = u16be_at(eur_data, final_off + 2)
            # Semi-Final event index is final_idx - 1
            played[final_idx - 1] = (fh != 0 or fa != 0)
        except Exception:
            pass

        for ev_idx, (stage, cnt) in enumerate(events):

            base_off = int(event_offsets[ev_idx])
            hdr = tree.insert('', 'end', values=(stage,))
            any_rows = False
            for j in range(int(cnt)):
                off = base_off + j * 8
                hh = u16be_at(eur_data, off + 0)
                aa = u16be_at(eur_data, off + 2)
                hg = u16be_at(eur_data, off + 4)
                ag = u16be_at(eur_data, off + 6)
                if hh == 0 and aa == 0:
                    continue  # avoid 00->Arsenal ghosts

                hnm = name_for_ec_idx(hh)
                anm = name_for_ec_idx(aa)

                # EC Patch 4: KO + Group "played" inference (UEFA-style) so 0-0 displays correctly.
                if ev_idx < 10:
                    if played[ev_idx]:
                        line = f"{hnm} {hg}-{ag} {anm}"
                    else:
                        line = f"{hnm} v {anm}"
                else:
                    # EC Patch 5: Semi-Final and Final are single-leg.
                    if ev_idx == 10:
                        # Semi-Final considered played once Final pairing is committed.
                        if played[ev_idx]:
                            line = f"{hnm} {hg}-{ag} {anm}"
                        else:
                            line = f"{hnm} v {anm}"
                    else:
                        # Final: no next-round commit, so only show score when HG/AG are non-zero.
                        if hg != 0 or ag != 0:
                            line = f"{hnm} {hg}-{ag} {anm}"
                        else:
                            line = f"{hnm} v {anm}"


                tree.insert(hdr, 'end', values=(line,))
                any_rows = True
            if not any_rows:
                tree.insert(hdr, 'end', values=('(no fixtures set)',))
            try:
                tree.item(hdr, open=True)
            except Exception:
                pass

    def _sr__live_slot_has_core_files(self, suf: str) -> bool:
        """Quick check: does DATA contain key files for this slot?"""
        try:
            root = self._sr__live_root()
            t1 = self._sr__find_live_slot_file('TEAM1', suf)
            ms = self._sr__find_live_slot_file('MISC', suf)
            return bool(t1 and t1.exists() and ms and ms.exists())
        except Exception:
            return False

    def _save_repo_on_slot_select(self):
        """When user clicks Save 1–4 slot list, show live slot details."""
        try:
            sel = self.save_slots_list.curselection()
            if not sel:
                return
            idx = int(sel[0])
            if idx < 0 or idx >= len(getattr(self, '_save_slot_items', []) or []):
                return
            suf, label = self._save_slot_items[idx]


            self._sr_selected_slot_suffix = suf
            self._sr_selected_slot_label = label
            self._sr_selected_slot_index = idx
            root = self._sr__live_root()


            # Treat the live DATA slot as a "virtual snapshot" so map views can populate
            # when a Save Slot is selected (not just repo snapshots).
            self._sr_selected_snapshot = {
                'root': root,
                'source_suffix': suf,
                'exported': '(live DATA slot)',
                'label': label,
            }
            # Populate Details panel from the live slot
            self._save_repo_populate_details_from_root(
                root=root,
                suf=suf,
                label=label,
                exported='(live DATA slot)',
                label_hint=label
            )
            try:
                self._sr_refresh_all_visible_maps()
            except Exception:
                pass

            try:
                self._sr_refresh_all_visible_maps()
            except Exception:
                pass

            try:
                self._save_repo_update_action_buttons()
            except Exception:
                pass

            # Refresh UEFA Map now that live slot context is set.
            try:
                if hasattr(self, '_sr_uefa_map_refresh'):
                    self._sr_uefa_map_refresh()
            except Exception:
                pass

            # For live slots, snapshot delete/import buttons don't apply
            try:
                if getattr(self, 'btn_repo_delete', None):
                    self.btn_repo_delete.configure(state='disabled')
            except Exception:
                pass
        except Exception:
            pass

    def _save_repo_export_selected_slot(self):
        """Convenience: export the currently selected live slot into the repo."""
        try:
            sel = self.save_slots_list.curselection()
            if not sel:
                return
            idx = int(sel[0])
            if idx < 0 or idx >= len(getattr(self, '_save_slot_items', []) or []):
                return
            suf, _ = self._save_slot_items[idx]
            self._save_repo_export_snapshot_prefilled_slot(suf)
        except Exception:
            pass

    def _sr__reassert_slot_selection_visual(self):
        """Keep the selected Save Slot visibly highlighted even when focus moves."""
        try:
            lb = getattr(self, 'save_slots_list', None)
            sel_idx = getattr(self, '_sr_selected_slot_index', None)
            if lb is None or sel_idx is None:
                return
            lb.selection_clear(0, 'end')
            lb.selection_set(sel_idx)
            lb.see(sel_idx)
        except Exception:
            pass

    def _save_repo_update_action_buttons(self):
        # Enable/disable convenience buttons based on current selections
        try:
            slot_ok = bool(getattr(self, '_sr_selected_slot_suffix', None))
            snap_ok = bool(getattr(self, '_sr_selected_snapshot', None))

            # Validate slot + snapshot bundles (required files)
            slot_valid = True
            try:
                if slot_ok:
                    vv = getattr(self, '_sr_slot_validation', {}).get(getattr(self, '_sr_selected_slot_suffix'))
                    if isinstance(vv, dict):
                        slot_valid = bool(vv.get('ok_required', True))
            except Exception:
                slot_valid = True

            snap_valid = True
            try:
                if snap_ok and isinstance(self._sr_selected_snapshot, dict):
                    vv = self._sr_selected_snapshot.get('validation') or {}
                    if isinstance(vv, dict):
                        snap_valid = bool(vv.get('ok_required', True))
                    else:
                        snap_valid = bool(self._sr_selected_snapshot.get('is_valid', True))
            except Exception:
                snap_valid = True

            if getattr(self, 'btn_slot_export', None):
                self.btn_slot_export.configure(state=('normal' if (slot_ok and slot_valid) else 'disabled'))
            if getattr(self, 'btn_slot_import', None):
                self.btn_slot_import.configure(state=('normal' if (slot_ok and snap_ok and slot_valid and snap_valid) else 'disabled'))
        except Exception:
            pass

    def _sr__has_blocking_uncommitted_changes(self) -> bool:
        """Return True if user has uncommitted changes or an existing staged op.

        Guard rails: we do not allow staging a new import/wipe if the editor is dirty
        or another staged Save Repo operation is already pending.
"""
        try:
            if getattr(self, '_db_dirty', False):
                return True
            if getattr(self, 'icons_dirty', False):
                return True
            if getattr(self, 'pending_teamname_plans', None):
                try:
                    if len(getattr(self, 'pending_teamname_plans', {})) > 0:
                        return True
                except Exception:
                    return True
            if getattr(self, 'pending_save_repo_import', None):
                return True
        except Exception:
            return True
        return False

    def _save_repo_update_staged_banner(self):
        """Update the staged banner + Clear button state based on pending_save_repo_import."""
        try:
            imp = getattr(self, 'pending_save_repo_import', None)
            if not getattr(self, 'save_repo_staged_var', None):
                return
            if not imp:
                self.save_repo_staged_var.set('')
                try:
                    if getattr(self, 'btn_repo_revert', None):
                        self.btn_repo_revert.configure(state='disabled')
                except Exception:
                    pass
                return
            op = imp.get('op') or 'import'
            slot = imp.get('target_slot') or ''
            src = imp.get('source_snapshot') or ''
            label = ''
            try:
                # snapshot folder name is good enough as a label
                from pathlib import Path
                label = Path(src).name if src else ''
            except Exception:
                label = ''
            if op == 'wipe':
                msg = f'STAGED: Reset/Wipe Slot {slot} (pending Save Commit)'
            else:
                msg = f'STAGED: Import {label} → Slot {slot} (pending Save Commit)' if label else f'STAGED: Import → Slot {slot} (pending Save Commit)'
            self.save_repo_staged_var.set(msg)
            try:
                if getattr(self, 'btn_repo_revert', None):
                    self.btn_repo_revert.configure(state='normal')
            except Exception:
                pass
        except Exception:
            pass
        try:
            pending = bool(getattr(self, 'pending_save_repo_import', None))
            if getattr(self, 'btn_repo_revert', None):
                self.btn_repo_revert.configure(state=('normal' if pending else 'disabled'))
        except Exception:
            pass


    def _save_repo_clear_staged(self):
        """Clear any staged Save Repo op (import/wipe) without writing to disk.

        Best effort: reload the currently selected slot buffers from disk if possible.
"""
        try:
            imp = getattr(self, 'pending_save_repo_import', None)
            if not imp:
                self._save_repo_update_staged_banner()
                return
            slot = imp.get('target_slot')
            self.pending_save_repo_import = None
            # Reload slot buffers from disk if we're currently in that slot
            try:
                if slot in {'S','T','U','V'}:
                    self._load_slot_database(slot)
            except Exception:
                pass
            self._save_repo_update_staged_banner()
            try:
                self._log_status('Cleared staged Save Repo operation.')
            except Exception:
                pass
            try:
                self.status_var.set('Cleared staged Save Repo operation.')
            except Exception:
                pass
        except Exception as e:
            try:
                messagebox.showerror('Clear staged', f'Failed to clear staged operation: {e}')
            except Exception:
                pass

    def _save_repo_populate_details_from_root(self, root: Path, suf: str, label: str, exported: str, label_hint: str):
        """Populate Details panel from a (root, suffix) context. Used for live slots and snapshots."""
        import struct
        # header
        try:
            self.save_repo_detail_vars['label'].set(label or '')
            self.save_repo_detail_vars['exported'].set(exported or '')
        except Exception:
            pass

        # clear derived fields
        for k in ('week','club','manager','budget','division','position','points','last','next','files_status','missing_req','missing_opt','fa_stage','fa_status','fa_prev','fa_next','fa_winner','uefa_stage','uefa_status','uefa_prev','uefa_next','uefa_winner','cwc_stage','cwc_status','cwc_prev','cwc_next','cwc_winner','ec_stage','ec_status','ec_prev','ec_next','ec_winner'):
            try:
                self.save_repo_detail_vars[k].set('')
            except Exception:
                pass

        dbg_lines = []
        try:
            dbg_lines.append(f'root: {root}')
            dbg_lines.append(f'suffix: {suf}')
        except Exception:
            pass

        compinfo = {}
        misc_data_local = None
        # Cache the raw league week counter from MISC for last/next fixture selection.
        # IMPORTANT: league FIXT uses 0-0 for BOTH unplayed games and 0-0 draws,
        # so we must not infer "played rounds" by scanning score bytes.
        misc_week_val = 0
        misc_event_ctr = 0

        # Parse MISC scheduler + classify competition/stage
        try:
            # live slots use _find_live_slot_file; snapshots use _find_slot_file
            misc_path = None
            try:
                live_root = self._sr__live_root()
            except Exception:
                live_root = None
            if live_root is not None and Path(root) == Path(live_root):
                misc_path = self._sr__find_live_slot_file('MISC', suf)
            else:
                misc_path = self._sr__find_slot_file(root, 'MISC', suf)

            if misc_path and misc_path.exists():
                misc_data = self._sr__read_bytes(misc_path)
                misc_data_local = misc_data
                week = self._sr__read_u16le(misc_data, 0x0000)
                try:
                    misc_week_val = int(week or 0)
                except Exception:
                    misc_week_val = 0
                event_ctr = self._sr__read_u16le(misc_data, 0x0002)
                try:
                    misc_event_ctr = int(event_ctr or 0)
                except Exception:
                    misc_event_ctr = 0
                sched = self._sr__parse_misc_scheduler(misc_data)
                compinfo = self._sr__classify_competition(sched, label_hint=str(label_hint))

                self.save_repo_detail_vars['week'].set(str(int(week)) if week else '')
                dbg_lines += [
                    f'misc_path: {misc_path}',
                    f'misc_u16le@0x0000(week): {week}',
                    f'misc_u16le@0x0002(event_ctr): {event_ctr}',
                    f'misc_euro_code: {sched.get("euro_code")}',
                    f'misc_dom_stage@0x0009: {sched.get("dom_stage", sched.get("domestic_stage"))}',
                    f'misc_dom_phase@0x000A: {sched.get("dom_phase", sched.get("domestic_phase"))}',
                    f'classified_competition: {compinfo.get("competition")} | {compinfo.get("stage")}',
                ]
            else:
                dbg_lines.append('misc_path: (missing)')
        except Exception as e:
            dbg_lines.append(f'misc_parse_error: {e}')

        # Managed club + division + TEAM-counter table (authoritative)
        club_info = {}
        div = ''
        try:
            club_info, div = self._sr__identify_managed_club(root, suf) if suf else ({}, '')
            if club_info:
                stadium = club_info.get('stadium','')
                city = club_info.get('city','')
                nick = club_info.get('nick','')
                shown = stadium
                if city:
                    shown = (shown + (', ' if shown else '') + city)
                if not shown:
                    shown = f"Team slot {club_info.get('team_slot','?')}"
                if nick:
                    shown = f"{shown} ({nick})"
                self.save_repo_detail_vars['club'].set(shown)
                try:
                    self.save_repo_detail_vars['manager'].set(str(club_info.get('manager_name','') or ''))
                except Exception:
                    pass
                try:
                    bk = int(club_info.get('budget_k', 0) or 0)
                    self.save_repo_detail_vars['budget'].set(f"£{bk:,}k" if bk else '')
                except Exception:
                    pass
                if div:
                    self.save_repo_detail_vars['division'].set(div)

                managed_tid = int(club_info.get('teamid', 0) or 0)
                division_teamids = self._sr__load_div_teamids(root, suf, div)
                team_table = self._sr__derive_table_from_team_counters(root, suf, div)
                if team_table:
                    for row in team_table:
                        if int(row.get('teamid', -1)) == managed_tid:
                            self.save_repo_detail_vars['position'].set(str(row.get('Pos','')))
                            self.save_repo_detail_vars['points'].set(str(row.get('Pts','')))
                            break

                # Last/next fixtures (derived from league FIXT).
                #
                # IMPORTANT:
                # - League FIXT uses 00 00 for BOTH unplayed games and 0-0 draws.
                # - Therefore we select the played round index using the MISC week counter.
                # - We *do not* gate this on the classified competition label, because the
                #   scheduler classification can lag/lead the league week counter during
                #   cup/euro weeks and would incorrectly hide fixtures.
                try:
                    if div and managed_tid and division_teamids:
                        # Select correct FIXT file (live DATA vs snapshot root)
                        try:
                            live_root2 = self._sr__live_root()
                        except Exception:
                            live_root2 = None
                        is_live = (live_root2 is not None and Path(root) == Path(live_root2))
                        if div == 'Premier':
                            fixt_path = (self._sr__find_live_slot_file('FIXT1', suf) if is_live else self._sr__find_slot_file(root, 'FIXT1', suf))
                            mpr = 11
                        else:
                            fixt_path = (self._sr__find_live_slot_file('FIXT2', suf) if is_live else self._sr__find_slot_file(root, 'FIXT2', suf))
                            mpr = 12
                        if fixt_path and fixt_path.exists():
                            # Align FIXT block by matching TEAM counters (prevents drift across cup/euro weeks and multi-block FIXT files).
                            team_rows_by_id = {int(r.get('teamid', -1)): r for r in (team_table or [])}
                            nteams = 22 if mpr == 11 else 24
                            expected_pts = [0] * nteams
                            expected_gf  = [0] * nteams
                            expected_ga  = [0] * nteams
                            expected_ply = 0
                            for i, tid in enumerate(division_teamids[:nteams]):
                                row = team_rows_by_id.get(int(tid), {})
                                expected_pts[i] = int(row.get('Pts', 0) or 0)
                                expected_gf[i]  = int(row.get('GF', 0) or 0)
                                expected_ga[i]  = int(row.get('GA', 0) or 0)
                                expected_ply = max(expected_ply, int(row.get('Ply', 0) or 0))
                            rounds = self._sr__parse_fixt_rounds_aligned(fixt_path, mpr, expected_pts, expected_gf, expected_ga, expected_ply, dbg_lines)
                            # League last/next selection must respect the season calendar (cups/euro inserted after the league match).
                            # Use (MISC.week, MISC.event_ctr) + calendar mapping to determine whether the league match for this week
                            # has already been played.
                            played = int(expected_ply or 0)  # fallback
                            played_src = f"TEAM.Ply={played}"
                            try:
                                subev, ws, we, cnt = self._sr__calendar_subevent(int(misc_week_val or 0), int(misc_event_ctr or 0))
                                if ws is not None and we is not None and cnt is not None:
                                    dbg_lines.append(f'calendar_week_event_range: {ws}..{we} (n={cnt})')
                                    dbg_lines.append(f'calendar_subevent_index: {subev}')
                                    # If we're in a post-league subevent, the league match for this week is already complete.
                                    # Otherwise (subev==0), the league match is the next league fixture.
                                    w = int(misc_week_val or 0)
                                    if subev > 0:
                                        played = max(0, w)
                                        played_src = f"calendar(after_league_week={w})"
                                    else:
                                        played = max(0, w - 1)
                                        played_src = f"calendar(before_league_week={w})"
                            except Exception:
                                pass
                            # Clamp to available rounds
                            try:
                                played = max(0, min(int(played), len(rounds)))
                            except Exception:
                                played = 0
                            dbg_lines.append(f'fixt_played_source: {played_src}')
                            dbg_lines.append(f'fixt_path: {fixt_path}')
                            dbg_lines.append(f'fixt_rounds: {len(rounds)} mpr={mpr}')
                            dbg_lines.append(f'fixt_played_rounds_selected: {played}')
                            fixt_bytes = self._sr__read_bytes(fixt_path) if fixt_path else b''
                            last_s, next_s = self._sr__last_next_league_by_team_ply(fixt_bytes, 0, managed_tid, division_teamids, int(expected_ply or 0))
                            try:
                                _lr = self._sr__lastnext_last_r
                                _nr = self._sr__lastnext_next_r
                                if _lr is None:
                                    _lr = max(0, int(played)-1)
                                if _nr is None:
                                    _nr = max(0, int(played))
                                dbg_lines.append(f'last_match_r{_lr}: {self._sr__lastnext_last_dbg}')
                                dbg_lines.append(f'next_match_r{_nr}: {self._sr__lastnext_next_dbg}')
                            except Exception:
                                dbg_lines.append('last_match_r?:')
                                dbg_lines.append('next_match_r?:')
                            if last_s:
                                self.save_repo_detail_vars['last'].set(str(last_s))
                            if next_s:
                                self.save_repo_detail_vars['next'].set(str(next_s))
                            try:
                                vv = self._sr__validate_bundle(root, suf, is_live=is_live)
                                self.save_repo_detail_vars['files_status'].set('OK' if vv.get('ok_required') else 'Missing required')
                                self.save_repo_detail_vars['missing_req'].set(', '.join(vv.get('missing_required') or []) or '(none)')
                                self.save_repo_detail_vars['missing_opt'].set(', '.join(vv.get('missing_optional') or []) or '(none)')
                            except Exception:
                                pass
                except Exception as e:
                    dbg_lines.append(f'last_next_error: {e}')

            else:
                hm = self._sr__read_human_manager_name(root, suf) if suf else ''
                if hm:
                    self.save_repo_detail_vars['club'].set('(no club — resigned/unemployed)')
        except Exception as e:
            dbg_lines.append(f'managed_club_error: {e}')

        # --- FA Cup panel (read-only, per FIX_EUR + MISC) ---
        try:
            # Defaults
            for kk in ('fa_stage','fa_status','fa_prev','fa_next','fa_winner','uefa_stage','uefa_status','uefa_prev','uefa_next','uefa_winner'):
                try:
                    self.save_repo_detail_vars[kk].set('')
                except Exception:
                    pass

            if misc_data_local:
                # Round index: MISC[0x000A] u8 (1=R1 complete .. 8=Final complete)
                try:
                    fa_round_idx = int(misc_data_local[0x000A]) if len(misc_data_local) > 0x000A else 0
                except Exception:
                    fa_round_idx = 0

                def fa_stage_from_idx(v: int) -> str:
                    m = {
                        0: 'R1',
                        1: 'R2',
                        2: 'R3',
                        3: 'R4',
                        4: 'R5',
                        5: 'QF',
                        6: 'SF',
                        7: 'Final',
                        8: 'Complete',
                    }
                    return m.get(int(v), f'0x{int(v)&0xFF:02X}')

                active_stage = fa_stage_from_idx(fa_round_idx)
                try:
                    self.save_repo_detail_vars['fa_stage'].set(active_stage)
                except Exception:
                    pass

                # Winner slot: MISC[0x0018] u16le (CLUBS index)
                winner_name = ''
                try:
                    wci = int(self._sr__read_u16le(misc_data_local, 0x0018) or 0)
                    if getattr(self, 'all_clubs', None) and 0 <= wci < len(self.all_clubs):
                        winner_name = (self.all_clubs[wci][0] or '').strip()
                    if not winner_name and wci:
                        winner_name = f'CLUBS {wci}'
                except Exception:
                    winner_name = ''
                try:
                    self.save_repo_detail_vars['fa_winner'].set(winner_name or '')
                except Exception:
                    pass

                # Need managed team (global index) to derive prev/next + status
                try:
                    managed_team_global = None
                    if club_info:
                        if div == 'Premier':
                            managed_team_global = int(club_info.get('team_slot', 0))
                        elif div == 'First Division':
                            managed_team_global = 22 + int(club_info.get('team_slot', 0))
                except Exception:
                    managed_team_global = None

                # Load FIX_EUR (optional)
                eur_path = None
                try:
                    try:
                        live_root3 = self._sr__live_root()
                    except Exception:
                        live_root3 = None
                    is_live3 = (live_root3 is not None and Path(root) == Path(live_root3))
                    eur_path = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live3 else self._sr__find_slot_file(root, 'FIX_EUR', suf))
                except Exception:
                    eur_path = None

                eur_data = self._sr__read_bytes(eur_path) if (eur_path and eur_path.exists()) else b''

                # Build global team index -> TeamID for this save (promo/relegation safe)
                global_teamids = []
                try:
                    def load_teamids(stem: str, count: int) -> List[int]:
                        p = None
                        try:
                            try:
                                live_root4 = self._sr__live_root()
                            except Exception:
                                live_root4 = None
                            is_live4 = (live_root4 is not None and Path(root) == Path(live_root4))
                            p = (self._sr__find_live_slot_file(stem, suf) if is_live4 else self._sr__find_slot_file(root, stem, suf))
                        except Exception:
                            p = None
                        if not (p and p.exists()):
                            p = Path(root) / f"{stem}{suf}.DAT"
                        buf = self._sr__read_bytes(p) if (p and p.exists()) else b''
                        out = []
                        for i in range(int(count)):
                            off = i * TEAM_REC_SIZE
                            if off + TEAM_REC_SIZE > len(buf):
                                break
                            rec = buf[off:off+TEAM_REC_SIZE]
                            tid = rec[TEAM_OFF_TEAMID] if len(rec) > TEAM_OFF_TEAMID else 0
                            out.append(int(tid))
                        return out

                    global_teamids = load_teamids('TEAM1', 22) + load_teamids('TEAM2', 24)
                except Exception:
                    global_teamids = []

                def name_for_global_idx(gidx: int) -> str:
                    try:
                        gi = int(gidx)
                        if global_teamids and 0 <= gi < len(global_teamids):
                            tid = int(global_teamids[gi])
                            return self._sr__teamid_to_clubname(tid)
                    except Exception:
                        pass
                    return f"CLUBS[{gidx}]"

                def u16be_at(buf: bytes, off: int) -> int:
                    try:
                        if off + 2 > len(buf):
                            return 0
                        return int.from_bytes(buf[off:off+2], 'big', signed=False)
                    except Exception:
                        return 0

                # Parse FA Cup blocks (FIX_EUR): u16be HH/AA/HG/AG
                stages = [
                    ('R1', 36, 0x0668),
                    ('R2', 18, 0x0788),
                    ('R3', 32, 0x0818),
                    ('R4', 16, 0x0918),
                    ('R5', 8,  0x0998),
                    ('QF', 4,  0x09D8),
                    ('SF', 2,  0x09F8),
                    ('Final', 1, 0x0A08),
                ]

                def stage_order(name: str) -> int:
                    for i, (n, _c, _o) in enumerate(stages):
                        if n == name:
                            return i
                    return -1

                def fmt_fixture(stage: str, hh: int, aa: int, hg: int, ag: int) -> str:
                    hnm = name_for_global_idx(hh)
                    anm = name_for_global_idx(aa)
                    # If fixture not yet known (merge placeholders), show pairing sans scores
                    if (hh == 0 and aa == 0):
                        return ''
                    if hg == 0 and ag == 0:
                        return f"{stage}: {hnm} v {anm}"
                    return f"{stage}: {hnm} {hg}-{ag} {anm}"


                appears_any = False
                appeared_before = False
                in_active_stage = False
                last_fixture = ''
                next_fixture = ''
                status = ''

                if managed_team_global is None:
                    status = ''
                elif not eur_data:
                    # No FIX_EUR file: we can still show winner + stage
                    status = ''
                else:
                    # Participation check (treat byes as Active): scan ALL FA Cup blocks for the team.
                    # Important for R3 merge fixtures where HH may be 0x0000 until R2 completes but AA is preset.
                    for _si, (_st, _cnt, _off0) in enumerate(stages):
                        for _j in range(int(_cnt)):
                            _off = int(_off0) + _j * 8
                            _hh = u16be_at(eur_data, _off + 0)
                            _aa = u16be_at(eur_data, _off + 2)
                            if _hh == 0 and _aa == 0:
                                continue
                            if int(_hh) == int(managed_team_global) or int(_aa) == int(managed_team_global):
                                appears_any = True
                                break
                        if appears_any:
                            break

                    # Determine max completed stage index from fa_round_idx
                    # fa_round_idx=0 means R1 not complete yet -> completed=-1
                    completed_stage_i = int(fa_round_idx) - 1
                    if int(fa_round_idx) >= 8:
                        completed_stage_i = 7

                    # Find last completed-stage fixture containing managed team
                    for si, (st, cnt, off0) in enumerate(stages):
                        if si > completed_stage_i:
                            break
                        for j in range(int(cnt)):
                            off = int(off0) + j * 8
                            hh = u16be_at(eur_data, off + 0)
                            aa = u16be_at(eur_data, off + 2)
                            hg = u16be_at(eur_data, off + 4)
                            ag = u16be_at(eur_data, off + 6)
                            if hh == 0 and aa == 0:
                                continue
                            if int(hh) == int(managed_team_global) or int(aa) == int(managed_team_global):
                                appeared_before = True
                                last_fixture = fmt_fixture(st, hh, aa, hg, ag)

                    # Determine next (active) stage to play (if any)
                    active_stage_i = max(0, int(fa_round_idx))
                    if int(fa_round_idx) >= 8:
                        active_stage_i = 7  # final block exists but competition complete

                    # If competition not complete, look for fixture in the active stage block
                    if int(fa_round_idx) < 8 and 0 <= active_stage_i < len(stages):
                        st, cnt, off0 = stages[active_stage_i]
                        for j in range(int(cnt)):
                            off = int(off0) + j * 8
                            hh = u16be_at(eur_data, off + 0)
                            aa = u16be_at(eur_data, off + 2)
                            hg = u16be_at(eur_data, off + 4)
                            ag = u16be_at(eur_data, off + 6)
                            if hh == 0 and aa == 0:
                                continue
                            if int(hh) == int(managed_team_global) or int(aa) == int(managed_team_global):
                                in_active_stage = True
                                next_fixture = fmt_fixture(st, hh, aa, hg, ag)
                                break

                    # Status resolution:
                    # - DNQ only if the team never appears anywhere in the FA Cup blocks
                    # - Active if they have a current fixture OR have a future fixture (bye/entry later)
                    # - Eliminated if they played previously but are not in the active stage (and comp not complete)
                    if not appears_any:
                        status = 'DNQ'
                    else:
                        if int(fa_round_idx) >= 8:
                            # Competition complete: winner=Active, everyone else Eliminated
                            try:
                                wci = int(self._sr__read_u16le(misc_data_local, 0x0018) or 0)
                                wn = ''
                                if getattr(self, 'all_clubs', None) and 0 <= int(wci) < len(self.all_clubs):
                                    wn = (self.all_clubs[int(wci)][0] or '').strip()
                                tm = (name_for_global_idx(managed_team_global) or '').strip()
                                status = 'Active' if (wn and tm and wn.upper() == tm.upper()) else 'Eliminated'
                            except Exception:
                                status = 'Eliminated'
                        else:
                            if in_active_stage:
                                status = 'Active'
                            elif appeared_before:
                                status = 'Eliminated'
                            else:
                                # Not yet played but appears in later rounds -> bye / later entry
                                status = 'Active'

                # Winner display rules:
                # - Only display winner after Final completes (fa_round_idx >= 8)
                # - If winner slot is 0, do NOT assume Arsenal unless Arsenal is actually a finalist and the Final has completed.
                winner_display = ''
                try:
                    if int(fa_round_idx) >= 8:
                        if int(wci) == 0:
                            # Niche: treat 0 as "unset" unless Arsenal is one of the finalists
                            try:
                                foff = 0x0A08
                                fhh = u16be_at(eur_data, foff + 0)
                                faa = u16be_at(eur_data, foff + 2)
                                fhn = (name_for_global_idx(fhh) or '').upper()
                                fan = (name_for_global_idx(faa) or '').upper()
                                if ('ARSENAL' in fhn) or ('ARSENAL' in fan):
                                    if getattr(self, 'all_clubs', None) and len(self.all_clubs) > 0:
                                        winner_display = (self.all_clubs[0][0] or '').strip() or 'Arsenal'
                                    else:
                                        winner_display = 'Arsenal'
                                else:
                                    winner_display = ''
                            except Exception:
                                winner_display = ''
                        else:
                            if getattr(self, 'all_clubs', None) and 0 <= int(wci) < len(self.all_clubs):
                                winner_display = (self.all_clubs[int(wci)][0] or '').strip()
                            else:
                                winner_display = f'CLUBS {int(wci)}'
                except Exception:
                    winner_display = ''

                # If eliminated, stage should reflect the stage eliminated at (their last played FA Cup match).
                if status == 'Eliminated' and last_fixture:
                    try:
                        elim_stage = (last_fixture.split(':', 1)[0] or '').strip()
                        if elim_stage:
                            self.save_repo_detail_vars['fa_stage'].set(elim_stage)
                    except Exception:
                        pass

                try:
                    self.save_repo_detail_vars['fa_winner'].set(winner_display or '')
                except Exception:
                    pass

                try:
                    self.save_repo_detail_vars['fa_status'].set(status)
                    self.save_repo_detail_vars['fa_prev'].set(last_fixture)
                    self.save_repo_detail_vars['fa_next'].set(next_fixture)
                except Exception:
                    pass
        except Exception as e:
            try:
                dbg_lines.append(f'fa_cup_error: {e}')
            except Exception:
                pass


        # --- League Cup panel (read-only, per FIX_EUR + MISC) ---
        try:
            # Defaults
            for kk in ('lc_stage','lc_status','lc_prev','lc_next','lc_final','lc_winner'):
                try:
                    self.save_repo_detail_vars[kk].set('')
                except Exception:
                    pass

            if misc_data_local:
                # Event index: MISC[0x0009] u8 (0=pre, 10=after final)
                try:
                    lc_evt_idx = int(misc_data_local[0x0009]) if len(misc_data_local) > 0x0009 else 0
                except Exception:
                    lc_evt_idx = 0

                def lc_stage_from_evt(v: int) -> str:
                    names = [
                        'R1 L1',
                        'R1 L2',
                        'R2 L1',
                        'R2 L2',
                        'R3',
                        'R4',
                        'QF',
                        'SF L1',
                        'SF L2',
                        'Final',
                    ]
                    if int(v) >= 10:
                        return 'Complete'
                    if int(v) <= 0:
                        return names[0]
                    try:
                        return names[int(v)]
                    except Exception:
                        return f'0x{int(v)&0xFF:02X}'

                try:
                    self.save_repo_detail_vars['lc_stage'].set(lc_stage_from_evt(lc_evt_idx))
                except Exception:
                    pass

                # Need managed team (global index) to derive prev/next + status
                try:
                    managed_team_global = None
                    if club_info:
                        if div == 'Premier':
                            managed_team_global = int(club_info.get('team_slot', 0))
                        elif div == 'First Division':
                            managed_team_global = 22 + int(club_info.get('team_slot', 0))
                except Exception:
                    managed_team_global = None

                # Load FIX_EUR (optional)
                eur_path = None
                try:
                    try:
                        live_root_lc = self._sr__live_root()
                    except Exception:
                        live_root_lc = None
                    is_live_lc = (live_root_lc is not None and Path(root) == Path(live_root_lc))
                    eur_path = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live_lc else self._sr__find_slot_file(root, 'FIX_EUR', suf))
                except Exception:
                    eur_path = None

                eur_data = self._sr__read_bytes(eur_path) if (eur_path and eur_path.exists()) else b''

                # Build global team index -> TeamID for this save (promo/relegation safe)
                global_teamids = []
                try:
                    def load_teamids(stem: str, count: int) -> List[int]:
                        p = None
                        try:
                            try:
                                live_root4 = self._sr__live_root()
                            except Exception:
                                live_root4 = None
                            is_live4 = (live_root4 is not None and Path(root) == Path(live_root4))
                            p = (self._sr__find_live_slot_file(stem, suf) if is_live4 else self._sr__find_slot_file(root, stem, suf))
                        except Exception:
                            p = None
                        if not (p and p.exists()):
                            p = Path(root) / f"{stem}{suf}.DAT"
                        buf = self._sr__read_bytes(p) if (p and p.exists()) else b''
                        out = []
                        for i in range(int(count)):
                            off = i * TEAM_REC_SIZE
                            if off + TEAM_REC_SIZE > len(buf):
                                break
                            rec = buf[off:off+TEAM_REC_SIZE]
                            tid = rec[TEAM_OFF_TEAMID] if len(rec) > TEAM_OFF_TEAMID else 0
                            out.append(int(tid))
                        return out

                    global_teamids = load_teamids('TEAM1', 22) + load_teamids('TEAM2', 24)
                except Exception:
                    global_teamids = []

                def name_for_global_idx(gidx: int) -> str:
                    try:
                        gi = int(gidx)
                        if global_teamids and 0 <= gi < len(global_teamids):
                            tid = int(global_teamids[gi])
                            return self._sr__teamid_to_clubname(tid)
                    except Exception:
                        pass
                    return f"CLUBS[{gidx}]"

                def read_rec(off: int):
                    try:
                        import struct
                        if off + 8 > len(eur_data):
                            return (0, 0, 0, 0)
                        return struct.unpack_from('<HHHH', eur_data, int(off))
                    except Exception:
                        return (0, 0, 0, 0)

                # Events: (label, n_records, offset, event_number)
                events = [
                    ('R1 L1', 18, 0x0A2B, 1),
                    ('R1 L2', 18, 0x0ABB, 2),
                    ('R2 L1', 32, 0x0B4B, 3),
                    ('R2 L2', 32, 0x0C4B, 4),
                    ('R3',    16, 0x0D4B, 5),
                    ('R4',     8, 0x0DCB, 6),
                    ('QF',     4, 0x0E0B, 7),
                    ('SF L1',  2, 0x0E2B, 8),
                    ('SF L2',  2, 0x0E3B, 9),
                    ('Final',  1, 0x0E4B, 10),
                ]

                def fmt_fixture(stage: str, hh: int, aa: int, hg: int, ag: int) -> str:
                    if (hh == 0 and aa == 0):
                        return ''
                    hnm = name_for_global_idx(hh)
                    anm = name_for_global_idx(aa)
                    # For display: show score if non-zero; otherwise show pairing.
                    if int(hg) == 0 and int(ag) == 0:
                        return f"{stage}: {hnm} v {anm}"
                    return f"{stage}: {hnm} {int(hg)}-{int(ag)} {anm}"

                # Final pairing (always from Final record)
                try:
                    fhh, faa, fhg, fag = read_rec(0x0E4B)
                    final_line = ''
                    if not (int(fhh) == 0 and int(faa) == 0):
                        fhn = name_for_global_idx(fhh)
                        fan = name_for_global_idx(faa)
                        if int(fhg) == 0 and int(fag) == 0:
                            final_line = f"{fhn} v {fan}"
                        else:
                            final_line = f"{fhn} {int(fhg)}-{int(fag)} {fan}"
                    self.save_repo_detail_vars['lc_final'].set(final_line)
                except Exception:
                    pass

                # Winner slot: MISC[0x0016] u16le (global TEAM index)
                lc_winner_idx = 0
                lc_winner_name = ''
                try:
                    lc_winner_idx = int(self._sr__read_u16le(misc_data_local, 0x0016) or 0)
                    if lc_winner_idx:
                        lc_winner_name = (name_for_global_idx(lc_winner_idx) or '').strip()
                except Exception:
                    lc_winner_idx = 0
                    lc_winner_name = ''

                # Previous/Next fixtures involving managed club
                prev_fix = ''
                next_fix = ''
                appears_any = False
                appeared_before = False

                if managed_team_global is not None and eur_data:
                    # Any appearance across authored blocks
                    for st, cnt, off0, _evn in events:
                        for j in range(int(cnt)):
                            hh, aa, hg, ag = read_rec(int(off0) + j*8)
                            if int(hh) == 0 and int(aa) == 0:
                                continue
                            if int(hh) == int(managed_team_global) or int(aa) == int(managed_team_global):
                                appears_any = True
                                break
                        if appears_any:
                            break

                    # Previous: scan completed events in order and keep last match
                    for st, cnt, off0, evn in events:
                        if int(evn) > int(lc_evt_idx):
                            break
                        for j in range(int(cnt)):
                            hh, aa, hg, ag = read_rec(int(off0) + j*8)
                            if int(hh) == 0 and int(aa) == 0:
                                continue
                            if int(hh) == int(managed_team_global) or int(aa) == int(managed_team_global):
                                appeared_before = True
                                prev_fix = fmt_fixture(st, hh, aa, hg, ag)

                    # Next: scan forward from current (next) event
                    start_i = max(0, min(len(events)-1, int(lc_evt_idx)))
                    for _i in range(start_i, len(events)):
                        st, cnt, off0, _evn = events[_i]
                        # if the block isn't authored yet, skip
                        any_auth = False
                        for j in range(int(cnt)):
                            hh, aa, hg, ag = read_rec(int(off0) + j*8)
                            if int(hh) != 0 or int(aa) != 0:
                                any_auth = True
                                break
                        if not any_auth:
                            continue
                        for j in range(int(cnt)):
                            hh, aa, hg, ag = read_rec(int(off0) + j*8)
                            if int(hh) == 0 and int(aa) == 0:
                                continue
                            if int(hh) == int(managed_team_global) or int(aa) == int(managed_team_global):
                                next_fix = fmt_fixture(st, hh, aa, hg, ag)
                                break
                        if next_fix:
                            break

                # Status (advancement decided by next-authored HH/AA)
                status = ''
                try:
                    if managed_team_global is None:
                        status = ''
                    elif not eur_data:
                        status = ''
                    else:
                        if not appears_any:
                            status = 'DNQ'
                        elif int(lc_evt_idx) >= 10:
                            # Competition complete: winner active, everyone else eliminated
                            status = 'Active' if (lc_winner_idx and int(lc_winner_idx) == int(managed_team_global)) else 'Eliminated'
                        else:
                            # Find the next authored event after the last completed one
                            next_auth_i = None
                            for i, (st, cnt, off0, evn) in enumerate(events):
                                if int(evn) <= int(lc_evt_idx):
                                    continue
                                # authored if any HH/AA non-zero
                                for j in range(int(cnt)):
                                    hh, aa, hg, ag = read_rec(int(off0) + j*8)
                                    if int(hh) != 0 or int(aa) != 0:
                                        next_auth_i = i
                                        break
                                if next_auth_i is not None:
                                    break

                            if next_auth_i is None:
                                # No next authored round yet; if appeared before, still active
                                status = 'Active'
                            else:
                                st, cnt, off0, evn = events[next_auth_i]
                                in_next = False
                                for j in range(int(cnt)):
                                    hh, aa, hg, ag = read_rec(int(off0) + j*8)
                                    if int(hh) == 0 and int(aa) == 0:
                                        continue
                                    if int(hh) == int(managed_team_global) or int(aa) == int(managed_team_global):
                                        in_next = True
                                        break
                                if in_next:
                                    status = 'Active'
                                elif appeared_before:
                                    status = 'Eliminated'
                                else:
                                    status = 'Active'
                except Exception:
                    status = ''

                try:
                    self.save_repo_detail_vars['lc_status'].set(status)
                    self.save_repo_detail_vars['lc_prev'].set(prev_fix)
                    self.save_repo_detail_vars['lc_next'].set(next_fix)
                    self.save_repo_detail_vars['lc_winner'].set(lc_winner_name if (int(lc_evt_idx) >= 10 or lc_winner_idx) else '')
                except Exception:
                    pass

        except Exception as e:
            try:
                dbg_lines.append(f'lc_cup_error: {e}')
            except Exception:
                pass


        # --- UEFA Cup panel (read-only, per FIX_EUR) ---
        try:
            # Defaults
            for kk in ('uefa_stage','uefa_status','uefa_prev','uefa_next','uefa_winner'):
                try:
                    self.save_repo_detail_vars[kk].set('')
                except Exception:
                    pass

            # Need managed team (global index) to derive status/prev/next
            try:
                managed_team_global_u = None
                if club_info:
                    if div == 'Premier':
                        managed_team_global_u = int(club_info.get('team_slot', 0))
                    elif div == 'First Division':
                        managed_team_global_u = 22 + int(club_info.get('team_slot', 0))
            except Exception:
                managed_team_global_u = None

            # Load FIX_EUR
            eur_path_u = None
            try:
                try:
                    live_root_u = self._sr__live_root()
                except Exception:
                    live_root_u = None
                is_live_u = (live_root_u is not None and Path(root) == Path(live_root_u))
                eur_path_u = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live_u else self._sr__find_slot_file(root, 'FIX_EUR', suf))
            except Exception:
                eur_path_u = None

            eur_data_u = self._sr__read_bytes(eur_path_u) if (eur_path_u and eur_path_u.exists()) else b''

            # Build global team index -> TeamID for this save (promo/relegation safe)
            global_teamids_u = None
            try:
                global_teamids_u = global_teamids  # may exist from FA/LC parsing
            except Exception:
                global_teamids_u = None
            if not (isinstance(global_teamids_u, list) and global_teamids_u):
                global_teamids_u = []
                try:
                    def load_teamids_u(stem: str, count: int) -> List[int]:
                        p = None
                        try:
                            try:
                                live_root5 = self._sr__live_root()
                            except Exception:
                                live_root5 = None
                            is_live5 = (live_root5 is not None and Path(root) == Path(live_root5))
                            p = (self._sr__find_live_slot_file(stem, suf) if is_live5 else self._sr__find_slot_file(root, stem, suf))
                        except Exception:
                            p = None
                        if not (p and p.exists()):
                            p = Path(root) / f"{stem}{suf}.DAT"
                        buf = self._sr__read_bytes(p) if (p and p.exists()) else b''
                        out = []
                        for i in range(int(count)):
                            off = i * TEAM_REC_SIZE
                            if off + TEAM_REC_SIZE <= len(buf):
                                tid = struct.unpack_from('<H', buf, off + TEAM_TEAMID_OFF)[0]
                                out.append(int(tid))
                        return out

                    t1 = load_teamids_u('TEAM1', 22)
                    t2 = load_teamids_u('TEAM2', 24)
                    global_teamids_u = list(t1) + list(t2)
                except Exception:
                    global_teamids_u = []

            def name_for_gi_u(gi: int) -> str:
                try:
                    gi = int(gi)
                except Exception:
                    return ''
                try:
                    if global_teamids_u and 0 <= gi < len(global_teamids_u):
                        return self._sr__teamid_to_clubname(int(global_teamids_u[gi]))
                except Exception:
                    pass
                try:
                    all_clubs = getattr(self, 'all_clubs', None)
                    if isinstance(all_clubs, list) and 0 <= gi < len(all_clubs):
                        nm = (all_clubs[gi][0] or '').strip()
                        if nm:
                            return nm
                except Exception:
                    pass
                return f'IDX {gi}'


            def read_round_fixtures_u(base: int, ties: int):
                # UEFA (locked in-tool implementation):
                # - FIX_EUR has a 2-byte 00 00 prefix before UEFA R1
                # - No round headers
                # - Each fixture is 8 bytes: HH, AA, HG, AG (u16)
                # - Team indices are stored in big-endian in FIX_EUR; goals are small and safe as u16.
                fx = []
                if not eur_data_u:
                    return fx
                start = int(base)
                nfix = int(ties) * 2  # two legs per tie
                for i in range(nfix):
                    off = start + i * 8
                    if off + 8 > len(eur_data_u):
                        break
                    hh = int.from_bytes(eur_data_u[off + 0:off + 2], 'big', signed=False)
                    aa = int.from_bytes(eur_data_u[off + 2:off + 4], 'big', signed=False)
                    hg = int.from_bytes(eur_data_u[off + 4:off + 6], 'big', signed=False)
                    ag = int.from_bytes(eur_data_u[off + 6:off + 8], 'big', signed=False)
                    fx.append((int(hh), int(aa), int(hg), int(ag)))
                return fx

            def build_ties_u(fx):
                # Group two-legged UEFA fixtures into ties by raw mirrored club pair (unordered).
                m = {}
                order = []
                for hh, aa, hg, ag in (fx or []):
                    key = tuple(sorted((int(hh), int(aa))))
                    if key not in m:
                        m[key] = []
                        order.append(key)
                    m[key].append((hh, aa, hg, ag))
                return [(k, m.get(k, [])) for k in order]

            rounds_u = [
                ('R1', 0x0002, 16),
                ('R2', 0x0102, 8),
                ('R3', 0x0182, 4),
                ('SF', 0x01C2, 2),
                ('Final', 0x01E2, 1),
            ]

            authored_u = []
            # Patch 4: canonicalize managed club + fixture sides for UEFA status/DNQ/highlight
            def _uefa_canon_id(raw_id: int) -> int:
                try:
                    n_teams = len(global_teamids_u) if global_teamids_u else (len(getattr(self,'teams_global', [])) or 46)
                    rid = int(raw_id)
                    if 0 <= rid < int(n_teams):
                        teamid = self._resolve_team_idx_to_teamid(rid)
                        return int(self._resolve_teamid_to_clubs_idx(teamid))
                    return rid
                except Exception:
                    return int(raw_id) if raw_id is not None else 0

            managed_club_u = None
            try:
                managed_club_u = _uefa_canon_id(managed_team_global_u) if managed_team_global_u is not None else None
            except Exception:
                managed_club_u = None

            team_rounds_u = []
            last_played_u = None
            next_unplayed_u = None

            for rname, base, ties in rounds_u:
                fx = read_round_fixtures_u(base, ties)
                ties_u = build_ties_u(fx)
                is_auth = any((hh != 0 or aa != 0) for hh, aa, _, _ in fx)
                if is_auth:
                    authored_u.append(rname)
                if managed_club_u is not None and any((_uefa_canon_id(hh) == managed_club_u or _uefa_canon_id(aa) == managed_club_u) for hh, aa, _, _ in fx):
                    team_rounds_u.append(rname)

                if managed_club_u is not None:
                    for key, legs in (ties_u or []):
                        if managed_club_u not in key:
                            continue
                        leg_parts = []
                        agg = {}
                        played_any = False
                        for hh, aa, hg, ag in legs:
                            played_any = played_any or (hg != 0 or ag != 0)
                            ch = _uefa_canon_id(hh); ca = _uefa_canon_id(aa)
                            agg[ch] = agg.get(ch, 0) + int(hg)
                            agg[ca] = agg.get(ca, 0) + int(ag)
                            leg_parts.append(name_for_gi_u(hh) + ' ' + str(hg) + '-' + str(ag) + ' ' + name_for_gi_u(aa))
                        line = f"{rname}: " + " | ".join(leg_parts)
                        if len(key) == 2 and len(legs) >= 2:
                            a, b = key
                            line += f"  (Agg {agg.get(a,0)}-{agg.get(b,0)})"
                        if played_any:
                            last_played_u = line
                        else:
                            if next_unplayed_u is None and is_auth:
                                next_unplayed_u = line

            # Stage (best effort): latest authored round
            stage_u = 'Not started'
            if authored_u:
                stage_u = authored_u[-1]
            try:
                self.save_repo_detail_vars['uefa_stage'].set(stage_u)
            except Exception:
                pass

            # Status
            status_u = ''
            if managed_team_global_u is None:
                status_u = ''
            else:
                if not team_rounds_u:
                    status_u = 'DNQ'
                else:
                    last_team_round = team_rounds_u[-1]
                    try:
                        idx_last = [r[0] for r in rounds_u].index(last_team_round)
                    except Exception:
                        idx_last = -1
                    elim = False
                    if idx_last >= 0:
                        for j in range(idx_last + 1, len(rounds_u)):
                            rname_j = rounds_u[j][0]
                            if rname_j in authored_u and rname_j not in team_rounds_u:
                                elim = True
                                break
                    status_u = 'Eliminated' if elim else 'Active'
            try:
                self.save_repo_detail_vars['uefa_status'].set(status_u)
            except Exception:
                pass

            try:
                self.save_repo_detail_vars['uefa_prev'].set(last_played_u or '')
                self.save_repo_detail_vars['uefa_next'].set(next_unplayed_u or '')
            except Exception:
                pass


            # Winner (UEFA): show derived (from Final aggregate) and stored (MISC[0x0014] u16le)
            derived_winner_u = ''
            stored_winner_u = ''

            # Stored winner from MISC (club idx; may be 0 due to TM94 bug -> Arsenal alias)
            try:
                misc_path_u = None
                try:
                    if is_live:
                        misc_path_u = self._sr__find_live_slot_file('MISC', suf)
                    else:
                        misc_path_u = self._sr__find_slot_file(root, 'MISC', suf)
                except Exception:
                    misc_path_u = None
                misc_data_u = self._sr__read_bytes(misc_path_u) if (misc_path_u and misc_path_u.exists()) else b''
                if misc_data_u and len(misc_data_u) >= 0x0016:
                    stored_idx = struct.unpack_from('<H', misc_data_u, 0x0014)[0]
                    stored_winner_u = name_for_gi_u(int(stored_idx))
            except Exception:
                stored_winner_u = ''

            # Derived winner from Final aggregate (display-only)
            try:
                fx_final = read_round_fixtures_u(0x01E2, 1)
                if fx_final and any((hh != 0 or aa != 0) for hh, aa, _, _ in fx_final):
                    teams = set()
                    for hh, aa, _, _ in fx_final:
                        teams.add(int(hh)); teams.add(int(aa))
                    if len(teams) == 2:
                        a, b = list(teams)
                        agg = {a: 0, b: 0}
                        for hh, aa, hg, ag in fx_final:
                            agg[int(hh)] += int(hg)
                            agg[int(aa)] += int(ag)
                        if agg[a] != agg[b]:
                            derived_winner_u = name_for_gi_u(a if agg[a] > agg[b] else b)
            except Exception:
                derived_winner_u = ''

            # Display: ONLY show winner once Final has been authored/played (prevents early-round 00->Arsenal noise).
            try:
                fx_final_chk = read_round_fixtures_u(0x01E2, 1)
                final_authored = False
                final_has_goals = False
                if fx_final_chk:
                    for hh, aa, hg, ag in fx_final_chk:
                        if int(hh) != 0 or int(aa) != 0:
                            final_authored = True
                        if int(hg) != 0 or int(ag) != 0:
                            final_has_goals = True
                # Allow showing winner if Final is authored and either we have recorded goals, or we can derive a winner,
                # or the stored winner is non-empty/non-placeholder.
                if final_authored and (final_has_goals or bool(derived_winner_u) or (stored_winner_u and not str(stored_winner_u).startswith('#'))):
                    disp = derived_winner_u or stored_winner_u
                    if derived_winner_u and stored_winner_u and (derived_winner_u.strip() != stored_winner_u.strip()):
                        disp = f"{derived_winner_u} (stored: {stored_winner_u})"
                    self.save_repo_detail_vars['uefa_winner'].set(disp)
                else:
                    self.save_repo_detail_vars['uefa_winner'].set('')
            except Exception:
                pass
        except Exception as e:
            try:
                dbg_lines.append(f'uefa_cup_error: {e}')
            except Exception:
                pass


        # --- CWC Stage (UEFA-style: inferred from authored fixtures; no known MISC cursor) ---
        try:
            # Load FIX_EUR (same file as UEFA/CWC fixtures)
            eur_data_c = b''
            try:
                try:
                    live_root_c = self._sr__live_root()
                except Exception:
                    live_root_c = None
                is_live_c = (live_root_c is not None and Path(root) == Path(live_root_c))
                eur_path_c = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live_c else self._sr__find_slot_file(root, 'FIX_EUR', suf))
                eur_data_c = self._sr__read_bytes(eur_path_c) if (eur_path_c and eur_path_c.exists()) else b''
            except Exception:
                eur_data_c = b''

            def _u16be(buf: bytes, off: int) -> int:
                try:
                    if off + 2 > len(buf):
                        return 0
                    return int.from_bytes(buf[off:off+2], 'big', signed=False)
                except Exception:
                    return 0

            # LOCKED CWC event map
            cwc_events = [
                ('R1 Leg 1', 16, 0x0204),
                ('R1 Leg 2', 16, 0x0284),
                ('R2 Leg 1', 8,  0x0304),
                ('R2 Leg 2', 8,  0x0344),
                ('QF Leg 1', 4,  0x0384),
                ('QF Leg 2', 4,  0x03A4),
                ('SF Leg 1', 2,  0x03C4),
                ('SF Leg 2', 2,  0x03D4),
                ('Final',    1,  0x03E4),
            ]

            authored_c = []
            if eur_data_c:
                for st, cnt, off0 in cwc_events:
                    any_auth = False
                    for j in range(int(cnt)):
                        off = int(off0) + j * 8
                        hh = _u16be(eur_data_c, off + 0)
                        aa = _u16be(eur_data_c, off + 2)
                        if hh != 0 or aa != 0:
                            any_auth = True
                            break
                    if any_auth:
                        authored_c.append(st)

            stage_c = 'Not started'
            if authored_c:
                stage_c = authored_c[-1]
            self.save_repo_detail_vars['cwc_stage'].set(stage_c)

            # --- Patch 4: CWC Status / Prev / Next (UEFA-style inference; no euro MISC cursor) ---
            try:
                # Reset (keep stage already set)
                for kk in ('cwc_status','cwc_prev','cwc_next','cwc_winner'):
                    try:
                        self.save_repo_detail_vars[kk].set('')
                    except Exception:
                        pass

                # Managed team (global index)
                managed_team_global_c = None
                try:
                    if club_info:
                        if div == 'Premier':
                            managed_team_global_c = int(club_info.get('team_slot', 0))
                        elif div == 'First Division':
                            managed_team_global_c = 22 + int(club_info.get('team_slot', 0))
                except Exception:
                    managed_team_global_c = None

                n_teams_c = len(getattr(self, 'teams_global', [])) or 46

                # Canonicalize ids into CLUBS index space (like UEFA)
                def _cwc_canon_id(raw_id: int) -> int:
                    try:
                        rid = int(raw_id)
                    except Exception:
                        return 0
                    try:
                        if 0 <= rid < int(n_teams_c):
                            teamid = self._resolve_team_idx_to_teamid(rid)
                            return int(self._resolve_teamid_to_clubs_idx(teamid))
                    except Exception:
                        pass
                    return rid

                managed_club_c = None
                try:
                    managed_club_c = _cwc_canon_id(managed_team_global_c) if managed_team_global_c is not None else None
                except Exception:
                    managed_club_c = None

                def _name_for_raw_cwc(rid: int) -> str:
                    try:
                        rid = int(rid)
                    except Exception:
                        return ''
                    if 0 <= rid < int(n_teams_c):
                        # English teams: One Resolver to Rule Them All (with robust fallback)
                        nm = ''
                        try:
                            nm = self._sr__resolve_team_idx_to_name(rid, suf=suf, root=root)
                        except Exception:
                            nm = ''
                        if nm and not (isinstance(nm, str) and nm.startswith('#')):
                            return nm
                        # Fallback: team idx -> TeamID -> CLUBS name
                        try:
                            prem = getattr(self, '_cwc__prem_teamids_cache', None)
                            div1 = getattr(self, '_cwc__div1_teamids_cache', None)
                            if not isinstance(prem, list) or not isinstance(div1, list):
                                prem = self._sr__load_div_teamids(Path(root), suf, 'Premier')
                                div1 = self._sr__load_div_teamids(Path(root), suf, 'First Division')
                                self._cwc__prem_teamids_cache = prem
                                self._cwc__div1_teamids_cache = div1
                            tid = None
                            if rid < 22 and rid < len(prem):
                                tid = prem[rid]
                            elif rid >= 22 and (rid-22) < len(div1):
                                tid = div1[rid-22]
                            if tid is not None:
                                nm2 = self._sr__teamid_to_clubname(int(tid))
                                if nm2:
                                    return nm2
                        except Exception:
                            pass
                        return nm if nm else f'IDX {rid}'
                    # European: CLUBS direct
                    try:
                        if hasattr(self, '_sr__clubs_name_by_index'):
                            return self._sr__clubs_name_by_index(rid)
                    except Exception:
                        pass
                    try:
                        all_clubs = getattr(self, 'all_clubs', None)
                        if isinstance(all_clubs, list) and 0 <= rid < len(all_clubs):
                            nm = (all_clubs[rid][0] or '').strip()
                            if nm:
                                return nm
                    except Exception:
                        pass
                    return f'CLUBS[{rid}]'

                # Played inference: Event E is played if Event E+1 has any authored HH/AA.
                def _event_auth(off0: int, cnt: int) -> bool:
                    if not eur_data_c:
                        return False
                    for j in range(int(cnt)):
                        off = int(off0) + j * 8
                        hh = _u16be(eur_data_c, off + 0)
                        aa = _u16be(eur_data_c, off + 2)
                        if hh != 0 or aa != 0:
                            return True
                    return False

                # Scan events in order to find prev/next involving managed club
                prev_s = ''
                next_s = ''
                appeared = False

                for idx_ev, (st, cnt, off0) in enumerate(cwc_events):
                    is_auth = _event_auth(off0, cnt)
                    if not is_auth:
                        continue

                    # Determine if this event is played
                    if idx_ev < len(cwc_events) - 1:
                        nxt = cwc_events[idx_ev + 1]
                        is_played = _event_auth(nxt[2], nxt[1])  # next event authored
                    else:
                        # Final: treat as played if goals are non-zero or winner derivable (non-draw)
                        offF = int(off0)
                        hhF = _u16be(eur_data_c, offF + 0); aaF = _u16be(eur_data_c, offF + 2)
                        hgF = _u16be(eur_data_c, offF + 4); agF = _u16be(eur_data_c, offF + 6)
                        is_played = ((hgF != 0 or agF != 0) or (hhF != 0 or aaF != 0 and hgF != agF))

                    for j in range(int(cnt)):
                        off = int(off0) + j * 8
                        hh = _u16be(eur_data_c, off + 0)
                        aa = _u16be(eur_data_c, off + 2)
                        hg = _u16be(eur_data_c, off + 4)
                        ag = _u16be(eur_data_c, off + 6)
                        if hh == 0 and aa == 0:
                            continue

                        if managed_club_c is None:
                            continue

                        ch = _cwc_canon_id(hh)
                        ca = _cwc_canon_id(aa)
                        if ch != managed_club_c and ca != managed_club_c:
                            continue

                        appeared = True
                        hnm = _name_for_raw_cwc(hh)
                        anm = _name_for_raw_cwc(aa)

                        if is_played:
                            prev_s = f"{st}: {hnm} {int(hg)}-{int(ag)} {anm}"
                        else:
                            if not next_s:
                                next_s = f"{st}: {hnm} v {anm}"

                # Status (DNQ/Active/Eliminated/Complete)
                status = ''
                if managed_club_c is None:
                    status = ''
                elif not appeared:
                    status = 'DNQ'
                elif next_s:
                    status = 'Active'
                else:
                    # No future fixtures; if final played and won => Complete else Eliminated
                    try:
                        offF = int(cwc_events[-1][2])
                        hhF = _u16be(eur_data_c, offF + 0); aaF = _u16be(eur_data_c, offF + 2)
                        hgF = _u16be(eur_data_c, offF + 4); agF = _u16be(eur_data_c, offF + 6)
                        final_auth = (hhF != 0 or aaF != 0)
                        final_played = (hgF != 0 or agF != 0 or (final_auth and hgF != agF))
                        if final_played and final_auth:
                            win_raw = None
                            if hgF != agF:
                                win_raw = hhF if hgF > agF else aaF

                            # Set winner display for completed competition (avoid 00->Arsenal ghosts by requiring final_auth + non-draw)
                            if win_raw is not None:
                                try:
                                    self.save_repo_detail_vars['cwc_winner'].set(_name_for_raw_cwc(int(win_raw)))
                                except Exception:
                                    pass

                            # winner derivable only if non-draw
                            if win_raw is not None and _cwc_canon_id(win_raw) == managed_club_c:
                                status = 'Complete'
                            else:
                                status = 'Eliminated'
                        else:
                            status = 'Eliminated'
                    except Exception:
                        status = 'Eliminated'

                try:
                    self.save_repo_detail_vars['cwc_status'].set(status)
                    self.save_repo_detail_vars['cwc_prev'].set(prev_s or '')
                    self.save_repo_detail_vars['cwc_next'].set(next_s or '')
                except Exception:
                    pass

                # Patch 5: CWC Winner gating (competition winner, UEFA-style: no 00->Arsenal ghosts)
                try:
                    # Default blank
                    try:
                        self.save_repo_detail_vars['cwc_winner'].set('')
                    except Exception:
                        pass

                    if eur_data_c:
                        offF = int(cwc_events[-1][2])
                        hhF = _u16be(eur_data_c, offF + 0); aaF = _u16be(eur_data_c, offF + 2)
                        hgF = _u16be(eur_data_c, offF + 4); agF = _u16be(eur_data_c, offF + 6)
                        final_auth = (hhF != 0 or aaF != 0)

                        win_raw = None

                        # Primary: derive from final score if non-draw
                        if final_auth and hgF != agF:
                            win_raw = hhF if hgF > agF else aaF

                        # Secondary: probe MISC for stored winner matching either finalist (covers pens / 0-0 finals)
                        if win_raw is None and final_auth and misc_data_local:
                            try:
                                fa_can = _cwc_canon_id(hhF)
                                fb_can = _cwc_canon_id(aaF)
                                for off in (0x0010, 0x0012, 0x0014, 0x0016, 0x0018):
                                    try:
                                        cand = self._sr__read_u16le(misc_data_local, off)
                                    except Exception:
                                        cand = 0
                                    if not cand:
                                        continue
                                    cc = int(cand)
                                    if cc == fa_can or cc == fb_can:
                                        # stored as CLUBS idx
                                        win_raw = cc
                                        break
                            except Exception:
                                pass

                        if win_raw is not None:
                            try:
                                self.save_repo_detail_vars['cwc_winner'].set(_name_for_raw_cwc(int(win_raw)))
                            except Exception:
                                pass
                except Exception:
                    pass

            except Exception as e2:
                try:
                    dbg_lines.append(f'cwc_status_error: {e2}')
                except Exception:
                    pass
        
            # --- Patch 6: EC Stage only (UEFA-style inference; no euro MISC cursor) ---
            try:
                # Reset stage
                try:
                    self.save_repo_detail_vars['ec_stage'].set('')
                except Exception:
                    pass

                # Load FIX_EUR (EC lives in FIX_EUR)
                eur_data_ec = b''
                try:
                    try:
                        live_root_ec = self._sr__live_root()
                    except Exception:
                        live_root_ec = None
                    is_live_ec = (live_root_ec is not None and Path(root) == Path(live_root_ec))
                    eur_path_ec = (self._sr__find_live_slot_file('FIX_EUR', suf) if is_live_ec else self._sr__find_slot_file(root, 'FIX_EUR', suf))
                    eur_data_ec = self._sr__read_bytes(eur_path_ec) if (eur_path_ec and Path(eur_path_ec).exists()) else b''
                except Exception:
                    eur_data_ec = b''

                def _u16be_ec(buf: bytes, off: int) -> int:
                    try:
                        if off + 2 > len(buf):
                            return 0
                        return int.from_bytes(buf[off:off+2], 'big', signed=False)
                    except Exception:
                        return 0

                # LOCKED EC event table (derived offsets; do not guess)
                ec_start = 0x0406
                ec_counts = [16,16,8,8,4,4,4,4,4,4,2,1]
                ec_names  = ['R1 Leg 1','R1 Leg 2','R2 Leg 1','R2 Leg 2',
                             'Group RRG1','Group RRG2','Group RRG3','Group RRG4','Group RRG5','Group RRG6',
                             'Semi-Final','Final']
                ec_offsets = []
                cur = ec_start
                for c in ec_counts:
                    ec_offsets.append(cur)
                    cur += int(c) * 8

                def _any_auth_event(i: int) -> bool:
                    try:
                        off0 = ec_offsets[i]
                        cnt = ec_counts[i]
                    except Exception:
                        return False
                    for j in range(int(cnt)):
                        off = int(off0) + j * 8
                        hh = _u16be_ec(eur_data_ec, off + 0)
                        aa = _u16be_ec(eur_data_ec, off + 2)
                        if hh != 0 or aa != 0:
                            return True
                    return False

                # Stage inference: latest "played" event (UEFA-style: next event committed)
                # For final: consider played only if authored and non-zero goals (single match) (winner gating added later).
                stage_ec = 'Not started'
                if eur_data_ec:
                    played = [False] * 12
                    # events 0..9 played if next event has any authored
                    for i in range(0, 10):
                        try:
                            played[i] = _any_auth_event(i+1)
                        except Exception:
                            played[i] = False
                    # Semi-Final played if Final authored
                    try:
                        played[10] = _any_auth_event(11)
                    except Exception:
                        played[10] = False
                    # Final played if authored and goals bytes non-zero (draw pens support comes later)
                    try:
                        if _any_auth_event(11):
                            off0 = ec_offsets[11]
                            hh = _u16be_ec(eur_data_ec, off0 + 0)
                            aa = _u16be_ec(eur_data_ec, off0 + 2)
                            hg = _u16be_ec(eur_data_ec, off0 + 4)
                            ag = _u16be_ec(eur_data_ec, off0 + 6)
                            played[11] = (hh != 0 or aa != 0) and ((hg != 0) or (ag != 0))
                        else:
                            played[11] = False
                    except Exception:
                        played[11] = False

                    last_played = -1
                    for i in range(12):
                        if played[i] and _any_auth_event(i):
                            last_played = i
                    if last_played >= 0:
                        stage_ec = ec_names[last_played]
                    else:
                        # If nothing "played" yet but first event authored, stage = first authored event
                        for i in range(12):
                            if _any_auth_event(i):
                                stage_ec = ec_names[i]
                                break

                try:
                    self.save_repo_detail_vars['ec_stage'].set(stage_ec)
                except Exception:
                    pass

                # --- Patch 7: EC Status / Prev / Next (UEFA-style; no euro MISC cursor) ---
                try:
                    # Reset fields (winner handled in later patch)
                    for _k in ('ec_status','ec_prev','ec_next'):
                        try:
                            self.save_repo_detail_vars[_k].set('')
                        except Exception:
                            pass

                    # Managed club canonical CLUBS index (compare in CLUBS space)
                    managed_tid_ec = None
                    managed_ci_ec = None
                    try:
                        if club_info:
                            managed_tid_ec = int(club_info.get('teamid', 0) or 0)
                    except Exception:
                        managed_tid_ec = None

                    # Ensure TeamID->CLUBS identity map exists
                    try:
                        if hasattr(self, '_ensure_clubs_teamid_identity_map'):
                            self._ensure_clubs_teamid_identity_map()
                    except Exception:
                        pass

                    _tid_to_ci = getattr(self, 'teamid_to_clubs_index', None)
                    try:
                        if isinstance(_tid_to_ci, dict) and managed_tid_ec is not None:
                            managed_ci_ec = _tid_to_ci.get(int(managed_tid_ec))
                    except Exception:
                        managed_ci_ec = None

                    # Helpers: TEAM idx -> TeamID, raw fixture id -> CLUBS idx
                    def _teamidx_to_teamid_ec(team_idx: int) -> int:
                        try:
                            i = int(team_idx)
                        except Exception:
                            return -1
                        try:
                            if i < 0:
                                return -1
                            if i < 22:
                                rec = i
                                p = self._sr__find_live_slot_file('TEAM1', suf) if is_live_ec else self._sr__find_slot_file(root, 'TEAM1', suf)
                                b = self._sr__read_bytes(p) if (p and Path(p).exists()) else b''
                            else:
                                rec = i - 22
                                p = self._sr__find_live_slot_file('TEAM2', suf) if is_live_ec else self._sr__find_slot_file(root, 'TEAM2', suf)
                                b = self._sr__read_bytes(p) if (p and Path(p).exists()) else b''
                            off = int(rec) * TEAM_REC_SIZE + TEAM_OFF_TEAMID
                            if off < 0 or off >= len(b):
                                return -1
                            return int(b[off])
                        except Exception:
                            return -1

                    def _raw_to_clubs_idx_ec(raw_id: int) -> int:
                        try:
                            rid = int(raw_id)
                        except Exception:
                            return -1
                        if rid < 0:
                            return -1
                        n_teams = len(getattr(self, 'teams_global', [])) or 46
                        if 0 <= rid < int(n_teams):
                            tid = _teamidx_to_teamid_ec(rid)
                            if tid < 0:
                                return -1
                            if isinstance(_tid_to_ci, dict):
                                ci = _tid_to_ci.get(int(tid))
                                return int(ci) if ci is not None else -1
                            return -1
                        # Euro ids are already CLUBS idx in FIX_EUR for EC
                        return rid

                    def _name_for_raw_ec(rid: int) -> str:
                        # Display rule (LOCKED): English via resolver, Euro via CLUBS
                        try:
                            i = int(rid)
                        except Exception:
                            return ''
                        n_teams = len(getattr(self, 'teams_global', [])) or 46
                        if 0 <= i < int(n_teams):
                            try:
                                nm = self._sr__resolve_team_idx_to_name(i, suf=suf, root=root)
                                nm = str(nm or '').strip()
                            except Exception:
                                nm = ''
                            if nm and (not nm.startswith('#')) and (not nm.upper().startswith('IDX')):
                                return nm
                            # fallback: TEAM idx -> TeamID -> clubname
                            try:
                                tid = _teamidx_to_teamid_ec(i)
                                if tid >= 0:
                                    return self._sr__teamid_to_clubname(int(tid))
                            except Exception:
                                pass
                            return f"#{i}"
                        # Euro: CLUBS direct
                        try:
                            if hasattr(self, '_sr__clubs_name_by_index'):
                                return self._sr__clubs_name_by_index(i)
                        except Exception:
                            pass
                        try:
                            all_clubs = getattr(self, 'all_clubs', None)
                            if isinstance(all_clubs, list) and 0 <= i < len(all_clubs):
                                nm = (all_clubs[i][0] or '').strip()
                                if nm:
                                    return nm
                        except Exception:
                            pass
                        return f"CLUBS[{i}]"

                    # Derive played[] same way as stage logic above
                    played_ec = [False] * 12
                    for i in range(0, 10):
                        try:
                            played_ec[i] = _any_auth_event(i+1)
                        except Exception:
                            played_ec[i] = False
                    try:
                        played_ec[10] = _any_auth_event(11)
                    except Exception:
                        played_ec[10] = False
                    try:
                        off0 = ec_offsets[11]
                        hh = _u16be_ec(eur_data_ec, off0 + 0)
                        aa = _u16be_ec(eur_data_ec, off0 + 2)
                        hg = _u16be_ec(eur_data_ec, off0 + 4)
                        ag = _u16be_ec(eur_data_ec, off0 + 6)
                        played_ec[11] = (hh != 0 or aa != 0) and ((hg != 0) or (ag != 0))
                    except Exception:
                        played_ec[11] = False

                    appeared_ec = False
                    prev_s_ec = ''
                    next_s_ec = ''

                    def _fmt_ec_line(st: str, hh: int, aa: int, hg: int, ag: int, played: bool) -> str:
                        hnm = _name_for_raw_ec(hh)
                        anm = _name_for_raw_ec(aa)
                        if not played:
                            return f"{st}: {hnm} v {anm}"
                        return f"{st}: {hnm} {int(hg)}-{int(ag)} {anm}"

                    if managed_ci_ec is not None and int(managed_ci_ec) >= 0:
                        for i in range(0, 12):
                            if not _any_auth_event(i):
                                continue
                            off0 = ec_offsets[i]
                            cnt = ec_counts[i]
                            st = ec_names[i]
                            for j in range(int(cnt)):
                                off = int(off0) + j * 8
                                hh = _u16be_ec(eur_data_ec, off + 0)
                                aa = _u16be_ec(eur_data_ec, off + 2)
                                if hh == 0 and aa == 0:
                                    continue
                                ci_h = _raw_to_clubs_idx_ec(hh)
                                ci_a = _raw_to_clubs_idx_ec(aa)
                                if ci_h < 0 or ci_a < 0:
                                    continue
                                if int(ci_h) != int(managed_ci_ec) and int(ci_a) != int(managed_ci_ec):
                                    continue
                                appeared_ec = True
                                hg = _u16be_ec(eur_data_ec, off + 4)
                                ag = _u16be_ec(eur_data_ec, off + 6)
                                if played_ec[i]:
                                    prev_s_ec = _fmt_ec_line(st, hh, aa, hg, ag, True)
                                else:
                                    if not next_s_ec:
                                        next_s_ec = _fmt_ec_line(st, hh, aa, hg, ag, False)

                    if managed_ci_ec is None:
                        status_ec = ''
                    elif not appeared_ec:
                        status_ec = 'DNQ'
                    elif next_s_ec:
                        status_ec = 'Active'
                    else:
                        won_ec = False
                        try:
                            off0 = ec_offsets[11]
                            fh = _u16be_ec(eur_data_ec, off0 + 0)
                            fa = _u16be_ec(eur_data_ec, off0 + 2)
                            fg = _u16be_ec(eur_data_ec, off0 + 4)
                            fga = _u16be_ec(eur_data_ec, off0 + 6)
                            if (fh != 0 or fa != 0) and (fg != fga) and played_ec[11]:
                                ci_fh = _raw_to_clubs_idx_ec(fh)
                                ci_fa = _raw_to_clubs_idx_ec(fa)
                                if fg > fga and int(ci_fh) == int(managed_ci_ec):
                                    won_ec = True
                                if fga > fg and int(ci_fa) == int(managed_ci_ec):
                                    won_ec = True
                        except Exception:
                            won_ec = False
                        status_ec = 'Complete' if won_ec else 'Eliminated'

                    try:
                        self.save_repo_detail_vars['ec_status'].set(status_ec or '')
                        self.save_repo_detail_vars['ec_prev'].set(prev_s_ec or '')
                        self.save_repo_detail_vars['ec_next'].set(next_s_ec or '')
                    except Exception:
                        pass
                except Exception as _e_ec7:
                    try:
                        dbg_lines.append(f'ec_status_error: {_e_ec7}')
                    except Exception:
                        pass
                    pass
                # Patch 8: EC Winner gating (competition winner; UEFA-style inference; avoids 00->Arsenal ghosts)
                try:
                    try:
                        self.save_repo_detail_vars['ec_winner'].set('')
                    except Exception:
                        pass

                    if eur_data_ec:
                        offF = ec_offsets[11]
                        fh = _u16be_ec(eur_data_ec, offF + 0)
                        fa = _u16be_ec(eur_data_ec, offF + 2)
                        fg = _u16be_ec(eur_data_ec, offF + 4)
                        fga = _u16be_ec(eur_data_ec, offF + 6)

                        final_auth = (fh != 0 or fa != 0)
                        win_raw = None

                        # Primary: derive from final score if non-draw (single match)
                        if final_auth and played_ec[11] and (fg != fga):
                            win_raw = fh if fg > fga else fa

                        # Secondary: if draw (incl 0-0 pens), probe MISC for a stored winner that matches either finalist (guarded)
                        misc_buf = None
                        try:
                            misc_buf = misc_data_local
                        except Exception:
                            misc_buf = None
                        if win_raw is None and final_auth and misc_buf:
                            try:
                                ci_fh = _raw_to_clubs_idx_ec(fh)
                                ci_fa = _raw_to_clubs_idx_ec(fa)
                                for off in (0x0010, 0x0012, 0x0014, 0x0016, 0x0018):
                                    try:
                                        cand = self._sr__read_u16le(misc_buf, off)
                                    except Exception:
                                        cand = 0
                                    if not cand:
                                        continue
                                    cc = int(cand)
                                    if cc == int(ci_fh) or cc == int(ci_fa):
                                        win_raw = cc
                                        break
                            except Exception:
                                pass

                        if win_raw is not None:
                            try:
                                self.save_repo_detail_vars['ec_winner'].set(_name_for_raw_ec(int(win_raw)))
                            except Exception:
                                pass
                except Exception:
                    pass

            except Exception as e:
                try:
                    dbg_lines.append(f'ec_stage_error: {e}')
                except Exception:
                    pass

        except Exception as e:
            try:
                dbg_lines.append(f'cwc_stage_error: {e}')
            except Exception:
                pass


        # Write debug
        try:
            if getattr(self, 'save_repo_debug_text', None):
                self.save_repo_debug_text.configure(state='normal')
                self.save_repo_debug_text.delete('1.0','end')
                self.save_repo_debug_text.insert('1.0', '\n'.join(dbg_lines))
                self.save_repo_debug_text.configure(state='disabled')
        except Exception:
            pass

    def _save_repo_on_select(self):
        try:
            sel = self.save_repo_list.curselection()
            if not sel:
                return
            idx = int(sel[0])
            if idx < 0 or idx >= len(getattr(self, '_save_repo_items', []) or []):
                return
            snap_dir, label, exported, root, suf, v = self._save_repo_items[idx]
            self._save_repo_selected_snap_dir = snap_dir

            # Snapshot root + suffix (precomputed)

            try:
                self._sr_selected_snapshot = {
                    'snap_dir': snap_dir,
                    'root': root,
                    'source_suffix': suf,
                    'label': label,
                    'exported': exported,
                    'validation': v,
                    'is_valid': bool(v.get('ok_required')) if isinstance(v, dict) else True,
                }
            except Exception:
                pass

            # Enable delete for real snapshots (exported by tool)
            try:
                meta = snap_dir / 'save_meta.json'
                if getattr(self, 'btn_repo_delete', None):
                    self.btn_repo_delete.configure(state=('normal' if meta.exists() else 'disabled'), command=self._save_repo_delete_snapshot)
            except Exception:
                pass

            # Populate Details panel using shared pipeline
            self._save_repo_populate_details_from_root(
                root=root,
                suf=suf,
                label=label,
                exported=exported,
                label_hint=label
            )

            try:
                self._sr_refresh_all_visible_maps()
            except Exception:
                pass

        except Exception:
            pass

        # Keep slot selection visually highlighted
        try:
            self._sr__reassert_slot_selection_visual()
        except Exception:
            pass

    def _save_repo_export_snapshot_prefilled_slot(self, suf: str):
        """Same as export snapshot, but slot suffix is preselected."""
        try:
            from tkinter import simpledialog
        except Exception:
            simpledialog = None

        try:
            repo = Path(self.save_repo_dir_var.get()).expanduser()
            repo.mkdir(parents=True, exist_ok=True)

            suf = (suf or '').strip().upper()[:1]
            if suf not in ('S','T','U','V'):
                messagebox.showerror('Export snapshot', 'Invalid slot. Use S, T, U, or V.')
                return

            live_root = self._sr__live_root()
            misc_path = self._sr__find_live_slot_file('MISC', suf)
            week = 0
            if misc_path and misc_path.exists():
                misc = self._sr__read_bytes(misc_path)
                week = self._sr__read_u16le(misc, 0x0000)
            suggested = f"{suf} Week {week}" if week else f"Slot {suf}"
            label = suggested
            if simpledialog:
                s = simpledialog.askstring('Export snapshot', 'Snapshot label', initialvalue=suggested)
                if s is None:
                    return
                label = s.strip() or suggested

            ts = datetime.datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            slug = re.sub(r'[^A-Za-z0-9._-]+', '_', label).strip('_')
            folder_name = f"{ts}_{slug}" if slug else ts
            snap_dir = repo / folder_name
            files_dir = snap_dir / 'files'
            files_dir.mkdir(parents=True, exist_ok=False)

            stems = ['TEAM1','TEAM2','PLAYER1','PLAYER2','MANAGER','MISC','FIXT1','FIXT2','FIX_EUR']
            copied = []
            for stem in stems:
                src = self._sr__find_live_slot_file(stem, suf)
                if src and src.exists() and src.is_file():
                    dst = files_dir / src.name
                    shutil.copy2(str(src), str(dst))
                    copied.append(dst)

            if not copied:
                try:
                    shutil.rmtree(str(snap_dir), ignore_errors=True)
                except Exception:
                    pass
                messagebox.showerror('Export snapshot', f"No slot files found for slot {suf} in {live_root}.")
                return

            self._save_repo_refresh_list()
        except Exception as e:
            messagebox.showerror('Export snapshot', f'Export failed: {e}')

    def _save_repo_import_selected_snapshot_into_selected_slot(self):
        # Convenience: import currently selected snapshot into currently selected slot
        try:
            suf = getattr(self, '_sr_selected_slot_suffix', None)
            snap = getattr(self, '_sr_selected_snapshot', None)
            if not suf or not snap:
                return
            snap_dir = snap.get('snap_dir') if isinstance(snap, dict) else None
            if not snap_dir:
                return
            self._save_repo_import_snapshot_to_slot(Path(snap_dir), suf)
        except Exception as e:
            try:
                messagebox.showerror('Import snapshot', f'Import failed: {e}')
            except Exception:
                pass

    def _save_repo_import_snapshot_to_slot(self, snap_dir: Path, target_suf: str):
        # Internal import: stage snapshot into target slot (no disk writes until Commit)
        # Guard rails: do not stage if there are uncommitted changes or an existing staged op
        if self._sr__has_blocking_uncommitted_changes():
            try:
                messagebox.showerror('Import snapshot', 'You have uncommitted changes or another staged operation. Commit or clear staged changes first.')
            except Exception:
                pass
            return

        snap_dir = Path(snap_dir)
        root = self._sr__snapshot_root(snap_dir)
        src_suf = self._sr__detect_slot_suffix(root)
        if not src_suf:
            raise RuntimeError('Could not detect slot suffix in snapshot files (S/T/U/V).')
        target_suf = (target_suf or src_suf).strip().upper()[:1]
        if target_suf not in ('S','T','U','V'):
            raise RuntimeError('Invalid target slot. Use S, T, U, or V.')

        stems = ['TEAM1','TEAM2','PLAYER1','PLAYER2','MANAGER','MISC','FIXT1','FIXT2','FIX_EUR']
        files = {}
        missing = []
        for stem in stems:
            p = self._sr__find_slot_file(root, stem, src_suf)
            if p and p.exists():
                files[stem] = bytes(self._sr__read_bytes(p))
            else:
                if stem in ('TEAM1','TEAM2','PLAYER1','PLAYER2','MANAGER','MISC','FIXT1','FIXT2'):
                    missing.append(stem)
        if missing:
            raise RuntimeError('Snapshot missing required files: ' + ', '.join(missing))

        # Load core buffers (in-memory)
        self.db_team1_data = bytearray(files['TEAM1'])
        self.db_team2_data = bytearray(files['TEAM2'])
        self.db_player1_data = bytearray(files['PLAYER1'])
        self.db_player2_data = bytearray(files['PLAYER2'])

        # Managers loader expects a path; use a temp file
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            mp = td / f'MANAGER{src_suf}.DAT'
            mp.write_bytes(files['MANAGER'])
            self._load_managers_file_from_path(mp)

        self.pending_save_repo_import = {
            'op': 'import',
            'target_slot': target_suf,
            'source_suffix': src_suf,
            'source_snapshot': str(snap_dir),
            'files': files,
        }

        try:
            self._save_repo_update_staged_banner()
        except Exception:
            pass

        try:
            self._save_repo_update_staged_banner()
        except Exception:
            pass

        self.db_mode = True
        self.db_source = f'slot:{target_suf}'

        try:
            self.team_combo['values'] = self._db_master_team_list()
        except Exception:
            pass
        if not self.team_var.get():
            try:
                self.team_var.set(self._db_master_team_list()[0])
            except Exception:
                pass
        self.current_club = self.team_var.get()
        try:
            self._db_switch_active_for_team(self.current_club)
        except Exception:
            pass
        try:
            self.on_select_team()
        except Exception:
            pass

        msg = f'Snapshot staged into slot {target_suf}. Click Save (Commit) to write to disk.'
        try:
            self._log_status(msg)
        except Exception:
            pass
        try:
            self.status_var.set(msg)
        except Exception:
            pass

    def _save_repo_import_snapshot(self):
        """Stage a repository snapshot into a live save slot (S/T/U/V).

        IMPORTANT: This does NOT write to disk.
        Disk writes happen only when the user clicks Save (Commit).

        What this does:
        - Loads TEAM/PLAYER/MANAGER into editor buffers (so UI reflects snapshot immediately)
        - Stages MISC/FIXT/FIX_EUR bytes to be written by Save (Commit)
        """
        try:
            from tkinter import simpledialog
        except Exception:
            simpledialog = None

        snap_dir = getattr(self, '_save_repo_selected_snap_dir', None)
        if not snap_dir:
            try:
                messagebox.showerror('Import snapshot', 'No snapshot selected.')
            except Exception:
                pass
            return

        try:
            snap_dir = Path(snap_dir)
            root = self._sr__snapshot_root(snap_dir)
            src_suf = self._sr__detect_slot_suffix(root)
            if not src_suf:
                messagebox.showerror('Import snapshot', 'Could not detect slot suffix in snapshot files (S/T/U/V).')
                return

            # Choose target slot
            target_suf = src_suf
            if simpledialog:
                s = simpledialog.askstring('Import snapshot', 'Import into which save slot? (S/T/U/V)', initialvalue=src_suf)
                if s is None:
                    return
                target_suf = (s.strip().upper()[:1] if s.strip() else src_suf)
            if target_suf not in ('S','T','U','V'):
                messagebox.showerror('Import snapshot', 'Invalid slot. Use S, T, U, or V.')
                return

            # Use shared internal importer
            self._save_repo_import_snapshot_to_slot(snap_dir, target_suf)
            return

            # Read snapshot bytes
            stems = ['TEAM1','TEAM2','PLAYER1','PLAYER2','MANAGER','MISC','FIXT1','FIXT2','FIX_EUR']
            files = {}
            missing = []
            for stem in stems:
                p = self._sr__find_slot_file(root, stem, src_suf)
                if p and p.exists():
                    files[stem] = bytes(self._sr__read_bytes(p))
                else:
                    if stem in ('TEAM1','TEAM2','PLAYER1','PLAYER2','MANAGER','MISC','FIXT1','FIXT2'):
                        missing.append(stem)
            if missing:
                messagebox.showerror('Import snapshot', 'Snapshot missing required files: ' + ', '.join(missing))
                return

            # Load the core DB buffers from snapshot bytes (no disk writes to live DATA)
            self.db_team1_data = bytearray(files['TEAM1'])
            self.db_team2_data = bytearray(files['TEAM2'])
            self.db_player1_data = bytearray(files['PLAYER1'])
            self.db_player2_data = bytearray(files['PLAYER2'])

            # Managers loader expects a path; use a temp file, but this still does NOT touch live DATA.
            import tempfile
            with tempfile.TemporaryDirectory() as td:
                td = Path(td)
                mp = td / f'MANAGER{src_suf}.DAT'
                mp.write_bytes(files['MANAGER'])
                self._load_managers_file_from_path(mp)

            # Stage non-core files for Save (Commit)
            self.pending_save_repo_import = {
                'op': 'import',
                'target_slot': target_suf,
                'source_suffix': src_suf,
                'source_snapshot': str(snap_dir),
                'files': files,
            }

            # Switch editor to DB slot mode for TARGET slot (buffers are already loaded)
            self.db_mode = True
            self.db_source = f'slot:{target_suf}'

            try:
                self.team_combo['values'] = self._db_master_team_list()
            except Exception:
                pass
            if not self.team_var.get():
                try:
                    self.team_var.set(self._db_master_team_list()[0])
                except Exception:
                    pass

            self.current_club = self.team_var.get()
            try:
                self._db_switch_active_for_team(self.current_club)
            except Exception:
                pass
            try:
                self.on_select_team()
            except Exception:
                pass

            msg = f"Snapshot staged into slot {target_suf}. Click Save (Commit) to write to disk."
            try:
                self._log_status(msg)
            except Exception:
                pass
            try:
                self.status_var.set(msg)
            except Exception:
                pass

        except Exception as e:
            try:
                messagebox.showerror('Import snapshot', str(e))
            except Exception:
                pass
            return


    def _save_repo_wipe_slot(self):
        # Guard rails
        if self._sr__has_blocking_uncommitted_changes():
            try:
                messagebox.showerror('Reset/Wipe slot', 'You have uncommitted changes or another staged operation. Commit or clear staged changes first.')
            except Exception:
                pass
            return

        """Stage a save-slot reset/wipe back to base-game templates.

        This does NOT write to disk. It stages template bytes into the editor buffers
        and into `pending_save_repo_import` (shared commit path) so the actual write
        happens only on File->Save (Commit).

        Wipe semantics:
          - TEAM1/TEAM2/PLAYER1/PLAYER2/MANAGER buffers become the non-lettered base templates
          - MISC/FIXT1/FIXT2/FIX_EUR are staged for the chosen target slot
        """
        try:
            from tkinter import simpledialog
        except Exception:
            simpledialog = None

        # Choose target slot
        target_suf = 'S'
        if simpledialog:
            s = simpledialog.askstring('Reset/Wipe slot', 'Reset which save slot? (S/T/U/V)', initialvalue='S')
            if s is None:
                return
            target_suf = (s.strip().upper()[:1] if s.strip() else 'S')
        if target_suf not in ('S', 'T', 'U', 'V'):
            try:
                messagebox.showerror('Reset/Wipe slot', 'Invalid slot. Use S, T, U, or V.')
            except Exception:
                pass
            return

        # Confirm
        try:
            if not messagebox.askyesno('Reset/Wipe slot', f"This will reset slot {target_suf} back to the base-game templates.\n\nNo files will be written until you click Save (Commit).\n\nProceed?"):
                return
        except Exception:
            pass

        base = self._sr__live_root()

        def read_template(stem_candidates):
            for nm in stem_candidates:
                p = base / nm
                if p.exists():
                    return bytes(self._sr__read_bytes(p))
            return None

        # Core templates
        t_team1 = read_template(['TEAM1.DAT'])
        t_team2 = read_template(['TEAM2.DAT'])
        t_p1 = read_template(['PLAYER1.DAT'])
        t_p2 = read_template(['PLAYER2.DAT'])
        t_mgr = read_template(['MANAGER.DAT', 'MANAGERS.DAT'])

        missing = [k for k, v in [('TEAM1', t_team1), ('TEAM2', t_team2), ('PLAYER1', t_p1), ('PLAYER2', t_p2), ('MANAGER', t_mgr)] if v is None]
        if missing:
            try:
                messagebox.showerror('Reset/Wipe slot', 'Missing base template files in DATA: ' + ', '.join(missing))
            except Exception:
                pass
            return

        # Non-core templates (optional but expected)
        t_misc = read_template(['MISC.DAT'])
        t_fixt1 = read_template(['FIXT1.DAT'])
        t_fixt2 = read_template(['FIXT2.DAT'])
        t_eur = read_template(['FIX_EUR.DAT', 'FIX_EUR.DAT'])

        # Load buffers immediately (in-memory)
        self.db_team1_data = bytearray(t_team1)
        self.db_team2_data = bytearray(t_team2)
        self.db_player1_data = bytearray(t_p1)
        self.db_player2_data = bytearray(t_p2)
        # Managers loader expects a path; use a temp file.
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            mp = td / 'MANAGER.DAT'
            mp.write_bytes(t_mgr)
            self._load_managers_file_from_path(mp)

        # Stage for Save (Commit)
        files = {
            'TEAM1': t_team1,
            'TEAM2': t_team2,
            'PLAYER1': t_p1,
            'PLAYER2': t_p2,
            'MANAGER': t_mgr,
        }
        if t_misc is not None:
            files['MISC'] = t_misc
        if t_fixt1 is not None:
            files['FIXT1'] = t_fixt1
        if t_fixt2 is not None:
            files['FIXT2'] = t_fixt2
        if t_eur is not None:
            files['FIX_EUR'] = t_eur
            files['FIX_EUR'] = t_eur

        self.pending_save_repo_import = {
            'op': 'wipe',
            'target_slot': target_suf,
            'source_suffix': None,
            'source_snapshot': None,
            'files': files,
        }

        # Switch editor to DB slot mode
        try:
            self._save_repo_update_staged_banner()
        except Exception:
            pass

        self.db_mode = True
        self.db_source = f'slot:{target_suf}'
        try:
            self.team_combo['values'] = self._db_master_team_list()
        except Exception:
            pass
        if not self.team_var.get():
            try:
                self.team_var.set(self._db_master_team_list()[0])
            except Exception:
                pass
        self.current_club = self.team_var.get()
        try:
            self._db_switch_active_for_team(self.current_club)
        except Exception:
            pass
        try:
            self.on_select_team()
        except Exception:
            pass

        msg = f"Slot {target_suf} reset staged. Click Save (Commit) to write base templates to disk."
        try:
            self._log_status(msg)
        except Exception:
            pass
        try:
            self.status_var.set(msg)
        except Exception:
            pass

        return


    def _save_repo_delete_snapshot(self):
        """Delete the currently selected snapshot folder from the repository."""
        try:
            sel = self.save_repo_list.curselection()
            if not sel:
                return
            idx = int(sel[0])
            if idx < 0 or idx >= len(self._save_repo_items):
                return
            snap_dir, label, exported, *_ = self._save_repo_items[idx]
            # Safety: only delete snapshots created by our exporter (must have meta file)
            meta = snap_dir / 'save_meta.json'
            if not meta.exists():
                messagebox.showerror('Delete snapshot', 'Refusing to delete: selected folder does not look like an exported snapshot.')
                return
            if not messagebox.askyesno('Delete snapshot', f"Delete snapshot '{label}'?\n\nThis will permanently remove the folder:\n{snap_dir}"):
                return
            shutil.rmtree(snap_dir)
            self._save_repo_refresh_list()
        except Exception as e:
            try:
                messagebox.showerror('Delete snapshot', f"Delete failed: {e}")
            except Exception:
                pass
                



    # --- Fixtures: FA Cup (Patch 4b5) ---
    def _fixtures_render_fa(self, f):
        # Round-centric FA Cup display using a Text widget so we can bold-highlight
        # the selected team's tie reliably (Listbox per-item font is not portable).
        for w in f.winfo_children():
            w.destroy()

        try:
            subject = int(self._current_team_index())
        except Exception:
            subject = None

        if subject is None:
            ttk.Label(f, text="No team selected.").grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            return

        data = getattr(self, "buf_fix_eur", None)
        if not data:
            ttk.Label(f, text="No FA Cup data loaded.").grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            return

        rounds = [
            ("R1", 36, 0x0668),
            ("R2", 18, 0x0788),
            ("R3", 32, 0x0818),
            ("R4", 16, 0x0918),
            ("R5", 8,  0x0998),
            ("QF", 4,  0x09D8),
            ("SF", 2,  0x09F8),
            ("Final", 1, 0x0A08),
        ]

        # Text widget + scrollbar
        f.grid_rowconfigure(0, weight=1)
        f.grid_columnconfigure(0, weight=1)

        ysb = ttk.Scrollbar(f, orient="vertical")
        ysb.grid(row=0, column=1, sticky="ns")

        txt = tk.Text(f, width=70, height=28, wrap="none", yscrollcommand=ysb.set)
        txt.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        ysb.config(command=txt.yview)

        # Configure fonts for bold tag
        try:
            base_font = tkfont.nametofont(txt.cget("font"))
            bold_font = base_font.copy()
            bold_font.configure(weight="bold")
            txt.tag_configure("bold", font=bold_font)
        except Exception:
            # If font config fails, we still provide a visible marker
            txt.tag_configure("bold")

        found_any = False

        def _write(line: str, bold: bool = False):
            start = txt.index("end-1c")
            txt.insert("end", line + "\n")
            if bold:
                end = txt.index("end-1c")
                try:
                    txt.tag_add("bold", start, end)
                except Exception:
                    pass

        for rnd, count, off in rounds:
            pos = off
            round_had_any = False

            # First pass: read all fixtures in this round and detect merge/partial state
            recs = []
            round_partial = False  # any fixture has exactly one side set (0 xor nonzero)
            for _ in range(count):
                if pos + 8 > len(data):
                    break
                hh, aa, hg, ag = struct.unpack_from(">HHHH", data, pos)
                evidence_played = (hg != 0 or ag != 0)
                pos += 8
                recs.append((hh, aa, hg, ag, evidence_played))
                if (hh == 0) ^ (aa == 0):
                    round_partial = True

            for (hh, aa, hg, ag, evidence_played) in recs:
                # Fully unset placeholder -> skip
                # NOTE: FA R3 has a special merge placeholder edge-case: Arsenal is index 0,
                # so 'TBD v Arsenal' appears as HH=0, AA=0. Treat that as real ONLY while the round is partial.
                if hh == 0 and aa == 0:
                    if evidence_played:
                        # Both sides are 0 but a score exists: treat as real (Arsenal is idx 0).
                        pass
                    elif rnd == 'R3' and round_partial:
                        # Merge placeholder edge-case: treat as TBD v Arsenal (index 0).
                        pass
                    else:
                        # Fully unset slot: display as TBD v TBD (keeps later rounds visible after randomisation).
                        hh_name = 'TBD'
                        aa_name = 'TBD'
                        played = False
                        is_subject = False
                        # Render immediately using the standard path below

                hh_name = None
                aa_name = None
                # If index is 0 (Arsenal) and we have evidence this fixture is real (score recorded),
                # do NOT treat it as a TBD placeholder.
                if hh == 0 and evidence_played:
                    try:
                        hh_name = self._fixtures_resolve_cup_team(0)
                    except Exception:
                        hh_name = "Team 0"
                if aa == 0 and evidence_played:
                    try:
                        aa_name = self._fixtures_resolve_cup_team(0)
                    except Exception:
                        aa_name = "Team 0"

                if hh != 0:
                    try:
                        hh_name = self._fixtures_resolve_cup_team(hh)
                    except Exception:
                        hh_name = f"Team {hh}"
                if aa != 0:
                    try:
                        aa_name = self._fixtures_resolve_cup_team(aa)
                    except Exception:
                        aa_name = f"Team {aa}"

                played = (hg != 0 or ag != 0)
                neutral_home = hh_name if hh_name else "TBD"
                neutral_away = aa_name if aa_name else "TBD"
                involves_subject = (hh == subject) or (aa == subject)

                # Guard: if both sides are 0 (TBD v TBD), never treat as Arsenal highlight
                if subject == 0 and hh == 0 and aa == 0:
                    involves_subject = False
                # Patch 4b7: Arsenal (0) highlight guard
                # If one side is 0 (TBD placeholder) and unplayed, do NOT treat as Arsenal
                if subject == 0 and ((hh == 0) ^ (aa == 0)) and (hg == 0 and ag == 0):
                    involves_subject = False

                # Ignore rogue later-stage FA fixtures (base DB stale bytes) until earlier rounds populate.
                # If SF/Final has teams set but no goals and the round isn't "partial", treat as unset.
                try:
                    if rnd in ("SF", "Final") and (hg == 0 and ag == 0) and ((hh != 0) or (aa != 0)) and (not round_partial):
                        neutral_home = "TBD"
                        neutral_away = "TBD"
                        involves_subject = False
                        played = False
                except Exception:
                    pass

                # Special FA R3 merge placeholder: 0/0 can be used as a merge placeholder in base DB.
                # Only highlight Arsenal if we actually resolved a real side (i.e. not TBD v TBD).
                # Special FA R3 merge placeholder: in TM94 base DB, HH=0/AA=0 means TBD v Arsenal.
                # Render it as TBD v Arsenal for everyone, but only highlight if Arsenal is the selected team.
                if rnd == 'R3' and round_partial and hh == 0 and aa == 0:
                    try:
                        neutral_home = 'TBD'
                        neutral_away = self._fixtures_resolve_cup_team(0)
                    except Exception:
                        neutral_home = 'TBD'
                        neutral_away = 'Arsenal'
                    involves_subject = (subject == 0)

                if not round_had_any:
                    if txt.index("end-1c") != "1.0":
                        _write("")  # spacer between rounds
                    _write(rnd)
                    round_had_any = True

                if played:
                    line = f"    {neutral_home} {hg}-{ag} {neutral_away}"
                else:
                    line = f"    {neutral_home} v {neutral_away}"

                # Bold highlight for selected team's tie
                _write(line, bold=involves_subject)
                found_any = True

        if not found_any:
            _write("No FA Cup fixtures available.")

        # Make read-only
        txt.config(state="disabled")



    # --- Fixtures: League Cup (Patch 4c7) ---
    def _fixtures_render_lc(self, f):
        # Round-centric League Cup display using Text widget (bold highlight)
        for w in f.winfo_children():
            w.destroy()
        def _fixtures__week_cursor():
            try:
                b = getattr(self, 'buf_misc', None)
                if not b or len(b) < 2:
                    return None
                # MISC week cursor at 0x0000 (u16le)
                return int.from_bytes(b[0:2], 'little', signed=False)
            except Exception:
                return None

        week_cur = _fixtures__week_cursor()

        try:
            subject = int(self._current_team_index())
        except Exception:
            subject = None

        if subject is None:
            ttk.Label(f, text="No team selected.").grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            return

        data = getattr(self, "buf_fix_eur", None)
        if not data:
            ttk.Label(f, text="No League Cup data loaded.").grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            return

        # Events (label, n_records, offset) from Save Repo LC map (locked)
        events = [
            ("R1 L1", 18, 0x0A2B),
            ("R1 L2", 18, 0x0ABB),
            ("R2 L1", 32, 0x0B4B),
            ("R2 L2", 32, 0x0C4B),
            ("R3",    16, 0x0D4B),
            ("R4",     8, 0x0DCB),
            ("QF",     4, 0x0E0B),
            ("SF L1",  2, 0x0E2B),
            ("SF L2",  2, 0x0E3B),
            ("Final",  1, 0x0E4B),
        ]

        f.grid_rowconfigure(0, weight=1)
        f.grid_columnconfigure(0, weight=1)

        ysb = ttk.Scrollbar(f, orient="vertical")
        ysb.grid(row=0, column=1, sticky="ns")

        txt = tk.Text(f, width=70, height=28, wrap="none", yscrollcommand=ysb.set)
        txt.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        ysb.config(command=txt.yview)

        # Bold tag for selected team's fixtures
        try:
            base_font = tkfont.nametofont(txt.cget("font"))
            bold_font = base_font.copy()
            bold_font.configure(weight="bold")
            txt.tag_configure("bold", font=bold_font)
        except Exception:
            txt.tag_configure("bold")

        def _write(line: str, bold: bool = False):
            start = txt.index("end-1c")
            txt.insert("end", line + "\n")
            if bold:
                end = txt.index("end-1c")
                try:
                    txt.tag_add("bold", start, end)
                except Exception:
                    pass

        found_any = False

        # Patch 4c6: R2 L1 is not written in base game at season start.
        # If R2 L1 block is all zeros, synthesize it as the reverse of R2 L2 (same row index).
        r2_l2_rows_cache = None
        try:
            for _label, _nrec, _off in events:
                if _label == "R2 L2":
                    _pos = _off
                    _rows = []
                    for _i in range(_nrec):
                        if _pos + 8 > len(data):
                            break
                        _hh, _aa, _hg, _ag = struct.unpack_from("<HHHH", data, _pos)
                        _pos += 8
                        _rows.append((_hh, _aa, _hg, _ag))
                    r2_l2_rows_cache = _rows
                    break
        except Exception:
            r2_l2_rows_cache = None

        for e_i, (label, nrec, off) in enumerate(events):

            pos = off
            event_had_any = False

            # Read raw fixtures for this event
            rows = []
            for i in range(nrec):
                if pos + 8 > len(data):
                    break
                hh, aa, hg, ag = struct.unpack_from("<HHHH", data, pos)
                pos += 8
                rows.append((hh, aa, hg, ag))

            # Patch 4c6: synthesize R2 L1 from reverse of R2 L2 if unwritten (all zeros, unplayed)
            if label == "R2 L1" and rows and all((hh==0 and aa==0 and hg==0 and ag==0) for (hh, aa, hg, ag) in rows):
                if isinstance(r2_l2_rows_cache, list) and len(r2_l2_rows_cache) > 0:
                    rows = [(aa2, hh2, ag2, hg2) for (hh2, aa2, hg2, ag2) in r2_l2_rows_cache[:len(rows)]]

            # For 0-0 results: if the *next* stage/event has teams populated, treat this event as played/assigned.
            next_event_has_teams = False
            try:
                if e_i + 1 < len(events):
                    _nlabel, _nnrec, _noff = events[e_i + 1]
                    _p2 = _noff
                    for _j in range(_nnrec):
                        if _p2 + 8 > len(data):
                            break
                        _hh2, _aa2, _hg2, _ag2 = struct.unpack_from("<HHHH", data, _p2)
                        _p2 += 8
                        if (_hh2 != 0 or _aa2 != 0) or (_hg2 != 0 or _ag2 != 0):
                            next_event_has_teams = True
                            break
            except Exception:
                next_event_has_teams = False

            is_r2 = label.startswith("R2")

            # Infer which side is the Prem side in R2 (so 0 on the non-Prem side => TBD)
            # Prem teams are indices 0..21 in FIX_EUR LC blocks.
            prem_side = [None] * len(rows)  # 'H' or 'A' or None

            def _is_prem(x: int) -> bool:
                return 0 <= int(x) <= 21

            if is_r2:
                # First infer from known nonzero prem indices
                for i, (hh, aa, hg, ag) in enumerate(rows):
                    played = (hg != 0 or ag != 0) or (next_event_has_teams and not (hh == 0 and aa == 0))
                    if (week_cur is not None) and week_cur <= 0:
                        played = (hg != 0 or ag != 0)
                    if played:
                        continue
                    if hh != 0 and _is_prem(hh) and (aa == 0 or not _is_prem(aa)):
                        prem_side[i] = "H"
                    elif aa != 0 and _is_prem(aa) and (hh == 0 or not _is_prem(hh)):
                        prem_side[i] = "A"
                    elif hh != 0 and aa != 0:
                        if _is_prem(hh) and (not _is_prem(aa)):
                            prem_side[i] = "H"
                        elif _is_prem(aa) and (not _is_prem(hh)):
                            prem_side[i] = "A"

                # Fill by alternation from nearest known (R2 alternates)
                for i in range(1, len(prem_side)):
                    if prem_side[i] is None and prem_side[i-1] in ("H", "A"):
                        prem_side[i] = "A" if prem_side[i-1] == "H" else "H"
                for i in range(len(prem_side)-2, -1, -1):
                    if prem_side[i] is None and prem_side[i+1] in ("H", "A"):
                        prem_side[i] = "A" if prem_side[i+1] == "H" else "H"

                # Ambiguity: Arsenal is 0, but 0 also used as unset. Only ambiguous when 0 is on the Prem side.
                prem_zero = [False] * len(rows)
                for i, (hh, aa, hg, ag) in enumerate(rows):
                    played = (hg != 0 or ag != 0) or (next_event_has_teams and not (hh == 0 and aa == 0))
                    if (week_cur is not None) and week_cur <= 0:
                        played = (hg != 0 or ag != 0)
                    if played:
                        continue
                    ps = prem_side[i]
                    if ps == "H":
                        prem_zero[i] = (hh == 0)
                    elif ps == "A":
                        prem_zero[i] = (aa == 0)

                # Heuristic: if >=3 consecutive prem_zero, middle one is Arsenal, others are TBD
                prem_is_arsenal = [False] * len(rows)
                i = 0
                while i < len(rows):
                    if prem_zero[i]:
                        j = i
                        while j < len(rows) and prem_zero[j]:
                            j += 1
                        run_len = j - i
                        if run_len >= 3:
                            mid = i + (run_len // 2)
                            prem_is_arsenal[mid] = True
                        i = j
                    else:
                        i += 1
            else:
                prem_is_arsenal = [False] * len(rows)

            # Patch 4c8: if fixtures allocated, only Arsenal remains as prem-side 0
            allocated = False
            if is_r2:
                prem_zero_count = 0
                for _i, (_hh, _aa, _hg, _ag) in enumerate(rows):
                    if (_hg != 0 or _ag != 0):
                        continue
                    _ps = prem_side[_i] if _i < len(prem_side) else None
                    if _ps == 'H' and _hh == 0:
                        prem_zero_count += 1
                    if _ps == 'A' and _aa == 0:
                        prem_zero_count += 1
                allocated = (prem_zero_count <= 2)

            def _lc_name(idx: int, is_tbd: bool) -> str:
                if is_tbd:
                    return "TBD"
                try:
                    return self._fixtures_resolve_cup_team(idx)
                except Exception:
                    return f"Team {idx}"

            # Render rows
            for i, (hh, aa, hg, ag) in enumerate(rows):
                played = (hg != 0 or ag != 0) or (next_event_has_teams and not (hh == 0 and aa == 0))
                if (week_cur is not None) and week_cur <= 0:
                    played = (hg != 0 or ag != 0)

                # Padding skip (except: in R2, allow TBD/TBD rows to show to preserve count/context)
                if hh == 0 and aa == 0 and (not is_r2 or played):
                    continue

                hh_is_tbd = False
                aa_is_tbd = False
                # LC R2 merge: before allocation (typically <= week 2), any 0 slot is TBD (avoid Arsenal spam).
                try:
                    if rnd == "R2" and round_partial and (week_cur is not None) and week_cur < 3:
                        if hh == 0:
                            hh_is_tbd = True
                        if aa == 0:
                            aa_is_tbd = True
                except Exception:
                    pass
                # LC R2 merge: if one side is 0 and the round is not allocated/played yet,
                # treat that 0 as TBD (avoid resolving it as Arsenal). Once allocated/played, 0 can legitimately be Arsenal.
                try:
                    if rnd == "R2" and round_partial and (hg == 0 and ag == 0) and ((hh == 0) ^ (aa == 0)):
                        if hh == 0:
                            hh_is_tbd = True
                        if aa == 0:
                            aa_is_tbd = True
                except Exception:
                    pass

                if is_r2 and (not played):
                    ps = prem_side[i]  # 'H' or 'A' or None

                    # Default: any 0 is TBD
                    if hh == 0:
                        hh_is_tbd = True
                    if aa == 0:
                        aa_is_tbd = True

                    # If 0 is on Prem side, it is TBD unless heuristic marks Arsenal
                    if ps == "H" and hh == 0:
                        hh_is_tbd = (False if allocated else (not prem_is_arsenal[i]))
                    if ps == "A" and aa == 0:
                        aa_is_tbd = (False if allocated else (not prem_is_arsenal[i]))

                    # If 0 is on NON-prem side, always TBD (prevents Sheffield U v Arsenal bug)
                    if ps == "H" and aa == 0:
                        aa_is_tbd = True
                    if ps == "A" and hh == 0:
                        hh_is_tbd = True

                    # If both sides 0:
                    # - if prem side can be inferred, this is the Arsenal slot (0) vs TBD
                    # - otherwise keep TBD/TBD
                    if hh == 0 and aa == 0:
                        if ps == "H":
                            # Prem side is home -> Arsenal v TBD
                            hh_is_tbd = False
                            aa_is_tbd = True
                        elif ps == "A":
                            # Prem side is away -> TBD v Arsenal
                            aa_is_tbd = False
                            hh_is_tbd = True
                        else:
                            # Unknown prem side in base DB: if Arsenal is selected, prefer showing the merge slot as TBD v Arsenal.
                            # Otherwise leave as TBD/TBD (avoids over-attributing Arsenal).
                            if subject == 0:
                                aa_is_tbd = False  # away is Arsenal (idx 0)
                                hh_is_tbd = True
                            else:
                                hh_is_tbd = True
                                aa_is_tbd = True

                # Base DB / pre-allocation guard: before week 3, treat merge zeros as TBD (0 is ambiguous with Arsenal).

                # Only show a single merge slot as TBD v Arsenal when Arsenal is the selected team.

                try:

                    if is_r2 and (not played) and (week_cur is not None) and week_cur < 3:

                        if (hh == 0) and (aa == 0):

                            if subject == 0:

                                hh_is_tbd = True

                                aa_is_tbd = False  # show TBD v Arsenal for Arsenal only

                            else:

                                hh_is_tbd = True

                                aa_is_tbd = True

                        else:

                            if hh == 0:

                                hh_is_tbd = True

                            if aa == 0:

                                aa_is_tbd = True

                except Exception:

                    pass


                hnm = _lc_name(hh, hh_is_tbd)
                anm = _lc_name(aa, aa_is_tbd)

                involves = ((hh == subject) and (not hh_is_tbd)) or ((aa == subject) and (not aa_is_tbd))

                if not event_had_any:
                    if txt.index("end-1c") != "1.0":
                        _write("")
                    _write(label)
                    event_had_any = True

                if played:
                    line = f"    {hnm} {int(hg)}-{int(ag)} {anm}"
                else:
                    line = f"    {hnm} v {anm}"

                _write(line, bold=involves)
                found_any = True

        if not found_any:
            _write("No League Cup fixtures available.")

        txt.config(state="disabled")


    def _fixtures_make_scrollable_listbox(self, parent):
        frame = ttk.Frame(parent)
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        lb = tk.Listbox(frame, width=70, height=25)
        sb = ttk.Scrollbar(frame, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        try:
            def _mw(e):
                lb.yview_scroll(int(-1*(e.delta/120)), "units")
                return "break"
            lb.bind("<MouseWheel>", _mw)
        except Exception:
            pass
        return frame, lb

    def _fixtures_make_scrollable_text(self, parent):
        frame = ttk.Frame(parent)
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        t = tk.Text(frame, width=90, height=28, wrap="none")
        sb = ttk.Scrollbar(frame, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        try:
            t.tag_configure("hdr", font=("TkDefaultFont", 10, "bold"))
            t.tag_configure("sel", font=("TkDefaultFont", 9, "bold"))
            t.tag_configure("tbd", foreground="#666666")
        except Exception:
            pass
        try:
            def _mw(e):
                t.yview_scroll(int(-1*(e.delta/120)), "units")
                return "break"
            t.bind("<MouseWheel>", _mw)
        except Exception:
            pass
        return frame, t

    def _fixtures_refresh_view(self):
        # League fixtures + Cups dispatch (promo/releg safe for save slots)
        try:
            f = getattr(self, '_fixtures_content_frame', None)
            if f is None:
                return

            try:
                f.grid_rowconfigure(0, weight=1)
                f.grid_columnconfigure(0, weight=1)
            except Exception:
                pass

            for w in f.winfo_children():
                w.destroy()

            # --- Fixtures competition dispatch ---
            if self.fixtures_comp == "FA Cup":
                self._fixtures_render_fa(f); return
            if self.fixtures_comp == "League Cup":
                self._fixtures_render_lc(f); return
            if self.fixtures_comp == "UEFA Cup":
                self._fixtures_render_uefa(f); return
            if self.fixtures_comp == "CWC":
                self._fixtures_render_cwc(f); return
            if self.fixtures_comp == "EC":
                self._fixtures_render_ec(f); return

            if self.fixtures_comp != "League":
                ttk.Label(f, text=f"{self.fixtures_comp} fixtures (coming next patch)").grid(
                    row=0, column=0, sticky="w", padx=8, pady=8
                )
                return

            # Selected team is CLUBS index (canonical)
            try:
                subject_clubs = int(self._current_team_index())
            except Exception:
                subject_clubs = None
            if subject_clubs is None:
                ttk.Label(f, text="No team selected.").grid(row=0, column=0, sticky="w", padx=8, pady=8)
                return

            # Resolve CLUBS index -> (team_id, file_key, roster_slot)
            team_id, file_key, roster_slot = self._resolve_team_context_from_slot(subject_clubs)
            if file_key not in ("team1", "team2") or roster_slot is None:
                ttk.Label(f, text="Resolver failed for selected team.").grid(row=0, column=0, sticky="w", padx=8, pady=8)
                return
            roster_slot = int(roster_slot)

            # Select FIXT buffer + interpretation
            if file_key == "team1":
                data = getattr(self, 'buf_fixt1', None) or getattr(self, 'db_fixt1_data', None)
                fixtures_per_season = 462
                matches_per_week = 11
                lo, hi = 0, 21                    # FIXT1 uses 0..21
                league_name = "Premier League"
                subject_global = roster_slot       # 0..21
            else:
                data = getattr(self, 'buf_fixt2', None) or getattr(self, 'db_fixt2_data', None)
                fixtures_per_season = 552
                matches_per_week = 12
                lo, hi = 22, 45                   # FIXT2 uses 22..45 (LOCKED RULE)
                league_name = "1st Division"
                subject_global = 22 + roster_slot  # 22..45

            if not data:
                ttk.Label(f, text="No league fixture data loaded.").grid(row=0, column=0, sticky="w", padx=8, pady=8)
                return

            # Optional: MISC week/event cursor
            week_cursor = None
            event_cursor = None
            try:
                misc = getattr(self, "buf_misc", None) or getattr(self, "db_misc_data", None)
                if misc and len(misc) >= 4:
                    week_cursor = int.from_bytes(misc[0x00:0x02], "little")
                    event_cursor = int.from_bytes(misc[0x02:0x04], "little")
            except Exception:
                week_cursor = None
                event_cursor = None

            # Header
            try:
                seed = ""
                try:
                    seed = str(self._fixtures_seed_entry.get()).strip()
                except Exception:
                    seed = ""
                hdr = f"League  |  {league_name}"
                try:
                    p = getattr(self, "db_fixt1_path", None) if file_key == "team1" else getattr(self, "db_fixt2_path", None)
                    if p is not None:
                        hdr += f"  |  FIXT: {p.name}"
                except Exception:
                    pass
                if week_cursor is not None:
                    hdr += f"  —  Current Week: {week_cursor}"
                if event_cursor is not None:
                    hdr += f"  |  Event: {event_cursor}"
                if seed:
                    hdr += f"  —  Seed: {seed}"
                try:
                    self._fixtures_header_var.set(hdr)
                except Exception:
                    pass
            except Exception:
                pass

            lf, lb = self._fixtures_make_scrollable_listbox(f)
            lf.grid(row=0, column=0, sticky="nsew")

            # Live block offset
            start_off = 4
            try:
                sel = getattr(self, "_sr__select_fixt_block_offset", None)
                if callable(sel):
                    start_off = int(sel(data, league=league_name))
                    if start_off < 0:
                        start_off = 4
            except Exception:
                start_off = 4

            valid_count = 0
            off = start_off

            while off + 4 <= len(data) and valid_count < fixtures_per_season:
                h = data[off]
                a = data[off + 1]
                hg = data[off + 2]
                ag = data[off + 3]
                off += 4

                if h == 0 and a == 0 and hg == 0 and ag == 0:
                    continue

                # Range check in the file’s native encoding
                if h < lo or h > hi or a < lo or a > hi:
                    continue

                valid_count += 1
                week_no = ((valid_count - 1) // matches_per_week) + 1

                # Only show selected team’s fixtures
                if h != subject_global and a != subject_global:
                    continue

                # Resolve names in global dyn slot space
                hn = self._resolve_team_name_unified(h)
                an = self._resolve_team_name_unified(a)

                played_by_score = (hg != 0 or ag != 0)
                played_by_week = (week_cursor is not None and int(week_no) <= int(week_cursor))

                if subject_global == h:
                    opp = an; side = "H"; sg, og = hg, ag
                else:
                    opp = hn; side = "A"; sg, og = ag, hg

                if played_by_score:
                    s = f"Week {week_no:02d} {side} {sg}-{og} {opp}"
                elif played_by_week:
                    s = f"Week {week_no:02d} {side} 0-0 {opp}"
                else:
                    s = f"Week {week_no:02d} {side} v {opp}"

                lb.insert(tk.END, s)

            if lb.size() == 0:
                lb.insert(tk.END, "No league fixtures found for this team.")

        except Exception as e:
            try:
                ttk.Label(f, text=f"Fixtures error: {e}").grid(row=0, column=0, sticky="w", padx=8, pady=8)
            except Exception:
                pass





    def _fixtures_render_uefa(self, f):
        # Patch 4d2e: UEFA leg split + unset guard + debug banner
        import struct
        for w in f.winfo_children():
            w.destroy()
        try:
            print("[UEFA DEBUG] _fixtures_render_uefa reached (patch 4d2e)")
        except Exception:
            pass

        try:
            subject = int(self._current_team_index())
        except Exception:
            subject = None

        if subject is None:
            ttk.Label(f, text="No team selected.").grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
            return

        data = getattr(self, "buf_fix_eur", None)
        if not data:
            ttk.Label(f, text="No UEFA Cup data loaded.").grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
            return

        # Locked UEFA spec: offsets + fixture counts (fixtures, not ties)
        rounds = [
            ("R1",   0x0000, 32),
            ("R2",   0x0100, 16),
            ("R3",   0x0180, 8),
            ("SF",   0x01C0, 4),
            ("Final",0x01E0, 2),
        ]
        # Text widget + scrollbar (scrollable helper)
        f.grid_rowconfigure(0, weight=1)
        f.grid_columnconfigure(0, weight=1)

        tf, txt = self._fixtures_make_scrollable_text(f)
        tf.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        # Configure bold tag
        try:
            base_font = tkfont.nametofont(txt.cget("font"))
            bold_font = base_font.copy()
            bold_font.configure(weight="bold")
            txt.tag_configure("bold", font=bold_font)
        except Exception:
            pass

        def _write(line: str, bold: bool = False):
            try:
                if bold:
                    txt.insert("end", line + "\n", "bold")
                else:
                    txt.insert("end", line + "\n")
            except Exception:
                pass

        def name_for_idx(i: int) -> str:
            # Use unified resolver for all cup indices (no branching by range)
            try:
                return self._fixtures_resolve_cup_team(int(i))
            except Exception:
                # fallback: preserve visibility
                try:
                    ii = int(i)
                    if ii == 0:
                        return "ARSENAL"
                    return f"IDX {ii}"
                except Exception:
                    return "TBD"

        def read_fixture(off: int):
            if off < 0 or off + 8 > len(data):
                return None
            hg16, hh, aa, ag16 = struct.unpack_from(">HHHH", data, off)
            # goals: low byte is used in TM94
            return (int(hh), int(aa), int(hg16 & 0xFF), int(ag16 & 0xFF))

        for (rname, base, nfix) in rounds:
            # read exact count
            fixtures = []
            for i in range(int(nfix)):
                rec = read_fixture(int(base) + i * 8)
                if rec is None:
                    break
                fixtures.append(rec)

            half = int(len(fixtures) // 2)
            legs = [("L1", fixtures[:half]), ("L2", fixtures[half:])]

            for leg, rows in legs:
                _write(f"{rname} {leg}")
                if not rows:
                    _write("    (no fixtures set)")
                    _write("")
                    continue

                for (hh, aa, hg, ag) in rows:
                    # Unset guard: 0/0 => TBD v TBD
                    if hh == 0 and aa == 0:
                        hnm = "TBD"
                        anm = "TBD"
                        played = False
                        involves = False
                        hg0, ag0 = 0, 0
                    else:
                        hnm = name_for_idx(hh)
                        anm = name_for_idx(aa)
                        played = (hg != 0 or ag != 0)
                        involves = (hh == subject) or (aa == subject)
                        hg0, ag0 = hg, ag

                    if played:
                        line = f"    {hnm} {hg0}-{ag0} {anm}"
                    else:
                        line = f"    {hnm} v {anm}"

                    _write(line, bold=involves)

                _write("")

        try:
            txt.config(state="disabled")
        except Exception:
            pass

    def _resolve_team_name_unified(self, raw_idx: int) -> str:
        # Patch 4d2e helper: unified resolver for cup team indices
        # 1) Try dynamic English slot mapping via global_teamids (if raw_idx is a playable slot 0..45)
        # 2) Fallback to CLUBS.DAT direct
        try:
            ii = int(raw_idx)
        except Exception:
            return "TBD"

        # dynamic slot resolution (One Resolver rule)
        try:
            if 0 <= ii < 46:
                return self._fixtures_resolve_cup_team(ii)
        except Exception:
            pass

        # fallback to CLUBS.DAT
        try:
            self.ensure_clubs_loaded()
        except Exception:
            pass
        try:
            ac = getattr(self, "all_clubs", None)
            if isinstance(ac, list) and 0 <= ii < len(ac):
                nm = str(ac[ii][0] or "").strip()
                return nm if nm else f"CLUBS[{ii}]"
        except Exception:
            pass

        return f"IDX {ii}"


    def _fixtures_debug_log_renderers(self):
        """Debug helper: logs which Fixtures renderers are currently bound (line numbers)."""
        try:
            items = [
                ("FA", getattr(self, "_fixtures_render_fa", None)),
                ("LC", getattr(self, "_fixtures_render_lc", None)),
                ("UEFA", getattr(self, "_fixtures_render_uefa", None)),
                ("CWC", getattr(self, "_fixtures_render_cwc", None)),
                ("EC", getattr(self, "_fixtures_render_ec", None)),
            ]
            for label, fn in items:
                if fn and hasattr(fn, "__code__"):
                    self._log_status(f"[FIXT RENDER] {label} -> line {fn.__code__.co_firstlineno}")
        except Exception:
            pass






    def _fixtures_resolve_cup_team(self, idx: int) -> str:
        """
        Cup team resolver (promotion/relegation safe).

        Locked rule:
          - idx 0..45 is an English dynamic slot (0..21 TEAM1, 22..45 TEAM2 with slot-22).
          - Resolve by reading TeamID at TEAM[0x99] from the CURRENT active TEAM buffers,
            then map TeamID -> club name via _sr__teamid_to_clubname.
          - Fallback: CLUBS.DAT direct lookup for non-English/Euro indices.
        """
        try:
            ii = int(idx)
        except Exception:
            return "TBD"

        # 1) Dynamic English slot -> TeamID -> Club name (USE CURRENT BUFFERS)
        try:
            if 0 <= ii <= 45:
                rec_size = TEAM_REC_SIZE if "TEAM_REC_SIZE" in globals() else 0x200

                # Always use the canonical buffer selector (must be slot-safe in your build now)
                t1, t2 = self._team_buffers()

                if ii < 22:
                    buf = t1
                    slot = ii
                else:
                    buf = t2
                    slot = ii - 22

                if isinstance(buf, (bytes, bytearray)) and len(buf) >= (slot + 1) * rec_size:
                    tid = int(buf[slot * rec_size + 0x99])
                    nm = self._sr__teamid_to_clubname(tid) if hasattr(self, "_sr__teamid_to_clubname") else ""
                    nm = str(nm or "").strip()
                    if nm and not nm.lower().startswith("teamid "):
                        return nm
        except Exception:
            pass

        # 2) CLUBS.DAT fallback (Euro/non-playable)
        try:
            self.ensure_clubs_loaded()
            raw = getattr(self, "clubs_bytes", None) or getattr(self, "clubs_data_bytes", None)

            if raw is None:
                ac = getattr(self, "all_clubs", None)
                if isinstance(ac, list) and 0 <= ii < len(ac):
                    nm = str(ac[ii][0] or "").strip()
                    if nm:
                        return nm

            if isinstance(raw, (bytes, bytearray)):
                off = ii * 0x10
                if 0 <= off < len(raw):
                    chunk = bytes(raw[off:off + 0x10])
                    nm = chunk.split(b"\x00", 1)[0].decode("latin-1", errors="replace").strip()
                    if nm:
                        return nm
        except Exception:
            pass

        return f"Club {ii}"




    def _fixtures_render_cwc(self, f):
        # Patch 4e: Cup Winners' Cup (CWC) fixtures per locked spec
        import struct
        for w in f.winfo_children():
            w.destroy()

        try:
            subject = int(self._current_team_index())
        except Exception:
            subject = None

        if subject is None:
            ttk.Label(f, text="No team selected.").grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            return

        data = getattr(self, "buf_fix_eur", None)
        if not data:
            ttk.Label(f, text="No CWC data loaded.").grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            return

        # UI: Text + scrollbar
        f.grid_rowconfigure(0, weight=1)
        f.grid_columnconfigure(0, weight=1)

        ysb = ttk.Scrollbar(f, orient="vertical")
        ysb.grid(row=0, column=1, sticky="ns")

        txt = tk.Text(f, width=70, height=28, wrap="none", yscrollcommand=ysb.set)
        txt.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        ysb.config(command=txt.yview)

        # Bold tag
        try:
            base_font = tkfont.nametofont(txt.cget("font"))
            bold_font = base_font.copy()
            bold_font.configure(weight="bold")
            txt.tag_configure("bold", font=bold_font)
        except Exception:
            pass

        def _write(line: str, bold: bool = False):
            try:
                if bold:
                    txt.insert("end", line + "\n", "bold")
                else:
                    txt.insert("end", line + "\n")
            except Exception:
                pass

        # Locked CWC event breakdown (fixtures, not ties)
        events = [
            ("R1 L1", 16),
            ("R1 L2", 16),
            ("R2 L1", 8),
            ("R2 L2", 8),
            ("QF L1", 4),
            ("QF L2", 4),
            ("SF L1", 2),
            ("SF L2", 2),
            ("Final", 1),
        ]
        start0 = 0x0204  # locked start offset

        def name_for_cwc_idx(raw_idx: int) -> str:
            # English/playable: One Resolver (global slot 0..45)
            # European: CLUBS.DAT direct (index into all_clubs)
            try:
                ii = int(raw_idx)
            except Exception:
                return "TBD"

            if ii == 0:
                # Ambiguous (Arsenal vs unset). Caller must decide via hh/aa check.
                # For non-unset, this is legitimately Arsenal in English slot.
                pass

            if 0 <= ii < 46:
                try:
                    return self._fixtures_resolve_cup_team(ii)
                except Exception:
                    return f"Team {ii}"

            # CLUBS.DAT direct
            try:
                self.ensure_clubs_loaded()
            except Exception:
                pass
            try:
                ac = getattr(self, "all_clubs", None)
                if isinstance(ac, list) and 0 <= ii < len(ac):
                    nm = str(ac[ii][0] or "").strip()
                    return nm if nm else f"CLUBS[{ii}]"
            except Exception:
                pass
            return f"IDX {ii}"

        def read_fixture(off: int):
            if off < 0 or off + 8 > len(data):
                return None
            hh, aa, hg16, ag16 = struct.unpack_from(">HHHH", data, off)
            return (int(hh), int(aa), int(hg16 & 0xFF), int(ag16 & 0xFF))


        # Pre-parse all events (linear stream, derived boundaries)
        parsed = []  # list of (ename, count, rows)
        off = start0
        for (ename, count) in events:
            rows = []
            for i in range(int(count)):
                rec = read_fixture(off + i * 8)
                if rec is None:
                    break
                rows.append(rec)
            parsed.append((ename, int(count), rows))
            off += int(count) * 8

        # Played inference (Save Repo canonical): goals set OR next-round HH/AA populated for this tie
        def next_round_populated(event_name: str, tie_idx: int) -> bool:
            base = event_name.split()[0]  # R1, R2, QF, SF, Final
            if base == "Final":
                return False
            nxt_map = {"R1": "R2 L1", "R2": "QF L1", "QF": "SF L1", "SF": "Final"}
            nxt = nxt_map.get(base)
            if not nxt:
                return False
            nxt_rows = None
            for (en, _cnt, rows) in parsed:
                if en == nxt:
                    nxt_rows = rows
                    break
            if not nxt_rows:
                return False
            idx = int(tie_idx // 2)
            if idx < 0 or idx >= len(nxt_rows):
                return False
            hh, aa, _hg, _ag = nxt_rows[idx]
            return not (hh == 0 and aa == 0)

        # Render events
        for (ename, count, rows) in parsed:
            _write(ename)
            if not rows:
                _write("    (no fixtures set)")
                _write("")
                continue

            for i, (hh, aa, hg, ag) in enumerate(rows):
                if hh == 0 and aa == 0:
                    hnm, anm = "TBD", "TBD"
                    involves = False
                    played = False
                    hg0, ag0 = 0, 0
                else:
                    hnm = name_for_cwc_idx(hh)
                    anm = name_for_cwc_idx(aa)
                    played = (hg != 0 or ag != 0) or next_round_populated(ename, i)
                    involves = (hh == subject) or (aa == subject)
                    hg0, ag0 = hg, ag

                if played:
                    line = f"    {hnm} {hg0}-{ag0} {anm}"
                else:
                    line = f"    {hnm} v {anm}"
                _write(line, bold=involves)

            _write("")
        try:
            txt.config(state="disabled")
        except Exception:
            pass




    def _fixtures_render_ec(self, f):
        # Patch 4f: European Cup (EC) fixtures per locked spec (Save Repo canonical)
        import struct
        for w in f.winfo_children():
            w.destroy()

        try:
            subject = int(self._current_team_index())
        except Exception:
            subject = None

        if subject is None:
            ttk.Label(f, text="No team selected.").grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            return

        data = getattr(self, "buf_fix_eur", None)
        if not data:
            ttk.Label(f, text="No EC data loaded.").grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
            return

        # UI: Text + scrollbar
        f.grid_rowconfigure(0, weight=1)
        f.grid_columnconfigure(0, weight=1)

        ysb = ttk.Scrollbar(f, orient="vertical")
        ysb.grid(row=0, column=1, sticky="ns")

        txt = tk.Text(f, width=74, height=28, wrap="none", yscrollcommand=ysb.set)
        txt.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        ysb.config(command=txt.yview)

        # Bold tag
        try:
            base_font = tkfont.nametofont(txt.cget("font"))
            bold_font = base_font.copy()
            bold_font.configure(weight="bold")
            txt.tag_configure("bold", font=bold_font)
        except Exception:
            pass

        def _write(line: str, bold: bool = False):
            try:
                if bold:
                    txt.insert("end", line + "\n", "bold")
                else:
                    txt.insert("end", line + "\n")
            except Exception:
                pass

        # Locked EC event breakdown (fixtures counts)
        events = [
            ("R1 L1", 16),
            ("R1 L2", 16),
            ("R2 L1", 8),
            ("R2 L2", 8),
            ("Group RRG1", 4),
            ("Group RRG2", 4),
            ("Group RRG3", 4),
            ("Group RRG4", 4),
            ("Group RRG5", 4),
            ("Group RRG6", 4),
            ("Semi-Final", 2),
            ("Final", 1),
        ]
        start0 = 0x0406  # locked start offset

        def name_for_ec_idx(raw_idx: int) -> str:
            # English/playable: One Resolver (global slot 0..45)
            # European: CLUBS.DAT direct
            try:
                ii = int(raw_idx)
            except Exception:
                return "TBD"
            if 0 <= ii < 46:
                try:
                    return self._fixtures_resolve_cup_team(ii)
                except Exception:
                    return f"Team {ii}"
            try:
                self.ensure_clubs_loaded()
            except Exception:
                pass
            try:
                ac = getattr(self, "all_clubs", None)
                if isinstance(ac, list) and 0 <= ii < len(ac):
                    nm = str(ac[ii][0] or "").strip()
                    return nm if nm else f"CLUBS[{ii}]"
            except Exception:
                pass
            return f"IDX {ii}"

        def read_fixture(off: int):
            if off < 0 or off + 8 > len(data):
                return None
            hh, aa, hg16, ag16 = struct.unpack_from(">HHHH", data, off)
            return (int(hh), int(aa), int(hg16 & 0xFF), int(ag16 & 0xFF))

        # Pre-parse all events (linear stream)
        parsed = []  # list of (ename, count, rows)
        off = start0
        for (ename, count) in events:
            rows = []
            for i in range(int(count)):
                rec = read_fixture(off + i * 8)
                if rec is None:
                    break
                rows.append(rec)
            parsed.append((ename, int(count), rows))
            off += int(count) * 8

        def rows_for(event_name: str):
            for (en, _cnt, rows) in parsed:
                if en == event_name:
                    return rows
            return []

        # Knockout next-stage population inference (tie_idx//2)
        def knockout_next_populated(base_round: str, tie_idx: int) -> bool:
            # R1 -> R2 L1, R2 -> Group RRG1 (group stage written after R2), Semi-Final -> Final
            nxt_map = {"R1": "R2 L1", "R2": "Group RRG1", "Semi-Final": "Final"}
            nxt = nxt_map.get(base_round)
            if not nxt:
                return False
            nxt_rows = rows_for(nxt)
            if not nxt_rows:
                return False
            idx = int(tie_idx // 2)
            if idx < 0 or idx >= len(nxt_rows):
                return False
            hh, aa, _hg, _ag = nxt_rows[idx]
            return not (hh == 0 and aa == 0)

        # Group stage: played if goals set OR later group events contain any populated fixture
        def group_later_populated(rrg_name: str) -> bool:
            order = ["Group RRG1","Group RRG2","Group RRG3","Group RRG4","Group RRG5","Group RRG6"]
            try:
                i = order.index(rrg_name)
            except Exception:
                return False
            for later in order[i+1:]:
                for (hh, aa, _hg, _ag) in rows_for(later):
                    if not (hh == 0 and aa == 0):
                        return True
            return False

        for (ename, _count, rows) in parsed:
            _write(ename)
            if not rows:
                _write("    (no fixtures set)")
                _write("")
                continue

            is_group = ename.startswith("Group")
            for i, (hh, aa, hg, ag) in enumerate(rows):
                if hh == 0 and aa == 0:
                    hnm, anm = "TBD", "TBD"
                    involves = False
                    played = False
                    hg0, ag0 = 0, 0
                else:
                    hnm = name_for_ec_idx(hh)
                    anm = name_for_ec_idx(aa)
                    involves = (hh == subject) or (aa == subject)
                    hg0, ag0 = hg, ag

                    if is_group:
                        played = (hg != 0 or ag != 0) or group_later_populated(ename)
                    else:
                        base = ename.split()[0]  # R1, R2, Semi-Final, Final
                        if base == "Final":
                            played = (hg != 0 or ag != 0)
                        else:
                            played = (hg != 0 or ag != 0) or knockout_next_populated(base, i)

                if played:
                    line = f"    {hnm} {hg0}-{ag0} {anm}"
                else:
                    line = f"    {hnm} v {anm}"
                _write(line, bold=involves)

            _write("")

        try:
            txt.config(state="disabled")
        except Exception:
            pass


    # --- Fixtures Randomiser helpers (Patch 5a/5b) ---
    
    # --- Fixtures/Cups Randomiser Infrastructure (Patch 6a) ---
    def _u16be(self, b: bytes, off: int) -> int:
        try:
            return (b[off] << 8) | b[off + 1]
        except Exception:
            return 0

    def _w16be(self, ba: bytearray, off: int, v: int):
        try:
            v = int(v) & 0xFFFF
            ba[off] = (v >> 8) & 0xFF
            ba[off + 1] = v & 0xFF
        except Exception:
            pass

    def _fixtures__seed_to_int_tagged(self, seed_str: str, tag: str) -> int:
        # Deterministic sub-seed per competition/tag derived from master seed string
        try:
            import hashlib
            ss = (seed_str or "").strip()
        except Exception:
            ss = ""
        if not ss:
            ss = "0"
        try:
            tt = (tag or "").strip().upper()
        except Exception:
            tt = ""
        payload = f"{ss}|{tt}".encode("utf-8", errors="ignore")
        h = hashlib.sha1(payload).hexdigest()
        return int(h, 16) & 0xFFFFFFFFFFFFFFFF

    def _fixtures_rng_for(self, tag: str):
        # Returns python Random seeded by master seed + tag
        try:
            import random
            seed_str = (self.fixtures_seed_var.get() or "").strip()
        except Exception:
            seed_str = ""
        seed_int = self._fixtures__seed_to_int_tagged(seed_str, tag)
        try:
            return random.Random(seed_int)
        except Exception:
            import random
            return random.Random(0)

    def _fixtures_strict_on(self) -> bool:
        try:
            return bool(self.fixtures_strict_var.get())
        except Exception:
            return True

    def _fixtures_capture_baselines_if_missing(self):
        # Capture pristine baselines once per DB source load (base/slot).
        try:
            if getattr(self, "db_fix_eur_data", None) is not None and getattr(self, "db_fix_eur_baseline", None) is None:
                self.db_fix_eur_baseline = bytes(self.db_fix_eur_data)
        except Exception:
            pass
        try:
            if getattr(self, "db_misc_data", None) is not None and getattr(self, "db_misc_baseline", None) is None:
                self.db_misc_baseline = bytes(self.db_misc_data)
        except Exception:
            pass
        try:
            if getattr(self, "db_fixt1_data", None) is not None and getattr(self, "db_fixt1_baseline", None) is None:
                self.db_fixt1_baseline = bytes(self.db_fixt1_data)
        except Exception:
            pass
        try:
            if getattr(self, "db_fixt2_data", None) is not None and getattr(self, "db_fixt2_baseline", None) is None:
                self.db_fixt2_baseline = bytes(self.db_fixt2_data)
        except Exception:
            pass

    def _fixtures_reset_db_buffers_from_baseline(self, *, reset_league: bool = True, reset_cups: bool = True):
        # Restores selected DB buffers from baselines (if present).
        # Important: league + cups have independent seeds; do NOT reset unrelated buffers when applying a seed.
        if reset_league:
            try:
                if getattr(self, "db_fixt1_baseline", None) is not None:
                    self.db_fixt1_data = bytearray(self.db_fixt1_baseline)
            except Exception:
                pass
            try:
                if getattr(self, "db_fixt2_baseline", None) is not None:
                    self.db_fixt2_data = bytearray(self.db_fixt2_baseline)
            except Exception:
                pass
        if reset_cups:
            try:
                if getattr(self, "db_fix_eur_baseline", None) is not None:
                    self.db_fix_eur_data = bytearray(self.db_fix_eur_baseline)
            except Exception:
                pass
            try:
                if getattr(self, "db_misc_baseline", None) is not None:
                    self.db_misc_data = bytearray(self.db_misc_baseline)
            except Exception:
                pass

    def _fixtures__cup_randomiser_preflight(self) -> bool:
        # Patch 6a: placeholder strict gating. Implement per-competition checks in 6b+.
        if self._fixtures_strict_on():
            if getattr(self, "db_fix_eur_baseline", None) is None and getattr(self, "db_fix_eur_data", None) is not None:
                try:
                    self.db_fix_eur_baseline = bytes(self.db_fix_eur_data)
                except Exception:
                    pass
            if getattr(self, "db_fix_eur_baseline", None) is None:
                try:
                    self._log_status("Cup randomiser: FIX_EUR baseline missing (load FIX_EUR first).")
                except Exception:
                    pass
                return False
        return True


    def _fixtures__seed_to_int(self, seed_str: str) -> int:
        # Patch 5c2d: stable seed hashing + write-through to UI fields
        import hashlib
        try:
            ss = (seed_str or "").strip()
        except Exception:
            ss = ""

        if not ss:
            # generate a deterministic-ish new seed token
            try:
                import time, random, string
                token = "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(8))
                ss = f"SEED-{int(time.time())}-{token}"
            except Exception:
                ss = "SEED-DEFAULT"

            try:
                self.fixtures_seed_var.set(ss)
            except Exception:
                pass

        # compute stable int
        h = hashlib.sha1(ss.encode("utf-8", errors="ignore")).hexdigest()
        seed_int = int(h, 16)

        # update numeric label
        try:
            self._fixtures__update_seedhash_from_ui()
        except Exception:
            pass

        # force UI update so the user sees it immediately
        try:
            (getattr(self, 'tab_fixtures', None) or getattr(self, 'tabs', None) or self).update_idletasks()
        except Exception:
            pass

        return seed_int


    def _fixtures__rng(self):
        seed_str = ""
        try:
            seed_str = self.fixtures_seed_var.get()
        except Exception:
            seed_str = ""
        seed_int = self._fixtures__seed_to_int(seed_str)
        return random.Random(seed_int)


    def _fixtures__seed_to_int(self, seed_str: str) -> int:
        # Patch 5d0: stable conversion for numeric seeds (string ok too)
        try:
            ss = (seed_str or "").strip()
        except Exception:
            ss = ""
        if ss.isdigit():
            try:
                return int(ss)
            except Exception:
                pass
        if not ss:
            return 0
        import hashlib
        h = hashlib.sha1(ss.encode("utf-8", errors="ignore")).hexdigest()
        return int(h, 16)

    def _fixtures_generate_and_apply_seed(self):
        # Generate a new seed number, show it in the Seed box, then apply fixtures for that seed
        try:
            import time, random
            seed_num = (int(time.time() * 1000) ^ random.getrandbits(31)) % 10000000000
            seed_str = str(seed_num).zfill(10)
        except Exception:
            seed_str = "0000000000"
        try:
            self.fixtures_seed_var.set(seed_str)
        except Exception:
            pass
        self._fixtures_apply_seed(seed_str)

    def _fixtures_apply_seed_from_box(self):
        # Use the seed currently shown in the Seed box
        try:
            seed_str = (self.fixtures_seed_var.get() or "").strip()
        except Exception:
            seed_str = ""
        if not seed_str:
            try:
                self._log_status("Seed is blank. Click Generate Seed first, or type a seed.")
            except Exception:
                pass
            return
        self._fixtures_apply_seed(seed_str)



    def _fixtures_copy_seed(self):
        """Copy seed in the box and remember it for later Paste."""
        try:
            seed = str(self._fixtures_seed_entry.get()).strip()
        except Exception:
            seed = ""
        if not seed:
            return
        try:
            self._fixtures_last_copied_seed = seed
        except Exception:
            pass
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(seed)
            self.root.update()
        except Exception:
            pass
        try:
            self.status_var.set(f"Seed copied: {seed}")
        except Exception:
            pass

    def _fixtures_paste_seed(self):
        """Paste seed into the box (does not apply until Input Seed)."""
        seed = ""
        try:
            seed = str(getattr(self, "_fixtures_last_copied_seed", "") or "").strip()
        except Exception:
            seed = ""
        if not seed:
            try:
                seed = str(self.root.clipboard_get()).strip()
            except Exception:
                seed = ""
        if not seed:
            return
        try:
            self._fixtures_seed_entry.delete(0, "end")
            self._fixtures_seed_entry.insert(0, seed)
        except Exception:
            pass
        try:
            self.status_var.set(f"Seed pasted: {seed}")
        except Exception:
            pass

    def _fixtures_reset_fixeur_segment(self, comp: str):
        """Reset ONLY the specified competition's FIX_EUR segment back to baseline.
        Cups share FIX_EUR; this prevents applying a seed for one cup from wiping other cups' seeded fixtures.
        """
        comp = (comp or "").strip()
        base = getattr(self, "db_fix_eur_baseline", None)
        data = getattr(self, "db_fix_eur_data", None)
        if not base or not data:
            return
        try:
            if comp == "UEFA Cup":
                start, size = 0x0000, 0x01F0  # 62 fixtures * 8
            elif comp == "CWC":
                start, size = 0x0204, 63 * 8
            elif comp == "EC":
                start, size = 0x0406, 75 * 8
            elif comp == "FA Cup":
                try:
                    offs = list(getattr(self, "FA_STAGE_OFFSETS"))
                    cnts = list(getattr(self, "FA_STAGE_COUNTS"))
                    start = min(offs)
                    end = max(o + c * 8 for o, c in zip(offs, cnts))
                    size = end - start
                except Exception:
                    start, size = 0x0668, 0x0A10 - 0x0668
            elif comp == "League Cup":
                try:
                    offs = list(getattr(self, "LC_STAGE_OFFSETS"))
                    cnts = list(getattr(self, "LC_STAGE_COUNTS"))
                    start = min(offs)
                    end = max(o + c * 8 for o, c in zip(offs, cnts))
                    size = end - start
                except Exception:
                    start, size = 0x0A2B, 0x0200
            else:
                return
            end = start + size
            if start < 0 or end > len(base) or end > len(data):
                return
            data[start:end] = base[start:end]
        except Exception:
            return


    def _fixtures_apply_seed(self, seed_str: str):
        # Apply/display fixtures for a given seed
        # Patch 6h9y: capture baselines, then reset ONLY buffers relevant to the selected competition.
        try:
            self._fixtures_capture_baselines_if_missing()
        except Exception:
            pass

        try:
            comp = getattr(self, "fixtures_comp", "League")
        except Exception:
            comp = "League"
        # Patch 6h9y2b: Cups share FIX_EUR, so do NOT reset the whole cup buffer.
        # Reset only the targeted competition segment to baseline before writing.
        try:
            if comp == "League":
                self._fixtures_reset_db_buffers_from_baseline(reset_league=True, reset_cups=False)
            else:
                self._fixtures_reset_db_buffers_from_baseline(reset_league=False, reset_cups=False)
                self._fixtures_reset_fixeur_segment(comp)
        except Exception:
            pass

        if comp == "League":
            self._fixtures_apply_league_seed(seed_str)
        elif comp == "FA Cup":
            self._fixtures_apply_fa_seed(seed_str)
        elif comp == "League Cup":
            self._fixtures_apply_lc_seed(seed_str)
        elif comp == "UEFA Cup":
            self._fixtures_apply_uefa_seed(seed_str)
        elif comp == "CWC":
            self._fixtures_apply_cwc_seed(seed_str)
        elif comp == "EC":
            self._fixtures_apply_ec_seed(seed_str)
        else:
            try:
                self._log_status(f"Seed apply not implemented for {comp} yet.")
            except Exception:
                pass


        # Keep active in-memory buffers in sync with DB buffers (fixtures tab reads buf_*)
        try:
            self.buf_fixt1 = bytes(self.db_fixt1_data) if getattr(self, "db_fixt1_data", None) else None
            self.buf_fixt2 = bytes(self.db_fixt2_data) if getattr(self, "db_fixt2_data", None) else None
            self.buf_fix_eur = bytes(self.db_fix_eur_data) if getattr(self, "db_fix_eur_data", None) else None
            self.buf_misc = bytes(self.db_misc_data) if getattr(self, "db_misc_data", None) else None
        except Exception:
            pass
        # --- Cache invalidation (Patch 6h9x) ---
        # League renderer caches the current block bytes; clear so UI re-parses from updated buf_* after seed apply.
        try:
            self._league_fixt1_base = None
            self._league_fixt2_base = None
        except Exception:
            pass
        # -----------------------------------------


        try:
            if getattr(self, "tabs", None) is not None and self.tabs.select() == str(getattr(self, "tab_fixtures", "")):
                self._fixtures_refresh_view()
        except Exception:
            pass

    def _fixtures_apply_league_seed(self, seed_str: str):
        # Deterministic league randomisation by permuting team labels, applied from pristine baselines
        import random
        seed_int = self._fixtures__seed_to_int(seed_str)
        rng = random.Random(seed_int)

        # strict gating
        strict = False
        try:
            strict = bool(getattr(self, "fixtures_strict_preplay", None).get())
        except Exception:
            strict = False

        # ensure baselines exist
        if getattr(self, "_league_fixt1_base", None) is None and getattr(self, "db_fixt1_data", None):
            self._league_fixt1_base = bytes(self.db_fixt1_data)
        if getattr(self, "_league_fixt2_base", None) is None and getattr(self, "db_fixt2_data", None):
            self._league_fixt2_base = bytes(self.db_fixt2_data)

        def any_results(buf: bytes, max_fx: int) -> bool:
            if not buf or len(buf) < 8:
                return False
            lim = min(len(buf) - 3, 4 + max_fx * 4)
            for off in range(4, lim, 4):
                if buf[off+2] != 0 or buf[off+3] != 0:
                    return True
            return False

        if strict:
            if getattr(self, "_league_fixt1_base", None) and any_results(self._league_fixt1_base, 462):
                raise ValueError("Premier fixtures already have results (strict mode).")
            if getattr(self, "_league_fixt2_base", None) and any_results(self._league_fixt2_base, 552):
                raise ValueError("Div1 fixtures already have results (strict mode).")

        def apply_perm(base_buf: bytes, team_ids: list[int], max_fx: int) -> bytes:
            out = bytearray(base_buf)
            perm = team_ids[:]
            rng.shuffle(perm)
            mapping = {team_ids[i]: perm[i] for i in range(len(team_ids))}
            lim = min(len(out) - 3, 4 + max_fx * 4)
            for off in range(4, lim, 4):
                h = out[off]; a = out[off+1]
                if h in mapping:
                    out[off] = mapping[h]
                if a in mapping:
                    out[off+1] = mapping[a]
            return bytes(out)

        if getattr(self, "_league_fixt1_base", None):
            new1 = apply_perm(self._league_fixt1_base, list(range(0, 22)), 462)
            if getattr(self, "db_fixt1_data", None) is not None:
                self.db_fixt1_data[:] = new1
            else:
                self.db_fixt1_data = bytearray(new1)
            self.buf_fixt1 = bytes(self.db_fixt1_data)

        if getattr(self, "_league_fixt2_base", None):
            new2 = apply_perm(self._league_fixt2_base, list(range(22, 46)), 552)
            if getattr(self, "db_fixt2_data", None) is not None:
                self.db_fixt2_data[:] = new2
            else:
                self.db_fixt2_data = bytearray(new2)
            self.buf_fixt2 = bytes(self.db_fixt2_data)

        try:
            self._log_status(f"Applied League fixtures for seed {seed_str}")
        except Exception:
            pass



    def _fixtures_apply_uefa_seed(self, seed_str: str):
        """
        Patch 6b2: UEFA Cup randomiser (R1 only, strict pre-play).
        UEFA fixture record is: HG | HH | AA | AG (each u16; teams big-endian).
        This rewrites Round 1 ties from baseline entrants, writes both legs, clears goals to 0.
        """
        import random

        # Preflight + baselines
        try:
            self._fixtures_capture_baselines_if_missing()
        except Exception:
            pass
        if not self._fixtures__cup_randomiser_preflight():
            return

        base = getattr(self, "db_fix_eur_baseline", None)
        if not base:
            try:
                self._log_status("UEFA randomiser: baseline FIX_EUR not available.")
            except Exception:
                pass
            return

        # Strict gating: TM94 goals are effectively the low byte; ignore any rogue high bytes.
        strict = self._fixtures_strict_on()
        UEFA_START = 0x0000

        # Round/fixture layout (fixtures, not ties)
        # R1=32, R2=16, R3=8, SF=4, Final=2 => 62 fixtures total
        UEFA_TOTAL_FIXTURES = 62
        lim = min(len(base), UEFA_START + UEFA_TOTAL_FIXTURES * 8)

        if strict:
            try:
                for off in range(UEFA_START, lim, 8):
                    hg = base[off + 1]
                    ag = base[off + 7]
                    if hg != 0 or ag != 0:
                        raise ValueError("UEFA fixtures already have results (strict mode).")
            except Exception as e:
                try:
                    self._log_status(f"UEFA randomiser blocked: {e}")
                except Exception:
                    pass
                return

        # derive deterministic RNG for UEFA using tagged seed
        try:
            seed_int = self._fixtures__seed_to_int_tagged(seed_str, "UEFA")
            rng = random.Random(seed_int)
        except Exception:
            rng = random.Random(0)

        out = bytearray(base)

        # Read entrants from baseline R1 (first 32 fixtures)
        # record: HG | HH | AA | AG
        entrants = []
        seen = set()
        for i in range(32):
            off = UEFA_START + i * 8
            if off + 8 > len(out):
                break
            hh = self._u16be(out, off + 2)
            aa = self._u16be(out, off + 4)
            if hh == 0 and aa == 0:
                continue
            for t in (hh, aa):
                if t not in seen:
                    seen.add(t)
                    entrants.append(t)

        if len(entrants) < 32:
            # Still proceed, but require even count
            pass

        if len(entrants) % 2 == 1:
            entrants = entrants[:-1]

        rng.shuffle(entrants)

        # Write new R1 ties into Leg 1 and Leg 2
        # Locked storage model: R1 L1 is 16 fixtures first, then R1 L2 is 16 fixtures mirrored.
        ties = min(16, len(entrants) // 2)
        # Leg 1 block
        for tie in range(ties):
            t1 = entrants[tie * 2]
            t2 = entrants[tie * 2 + 1]
            off1 = UEFA_START + tie * 8  # fixture index 0..15
            # leg1: HG=0, HH=t1, AA=t2, AG=0
            self._w16be(out, off1 + 0, 0)
            self._w16be(out, off1 + 2, t1)
            self._w16be(out, off1 + 4, t2)
            self._w16be(out, off1 + 6, 0)

        # Leg 2 mirror block
        for tie in range(ties):
            t1 = entrants[tie * 2]
            t2 = entrants[tie * 2 + 1]
            off2 = UEFA_START + (16 + tie) * 8  # fixture index 16..31
            self._w16be(out, off2 + 0, 0)
            self._w16be(out, off2 + 2, t2)
            self._w16be(out, off2 + 4, t1)
            self._w16be(out, off2 + 6, 0)

        # Commit back into DB buffers
        try:
            if getattr(self, "db_fix_eur_data", None) is not None:
                self.db_fix_eur_data[:] = out
            else:
                self.db_fix_eur_data = out
        except Exception:
            self.db_fix_eur_data = out

        try:
            self.buf_fix_eur = bytes(self.db_fix_eur_data)
        except Exception:
            pass

        try:
            self._log_status(f"Applied UEFA Cup fixtures for seed {seed_str}")
        except Exception:
            pass

    def _fixtures_apply_cwc_seed(self, seed_str: str):
        """
        Patch 6c: Cup Winners' Cup randomiser (R1 only, strict pre-play).
        CWC record: HH | AA | HG | AG (each u16 big-endian).
        Rewrites Round 1 Leg 1 (16 fixtures) + Leg 2 mirror (16 fixtures), clears goals.
        """
        import random

        try:
            self._fixtures_capture_baselines_if_missing()
        except Exception:
            pass
        if not self._fixtures__cup_randomiser_preflight():
            return

        base = getattr(self, "db_fix_eur_baseline", None)
        if not base:
            try:
                self._log_status("CWC randomiser: baseline FIX_EUR not available.")
            except Exception:
                pass
            return

        CWC_START = 0x0204
        CWC_TOTAL_FIXTURES = 63
        cwc_lim = min(len(base), CWC_START + CWC_TOTAL_FIXTURES * 8)

        strict = self._fixtures_strict_on()
        if strict:
            try:
                # block if any results bytes set OR later-round teams populated
                for off in range(CWC_START, cwc_lim, 8):
                    if off + 8 > len(base):
                        break
                    hh = self._u16be(base, off + 0)
                    aa = self._u16be(base, off + 2)
                    hg_low = base[off + 5] if off + 5 < len(base) else 0
                    ag_low = base[off + 7] if off + 7 < len(base) else 0
                    if hg_low != 0 or ag_low != 0:
                        raise ValueError("CWC fixtures already have results (strict mode).")
                    # If beyond R1 (first 32 fixtures) and teams are populated, treat as started
                    fi = (off - CWC_START) // 8
                    if fi >= 32 and (hh != 0 or aa != 0):
                        raise ValueError("CWC later rounds already populated (strict mode).")
            except Exception as e:
                try:
                    self._log_status(f"CWC randomiser blocked: {e}")
                except Exception:
                    pass
                return

        # deterministic RNG for CWC
        try:
            seed_int = self._fixtures__seed_to_int_tagged(seed_str, "CWC")
            rng = random.Random(seed_int)
        except Exception:
            rng = random.Random(0)

        out = bytearray(base)

        # Entrants from baseline R1 (Leg 1 block = first 16 fixtures)
        entrants = []
        seen = set()
        for i in range(16):
            off = CWC_START + i * 8
            if off + 8 > len(out):
                break
            hh = self._u16be(out, off + 0)
            aa = self._u16be(out, off + 2)
            if hh == 0 and aa == 0:
                continue
            for t in (hh, aa):
                if t not in seen:
                    seen.add(t)
                    entrants.append(t)

        if len(entrants) < 2:
            try:
                self._log_status("CWC randomiser: not enough entrants found in baseline.")
            except Exception:
                pass
            return

        if len(entrants) % 2 == 1:
            entrants = entrants[:-1]

        rng.shuffle(entrants)
        ties = min(16, len(entrants) // 2)

        # R1 Leg 1: offsets CWC_START .. + (16*8)
        for tie in range(ties):
            t1 = entrants[tie * 2]
            t2 = entrants[tie * 2 + 1]
            off1 = CWC_START + tie * 8
            self._w16be(out, off1 + 0, t1)
            self._w16be(out, off1 + 2, t2)
            self._w16be(out, off1 + 4, 0)
            self._w16be(out, off1 + 6, 0)

        # R1 Leg 2 mirror: starts after 16 fixtures (offset + 0x80 = 16*8)
        leg2_start = CWC_START + 16 * 8
        for tie in range(ties):
            t1 = entrants[tie * 2]
            t2 = entrants[tie * 2 + 1]
            off2 = leg2_start + tie * 8
            self._w16be(out, off2 + 0, t2)
            self._w16be(out, off2 + 2, t1)
            self._w16be(out, off2 + 4, 0)
            self._w16be(out, off2 + 6, 0)

        # Ensure any remaining R1 fixtures (if entrants <32) are blanked
        for tie in range(ties, 16):
            off1 = CWC_START + tie * 8
            off2 = leg2_start + tie * 8
            self._w16be(out, off1 + 0, 0); self._w16be(out, off1 + 2, 0); self._w16be(out, off1 + 4, 0); self._w16be(out, off1 + 6, 0)
            self._w16be(out, off2 + 0, 0); self._w16be(out, off2 + 2, 0); self._w16be(out, off2 + 4, 0); self._w16be(out, off2 + 6, 0)

        # Commit
        try:
            if getattr(self, "db_fix_eur_data", None) is not None:
                self.db_fix_eur_data[:] = out
            else:
                self.db_fix_eur_data = out
        except Exception:
            self.db_fix_eur_data = out

        try:
            self.buf_fix_eur = bytes(self.db_fix_eur_data)
        except Exception:
            pass

        try:
            self._log_status(f"Applied CWC fixtures for seed {seed_str}")
        except Exception:
            pass


    def _fixtures_apply_ec_seed(self, seed_str: str):
        """
        Patch 6d (Option A): European Cup randomiser (R1 only, strict pre-play).
        EC record: HH | AA | HG | AG (each u16 big-endian).
        Rewrites Round 1 Leg 1 (16 fixtures) + Leg 2 mirror (16 fixtures), clears goals.
        Clears subsequent EC fixtures (R2, Group, SF, Final) to unset (0) to avoid inconsistent state.
        """
        import random

        try:
            self._fixtures_capture_baselines_if_missing()
        except Exception:
            pass
        if not self._fixtures__cup_randomiser_preflight():
            return

        base = getattr(self, "db_fix_eur_baseline", None)
        if not base:
            try:
                self._log_status("EC randomiser: baseline FIX_EUR not available.")
            except Exception:
                pass
            return

        EC_START = 0x0406
        EC_TOTAL_FIXTURES = 75
        ec_lim = min(len(base), EC_START + EC_TOTAL_FIXTURES * 8)

        strict = self._fixtures_strict_on()
        if strict:
            try:
                # Patch 6d1: strict mode blocks only if any EC goals are non-zero.
                # Later-stage HH/AA pre-population can be rogue/placeholder and will be cleared by Option A.
                for off in range(EC_START, ec_lim, 8):
                    if off + 8 > len(base):
                        break
                    hg_low = base[off + 5] if off + 5 < len(base) else 0
                    ag_low = base[off + 7] if off + 7 < len(base) else 0
                    if hg_low != 0 or ag_low != 0:
                        raise ValueError("EC fixtures already have results (strict mode).")
            except Exception as e:
                try:
                    self._log_status(f"EC randomiser blocked: {e}")
                except Exception:
                    pass
                return

        # deterministic RNG for EC
        try:
            seed_int = self._fixtures__seed_to_int_tagged(seed_str, "EC")
            rng = random.Random(seed_int)
        except Exception:
            rng = random.Random(0)

        out = bytearray(base)

        # Entrants from baseline R1 (Leg 1 block = first 16 fixtures)
        entrants = []
        seen = set()
        for i in range(16):
            off = EC_START + i * 8
            if off + 8 > len(out):
                break
            hh = self._u16be(out, off + 0)
            aa = self._u16be(out, off + 2)
            if hh == 0 and aa == 0:
                continue
            for t in (hh, aa):
                if t not in seen:
                    seen.add(t)
                    entrants.append(t)

        if len(entrants) < 2:
            try:
                self._log_status("EC randomiser: not enough entrants found in baseline.")
            except Exception:
                pass
            return

        if len(entrants) % 2 == 1:
            entrants = entrants[:-1]

        rng.shuffle(entrants)
        ties = min(16, len(entrants) // 2)

        # R1 Leg 1
        for tie in range(ties):
            t1 = entrants[tie * 2]
            t2 = entrants[tie * 2 + 1]
            off1 = EC_START + tie * 8
            self._w16be(out, off1 + 0, t1)
            self._w16be(out, off1 + 2, t2)
            self._w16be(out, off1 + 4, 0)
            self._w16be(out, off1 + 6, 0)

        # R1 Leg 2 mirror (next 16 fixtures)
        leg2_start = EC_START + 16 * 8
        for tie in range(ties):
            t1 = entrants[tie * 2]
            t2 = entrants[tie * 2 + 1]
            off2 = leg2_start + tie * 8
            self._w16be(out, off2 + 0, t2)
            self._w16be(out, off2 + 2, t1)
            self._w16be(out, off2 + 4, 0)
            self._w16be(out, off2 + 6, 0)

        # Blank remaining R1 fixtures if needed
        for tie in range(ties, 16):
            off1 = EC_START + tie * 8
            off2 = leg2_start + tie * 8
            self._w16be(out, off1 + 0, 0); self._w16be(out, off1 + 2, 0); self._w16be(out, off1 + 4, 0); self._w16be(out, off1 + 6, 0)
            self._w16be(out, off2 + 0, 0); self._w16be(out, off2 + 2, 0); self._w16be(out, off2 + 4, 0); self._w16be(out, off2 + 6, 0)

        # Option A: Clear subsequent EC fixtures (R2+group+SF+Final) to avoid inconsistency
        clear_from = EC_START + 32 * 8
        for off in range(clear_from, ec_lim, 8):
            if off + 8 > len(out):
                break
            self._w16be(out, off + 0, 0)
            self._w16be(out, off + 2, 0)
            self._w16be(out, off + 4, 0)
            self._w16be(out, off + 6, 0)

        # Commit
        try:
            if getattr(self, "db_fix_eur_data", None) is not None:
                self.db_fix_eur_data[:] = out
            else:
                self.db_fix_eur_data = out
        except Exception:
            self.db_fix_eur_data = out

        try:
            self.buf_fix_eur = bytes(self.db_fix_eur_data)
        except Exception:
            pass

        try:
            self._log_status(f"Applied EC fixtures (R1 only) for seed {seed_str}")
        except Exception:
            pass


    def _fixtures_apply_fa_seed(self, seed_str: str):
        """
        Patch 6e: FA Cup randomiser (R1 only, strict pre-play).
        Uses the same record layout as the Fixtures tab FA renderer (currently >HHHH).
        Rewrites R1 pairings, clears goals, and clears later rounds to unset to avoid inconsistency.
        """
        import random

        try:
            self._fixtures_capture_baselines_if_missing()
        except Exception:
            pass
        if not self._fixtures__cup_randomiser_preflight():
            return

        base = getattr(self, "db_fix_eur_baseline", None)
        if not base:
            try: self._log_status("FA randomiser: baseline FIX_EUR not available.")
            except Exception: pass
            return

        # Round table must match _fixtures_render_fa
        rounds = [
            ("R1", 36, 0x0668),
            ("R2", 18, 0x0788),
            ("R3", 32, 0x0818),
            ("R4", 16, 0x0918),
            ("R5", 8,  0x0998),
            ("QF", 4,  0x09D8),
            ("SF", 2,  0x09F8),
            ("Final", 1, 0x0A08),
        ]

        strict = self._fixtures_strict_on()
        if strict:
            try:
                # Strict blocks only if any FA goals are non-zero (low byte checks are safe, but we read full u16 here)
                for _lbl, n, off in rounds:
                    lim = min(len(base), off + n * 8)
                    for pos in range(off, lim, 8):
                        if pos + 8 > len(base): break
                        hh, aa, hg, ag = struct.unpack_from(">HHHH", base, pos)
                        if hg != 0 or ag != 0:
                            raise ValueError("FA Cup already has results (strict mode).")
            except Exception as e:
                try: self._log_status(f"FA randomiser blocked: {e}")
                except Exception: pass
                return

        try:
            seed_int = self._fixtures__seed_to_int_tagged(seed_str, "FA")
            rng = random.Random(seed_int)
        except Exception:
            rng = random.Random(0)

        out = bytearray(base)

        # Entrants from baseline R1 (collect unique teams, ignore fully unset 0/0)
        entrants = []
        seen = set()
        r1_off = rounds[0][2]
        for i in range(rounds[0][1]):
            pos = r1_off + i * 8
            if pos + 8 > len(out): break
            hh, aa, hg, ag = struct.unpack_from(">HHHH", out, pos)
            if hh == 0 and aa == 0:
                continue
            for t in (hh, aa):
                if t not in seen:
                    seen.add(t); entrants.append(t)

        if len(entrants) < 2:
            try: self._log_status("FA randomiser: not enough entrants found in R1 baseline.")
            except Exception: pass
            return
        if len(entrants) % 2 == 1:
            entrants = entrants[:-1]

        rng.shuffle(entrants)
        ties = min(36, len(entrants) // 2)

        # Write R1 fixtures as sequential ties (no leg concept for FA in this viewer; each row is a fixture slot)
        for i in range(ties):
            t1 = entrants[i*2]
            t2 = entrants[i*2+1]
            pos = r1_off + i * 8
            struct.pack_into(">HHHH", out, pos, t1, t2, 0, 0)

        # Blank remaining R1 rows if any
        for i in range(ties, 36):
            pos = r1_off + i * 8
            if pos + 8 > len(out): break
            struct.pack_into(">HHHH", out, pos, 0, 0, 0, 0)

        
        # --- R3 merge shuffle (preserve 18 merge placeholders + 14 preset ties) ---
        # R3 is a merge round in TM94: 32 fixtures = 18 merge placeholders (TBD vs Prem) + 14 preset fixtures.
        # We shuffle ONLY the Prem assignments inside the placeholder fixtures, keeping:
        # - the exact placeholder slots (which side is TBD)
        # - the 14 preset fixtures untouched
        # - Arsenal special (index 0 encoded as 0/0) fixed to its existing placeholder slot
        try:
            r3_off = next(off for (lbl, _n, off) in rounds if lbl == "R3")
            r3_n   = next(n   for (lbl, n, _off) in rounds if lbl == "R3")
            # read baseline R3 (not 'out', because out may have been cleared elsewhere in future patches)
            r3_base = []
            for i in range(r3_n):
                pos = r3_off + i * 8
                if pos + 8 > len(base):
                    break
                hh, aa, hg, ag = struct.unpack_from(">HHHH", base, pos)
                r3_base.append((hh, aa, hg, ag))

            # classify slots
            placeholder_idxs = []
            placeholder_ids = []
            arsenal_special_idxs = []  # hh==0 and aa==0 slots (Arsenal merge encoding)
            for i, (hh, aa, hg, ag) in enumerate(r3_base):
                if hh == 0 and aa == 0:
                    arsenal_special_idxs.append(i)
                    continue
                if (hh == 0) ^ (aa == 0):
                    placeholder_idxs.append(i)
                    # capture the non-zero team id
                    placeholder_ids.append(aa if hh == 0 else hh)

            if placeholder_idxs and placeholder_ids:
                # Deterministic shuffle tied to FA seed (same RNG instance)
                rng.shuffle(placeholder_ids)

                # write shuffled placeholders back into OUT, preserving which side is TBD
                for j, i in enumerate(placeholder_idxs):
                    hh, aa, hg, ag = r3_base[i]
                    t = placeholder_ids[j]
                    if hh == 0:
                        hh2, aa2 = 0, t
                    else:
                        hh2, aa2 = t, 0
                    pos = r3_off + i * 8
                    if pos + 8 <= len(out):
                        struct.pack_into(">HHHH", out, pos, hh2, aa2, 0, 0)

                # keep Arsenal special slot as-is (0/0) so merge logic remains stable
                for i in arsenal_special_idxs:
                    pos = r3_off + i * 8
                    if pos + 8 <= len(out):
                        struct.pack_into(">HHHH", out, pos, 0, 0, 0, 0)

                # Shuffle the 14 preset fixtures among themselves (pairings), but keep them in the same preset slots.
                preset_idxs = []
                preset_teams = []
                for i, (hh, aa, hg, ag) in enumerate(r3_base):
                    if hh != 0 and aa != 0:
                        preset_idxs.append(i)
                        preset_teams.extend([hh, aa])

                # Deterministic shuffle with the same RNG instance
                if preset_idxs and len(preset_teams) >= 4:
                    rng.shuffle(preset_teams)
                    # pair sequentially
                    k = 0
                    for i in preset_idxs:
                        if k + 1 >= len(preset_teams):
                            break
                        hh2 = preset_teams[k]
                        aa2 = preset_teams[k + 1]
                        k += 2
                        pos = r3_off + i * 8
                        if pos + 8 <= len(out):
                            struct.pack_into(">HHHH", out, pos, hh2, aa2, 0, 0)
                else:
                    # Fallback: keep preset fixtures from baseline
                    for i, (hh, aa, hg, ag) in enumerate(r3_base):
                        if hh != 0 and aa != 0:
                            pos = r3_off + i * 8
                            if pos + 8 <= len(out):
                                struct.pack_into(">HHHH", out, pos, hh, aa, 0, 0)
        except Exception:
            pass

# Preserve R3 merge placeholders from baseline (prem teams pre-seeded) so UI stays faithful.
        # Clear R2 and R4+ only (Option A style) to avoid inconsistent progression.
        for _lbl, n, off in rounds[1:]:
            if _lbl == 'R3':
                continue
            lim = min(len(out), off + n * 8)
            for pos in range(off, lim, 8):
                if pos + 8 > len(out): break
                struct.pack_into(">HHHH", out, pos, 0, 0, 0, 0)

        # Commit
        try:
            if getattr(self, "db_fix_eur_data", None) is not None:
                self.db_fix_eur_data[:] = out
            else:
                self.db_fix_eur_data = out
        except Exception:
            self.db_fix_eur_data = out
        try:
            self.buf_fix_eur = bytes(self.db_fix_eur_data)
        except Exception:
            pass
        try: self._log_status(f"Applied FA Cup fixtures (R1 only) for seed {seed_str}")
        except Exception: pass

    def _fixtures_apply_lc_seed(self, seed_str: str):
        """
        Patch 6f: League Cup randomiser (R1 only, strict pre-play).
        LC records are little-endian <HHHH starting at 0x0A2B (per locked spec).
        Rewrites R1 L1 (18 fixtures) + R1 L2 mirror (18 fixtures), clears goals,
        clears later rounds to unset (Option A) to avoid inconsistent progression.
        """
        import random

        try:
            self._fixtures_capture_baselines_if_missing()
        except Exception:
            pass
        if not self._fixtures__cup_randomiser_preflight():
            return

        base = getattr(self, "db_fix_eur_baseline", None)
        if not base:
            try: self._log_status("LC randomiser: baseline FIX_EUR not available.")
            except Exception: pass
            return

        events = [
            ("R1 L1", 18, 0x0A2B),
            ("R1 L2", 18, 0x0ABB),
            ("R2 L1", 32, 0x0B4B),
            ("R2 L2", 32, 0x0C4B),
            ("R3",    16, 0x0D4B),
            ("R4",     8, 0x0DCB),
            ("QF",     4, 0x0E0B),
            ("SF L1",  2, 0x0E2B),
            ("SF L2",  2, 0x0E3B),
            ("Final",  1, 0x0E4B),
        ]

        strict = self._fixtures_strict_on()
        if strict:
            try:
                for _lbl, n, off in events:
                    lim = min(len(base), off + n * 8)
                    for pos in range(off, lim, 8):
                        if pos + 8 > len(base): break
                        hh, aa, hg, ag = struct.unpack_from("<HHHH", base, pos)
                        if hg != 0 or ag != 0:
                            raise ValueError("League Cup already has results (strict mode).")
            except Exception as e:
                try: self._log_status(f"LC randomiser blocked: {e}")
                except Exception: pass
                return

        try:
            seed_int = self._fixtures__seed_to_int_tagged(seed_str, "LC")
            rng = random.Random(seed_int)
        except Exception:
            rng = random.Random(0)

        out = bytearray(base)

        # Entrants from baseline R1 L1 (18 fixtures)
        entrants = []
        seen = set()
        r1_off = events[0][2]
        for i in range(18):
            pos = r1_off + i * 8
            if pos + 8 > len(out): break
            hh, aa, hg, ag = struct.unpack_from("<HHHH", out, pos)
            if hh == 0 and aa == 0:
                continue
            for t in (hh, aa):
                if t not in seen:
                    seen.add(t); entrants.append(t)

        if len(entrants) < 2:
            try: self._log_status("LC randomiser: not enough entrants found in R1 baseline.")
            except Exception: pass
            return
        if len(entrants) % 2 == 1:
            entrants = entrants[:-1]

        rng.shuffle(entrants)
        ties = min(18, len(entrants) // 2)

        # R1 L1
        for i in range(ties):
            t1 = entrants[i*2]
            t2 = entrants[i*2+1]
            pos = events[0][2] + i * 8
            struct.pack_into("<HHHH", out, pos, t1, t2, 0, 0)

        # R1 L2 mirror
        for i in range(ties):
            t1 = entrants[i*2]
            t2 = entrants[i*2+1]
            pos = events[1][2] + i * 8
            struct.pack_into("<HHHH", out, pos, t2, t1, 0, 0)

        # Blank remaining rows in R1 L1/L2 if needed
        for i in range(ties, 18):
            pos1 = events[0][2] + i * 8
            pos2 = events[1][2] + i * 8
            if pos1 + 8 <= len(out): struct.pack_into("<HHHH", out, pos1, 0,0,0,0)
            if pos2 + 8 <= len(out): struct.pack_into("<HHHH", out, pos2, 0,0,0,0)

        
        # --- R2 merge shuffle (preserve 32 fixtures: 18 merge placeholders + 14 preset fixtures) ---
        # In base game, R2 L2 is populated first; R2 L1 may be empty until week advances.
        # We shuffle BOTH:
        #  - the non-zero Prem team assignments inside the 18 placeholder ties (where one side is 0)
        #  - the 14 preset fixtures (both sides non-zero) among themselves
        # Then we (re)materialize R2 L1 as a mirror of the shuffled R2 L2.
        try:
            r2l1_off = next(off for (lbl, _n, off) in events if lbl == "R2 L1")
            r2l2_off = next(off for (lbl, _n, off) in events if lbl == "R2 L2")
            r2_n     = next(n   for (lbl, n, _off) in events if lbl == "R2 L2")  # 32

            # Read baseline R2 L2 (little-endian)
            r2_base = []
            for i in range(r2_n):
                pos = r2l2_off + i * 8
                if pos + 8 > len(base):
                    break
                hh, aa, hg, ag = struct.unpack_from("<HHHH", base, pos)
                r2_base.append((hh, aa, hg, ag))

            placeholder_idxs = []
            placeholder_ids = []
            preset_idxs = []
            preset_teams = []

            for i, (hh, aa, hg, ag) in enumerate(r2_base):
                if hh == 0 and aa == 0:
                    continue
                if (hh == 0) ^ (aa == 0):
                    placeholder_idxs.append(i)
                    placeholder_ids.append(aa if hh == 0 else hh)
                elif hh != 0 and aa != 0:
                    preset_idxs.append(i)
                    preset_teams.extend([hh, aa])

            # Shuffle placeholders
            if placeholder_idxs and placeholder_ids:
                rng.shuffle(placeholder_ids)
                for j, i in enumerate(placeholder_idxs):
                    hh, aa, hg, ag = r2_base[i]
                    t = placeholder_ids[j]
                    if hh == 0:
                        hh2, aa2 = 0, t
                    else:
                        hh2, aa2 = t, 0
                    pos = r2l2_off + i * 8
                    if pos + 8 <= len(out):
                        struct.pack_into("<HHHH", out, pos, hh2, aa2, 0, 0)

            # Shuffle preset fixtures among themselves (re-pair)
            if preset_idxs and len(preset_teams) >= 4:
                rng.shuffle(preset_teams)
                k = 0
                for i in preset_idxs:
                    if k + 1 >= len(preset_teams):
                        break
                    hh2 = preset_teams[k]
                    aa2 = preset_teams[k + 1]
                    k += 2
                    pos = r2l2_off + i * 8
                    if pos + 8 <= len(out):
                        struct.pack_into("<HHHH", out, pos, hh2, aa2, 0, 0)

            # Ensure fully-unset rows remain unset in L2
            for i, (hh, aa, hg, ag) in enumerate(r2_base):
                if hh == 0 and aa == 0:
                    pos = r2l2_off + i * 8
                    if pos + 8 <= len(out):
                        struct.pack_into("<HHHH", out, pos, 0, 0, 0, 0)

            # Materialize R2 L1 as mirror of the shuffled R2 L2
            for i in range(r2_n):
                pos2 = r2l2_off + i * 8
                pos1 = r2l1_off + i * 8
                if pos2 + 8 > len(out) or pos1 + 8 > len(out):
                    break
                hh, aa, hg, ag = struct.unpack_from("<HHHH", out, pos2)
                struct.pack_into("<HHHH", out, pos1, aa, hh, 0, 0)
        except Exception:
            pass

# Preserve R2 placeholders (merge round) — do NOT clear R2 L1/L2.
        # Clear from R3 onwards to avoid inconsistent progression.
        for _lbl, n, off in events[4:]:
            lim = min(len(out), off + n * 8)
            for pos in range(off, lim, 8):
                if pos + 8 > len(out): break
                struct.pack_into("<HHHH", out, pos, 0, 0, 0, 0)

        # Commit
        try:
            if getattr(self, "db_fix_eur_data", None) is not None:
                self.db_fix_eur_data[:] = out
            else:
                self.db_fix_eur_data = out
        except Exception:
            self.db_fix_eur_data = out
        try:
            self.buf_fix_eur = bytes(self.db_fix_eur_data)
        except Exception:
            pass
        try: self._log_status(f"Applied League Cup fixtures (R1 only) for seed {seed_str}")
        except Exception: pass

    def _fixtures_randomise_current(self):
        try:
            self._fixtures__update_seedhash_from_ui()
        except Exception:
            pass
        try:
            comp = getattr(self, "fixtures_comp", "League")
        except Exception:
            comp = "League"
        if comp != "League":
            try:
                messagebox.showinfo("Randomise", f"Randomiser for {comp} will be enabled in later patches.")
            except Exception:
                pass
            return
        self._fixtures_randomise_league()
    def _fixtures_randomise_all(self):
        try:
            self._fixtures__update_seedhash_from_ui()
        except Exception:
            pass
        self._fixtures_randomise_league(randomise_both_divisions=True)
    def _fixtures__league_region(self, is_div1: bool):
        # Active season block selection: reuse Save Repo helper if present; else base offset 0.
        max_fix = 552 if is_div1 else 462
        base_off = 0
        try:
            fn = getattr(self, "_sr__select_fixt_block_offset", None)
            if callable(fn):
                # try common call patterns
                try:
                    base_off = int(fn(is_div1=is_div1))
                except TypeError:
                    try:
                        base_off = int(fn(is_div1))
                    except Exception:
                        base_off = int(fn())
        except Exception:
            base_off = 0
        return int(base_off), int(max_fix)

    def _fixtures__league_is_preplay(self, data: bytes, base_off: int, max_fixtures: int) -> bool:
        try:
            off = base_off + 4
            end = min(len(data), off + max_fixtures * 4)
            for p in range(off, end, 4):
                hg = data[p + 2]
                ag = data[p + 3]
                if hg != 0 or ag != 0:
                    return False
            return True
        except Exception:
            return False

    def _fixtures_randomise_league(self, randomise_both_divisions: bool = False):
        rng = self._fixtures__rng()

        def apply_perm(db_attr_data: str, buf_attr: str, is_div1: bool):
            db = getattr(self, db_attr_data, None)
            if db is None:
                return False, "No league fixture buffer loaded."
            if isinstance(db, bytes):
                db = bytearray(db)
                setattr(self, db_attr_data, db)
            if not isinstance(db, bytearray):
                return False, "League fixture buffer invalid."

            base_off, max_fix = self._fixtures__league_region(is_div1)

            strict = True
            try:
                strict = bool(self.fixtures_strict_preplay.get())
            except Exception:
                strict = True
            if strict:
                if not self._fixtures__league_is_preplay(bytes(db), base_off, max_fix):
                    return False, "Not in strict pre-play state (results already present)."

            teams = list(range(22, 46)) if is_div1 else list(range(0, 22))
            perm = teams[:]
            rng.shuffle(perm)
            mapping = {t: perm[i] for i, t in enumerate(teams)}

            start = base_off + 4
            end = min(len(db), start + max_fix * 4)
            for p in range(start, end, 4):
                h = db[p]
                a = db[p + 1]
                if h in mapping:
                    db[p] = mapping[h]
                if a in mapping:
                    db[p + 1] = mapping[a]

            try:
                setattr(self, buf_attr, bytes(db))
            except Exception:
                pass
            return True, "OK"

        if randomise_both_divisions:
            ok1, msg1 = apply_perm("db_fixt1_data", "buf_fixt1", is_div1=False)
            ok2, msg2 = apply_perm("db_fixt2_data", "buf_fixt2", is_div1=True)
            if ok1 or ok2:
                try:
                    self._log_status(f"League fixtures randomised (seed='{self.fixtures_seed_var.get()}').")
                except Exception:
                    pass
                try:
                    self._fixtures_refresh_view()
                except Exception:
                    pass
            else:
                try:
                    messagebox.showwarning("Randomise League", f"Premier: {msg1}\nDiv1: {msg2}")
                except Exception:
                    pass
            return

        try:
            subject = int(self._current_team_index())
        except Exception:
            subject = 0
        is_div1 = subject >= 22

        ok, msg = apply_perm("db_fixt2_data" if is_div1 else "db_fixt1_data",
                             "buf_fixt2" if is_div1 else "buf_fixt1",
                             is_div1=is_div1)
        if ok:
            try:
                self._log_status(f"League fixtures randomised (seed='{self.fixtures_seed_var.get()}').")
            except Exception:
                pass
            try:
                self._fixtures_refresh_view()
            except Exception:
                pass
        else:
            try:
                messagebox.showwarning("Randomise League", msg)
            except Exception:
                pass


def main():
    root = tk.Tk()
    try:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    App(root)
    root.geometry("1040x700")
    root.mainloop()

if __name__ == "__main__":
    main()




    