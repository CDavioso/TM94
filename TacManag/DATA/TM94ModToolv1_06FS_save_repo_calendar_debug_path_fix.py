from __future__ import annotations
from typing import Optional, List, Tuple, Dict, Any
import json, shutil, datetime, random, csv, hashlib, pickle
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
import tkinter as tk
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



# MANAGERS.DAT parsing (manager records)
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
    def try_load(path: Path) ->Optional[TeamNameConfig]:
        try:
            if not path.exists():
                return None
            raw = path.read_text(encoding="utf-8")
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
                    mapping=list(spec.get("mapping") or []) if spec.get("mapping") is not None else None,
                    transforms=list(spec.get("transforms") or []) if spec.get("transforms") is not None else None,
                    truncate=bool(spec.get("truncate") or False),
                    abbrev_map=dict(spec.get("abbrev_map") or {}) if spec.get("abbrev_map") is not None else None,
                )
            if not targets:
                return None
            TeamNameConfig.last_error = None
            TeamNameConfig.last_error = None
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
        self.teamname_last_report: str = ""
        # Pending (staged) changes
        # - Team names: staged per TeamSlotID; committed to EXE/CLUBS targets only on FileâSave
        self.pending_teamname_plans = {}   # team_slot_id -> list of (file_path, offset, bytes, slice_len)
        self.pending_teamname_labels = {}  # team_slot_id -> effective label for UI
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

        self._build_ui()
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
        Preference order:
          - DB mode buffers (db_team1_data/db_team2_data)
          - manual loaded buffers (team1_data/team2_data)
          - fallback: if only team_data is loaded, infer which half it is (TEAM1 vs TEAM2) using team_league_name
        Returns (None, None) if we don't have enough info.
        """
        t1 = getattr(self, "db_team1_data", None) if getattr(self, "db_mode", False) else None
        t2 = getattr(self, "db_team2_data", None) if getattr(self, "db_mode", False) else None

        if t1 is not None or t2 is not None:
            return t1, t2

        t1 = getattr(self, "team1_data", None)
        t2 = getattr(self, "team2_data", None)
        if t1 is not None or t2 is not None:
            return t1, t2

        # Last resort: only one TEAM file loaded into team_data
        td = getattr(self, "team_data", None)
        league = getattr(self, "team_league_name", None)
        if td is None or league is None:
            return None, None
        if league == "Premier League":
            return td, None
        if league == "1st Division":
            return None, td
        return None, None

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
        Build clubs_index -> team_id map by reading TEAM records in *global slot order* (0..45).
        NOTE: Patch 1 builds only; Patch 2 will actually use it for routing.
        """
        # Build identity map from base (unsuffixed) TEAM files when possible.
        # Save-slot TEAM buffers can be repacked and are NOT in CLUBS.DAT order.
        t1, t2 = self._get_base_team_buffers_clubs_order()
        if t1 is None and t2 is None:
            t1, t2 = self._get_team_buffers_for_teamid_maps()

        if t1 is None and t2 is None:
            self.clubs_index_to_teamid = None
            self.teamid_to_clubs_index = None
            return

        clubs_to_tid = {}
        tid_to_clubs = {}

        warnings = []

        for clubs_index in range(46):
            # Resolve where the record *should* be in the current buffers by global slot
            if clubs_index < 22:
                if t1 is None or len(t1) < (clubs_index + 1) * TEAM_REC_SIZE:
                    warnings.append(f"TEAM1 missing slot {clubs_index}")
                    continue
                rec = bytes(t1[clubs_index * TEAM_REC_SIZE:(clubs_index + 1) * TEAM_REC_SIZE])
            else:
                local = clubs_index - 22
                if t2 is None or len(t2) < (local + 1) * TEAM_REC_SIZE:
                    warnings.append(f"TEAM2 missing slot {clubs_index} (local {local})")
                    continue
                rec = bytes(t2[local * TEAM_REC_SIZE:(local + 1) * TEAM_REC_SIZE])

            tid = self._read_teamid_from_record(rec)
            if tid is None:
                warnings.append(f"Slot {clubs_index}: no TeamID readable")
                continue

            clubs_to_tid[clubs_index] = tid
            # Inverse map: if duplicates exist, keep first but warn
            if tid not in tid_to_clubs:
                tid_to_clubs[tid] = clubs_index

        # Validate
        uniq_tids = set(clubs_to_tid.values())
        bad_range = [tid for tid in uniq_tids if tid < 0 or tid > 45]
        if bad_range:
            warnings.append(f"TeamID out of range: {sorted(set(bad_range))}")

        if len(clubs_to_tid) != 46:
            warnings.append(f"clubs_index_to_teamid incomplete: built {len(clubs_to_tid)}/46")

        if len(uniq_tids) != len(clubs_to_tid):
            warnings.append("Duplicate TeamID(s) detected in clubs_index_to_teamid")

        if len(uniq_tids) != 46:
            warnings.append(f"TeamID uniqueness check: unique={len(uniq_tids)} (expected 46)")

        # Store results (even if partial; Patch 2 will decide whether to fallback)
        self.clubs_index_to_teamid = clubs_to_tid
        self.teamid_to_clubs_index = tid_to_clubs

        # Optional: log warnings (non-fatal)
        try:
            for w in warnings[:8]:
                self._log_status(f"[TEAM_ID MAP] {w}")
        except Exception:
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
        self._log_status(f"Loading save slot {slot}â¦")

        def load_team(path: Path) -> Optional[bytearray]:
            raw = path.read_bytes()
            return bytearray(raw) if (len(raw) % TEAM_REC_SIZE == 0) else None

        def load_player(path: Path) -> Optional[bytearray]:
            raw = path.read_bytes()
            return bytearray(raw) if (len(raw) % REC_SIZE == 0) else None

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

            # 2) Backup + write DB buffers (TEAM/PLAYER/MANAGER)
            if self.db_team1_data is not None:
                out = target('TEAM1'); self._backup_once(out, backups); out.write_bytes(bytes(self.db_team1_data))
            if self.db_team2_data is not None:
                out = target('TEAM2'); self._backup_once(out, backups); out.write_bytes(bytes(self.db_team2_data))
            if self.db_player1_data is not None:
                out = target('PLAYER1'); self._backup_once(out, backups); out.write_bytes(bytes(self.db_player1_data))
            if self.db_player2_data is not None:
                out = target('PLAYER2'); self._backup_once(out, backups); out.write_bytes(bytes(self.db_player2_data))
            if getattr(self, 'managers_data', None) is not None:
                out = target('MANAGER'); self._backup_once(out, backups); out.write_bytes(bytes(self.managers_data))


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
                    # FIXT1/FIXT2
                    if 'FIXT1' in files:
                        out = base / f'FIXT1{slot}.DAT'
                        self._backup_once(out, backups)
                        out.write_bytes(files['FIXT1'])
                    if 'FIXT2' in files:
                        out = base / f'FIXT2{slot}.DAT'
                        self._backup_once(out, backups)
                        out.write_bytes(files['FIXT2'])
                    # European fixtures: write to both names to keep baseline consistent if both exist
                    eur = files.get('FIX_EUR') or files.get('FIX_EUR')
                    if eur is not None:
                        out1 = base / f'FIX_EUR{slot}.DAT'
                        self._backup_once(out1, backups)
                        out1.write_bytes(eur)
                        out2 = base / f'FIX_EUR{slot}.DAT'
                        self._backup_once(out2, backups)
                        out2.write_bytes(eur)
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

        # Managers (populate UI)
        try:
            if getattr(self, "managers_data", None) is None:
                p = self._find_existing_case_insensitive(base, ["MANAGERS.DAT", "MANAGERL.DAT", "MANAGER.DAT"])
                if p is not None:
                    self._load_managers_file_from_path(Path(p))
                    loaded_any = True
                    self._log_status(f"Auto-loaded {Path(p).name} (managers).")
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
        fm.add_command(label="Save (commit current database)", command=self._save_current_database)
        fm.add_separator()
        tn = tk.Menu(fm, tearoff=0)
        tn.add_command(label="Export TeamName config templateâ¦", command=self._export_teamname_config_template)
        tn.add_command(label="Reload TeamName config", command=self._reload_teamname_config)
        tn.add_command(label="Show TeamName config status", command=self._show_teamname_config_status)
        fm.add_cascade(label="Team Names", menu=tn)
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
        note.grid(row=0, column=0, sticky="w", pady=(0, 8))

        # Controls row
        ctrl = ttk.Frame(f)
        ctrl.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctrl.columnconfigure(15, weight=1)

        ttk.Label(ctrl, text="Position:").grid(row=0, column=0, sticky="w")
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

        r = 0
        tn_row = ttk.Frame(f)
        self.teamname_entry = ttk.Entry(tn_row, textvariable=self.t_teamname)
        self.teamname_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._row(f, r, "Team name", tn_row); r += 1
        self._sync_teamname_widgets()
        self._row(f, r, "Manager name (0x00, 20)", ttk.Entry(f, textvariable=self.t_manager)); r += 1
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

        ttk.Label(self._ai_import_settings, text="Layout").grid(row=0, column=0, sticky="w", padx=(8, 6), pady=(6, 2))
        self._ai_layout_combo = ttk.Combobox(self._ai_import_settings, textvariable=self.ai_layout_var, values=CREST_LAYOUT_OPTIONS, state="readonly", width=18)
        self._ai_layout_combo.grid(row=0, column=1, sticky="w", padx=(0, 8), pady=(6, 2))

        ttk.Label(self._ai_import_settings, text="Set Background As").grid(row=1, column=0, sticky="w", padx=(8, 6), pady=(2, 2))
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

        ttk.Label(self._crest_refine_panel, text="Change Background").grid(row=0, column=0, sticky="w", padx=(8, 6), pady=(6, 2))
        bg_names2 = [n for (n, _idx) in CREST_BG_OPTIONS]
        self._ref_bg_combo = ttk.Combobox(self._crest_refine_panel, textvariable=self._bg_choice, values=bg_names2, state="readonly", width=18)
        self._ref_bg_combo.grid(row=0, column=1, sticky="w", padx=(0, 8), pady=(6, 2))

        self._ref_simplify_chk = ttk.Checkbutton(self._crest_refine_panel, text="Simplify Colours", variable=self._chk_simplify_var)
        self._ref_simplify_chk.grid(row=1, column=0, sticky="w", padx=(8, 6), pady=(2, 2))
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
        self._row(form, r, "Status/Class (0x15)", ttk.Entry(form, textvariable=self.m_class)); r += 1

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

        ttk.Label(
            f,
            text="MANAGERS.DAT record size is fixed at 0x40 bytes per record. Offsets used: name 0x00, rep 0x14, class 0x15, losses 0x28/0x2C, streak 0x3E/0x3F, wins 0x56, draws 0x58.",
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
        self.t_manager.set(get_ascii(rec, TEAM_OFF_MANAGER, TEAM_LEN_MANAGER))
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
        try:
            base_dir = Path(self.data_dir)  # type: ignore[attr-defined]
        except Exception:
            base_dir = None

        # Search a few sensible places:
        # - data_dir (usually DATA or snapshot root)
        # - parent dirs (covers DATA\snapshot\files, etc.)
        # - live root (DATA)
        # - current working dir
        # - script dir
        search_dirs: list[Path] = []
        try:
            if base_dir:
                search_dirs.append(base_dir)
                search_dirs.append(base_dir.parent)
                search_dirs.append(base_dir.parent.parent)
                search_dirs.append(base_dir.parent.parent.parent)
        except Exception:
            pass
        try:
            lr = Path(self._sr__live_root())
            search_dirs.append(lr)
            search_dirs.append(lr / "DATA")
        except Exception:
            pass
        try:
            search_dirs.append(Path.cwd())
        except Exception:
            pass
        try:
            search_dirs.append(Path(__file__).resolve().parent)
        except Exception:
            pass

        # De-dupe while preserving order
        _seen = set()
        _tmp = []
        for d in search_dirs:
            try:
                d = d.resolve()
            except Exception:
                pass
            if str(d) in _seen:
                continue
            _seen.add(str(d))
            _tmp.append(d)
        search_dirs = _tmp

        csv_path = None
        tried: list[str] = []
        for d in search_dirs:
            for name in candidates:
                try:
                    p = d / name
                    tried.append(str(p))
                    if p.exists():
                        csv_path = p
                        break
                except Exception:
                    continue
            if csv_path:
                break

        # expose load status for Debug panel
        try:
            if csv_path:
                self._sr_calendar_status = f'calendar_csv: {csv_path}'
            else:
                self._sr_calendar_status = 'calendar_csv: NOT FOUND (looked in: ' + ', '.join(tried[:4]) + (' ...)' if len(tried) > 4 else ')')
        except Exception:
            pass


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

    def _sr__last_next_for_team(self, rounds: List[List[Tuple[int,int,int,int,int]]], played_rounds: int, teamid: int, division_teamids: List[int]) -> Tuple[str, str]:
        last_s = ''
        next_s = ''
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
            'label': tk.StringVar(value=''),
            'exported': tk.StringVar(value=''),
            'week': tk.StringVar(value=''),
            'competition': tk.StringVar(value=''),
            'stage': tk.StringVar(value=''),
            'club': tk.StringVar(value=''),
            'division': tk.StringVar(value=''),
            'position': tk.StringVar(value=''),
            'points': tk.StringVar(value=''),
            'last': tk.StringVar(value=''),
            'next': tk.StringVar(value=''),
            'files_status': tk.StringVar(value=''),
            'missing_req': tk.StringVar(value=''),
            'missing_opt': tk.StringVar(value=''),
        }

        row = 0
        fields = [
            ('label', 'Label'),
            ('exported', 'Exported'),
            ('week', 'Week'),
            ('competition', 'Competition'),
            ('stage', 'Stage'),
            ('club', 'Managed Club'),
            ('division', 'Division'),
            ('position', 'Position'),
            ('points', 'Points'),
            ('last', 'Last result'),
            ('next', 'Next fixture'),
            ('files_status', 'File set'),
            ('missing_req', 'Missing req'),
            ('missing_opt', 'Missing opt'),
        ]
        for key, title in fields:
            ttk.Label(right, text=title + ':').grid(row=row, column=0, sticky='w', padx=(0, 8), pady=2)
            ttk.Label(right, textvariable=self.save_repo_detail_vars[key]).grid(row=row, column=1, sticky='w', pady=2)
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
        """Toggle Save Repo Debug panel visibility (Advanced)."""
        try:
            show = bool(self.save_repo_show_debug_var.get())
        except Exception:
            show = False
        try:
            frm = getattr(self, '_sr_dbg_frame', None)
            if not frm:
                return
            if show:
                frm.grid()
            else:
                frm.grid_remove()
        except Exception:
            pass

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
                        last_s, next_s = self._sr__last_next_for_team(rounds, played, managed_tid, division_teamids)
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

            # Populate Details panel from the live slot
            self._save_repo_populate_details_from_root(
                root=root,
                suf=suf,
                label=label,
                exported='(live DATA slot)',
                label_hint=label
            )
            try:
                self._save_repo_update_action_buttons()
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
        # header
        try:
            self.save_repo_detail_vars['label'].set(label or '')
            self.save_repo_detail_vars['exported'].set(exported or '')
        except Exception:
            pass

        # clear derived fields
        for k in ('week','competition','stage','club','division','position','points','last','next'):
            try:
                self.save_repo_detail_vars[k].set('')
            except Exception:
                pass

        dbg_lines = []
        try:
            # calendar mapping load status (if any)
            try:
                st = getattr(self, "_sr_calendar_status", None)
                if st:
                    dbg_lines.append(str(st))
            except Exception:
                pass
            dbg_lines.append(f'root: {root}')

            dbg_lines.append(f'suffix: {suf}')
        except Exception:
            pass

        compinfo = {}
        # Cache the raw league week counter from MISC for last/next fixture selection.
        # IMPORTANT: league FIXT uses 0-0 for BOTH unplayed games and 0-0 draws,
        # so we must not infer "played rounds" by scanning score bytes.
        misc_week_val = 0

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
                week = self._sr__read_u16le(misc_data, 0x0000)
                try:
                    misc_week_val = int(week or 0)
                except Exception:
                    misc_week_val = 0
                event_ctr = self._sr__read_u16le(misc_data, 0x0002)
                sched = self._sr__parse_misc_scheduler(misc_data)
                compinfo = self._sr__classify_competition(sched, label_hint=str(label_hint))

                self.save_repo_detail_vars['week'].set(str(int(week)) if week else '')
                self.save_repo_detail_vars['competition'].set(compinfo.get('competition',''))
                self.save_repo_detail_vars['stage'].set(compinfo.get('stage',''))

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
                            last_s, next_s = self._sr__last_next_for_team(rounds, played, managed_tid, division_teamids)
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
