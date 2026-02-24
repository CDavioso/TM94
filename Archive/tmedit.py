#!/usr/bin/env python3
"""
tmedit.py - Tactical Manager CLI editor (cleaner text UI)

Supports:
- PLAYER1.DAT (Premier League players)  : 22 teams, 20 slots each, first team starts at record index 1
- PLAYER2.DAT (1st Division players)    : 24 teams, 20 slots each, first team starts at record index 0 (Birmingham C)

Requires:
- CLUBS.DAT for team order (Premier League first 22, 1st Division next 24)

Key commands:
  fields
  find <name>
  show <idx>
  showv <idx>
  edit <idx>
  team <club>
  newplayer <club>
  save [path]
"""

import argparse
import os
import re
import shutil
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

REC_SIZE = 0x40
SQUAD_SLOTS = 20
AGE_BASE = 94  # observed: Age = 94 - byte(0x1E)

# ---------- helpers ----------
def clamp(n: int, lo: int, hi: int) -> int:
    return lo if n < lo else hi if n > hi else n

def bytes_to_ascii(b) -> str:
    s = bytes(b).decode("latin-1", errors="ignore")
    return "".join(ch for ch in s if 32 <= ord(ch) <= 126)

def read_ascii_name(b) -> str:
    return bytes_to_ascii(b).rstrip()

def fmt_name(rec) -> str:
    surname = read_ascii_name(rec[0x00:0x0C]).strip()
    firstname = read_ascii_name(rec[0x0C:0x12]).strip()
    if surname and firstname:
        return f"{firstname} {surname}"
    return (firstname or surname or "<NO NAME>").strip()

def get_nibble_hi(x: int) -> int:
    return (x >> 4) & 0x0F

def get_nibble_lo(x: int) -> int:
    return x & 0x0F

def set_nibbles(hi: int, lo: int) -> int:
    return ((hi & 0x0F) << 4) | (lo & 0x0F)

def freshness_decode(v: int) -> int:
    return v // 2

def freshness_encode(display_0_10: int) -> int:
    return clamp(display_0_10, 0, 10) * 2

# ---------- CLUBS.DAT ----------
def load_clubs_dat(path: str) -> List[str]:
    """
    Observed format: 16-byte records.
      - bytes 0..14: name (15 bytes), space padded
      - byte 15: rating/level (ignored)
    """
    with open(path, "rb") as f:
        data = f.read()
    if len(data) % 16 != 0:
        raise ValueError(f"CLUBS.DAT size {len(data)} is not a multiple of 16 bytes.")

    clubs: List[str] = []
    for i in range(len(data) // 16):
        name_bytes = data[i * 16 : i * 16 + 15]
        name = name_bytes.decode("latin-1", errors="ignore").rstrip().strip()
        clubs.append(name)

    if clubs and clubs[0].upper() == "RAYL":
        clubs[0] = "Arsenal"
    return clubs

def build_team_ranges(club_names: List[str], first_team_index: int, count: int) -> Dict[str, Tuple[int, int]]:
    if len(club_names) < count:
        raise ValueError(f"Need {count} club names, only have {len(club_names)}.")
    ranges: Dict[str, Tuple[int, int]] = {}
    for i in range(count):
        a = first_team_index + i * SQUAD_SLOTS
        b = a + (SQUAD_SLOTS - 1)
        ranges[club_names[i].lower()] = (a, b)
    return ranges

# ---------- fields ----------
@dataclass(frozen=True)
class PackedField:
    off: int
    which: str  # "hi" / "lo"
    minv: int = 0
    maxv: int = 10

@dataclass(frozen=True)
class ByteField:
    off: int
    minv: int = 0
    maxv: int = 255

FIELDS_PACKED: Dict[str, PackedField] = {
    "passing": PackedField(0x20, "hi"),
    "shooting": PackedField(0x20, "lo"),
    "stamina": PackedField(0x24, "hi"),
    "heading": PackedField(0x24, "lo"),
    "vision": PackedField(0x26, "hi"),
    "tackling": PackedField(0x26, "lo"),
    "reliability": PackedField(0x28, "hi"),
    "influence": PackedField(0x28, "lo"),
    "attitude": PackedField(0x2B, "hi"),
    "experience": PackedField(0x2B, "lo"),
    "speed": PackedField(0x2D, "hi"),
    "marking": PackedField(0x2D, "lo"),
}

FIELDS_BYTE: Dict[str, ByteField] = {
    "control": ByteField(0x22, 0, 10),
    "fitness": ByteField(0x23, 0, 10),
    "caps": ByteField(0x1F, 0, 255),

    "played": ByteField(0x18, 0, 255),
    "goals": ByteField(0x1A, 0, 255),
    "weeks_suspended": ByteField(0x1B, 0, 255),
    "penalty_points": ByteField(0x36, 0, 255),

    "form_penalty": ByteField(0x35, 0, 255),

    "heavily_marked": ByteField(0x30, 0, 255),
    "prone_injury": ByteField(0x31, 0, 255),
    "wild_tackling": ByteField(0x32, 0, 255),
    "bad_behaviour": ByteField(0x33, 0, 255),
    "wild_tackling_mod": ByteField(0x34, 0, 255),

    "position": ByteField(0x1C, 0, 255),
    "status": ByteField(0x1D, 0, 255),
    "flags": ByteField(0x3B, 0, 255),
    "transfer": ByteField(0x2F, 0, 255),
}

POS_LABELS = {
    0x01: "Goalkeeper",
    0x02: "Defender",
    0x03: "M/D",
    0x04: "Midfielder",
    0x05: "M/A",
    0x06: "Attacker",
    0x07: "Vacant",
}

STATUS_LABELS = {
    0x01: "Goalkeeper",
    0x02: "Defender",
    0x03: "Sweeper",
    0x04: "Midfielder",
    0x05: "Winger",
    0x06: "Attacker",
    0x07: "Unknown",
    0x08: "Substitute",
    0x09: "Reserve",
    0x0B: "Injured",
    0x0C: "Vacant",
}

ATTRIBUTE_INFO = {
    # Technical
    "shooting":   dict(label="Shooting",   desc="Finishing/goal scoring", group="Technical", kind="packed"),
    "passing":    dict(label="Passing",    desc="Quality of passing", group="Technical", kind="packed"),
    "control":    dict(label="Control",    desc="First touch/ball control", group="Technical", kind="byte"),
    "heading":    dict(label="Heading",    desc="Aerial/heading ability", group="Technical", kind="packed"),
    "tackling":   dict(label="Tackling",   desc="Winning the ball", group="Technical", kind="packed"),
    "marking":    dict(label="Marking",    desc="Marking opponents", group="Technical", kind="packed"),

    # Physical
    "speed":      dict(label="Speed",      desc="Pace/acceleration", group="Physical", kind="packed"),
    "stamina":    dict(label="Stamina",    desc="Endurance over a match", group="Physical", kind="packed"),
    "fitness":    dict(label="Fitness",    desc="Current fitness level", group="Physical", kind="byte"),
    "freshness":  dict(label="Freshness",  desc="Sharpness; stored half-scale", group="Physical", kind="freshness"),

    # Mental
    "vision":     dict(label="Vision",     desc="Creativity/awareness", group="Mental", kind="packed"),
    "reliability":dict(label="Reliability",desc="Consistency", group="Mental", kind="packed"),
    "influence":  dict(label="Influence",  desc="Leadership influence", group="Mental", kind="packed"),
    "attitude":   dict(label="Attitude",   desc="Professionalism", group="Mental", kind="packed"),
    "experience": dict(label="Experience", desc="Know-how", group="Mental", kind="packed"),

    # Career
    "age":        dict(label="Age",        desc="Encoded: byte=94-age", group="Career", kind="age"),
    "caps":       dict(label="International caps", desc="National team appearances", group="Career", kind="byte"),
    "played":     dict(label="Played",     desc="Season appearances", group="Career", kind="byte"),
    "goals":      dict(label="Goals",      desc="Season goals", group="Career", kind="byte"),

    # Form / Discipline
    "form_penalty": dict(label="Form penalty", desc="Score modifier without changing attributes", group="Form/Discipline", kind="byte"),
    "penalty_points": dict(label="Penalty points", desc="Discipline points (cards)", group="Form/Discipline", kind="byte"),
    "weeks_suspended": dict(label="Weeks suspended", desc="Suspension duration", group="Form/Discipline", kind="byte"),

    # Traits
    "heavily_marked": dict(label="Heavily marked", desc="Negative trait (raw)", group="Traits", kind="byte"),
    "prone_injury":   dict(label="Prone to injury", desc="Negative trait (raw)", group="Traits", kind="byte"),
    "wild_tackling":  dict(label="Wild tackling", desc="Negative trait (raw)", group="Traits", kind="byte"),
    "bad_behaviour":  dict(label="Bad behaviour", desc="Negative trait (raw)", group="Traits", kind="byte"),
    "wild_tackling_mod": dict(label="Wild tackling mod", desc="Trait modifier byte (raw)", group="Traits", kind="byte"),

    # Team / meta
    "position":   dict(label="Position",   desc="Squad position code", group="Team", kind="byte"),
    "status":     dict(label="Status/Role",desc="Lineup status/role code", group="Team", kind="byte"),
    "flags":      dict(label="Flags",      desc="Captain/pen taker etc. (raw)", group="Team", kind="byte"),
    "transfer":   dict(label="Transfer/Interest", desc="Transfer status / interested club (raw)", group="Team", kind="byte"),
}

GROUP_ORDER = ["Technical", "Physical", "Mental", "Career", "Form/Discipline", "Traits", "Team"]

class TMEditor:
    def __init__(self, path: str):
        self.path = path
        self.data = bytearray()
        self.records: List[memoryview] = []
        self.load(path)

    def load(self, path: str):
        with open(path, "rb") as f:
            self.data = bytearray(f.read())
        if len(self.data) % REC_SIZE != 0:
            raise ValueError(f"File size {len(self.data)} is not a multiple of 0x40 (64).")
        n = len(self.data) // REC_SIZE
        self.records = [memoryview(self.data)[i * REC_SIZE : (i + 1) * REC_SIZE] for i in range(n)]

    def count(self) -> int:
        return len(self.records)

    def name(self, idx: int) -> str:
        return fmt_name(self.records[idx])

    def find(self, term: str, limit: int = 20) -> List[int]:
        term_l = term.lower()
        hits: List[int] = []
        for i in range(self.count()):
            if term_l in self.name(i).lower():
                hits.append(i)
                if len(hits) >= limit:
                    break
        return hits

    def get_age(self, idx: int) -> int:
        return AGE_BASE - int(self.records[idx][0x1E])

    def set_age(self, idx: int, age: int):
        self.records[idx][0x1E] = (AGE_BASE - clamp(age, 15, 60)) & 0xFF

    def get_freshness(self, idx: int) -> int:
        return freshness_decode(int(self.records[idx][0x2A]))

    def set_freshness(self, idx: int, v_0_10: int):
        self.records[idx][0x2A] = freshness_encode(v_0_10) & 0xFF

    def get_byte(self, idx: int, off: int) -> int:
        return int(self.records[idx][off])

    def set_byte(self, idx: int, off: int, v: int):
        self.records[idx][off] = v & 0xFF

    def get_packed(self, idx: int, field: PackedField) -> int:
        b = int(self.records[idx][field.off])
        return get_nibble_hi(b) if field.which == "hi" else get_nibble_lo(b)

    def set_packed(self, idx: int, field: PackedField, value: int):
        value = clamp(value, field.minv, field.maxv)
        b = int(self.records[idx][field.off])
        hi = get_nibble_hi(b)
        lo = get_nibble_lo(b)
        if field.which == "hi":
            hi = value
        else:
            lo = value
        self.records[idx][field.off] = set_nibbles(hi, lo)

    def clone(self, src: int, dst: int):
        self.records[dst][:] = self.records[src].tobytes()

    def set_name(self, idx: int, first: str, last: str):
        def pack(s: str, n: int) -> bytes:
            s = (s or "").upper()
            s = "".join(ch for ch in s if 32 <= ord(ch) <= 126)
            b = s.encode("latin-1", errors="ignore")[:n]
            return b.ljust(n, b"\x20")
        self.records[idx][0x00:0x0C] = pack(last, 0x0C)
        self.records[idx][0x0C:0x12] = pack(first, 0x06)

    def is_vacant(self, idx: int) -> bool:
        sur = bytes(self.records[idx][0x00:0x0C]).decode("latin-1", errors="ignore").strip().upper()
        return sur.startswith("VACANT")

    def get_field_value(self, idx: int, field_name: str) -> int:
        field_name = field_name.lower()
        kind = ATTRIBUTE_INFO[field_name]["kind"]
        if kind == "age":
            return self.get_age(idx)
        if kind == "freshness":
            return self.get_freshness(idx)
        if kind == "packed":
            return self.get_packed(idx, FIELDS_PACKED[field_name])
        return self.get_byte(idx, FIELDS_BYTE[field_name].off)

    def set_field_value(self, idx: int, field_name: str, value: int):
        field_name = field_name.lower()
        kind = ATTRIBUTE_INFO[field_name]["kind"]
        if kind == "age":
            self.set_age(idx, value)
            return
        if kind == "freshness":
            self.set_freshness(idx, value)
            return
        if kind == "packed":
            self.set_packed(idx, FIELDS_PACKED[field_name], value)
            return
        bf = FIELDS_BYTE[field_name]
        self.set_byte(idx, bf.off, clamp(value, bf.minv, bf.maxv))

    def show(self, idx: int, verbose: bool = False) -> str:
        r = self.records[idx]
        pos = int(r[0x1C])
        st = int(r[0x1D])
        lines = [f"[{idx}] {self.name(idx)}"]
        lines.append(
            f"  Age: {self.get_age(idx)}   Caps: {int(r[0x1F])}   "
            f"Position: {POS_LABELS.get(pos, f'0x{pos:02X}')}   "
            f"Status: {STATUS_LABELS.get(st, f'0x{st:02X}')}"
        )
        if not verbose:
            lines.append(
                f"  Played: {int(r[0x18])}  Goals: {int(r[0x1A])}  "
                f"Fitness: {int(r[0x23])}  Freshness: {self.get_freshness(idx)}  "
                f"Form penalty: {int(r[0x35])}"
            )
            lines.append(
                f"  pass={self.get_packed(idx, FIELDS_PACKED['passing'])} "
                f"shoot={self.get_packed(idx, FIELDS_PACKED['shooting'])} "
                f"spd={self.get_packed(idx, FIELDS_PACKED['speed'])} "
                f"mark={self.get_packed(idx, FIELDS_PACKED['marking'])}"
            )
            return "\n".join(lines)

        for grp in GROUP_ORDER:
            items = [k for k, v in ATTRIBUTE_INFO.items() if v["group"] == grp]
            if not items:
                continue
            lines.append(f"\n== {grp} ==")
            for key in items:
                info = ATTRIBUTE_INFO[key]
                val = self.get_field_value(idx, key)
                lines.append(f"  {info['label']:<18} {val:<4}  {info['desc']}")
        return "\n".join(lines)

    def save(self, out_path: Optional[str] = None, make_backup: bool = True):
        out_path = out_path or self.path
        if make_backup and os.path.abspath(out_path) == os.path.abspath(self.path):
            bak = self.path + ".bak"
            if not os.path.exists(bak):
                shutil.copy2(self.path, bak)
        with open(out_path, "wb") as f:
            f.write(self.data)

def prompt_int(prompt: str, default: Optional[int] = None, allow_blank: bool = True) -> Optional[int]:
    while True:
        s = input(prompt).strip()
        if not s and allow_blank:
            return default
        try:
            return int(s, 0)
        except ValueError:
            print("Please enter a number (decimal or 0x..).")

def choose_from_map(title: str, mapping: Dict[int, str], default: Optional[int] = None) -> int:
    print(title)
    for k in sorted(mapping.keys()):
        print(f"  {k:02d}) {mapping[k]}")
    v = prompt_int(f"Select [{default if default is not None else ''}]: ", default=default, allow_blank=True)
    return int(v if v is not None else (default if default is not None else 0))

def print_compact_team(ed: TMEditor, a: int, b: int):
    for i in range(a, b + 1):
        nm = ed.name(i)
        tag = " (VACANT)" if ed.is_vacant(i) else ""
        print(f"[{i}] {nm}{tag}")

HELP = """Commands:
  help
  fields
  count
  list [n]
  find <text>
  show <idx>
  showv <idx>
  set <idx> <field> <value>
  edit <idx>
  clone <src_idx> <dst_idx>
  setname <idx> <first> <last>
  clubs
  team <name>
  newplayer <team>
  save [path]
  quit
"""

def list_fields():
    for grp in GROUP_ORDER:
        items = [k for k, v in ATTRIBUTE_INFO.items() if v["group"] == grp]
        if not items:
            continue
        print(f"\n== {grp} ==")
        for key in items:
            info = ATTRIBUTE_INFO[key]
            print(f"  {key:<18} {info['label']:<22}  {info['desc']}")
    print("")

def edit_player(ed: TMEditor, idx: int):
    print(ed.show(idx, verbose=True))

    menu_fields: List[str] = []
    for grp in GROUP_ORDER:
        for key, info in ATTRIBUTE_INFO.items():
            if info["group"] == grp:
                menu_fields.append(key)

    numbered = list(enumerate(menu_fields, start=1))
    while True:
        print("\nSelect a field number to edit (Enter to exit):")
        for n, key in numbered:
            info = ATTRIBUTE_INFO[key]
            val = ed.get_field_value(idx, key)
            print(f"  {n:2d}) {info['label']:<18} {val:<4}  ({key})")
        s = input("> ").strip()
        if not s:
            return
        try:
            sel = int(s)
        except ValueError:
            print("Enter a number from the list.")
            continue
        if sel < 1 or sel > len(menu_fields):
            print("Out of range.")
            continue

        field = menu_fields[sel - 1]
        info = ATTRIBUTE_INFO[field]
        cur = ed.get_field_value(idx, field)

        print(f"\nEditing {info['label']} ({field})")
        print(f"  {info['desc']}")
        print(f"  Current: {cur}")

        if field == "position":
            newv = choose_from_map("Position:", POS_LABELS, default=cur)
            ed.set_field_value(idx, field, newv)
        elif field == "status":
            newv = choose_from_map("Status/Role:", STATUS_LABELS, default=cur)
            ed.set_field_value(idx, field, newv)
        else:
            if info["kind"] in ("packed", "freshness") or field in ("control", "fitness"):
                lo, hi = 0, 10
            elif field == "age":
                lo, hi = 15, 60
            else:
                lo, hi = 0, 255
            newv = prompt_int(f"New value [{lo}-{hi}] (blank cancels): ", default=None, allow_blank=True)
            if newv is None:
                print("Cancelled.")
                continue
            ed.set_field_value(idx, field, clamp(int(newv), lo, hi))

        print("Updated:")
        print(ed.show(idx, verbose=True))

def main():
    ap = argparse.ArgumentParser(description="Tactical Manager CLI editor (cleaner text UI).")
    ap.add_argument("file", help="PLAYER1.DAT or PLAYER2.DAT (0x40-record file)")
    ap.add_argument("--clubs", default="CLUBS.DAT", help="Path to CLUBS.DAT (default: CLUBS.DAT)")
    ap.add_argument("--league", choices=["pl", "div1"], default="pl",
                    help="pl=Premier League (first 22 clubs), div1=1st Division (next 24 clubs)")
    ap.add_argument("--first-team-offset", help="Override: file offset where first team block starts (hex OK)")
    ap.add_argument("--first-team-index", type=int, help="Override: record index where first team block starts")
    args = ap.parse_args()

    ed = TMEditor(args.file)
    clubs_all = load_clubs_dat(args.clubs)

    if args.league == "pl":
        club_subset = clubs_all[:22]
        first_team_index = 1
    else:
        club_subset = clubs_all[22:22+24]
        first_team_index = 0  # confirmed by you: Birmingham C at offset 0x0 in PLAYER2.DAT

    if args.first_team_index is not None:
        first_team_index = args.first_team_index
    elif args.first_team_offset is not None:
        first_team_index = int(args.first_team_offset, 0) // REC_SIZE

    TEAM_RANGES = build_team_ranges(club_subset, first_team_index, len(club_subset))

    print(f"Loaded {ed.count()} records from {args.file}")
    print(f"Loaded {len(club_subset)} clubs for league '{args.league}'. Type 'clubs' to list.")
    print("Type 'help' for commands.")

    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue

        parts = re.split(r"\s+", line)
        cmd = parts[0].lower()

        try:
            if cmd in ("help", "?"):
                print(HELP)
            elif cmd == "fields":
                list_fields()
            elif cmd == "count":
                print(ed.count())
            elif cmd == "list":
                n = int(parts[1]) if len(parts) > 1 else 20
                n = clamp(n, 1, 200)
                for i in range(min(n, ed.count())):
                    print(f"[{i}] {ed.name(i)}")
            elif cmd == "clubs":
                for nm in club_subset:
                    print(nm)
            elif cmd == "find":
                if len(parts) < 2:
                    print("Usage: find <text>")
                    continue
                term = " ".join(parts[1:])
                hits = ed.find(term)
                for i in hits:
                    print(f"[{i}] {ed.name(i)}")
                if not hits:
                    print("(no matches)")
            elif cmd == "show":
                idx = int(parts[1])
                print(ed.show(idx, verbose=False))
            elif cmd == "showv":
                idx = int(parts[1])
                print(ed.show(idx, verbose=True))
            elif cmd == "set":
                if len(parts) < 4:
                    print("Usage: set <idx> <field> <value>")
                    continue
                idx = int(parts[1])
                field = parts[2].lower()
                value = int(parts[3], 0)
                if field not in ATTRIBUTE_INFO:
                    print("Unknown field. Use 'fields' to list.")
                    continue
                ed.set_field_value(idx, field, value)
                print("OK")
            elif cmd == "edit":
                idx = int(parts[1])
                edit_player(ed, idx)
            elif cmd == "clone":
                src = int(parts[1]); dst = int(parts[2])
                ed.clone(src, dst)
                print("OK")
            elif cmd == "setname":
                idx = int(parts[1])
                first = parts[2]
                last = " ".join(parts[3:])
                ed.set_name(idx, first, last)
                print("OK")
            elif cmd == "team":
                if len(parts) < 2:
                    print("Usage: team <name> (try 'clubs')")
                    continue
                t = " ".join(parts[1:]).lower()
                if t not in TEAM_RANGES:
                    print("Unknown team. Try 'clubs' to list.")
                    continue
                a, b = TEAM_RANGES[t]
                print_compact_team(ed, a, b)
                print(f"(team '{t}' slots: {a}..{b})")
            elif cmd == "newplayer":
                if len(parts) < 2:
                    print("Usage: newplayer <team>")
                    continue
                t = " ".join(parts[1:]).lower()
                if t not in TEAM_RANGES:
                    print("Unknown team. Try 'clubs' to list.")
                    continue
                a, b = TEAM_RANGES[t]

                dst = None
                for i in range(a, b + 1):
                    if ed.is_vacant(i):
                        dst = i
                        break

                if dst is None:
                    print("No VACANT slots. Choose a player index to overwrite:")
                    print_compact_team(ed, a, b)
                    dst = int(input("overwrite index> ").strip())

                print(f"Using slot [{dst}] in team '{t}'.")

                tpl = input("Template player index to clone (press Enter to skip)> ").strip()
                if tpl:
                    ed.clone(int(tpl), dst)

                first = input("First name> ").strip()
                last = input("Last name> ").strip()
                ed.set_name(dst, first, last)

                pos = choose_from_map("Position:", POS_LABELS, default=0x02)
                age = prompt_int("Age (e.g. 21)> ", default=21, allow_blank=True)
                caps = prompt_int("Caps (e.g. 0)> ", default=0, allow_blank=True)

                ed.set_field_value(dst, "position", pos)
                if age is not None:
                    ed.set_field_value(dst, "age", age)
                if caps is not None:
                    ed.set_field_value(dst, "caps", caps)

                st_default = pos if pos in STATUS_LABELS else 0x09
                st = choose_from_map("Status/Role:", STATUS_LABELS, default=st_default)
                ed.set_field_value(dst, "status", st)

                print("Created/updated player:")
                print(ed.show(dst, verbose=True))
                print("Run 'save' to write changes to disk.")
            elif cmd == "save":
                out_path = parts[1] if len(parts) > 1 else None
                ed.save(out_path)
                print(f"Saved{' to ' + out_path if out_path else ''} (backup .bak created if saving in-place).")
            elif cmd in ("quit", "exit"):
                break
            else:
                print("Unknown command. Type 'help'.")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    main()
