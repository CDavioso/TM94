from __future__ import annotations
from typing import Optional, List, Tuple, Dict, Any
import json, shutil, datetime, random
from dataclasses import dataclass

EDITOR_NAME = "Tactical Manager Editor"
EDITOR_VERSION = "0.86.0"

# --- Crest palette support (ICONS.CHR / Crests 78×64) -------------------------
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


# Simple starter presets (you can fine-tune via the "Edit…" button).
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
    13: 42,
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
    42: 43,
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

TEAM_OFF_BUDGET = 0x0DC  # 2 bytes, big-endian, £000s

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
        # - Team names: staged per TeamSlotID; committed to EXE/CLUBS targets only on File→Save
        self.pending_teamname_plans = {}   # team_slot_id -> list of (file_path, offset, bytes, slice_len)
        self.pending_teamname_labels = {}  # team_slot_id -> effective label for UI
        # - Crests: edits are applied into icons_bytes (in-memory) and only written to disk on File→Save
        self.icons_bytes_disk = None       # last-known on-disk ICONS.CHR snapshot for revert
        self.icons_dirty = False           # in-memory ICONS differs from disk
        self.pending_crest_slots = set()   # set of TeamSlotID with staged crest tiles
        self.managers_staged_records = {}  # manager_index -> bytes (staged/applied) for Reset semantics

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
            # Working buffer (staged). Only written to disk on File→Save.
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

        IMPORTANT:
        - team_slot MUST be the canonical UI/CLUBS.DAT index (your routing table index).
        - The crest tiles inside ICONS.CHR are stored in the EXE list order.
        - TEAM_INDEX_TO_ICON_INDEX bridges (canonical team slot) -> (ICONS.CHR tile index).
        """
        try:
            s = int(team_slot)
        except Exception:
            return 0
        return int(TEAM_INDEX_TO_ICON_INDEX.get(s, s if 0 <= s <= 45 else 0))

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
        """Write 78×64 indexed pixels into the given ICONS.CHR buffer at the specified tile index."""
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
        """Teams tab: Import an indexed (mode 'P') 78×64 PNG into the current team's crest tile (in-memory only)."""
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
                messagebox.showerror("Import crest", f"PNG must be 78×64 pixels.\nGot {img.size[0]}×{img.size[1]}.")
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

            # Generate 78×64 indexed pixels using current Panel 2 options (master indices enforced).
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


        # Panel 3 (Post-Import Refinement) — visible in edit mode, enabled only after AI import.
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

        This is stronger than a simple 'undo preview' — it also clears any staged (Applied)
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
                self._btn_preview_crest.configure(state="disabled")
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



    def _db_switch_active_for_team(self, club: str):
        """In DB mode, route TEAM/PLAYER buffers (TEAM1 vs TEAM2, PLAYER1 vs PLAYER2) based on club league membership."""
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

    def _autoswitch_saved_slot_from_path(self, p: Path):
        """If user manually opens a slotted file (…S/T/U/V.DAT), load the matching saved-slot files."""
        slot = self._extract_save_slot_letter(Path(p))
        if not slot:
            return
        base = Path(p).resolve().parent
        self._log_status(f"Auto-switching save slot {slot}…")
    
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
            mng = find_one(f"MANAGER{slot}.DAT") or find_one("MANAGER.DAT")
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
        self._log_status(f"Loading save slot {slot}…")
    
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
            mp = self._find_existing_case_insensitive(base, [f"MANAGER{slot}.DAT"])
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

    def _export_teamname_config_template(self):
        """Boot-fix stub: menu item expects this method."""
        try:
            from tkinter import messagebox
            messagebox.showinfo('TeamName Config', 'Export TeamName config template is not implemented in this build.')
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
        tn.add_command(label="Export TeamName config template…", command=self._export_teamname_config_template)
        tn.add_command(label="Reload TeamName config", command=self._reload_teamname_config)
        tn.add_command(label="Show TeamName config status", command=self._show_teamname_config_status)
        fm.add_cascade(label="Team Names", menu=tn)
        fm.add_separator()
        adv = tk.Menu(fm, tearoff=0)
        adv.add_command(label="Open Custom PLAYER…", command=self.open_player_file)
        adv.add_command(label="Open Custom TEAM…", command=self.open_team_file)
        adv.add_command(label="Open Custom MANAGER…", command=self.open_managers_file)
        adv.add_command(label="Open Custom ICONS.CHR…", command=self._open_icons_chr_safe)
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

        self._build_basic_tab()
        self._build_attr_tab()
        self._build_search_tab()
        self._build_team_tab()
        self._build_mgr_tab()
        self._build_maps_tab()
        self._build_regen_tab()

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
        for i in range(24):  # grayscale (232–255)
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

        ttk.Button(btns, text="Copy selected colours → current team", command=apply_from_selected).pack(side=tk.LEFT)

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

        self.apply_btn = ttk.Button(qtf, text="Apply changes", command=self.apply_changes, state="disabled")
        self.apply_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.reset_btn = ttk.Button(qtf, text="Reset", command=self.reset_current_player, state="disabled")
        self.reset_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.revert_btn = ttk.Button(qtf, text="Revert", command=self.reload_current_player, state="disabled")
        self.revert_btn.pack(side=tk.LEFT, padx=(0, 12))

        ttk.Separator(qtf, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)

        self.god_btn = ttk.Button(qtf, text="GOD Player", command=self.god_player, state="disabled")
        self.god_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.god_team_btn = ttk.Button(qtf, text="GOD Team", command=self.god_team, state="disabled")
        self.god_team_btn.pack(side=tk.LEFT)

        # Backwards-compat aliases (some handlers toggle *_attr names)
        self.god_btn_attr = self.god_btn
        self.god_team_btn_attr = self.god_team_btn
        r += 1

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
          - Minimum thresholds for core attributes (0–10)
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
            text="Set minimum values (0–10). Players meeting >= the thresholds will be listed.\n"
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

        ttk.Label(ctrl, text="Age ≥:").grid(row=0, column=4, sticky="w")
        self.search_age_min = tk.StringVar(value="")
        ttk.Entry(ctrl, textvariable=self.search_age_min, width=4).grid(row=0, column=5, sticky="w", padx=(6, 14))

        ttk.Label(ctrl, text="Age ≤:").grid(row=0, column=6, sticky="w")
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
            if getattr(self, 'db_player1_data', None) is not None:
                pl = playable_clubs_for_league(self.all_clubs, "Premier League")
                sources.append(("Premier League", self.db_player1_data, {name: i * SQUAD_BYTES for i, (name, _rep, _idx) in enumerate(pl)}))
            if getattr(self, 'db_player2_data', None) is not None:
                d1 = playable_clubs_for_league(self.all_clubs, "1st Division")
                sources.append(("1st Division", self.db_player2_data, {name: i * SQUAD_BYTES for i, (name, _rep, _idx) in enumerate(d1)}))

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
                messagebox.showerror("Search", f"Invalid Age ≥: '{age_min_raw}'. Use an integer or leave blank.")
                return
        if age_max_raw != '':
            try:
                age_max = int(age_max_raw)
            except ValueError:
                messagebox.showerror("Search", f"Invalid Age ≤: '{age_max_raw}'. Use an integer or leave blank.")
                return
        if (age_min is not None) and (age_max is not None) and (age_min > age_max):
            messagebox.showerror("Search", f"Age ≥ ({age_min}) cannot be greater than Age ≤ ({age_max}).")
            return


        # Parse minimum thresholds (blank = ignore)
        mins = {}
        for k, v in self.search_min_vars.items():
            s = (v.get() or "").strip()
            if s == "":
                continue
            try:
                mins[k] = max(0, min(10, int(s)))
            except ValueError:
                messagebox.showerror("Search", f"Invalid value for {k}: '{s}'. Use 0–10 or leave blank.")
                return

        # Total score minimum (blank = ignore)
        total_min_raw = (self.search_total_min.get() if hasattr(self, 'search_total_min') else '').strip()
        total_min = None
        if total_min_raw != '':
            try:
                total_min = int(total_min_raw)
            except ValueError:
                messagebox.showerror('Search', f"Invalid Total score ≥: '{total_min_raw}'. Use an integer or leave blank.")
                return
        if (not mins) and (total_min is None) and (name_q == "") and (age_min is None) and (age_max is None):
            messagebox.showinfo("Search", "Enter at least one minimum attribute value, Total score ≥, a Name query, or an Age filter (or use Clear results).")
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
                        label = f"{league_tag}TS:{total_score}  {club_name} — {name} ({pos})  [{matches}/{len(mins)}]"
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
            self.status_var.set(f"Search results — {self.league_name}")
        else:
            self.status_var.set("Search results — Entire DB")

        # Disable apply/god until a player is selected
        self.apply_btn.config(state="disabled")
        self.reset_btn.config(state="disabled")
        self.revert_btn.config(state="disabled")
        self.god_btn.config(state="disabled")
        if hasattr(self, 'god_btn_attr'):
            self.god_btn_attr.config(state="disabled")

    def clear_search_results(self, silent: bool = False):
        """
        Exit search mode and restore the normal 20-man squad view for the currently selected club.
        """
        if not getattr(self, "search_mode", False):
            return
        self.search_mode = False
        self.search_results = []
        self.search_count_var.set("")
        self.clear_btn.config(state="disabled")
        self._sync_search_state()

        # Restore list for current club if possible
        club = self.current_club or self.team_var.get()
        if club and club in self.club_to_offset and self.data is not None:
            self._populate_player_list(self.club_to_offset[club])
            if not silent:
                self.status_var.set(f"{display_name} — {self.league_name}")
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
        self._row(f, r, "Transfer budget £000s (0x0DC BE)", ttk.Entry(f, textvariable=self.t_budget)); r += 1

        btns = ttk.Frame(f)
        btns.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.team_apply_btn = ttk.Button(btns, text="Apply Changes", command=self.apply_team_changes, state="disabled")
        self.team_apply_btn.pack(side=tk.LEFT)
        self.team_reset_btn = ttk.Button(btns, text="Reset", command=self.reset_current_team, state="disabled")
        self.team_reset_btn.pack(side=tk.LEFT, padx=(8, 0))
        self.team_revert_btn = ttk.Button(btns, text="Revert", command=self.revert_current_team, state="disabled")
        self.team_revert_btn.pack(side=tk.LEFT, padx=(8, 0))

        ttk.Label(
            f,
            text="TEAM*.DAT uses fixed 0x200 team blocks. Budget is big-endian and stored in £000s.",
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

        self._btn_export_png = ttk.Button(self._crest_btns_edit, text="Export Crest PNG…", command=self.export_team_crest_png)
        self._btn_export_png.pack(side=tk.LEFT)

        self._btn_import_png = ttk.Button(self._crest_btns_edit, text="Import Crest PNG…", command=self.import_team_crest_png)
        self._btn_import_png.pack(side=tk.LEFT, padx=(8, 0))

        self._btn_import_ai = ttk.Button(self._crest_btns_edit, text="Import AI Crest…", command=self._on_ai_import_crest_clicked)
        self._btn_import_ai.pack(side=tk.LEFT, padx=(8, 0))

        self._btn_preview_crest = ttk.Button(self._crest_btns_edit, text="Preview Changes", command=self._preview_crest_edits)
        self._btn_preview_crest.pack(side=tk.LEFT, padx=(8, 0))

        self._btn_revert_crest = ttk.Button(self._crest_btns_edit, text="Revert Changes", command=self._revert_crest_edits)
        self._btn_revert_crest.pack(side=tk.LEFT, padx=(8, 0))
        # Crest Cleanup panel is deferred until later in the UI pipeline

        # Panel 2 (AI Import Settings) — hidden until the user clicks "Import AI Crest…"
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

        # Panel 3 (Post-Import Refinement) — visible in edit mode, enabled only after AI import.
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
        self.mgr_apply_btn = ttk.Button(btns, text="Apply MANAGER changes", command=self.apply_manager_changes, state="disabled")
        self.mgr_apply_btn.pack(side=tk.LEFT)
        self.mgr_reset_btn = ttk.Button(btns, text="Reset", command=self.reset_current_manager_from_buffer, state="disabled")
        self.mgr_reset_btn.pack(side=tk.LEFT, padx=(8, 0))
        self.mgr_revert_btn = ttk.Button(btns, text="Revert", command=self.revert_current_manager, state="disabled")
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
            self.file_menu.entryconfig("Save MANAGERS As…", state="normal")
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
            self.mgr_apply_btn.config(state="disabled")
            self.mgr_reset_btn.config(state="disabled")
            self.mgr_revert_btn.config(state="disabled")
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
            self.file_menu.entryconfig("Save TEAM As…", state="normal")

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

        # DB mode: dropdown is global (46). Translate to TEAM2 local index.
        if getattr(self, "db_mode", False):
            if league == "Premier League":
                return int(slot)  # 0..21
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
                self.team_apply_btn.config(state="disabled")
                self.team_reset_btn.config(state="disabled")
                self.team_revert_btn.config(state="disabled")
            return
        # Allow TEAM editing if no PLAYER file is loaded yet.
        # In DB mode we expect TEAM/PLAYER leagues to be routed consistently; in manual mode allow TEAM view regardless.
        if getattr(self, "db_mode", False) and self.league_name is not None and self.team_league_name != self.league_name:
            if hasattr(self, "team_apply_btn"):
                self.team_apply_btn.config(state="disabled")
                self.team_reset_btn.config(state="disabled")
                self.team_revert_btn.config(state="disabled")
            return
        t_idx = self._team_index_for_current_club()
        if t_idx is None:
            self.team_apply_btn.config(state="disabled")
            self.team_reset_btn.config(state="disabled")
            self.team_revert_btn.config(state="disabled")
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
            self.file_menu.entryconfig("Save As…", state="normal")
        except Exception:
            pass
        try:
            self.apply_btn.config(state="normal")
            self.reset_btn.config(state="normal")
            self.revert_btn.config(state="normal")
            self.god_btn.config(state="normal")
            if hasattr(self, 'god_btn_attr'):
                self.god_btn_attr.config(state="normal")
            self.god_team_btn.config(state="normal")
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
                    self.file_menu.entryconfig("Save TEAM As…", state="normal")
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

        # IMPORTANT: routing must be driven by the stable TeamSlotID (combobox index),
        # not by the displayed name text (which is a mutable label once EXE lists/clubs are edited).
        slot_id = self._current_team_index()
        display_name = self.team_var.get()
        club = self._canonical_club_name_for_team_slot(slot_id)

        self._db_switch_active_for_team(club)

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
            self.status_var.set(f"{display_name} — {self.league_name}")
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

        # Display rows as 01–20
        for row, (_is_vacant, slot, fn, sn) in enumerate(slots, start=1):
            self.player_list.insert(tk.END, f"{row:02d}  {fn} {sn}".strip())

        self.apply_btn.config(state="disabled")
        self.reset_btn.config(state="disabled")
        self.revert_btn.config(state="disabled")
        self.god_btn.config(state="disabled")
        if hasattr(self, 'god_btn_attr'):
            self.god_btn_attr.config(state="disabled")
        self.god_team_btn.config(state="normal")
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

        # Freshness (0x2A) is an in-game value (0–255 in file; typically 0–20)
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
    def _apply_god_to_record(self, rec):
        """
        Max out desirable attributes for a single 0x40-byte player record (in-place).
        - Max core attributes to 10
        - Max freshness
        - Heal injured roster state
        - Clear negative traits (0x30–0x34)
        - Clear hidden score penalty scalar (0x35)
        - Clear suspension + penalty points
        Does NOT touch: names, position, global id, internal bytes, captain/pen-taker flags.
        """
        # Core attributes to 10
        set_packed_pair(rec, 0x20, 10, 10)  # Passing/Shooting
        rec[0x22] = 10  # Control
        rec[0x23] = 10  # Fitness
        set_packed_pair(rec, 0x24, 10, 10)  # Stamina/Heading
        set_packed_pair(rec, 0x26, 10, 10)  # Vision/Tackling
        set_packed_pair(rec, 0x28, 10, 10)  # Reliability/Influence
        set_packed_pair(rec, 0x2B, 10, 10)  # Attitude/Experience
        set_packed_pair(rec, 0x2D, 10, 10)  # Speed/Marking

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

            def stat(name): return max(0, min(10, int(self.stats[name].get() or 0)))
            set_packed_pair(rec, 0x20, stat("Passing"), stat("Shooting"))
            rec[0x22] = stat("Control")
            rec[0x23] = stat("Fitness")
            set_packed_pair(rec, 0x24, stat("Stamina"), stat("Heading"))
            set_packed_pair(rec, 0x26, stat("Vision"), stat("Tackling"))
            set_packed_pair(rec, 0x28, stat("Reliability"), stat("Influence"))
            set_packed_pair(rec, 0x2B, stat("Attitude"), stat("Experience"))
            set_packed_pair(rec, 0x2D, stat("Speed"), stat("Marking"))

            rec[0x2F] = max(0, min(255, int(self.v_transfer.get() or 0)))

            # Cap 0x35 at 0x00–0x20 (recommended safe editor range)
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

        # Refresh the visible row text for this player (preserve displayed numbering 01–20)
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
        ttk.Button(btnrow, text="Open .MAP / .CHR…", command=self.open_map_file).pack(side=tk.LEFT)
        ttk.Button(btnrow, text="Save as…", command=self.save_map_as).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(btnrow, text="Load palette…", command=self.load_map_palette).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Checkbutton(btnrow, text="VGA 6-bit", variable=self.map_palette_vga6, command=self.render_map_preview).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(btnrow, text="Load flag palette", command=self.load_flag_palette).pack(side=tk.LEFT, padx=(8, 0))

        presets = ttk.LabelFrame(left, text="Presets", padding=6)
        presets.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Button(presets, text="Flags 32×32 (seq)", command=lambda: self.apply_map_preset("flags32")).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(presets, text="Flags 48×48 (seq)", command=lambda: self.apply_map_preset("flags48")).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(presets, text="Tiles 16×16 (seq)", command=lambda: self.apply_map_preset("tiles16")).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(presets, text="Bitmap 96×115", command=lambda: self.apply_map_preset("bitmap")).pack(side=tk.LEFT)
        ttk.Button(presets, text="Crests 78×64 (ICONS)", command=lambda: self.apply_map_preset("crests78x64")).pack(side=tk.LEFT, padx=(6, 0))

        crestf = ttk.LabelFrame(left, text="Crest palette (ICONS.CHR)", padding=6)
        crestf.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        crestf.columnconfigure(0, weight=1)

        ttk.Checkbutton(
            crestf,
            text="Override palette indices 0–63 when previewing crests",
            variable=self.crest_palette_on,
            command=self.render_map_preview
        ).grid(row=0, column=0, columnspan=4, sticky="w")

        # Palette actions (tidy row)
        crest_actions = ttk.Frame(crestf)
        crest_actions.grid(row=1, column=0, columnspan=5, sticky="ew", pady=(6, 0))
        ttk.Button(crest_actions, text="Edit…", command=self.edit_crest_palette).pack(side=tk.LEFT)
        ttk.Button(crest_actions, text="Load…", command=self.load_crest_palette).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(crest_actions, text="Save…", command=self.save_crest_palette).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(crest_actions, text="Extract palette from screenshot…", command=self.extract_crest_palette_from_screenshot).pack(side=tk.LEFT, padx=(8, 0))

        # Crest image actions (tidy row)
        crest_io = ttk.Frame(crestf)
        crest_io.grid(row=2, column=0, columnspan=5, sticky="ew", pady=(6, 0))
        ttk.Button(crest_io, text="Export crest PNG…", command=self.export_current_crest_png).pack(side=tk.LEFT)
        ttk.Button(crest_io, text="Import crest PNG…", command=self.import_current_crest_png).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(crest_io, text="Import AI crest…", command=self.import_ai_crest_image).pack(side=tk.LEFT, padx=(8, 0))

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

        ttk.Button(crestf, text="Save…", command=self.save_crest_palette).grid(row=2, column=4, sticky="e", padx=(8, 0), pady=(6, 0))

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

        ttk.Label(tiles, text="Tile W").grid(row=1, column=0, sticky="w")
        ttk.Entry(tiles, textvariable=self.map_tile_w, width=6).grid(row=1, column=1, sticky="w", padx=(6, 12))
        ttk.Label(tiles, text="Tile H").grid(row=1, column=2, sticky="w")
        ttk.Entry(tiles, textvariable=self.map_tile_h, width=6).grid(row=1, column=3, sticky="w", padx=(6, 0))

        ttk.Label(tiles, text="Record stride").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(tiles, textvariable=self.map_record_stride, width=8).grid(row=2, column=1, sticky="w", padx=(6, 12), pady=(6, 0))
        ttk.Label(tiles, text="Record header").grid(row=2, column=2, sticky="w", pady=(6, 0))
        ttk.Entry(tiles, textvariable=self.map_record_header, width=8).grid(row=2, column=3, sticky="w", padx=(6, 0), pady=(6, 0))


        ttk.Label(tiles, text="Tile index").grid(row=3, column=0, sticky="w", pady=(6, 0))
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
        Advanced → Player Regeneration

        Milestone 2: hook the tab into the existing DB load model and provide a DB-wide
        player browser using the already-loaded PLAYER1/PLAYER2 buffers (staging).
        No regeneration logic yet; this is UI + data plumbing only.
        """
        f = getattr(self, "tab_regen", None)
        if f is None:
            return

        # Layout: left = controls/status, right = browser + preview placeholder
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=3)

        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        right = ttk.Frame(f)
        right.grid(row=0, column=1, sticky="nsew")

        # --- Header / status ---
        hdr = ttk.LabelFrame(left, text="End of Season Regeneration", padding=10)
        hdr.pack(fill="x", pady=(0, 8))

        msg = (
            "Ages all players (+1 year) and regenerates retirees to keep long-term saves fresh.\n"
            "This tab is wired to the DB buffers (PLAYER1/PLAYER2) and supports preview + staging.\n"
            "Milestone 2: DB-wide player browser + applied-state plumbing (no regen yet)."
        )
        ttk.Label(hdr, text=msg, justify="left").pack(anchor="w")

        st = ttk.Frame(hdr)
        st.pack(fill="x", pady=(8, 0))
        ttk.Label(st, text="DB status:").pack(side="left")
        ttk.Label(st, textvariable=self.regen_db_status_var).pack(side="left", padx=(6, 0))

        ttk.Button(hdr, text="Refresh Player Index", command=self._regen_refresh_player_index).pack(anchor="w", pady=(8, 0))

        # --- Config stub (will become live later) ---
        cfg = ttk.LabelFrame(left, text="Config (stub)", padding=10)
        cfg.pack(fill="x", pady=(0, 8))
        ttk.Label(cfg, text="Config controls will appear here (retirement ages, weights, seed, etc.).").pack(anchor="w")

        # --- Actions (still stubbed) ---
        act = ttk.LabelFrame(left, text="Actions", padding=10)
        act.pack(fill="x")

        self.regen_preview_btn = ttk.Button(act, text="Generate Preview", command=self._regen_generate_preview)
        self.regen_preview_btn.pack(side="left")

        self.regen_apply_btn = ttk.Button(act, text="Apply to Staging (next milestone)", command=self._regen_apply_stub, state="disabled")
        self.regen_apply_btn.pack(side="left", padx=(8, 0))

        # --- DB-wide player browser ---
        browser = ttk.LabelFrame(right, text="DB Player Browser", padding=10)
        browser.pack(fill="both", expand=True)

        # Tree + scrollbar
        cols = ("team", "slot", "name", "age", "pos", "apps", "subs", "starts", "goals", "mom")
        self.regen_tree = ttk.Treeview(browser, columns=cols, show="headings", height=18)
        self.regen_tree.heading("team", text="Team")
        self.regen_tree.heading("slot", text="Slot")
        self.regen_tree.heading("name", text="Player")
        self.regen_tree.heading("age", text="Age")
        self.regen_tree.heading("pos", text="Pos")
        self.regen_tree.heading("apps", text="Apps")
        self.regen_tree.heading("subs", text="Sub")
        self.regen_tree.heading("starts", text="Starts")
        self.regen_tree.heading("goals", text="G")
        self.regen_tree.heading("mom", text="MoM")

        self.regen_tree.column("team", width=140, anchor="w")
        self.regen_tree.column("slot", width=50, anchor="center")
        self.regen_tree.column("name", width=200, anchor="w")
        self.regen_tree.column("age", width=45, anchor="center")
        self.regen_tree.column("pos", width=70, anchor="center")
        self.regen_tree.column("apps", width=45, anchor="center")
        self.regen_tree.column("subs", width=45, anchor="center")
        self.regen_tree.column("starts", width=55, anchor="center")
        self.regen_tree.column("goals", width=40, anchor="center")
        self.regen_tree.column("mom", width=45, anchor="center")

        ysb = ttk.Scrollbar(browser, orient="vertical", command=self.regen_tree.yview)
        self.regen_tree.configure(yscrollcommand=ysb.set)

        self.regen_tree.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        browser.grid_rowconfigure(0, weight=1)
        browser.grid_columnconfigure(0, weight=1)

        self.regen_tree.bind("<<TreeviewSelect>>", self._regen_on_tree_select)

        # Details box (raw + key fields)
        details = ttk.LabelFrame(right, text="Selected Record Details", padding=10)
        details.pack(fill="x", pady=(8, 0))

        self.regen_details = tk.Text(details, height=7, wrap="none")
        self.regen_details.pack(fill="x", expand=False)

        # Preview (Milestone 3: retirement + regen preview only; no staging writes yet)
        pv = ttk.LabelFrame(right, text="Preview", padding=10)
        pv.pack(fill="both", expand=False, pady=(8, 0))

        self.regen_preview_summary_var = tk.StringVar(value="No preview generated.")
        ttk.Label(pv, textvariable=self.regen_preview_summary_var, justify="left").pack(anchor="w", pady=(0, 6))

        nb = ttk.Notebook(pv)
        nb.pack(fill="both", expand=True)

        # --- Retirements tab ---
        t_ret = ttk.Frame(nb)
        nb.add(t_ret, text="Retirements")

        ret_cols = ("team", "slot", "name", "age0", "age1", "pos", "apps", "subs", "goals", "mom", "pens", "di", "p", "roll", "result")
        self.regen_ret_tree = ttk.Treeview(t_ret, columns=ret_cols, show="headings", height=8)
        for c, h, w, a in [
            ("team","Team",140,"w"), ("slot","Slot",45,"center"), ("name","Player",200,"w"),
            ("age0","Age",40,"center"), ("age1","New",40,"center"), ("pos","Pos",55,"center"),
            ("apps","Apps",45,"center"), ("subs","Sub",45,"center"), ("goals","G",35,"center"),
            ("mom","MoM",45,"center"), ("pens","Pens",45,"center"), ("di","DI",35,"center"),
            ("p","P",55,"center"), ("roll","Roll",55,"center"), ("result","Result",70,"center")
        ]:
            self.regen_ret_tree.heading(c, text=h)
            self.regen_ret_tree.column(c, width=w, anchor=a)

        rysb = ttk.Scrollbar(t_ret, orient="vertical", command=self.regen_ret_tree.yview)
        self.regen_ret_tree.configure(yscrollcommand=rysb.set)
        self.regen_ret_tree.grid(row=0, column=0, sticky="nsew")
        rysb.grid(row=0, column=1, sticky="ns")
        t_ret.grid_rowconfigure(0, weight=1)
        t_ret.grid_columnconfigure(0, weight=1)

        # --- Regens tab ---
        t_reg = ttk.Frame(nb)
        nb.add(t_reg, text="Regens")

        reg_cols = ("new_team", "new_slot", "new_name", "pos", "tier", "src_team", "src_slot", "src_name")
        self.regen_new_tree = ttk.Treeview(t_reg, columns=reg_cols, show="headings", height=8)
        for c, h, w, a in [
            ("new_team","Assigned Team",160,"w"), ("new_slot","Slot",45,"center"),
            ("new_name","New Player",220,"w"), ("pos","Pos",55,"center"),
            ("tier","Tier",45,"center"), ("src_team","From Team",160,"w"),
            ("src_slot","Slot",45,"center"), ("src_name","Retired Player",220,"w")
        ]:
            self.regen_new_tree.heading(c, text=h)
            self.regen_new_tree.column(c, width=w, anchor=a)

        nysb = ttk.Scrollbar(t_reg, orient="vertical", command=self.regen_new_tree.yview)
        self.regen_new_tree.configure(yscrollcommand=nysb.set)
        self.regen_new_tree.grid(row=0, column=0, sticky="nsew")
        nysb.grid(row=0, column=1, sticky="ns")
        t_reg.grid_rowconfigure(0, weight=1)
        t_reg.grid_columnconfigure(0, weight=1)

        # Initial refresh if DB already loaded
        self._regen_refresh_player_index(auto=True)

    
    def _regen_refresh_player_index(self, auto: bool = False):
        """
        Build a DB-wide index of all player records from the currently loaded DB buffers.
        This reads from staging buffers (db_player1_data/db_player2_data) and does not write.
        """
        try:
            # Ensure UI exists
            tree = getattr(self, "regen_tree", None)
            if tree is None:
                return

            # Clear current view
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
                is_prem = (team_slot < 22)
                data = p1 if is_prem else p2
                team_local = team_slot if is_prem else (team_slot - 22)
                team_off = team_local * SQUAD_BYTES

                team_name = self._label_for_team_slot(team_slot)
                for slot in range(SQUAD_SIZE):
                    rec_off = team_off + slot * REC_SIZE
                    rec = bytes(data[rec_off:rec_off + REC_SIZE])

                    sn = get_ascii(rec, 0x00, 12).strip()
                    fn = get_ascii(rec, 0x0C, 6).strip()
                    name = (fn + " " + sn).strip()

                    pos = rec[0x1C]
                    st = rec[0x1D]
                    is_blank = (fn == "" and sn == "")
                    is_vac = (pos == 0x07) or (st == 0x0C) or is_blank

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

            # Populate tree + index
            for i, r in enumerate(rows):
                self.regen_index.append(r)
                iid = f"r{i}"
                self.regen_tree_map[iid] = i
                self.regen_tree.insert(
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
                "assignment": {
                    "policy": "DIV1_THEN_PREM_THEN_PARENT"
                }
            }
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
        freshness = min(20, freshness_raw)  # keep AQS stable; file can be 0–255

        return {
            "Speed": speed, "Control": control, "Tackling": tackling, "Passing": passing,
            "Heading": heading, "Shooting": shooting, "Marking": marking, "Vision": vision,
            "Experience": experience, "Stamina": stamina, "Fitness": fitness, "Freshness": freshness,
            "Influence": influence, "Attitude": attitude, "Reliability": reliability
        }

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

            cfg = self._regen_get_config()
            r_cfg = cfg["retirement"]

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
            div1_vacs = [r for r in self.regen_index if r.get("is_vacant") and r["team_slot"] >= 22]
            prem_vacs = [r for r in self.regen_index if r.get("is_vacant") and r["team_slot"] < 22]
            # Use stable order by team/slot
            div1_vacs.sort(key=lambda x: (x["team_slot"], x["slot"]))
            prem_vacs.sort(key=lambda x: (x["team_slot"], x["slot"]))

            # --- Clear preview tables ---
            for tree_name in ("regen_ret_tree", "regen_new_tree"):
                tv = getattr(self, tree_name, None)
                if tv is not None:
                    for iid in tv.get_children():
                        tv.delete(iid)

            rng = random.Random()
            # Deterministic preview: prefer configured seed if present; else stable seed derived from buffers length
            seed = None
            if cfg.get("random", {}).get("seed_mode") == "fixed":
                seed = int(cfg.get("random", {}).get("seed", 0))
            else:
                seed = int(len(p1) + 31 * len(p2))
            rng.seed(seed)

            retirees = []
            regens = []

            start_age = int(r_cfg["start_age"])
            forced_age = int(r_cfg["forced_age"])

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
                    retirees.append({
                        "row": r, "rec": rec, "role": role, "tier": tier_for_q(q),
                        "age0": age0, "age1": age1, "apps": apps, "subs": subs,
                        "goals": goals, "mom": mom, "pens": pens, "di": di,
                        "p": p, "roll": roll
                    })

            # --- Build regen assignments ---
            for ret in retirees:
                src = ret["row"]
                src_team = src["team_name"]
                src_slot = src["slot"]
                src_name = src["name"]
                role = ret["role"]
                tier = ret["tier"]

                # choose vacancy by policy: Div1 then Prem then Parent
                if div1_vacs:
                    tgt = div1_vacs.pop(0)
                elif prem_vacs:
                    tgt = prem_vacs.pop(0)
                else:
                    tgt = src  # parent fallback

                new_name = self._regen_generate_name(rng)

                # Build regen record bytes (preview-only)
                src_team_slot = int(src.get("team_slot", -1))
                src_file = int(src.get("file", 0))
                src_rec_off = int(src.get("rec_off", 0))

                dst_team_slot = int(tgt.get("team_slot", -1))
                dst_file = int(tgt.get("file", 0))
                dst_rec_off = int(tgt.get("rec_off", 0))

                # Use the destination vacant record as the vacancy template (so vacating source is game-faithful)
                vacant_bytes = bytes(p1[dst_rec_off:dst_rec_off + REC_SIZE]) if dst_file == 1 else bytes(p2[dst_rec_off:dst_rec_off + REC_SIZE])

                regen_bytes = bytearray(ret["rec"])
                # New name split: last token surname, rest forename
                parts = [p for p in (new_name or "").split(" ") if p]
                sn = parts[-1] if parts else ""
                fn = " ".join(parts[:-1]) if len(parts) > 1 else (parts[0] if parts else "")
                set_ascii(regen_bytes, 0x00, 12, sn)
                set_ascii(regen_bytes, 0x0C, 6, fn)

                # Age = 18
                regen_bytes[0x1E] = int(AGE_BASE - 18) & 0xFF

                # Clear season/disc/suspension counters (minimal safe reset)
                regen_bytes[0x18] = 0  # league apps
                regen_bytes[0x27] = 0  # sub apps
                regen_bytes[0x1A] = 0  # goals
                regen_bytes[0x25] = 0  # MoM
                regen_bytes[0x21] = 0  # packed cards
                regen_bytes[0x2C] = 0  # pens/hat tricks packed area
                regen_bytes[0x3D] = 0  # weeks suspended

                regens.append({
                    "new_team": tgt["team_name"],
                    "new_team_slot": dst_team_slot,
                    "new_slot": tgt["slot"],
                    "dst_file": dst_file,
                    "dst_rec_off": dst_rec_off,

                    "new_name": new_name,
                    "pos": POS_LABELS.get(int(ret["rec"][0x1C]), f"0x{int(ret['rec'][0x1C]):02X}"),
                    "tier": tier,

                    "src_team": src_team,
                    "src_team_slot": src_team_slot,
                    "src_slot": src_slot,
                    "src_file": src_file,
                    "src_rec_off": src_rec_off,
                    "src_name": src_name,

                    "regen_record_bytes": bytes(regen_bytes),
                    "vacant_record_bytes": vacant_bytes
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
                            ret["di"], f"{ret['p']:.2f}", f"{ret['roll']:.2f}", "RETIRE"
                        )
                    )

            for i, rg in enumerate(regens):
                if new_tv is not None:
                    new_tv.insert(
                        "", "end", iid=f"new{i}",
                        values=(rg["new_team"], rg["new_slot"], rg["new_name"], rg["pos"], rg["tier"],
                                rg["src_team"], rg["src_slot"], rg["src_name"])
                    )

            # Summary text
            vac_total = sum(1 for r in self.regen_index if r.get("is_vacant"))
            div1_total = sum(1 for r in self.regen_index if r.get("is_vacant") and r["team_slot"] >= 22)
            prem_total = vac_total - div1_total
            self.regen_preview_summary_var.set(
                f"Preview seed: {seed} | Retirements: {len(retirees)} | Regens: {len(regens)} | "
                f"Vacancies: {vac_total} (Div1 {div1_total}, Prem {prem_total})\n"
                f"Note: This milestone previews retirements + regen assignments only (no staging writes yet)."
            )

            # Store preview in-memory for next milestone (Apply)
            self.regen_preview = {
                "seed": seed,
                "retirees": retirees,
                "regens": regens
            }

            # FIX25: Enable Apply button now that regen_plan exists (Apply writes to staging only).
            try:
                self.regen_apply_btn.config(state='normal')
            except Exception:
                pass
            messagebox.showinfo("Player Regeneration", "Preview generated. Review Retirements/Regens tabs below.")

        except Exception as e:
            messagebox.showerror("Player Regeneration", f"Preview generation failed:\n{e}")
    def _regen_apply_stub(self):
        """
        FIX25: Apply the currently generated regen_plan to staging buffers.
        Semantics:
          - Write regen into destination VACANT slot (new club)
          - Vacate retiree's original slot at parent club
        No disk writes here; Save Commit remains the only writer.
        """
        try:
            plan = getattr(self, "regen_plan", None)
            if not plan or not plan.get("regens"):
                messagebox.showwarning("Player Regeneration", "No preview plan to apply. Generate Preview first.")
                return

            p1 = getattr(self, "db_player1_data", None)
            p2 = getattr(self, "db_player2_data", None)
            if p1 is None or p2 is None:
                messagebox.showwarning("Player Regeneration", "PLAYER1/PLAYER2 buffers are not loaded.")
                return

            applied = 0
            for rg in plan["regens"]:
                # destination write
                dst_file = int(rg.get("dst_file", 0))
                dst_off = int(rg.get("dst_rec_off", 0))
                regen_bytes = rg.get("regen_record_bytes", None)

                # source vacate
                src_file = int(rg.get("src_file", 0))
                src_off = int(rg.get("src_rec_off", 0))
                vac_bytes = rg.get("vacant_record_bytes", None)

                if not regen_bytes or not vac_bytes:
                    continue

                if dst_file == 1:
                    p1[dst_off:dst_off + REC_SIZE] = regen_bytes
                else:
                    p2[dst_off:dst_off + REC_SIZE] = regen_bytes

                if src_file == 1:
                    p1[src_off:src_off + REC_SIZE] = vac_bytes
                else:
                    p2[src_off:src_off + REC_SIZE] = vac_bytes

                applied += 1

            # consume plan and lock Apply
            self.regen_plan = None
            try:
                self.regen_apply_btn.config(state="disabled")
            except Exception:
                pass

            # refresh regen index display
            try:
                self._regen_refresh_player_index()
            except Exception:
                pass

            messagebox.showinfo("Player Regeneration", f"Applied {applied} regen moves to staging. Use Save Commit to write to disk.")
        except Exception as e:
            messagebox.showerror("Player Regeneration", f"Apply failed: {e}")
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
