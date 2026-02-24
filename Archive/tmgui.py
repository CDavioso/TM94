import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import json

REC_SIZE = 0x40
SQUAD_SIZE = 20
SQUAD_BYTES = REC_SIZE * SQUAD_SIZE  # 0x500
AGE_BASE = 94

CLUBS_REC_SIZE = 16  # CLUBS.DAT: 15-byte name + 1-byte reputation (observed)

# ---------- Binary helpers ----------
def u16le(b: bytes) -> int:
    return b[0] | (b[1] << 8)

def set_u16le(buf: bytearray, off: int, val: int):
    val = max(0, min(65535, int(val)))
    buf[off] = val & 0xFF
    buf[off + 1] = (val >> 8) & 0xFF

def get_ascii(buf: bytes, off: int, ln: int) -> str:
    return buf[off:off + ln].decode("ascii", errors="ignore").rstrip(" ")

def set_ascii(buf: bytearray, off: int, ln: int, s: str):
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

def set_packed_pair(buf: bytearray, off: int, a: int, b: int):
    buf[off] = pack_nibs(a, b)

# ---------- Labels ----------
POS_LABELS = {
    0x01: "GK", 0x02: "DEF", 0x03: "M/D", 0x04: "MID", 0x05: "M/A", 0x06: "ATT", 0x07: "Vacant"
}
STATUS_LABELS = {
    0x01: "Role 1", 0x02: "Role 2", 0x03: "Sweeper", 0x04: "Role 4", 0x05: "Role 5", 0x06: "Role 6",
    0x07: "Unknown (avoid)",
    0x08: "Sub", 0x09: "Reserve", 0x0B: "Injured", 0x0C: "Vacant",
    # OFF is match-only (sent off) and should not be set via editor.
}
def inv_map(d): return {v: k for k, v in d.items()}
INV_POS = inv_map(POS_LABELS)
INV_STATUS = inv_map(STATUS_LABELS)

# ---------- CLUBS.DAT parsing ----------
def load_clubs_dat(path: Path):
    """
    Observed format: 16-byte records: 15 ASCII name (space padded) + 1 byte (reputation/level/unknown).
    Note: CLUBS.DAT may contain duplicates (same club name multiple times). We de-duplicate by name, keeping first seen.
    """
    if not path.exists():
        return []
    raw = path.read_bytes()
    if len(raw) % CLUBS_REC_SIZE != 0:
        # still try best-effort chunking
        pass
    clubs = []
    seen = set()
    for i in range(0, len(raw) - (len(raw) % CLUBS_REC_SIZE), CLUBS_REC_SIZE):
        rec = raw[i:i + CLUBS_REC_SIZE]
        name = rec[:15].decode("ascii", errors="ignore").rstrip(" ")
        if not name or name.strip(".") == "":
            continue
        if name in seen:
            continue
        seen.add(name)
        rep = rec[15]
        clubs.append((name, rep, i // CLUBS_REC_SIZE))
    return clubs

# ---------- GUI ----------
class TMGui:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Tactical Manager Player Editor (GUI)")

        self.player_path: Path | None = None
        self.data: bytearray | None = None

        # clubs list + mapping to squad start offsets in current PLAYER file
        self.clubs_dat_path = Path("/mnt/data/CLUBS.DAT") if Path("/mnt/data/CLUBS.DAT").exists() else Path("CLUBS.DAT")
        self.clubs = load_clubs_dat(self.clubs_dat_path)  # list of (name, rep_byte, idx_in_clubsdat)
        self.club_names = [c[0] for c in self.clubs]

        self.club_to_offset: dict[str, int] = {}  # loaded/saved per PLAYER file
        self.current_club: str | None = None
        self.current_player_rec_index: int | None = None

        self._build_ui()

    # ---------- UI build ----------
    def _build_ui(self):
        menubar = tk.Menu(self.root)
        filem = tk.Menu(menubar, tearoff=0)
        filem.add_command(label="Open PLAYER*.DAT...", command=self.open_player_file)
        filem.add_command(label="Save", command=self.save_player_file, state="disabled")
        filem.add_command(label="Save As...", command=self.save_as, state="disabled")
        filem.add_separator()
        filem.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=filem)
        self.file_menu = filem
        self.root.config(menu=menubar)

        outer = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        outer.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(outer, padding=8)
        outer.add(left, weight=1)

        # Club selector
        club_frame = ttk.LabelFrame(left, text="Team", padding=8)
        club_frame.pack(fill=tk.X)

        self.club_combo = ttk.Combobox(club_frame, state="readonly", values=self._club_combo_values())
        self.club_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.club_combo.bind("<<ComboboxSelected>>", lambda e: self.on_select_club())

        ttk.Button(club_frame, text="Map…", command=self.map_selected_club).pack(side=tk.LEFT, padx=(8, 0))

        # Player list
        list_frame = ttk.LabelFrame(left, text="Players (20-man squad)", padding=8)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=(8, 0))

        self.player_list = tk.Listbox(list_frame, height=22)
        self.player_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.player_list.bind("<<ListboxSelect>>", lambda e: self.on_select_player())

        sb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.player_list.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.player_list.config(yscrollcommand=sb.set)

        # Right side tabs
        right = ttk.Frame(outer, padding=8)
        outer.add(right, weight=3)

        self.form = ttk.Notebook(right)
        self.form.pack(fill=tk.BOTH, expand=True)

        self.tab_basic = ttk.Frame(self.form, padding=10)
        self.tab_stats = ttk.Frame(self.form, padding=10)
        self.tab_season = ttk.Frame(self.form, padding=10)
        self.tab_discipline = ttk.Frame(self.form, padding=10)
        self.tab_meta = ttk.Frame(self.form, padding=10)

        self.form.add(self.tab_basic, text="Basic")
        self.form.add(self.tab_stats, text="Attributes")
        self.form.add(self.tab_season, text="Season")
        self.form.add(self.tab_discipline, text="Discipline")
        self.form.add(self.tab_meta, text="Meta / Internals")

        self._build_basic_tab()
        self._build_stats_tab()
        self._build_season_tab()
        self._build_discipline_tab()
        self._build_meta_tab()

        # Bottom buttons
        btns = ttk.Frame(right)
        btns.pack(fill=tk.X, pady=(8, 0))
        self.apply_btn = ttk.Button(btns, text="Apply Changes to Player", command=self.apply_changes, state="disabled")
        self.apply_btn.pack(side=tk.LEFT)
        self.revert_btn = ttk.Button(btns, text="Revert Player", command=self.reload_current_player, state="disabled")
        self.revert_btn.pack(side=tk.LEFT, padx=(8, 0))

        self.status_var = tk.StringVar(value="Open a PLAYER*.DAT file to begin.")
        ttk.Label(self.root, textvariable=self.status_var, anchor="w").pack(fill=tk.X)

    def _club_combo_values(self):
        # show rep byte for debugging; can be hidden later
        if not self.clubs:
            return []
        return [f"{name}  (repbyte {rep})" for (name, rep, _) in self.clubs]

    def _row(self, parent, r, label, widget):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=2, padx=(0, 8))
        widget.grid(row=r, column=1, sticky="ew", pady=2)
        parent.grid_columnconfigure(1, weight=1)

    # ---------- Tabs ----------
    def _build_basic_tab(self):
        f = self.tab_basic
        self.v_first = tk.StringVar()
        self.v_surname = tk.StringVar()
        self.v_wages = tk.StringVar()
        self.v_value = tk.StringVar()
        self.v_age = tk.StringVar()
        self.v_caps = tk.StringVar()
        self.v_fresh = tk.StringVar()
        self.v_pos = tk.StringVar()
        self.v_status = tk.StringVar()

        r = 0
        self._row(f, r, "First name", ttk.Entry(f, textvariable=self.v_first)); r += 1
        self._row(f, r, "Surname", ttk.Entry(f, textvariable=self.v_surname)); r += 1
        self._row(f, r, "Wages (u16)", ttk.Entry(f, textvariable=self.v_wages)); r += 1
        self._row(f, r, "Value (u16)", ttk.Entry(f, textvariable=self.v_value)); r += 1
        pos_combo = ttk.Combobox(f, textvariable=self.v_pos, state="readonly", values=list(POS_LABELS.values()))
        self._row(f, r, "Position (0x1C)", pos_combo); r += 1
        status_combo = ttk.Combobox(f, textvariable=self.v_status, state="readonly", values=list(STATUS_LABELS.values()))
        self._row(f, r, "Role/Status (0x1D)", status_combo); r += 1
        self._row(f, r, "Age (decoded)", ttk.Entry(f, textvariable=self.v_age)); r += 1
        self._row(f, r, "International caps", ttk.Entry(f, textvariable=self.v_caps)); r += 1
        self._row(f, r, "Freshness (UI units)", ttk.Entry(f, textvariable=self.v_fresh)); r += 1
        ttk.Label(f, text="Freshness stored doubled at 0x2A; UI ≈ value/2").grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 0))

    def _build_stats_tab(self):
        f = self.tab_stats
        self.stats_vars = {
            "Passing": tk.StringVar(), "Shooting": tk.StringVar(),
            "Control": tk.StringVar(),
            "Fitness": tk.StringVar(),
            "Stamina": tk.StringVar(), "Heading": tk.StringVar(),
            "Vision": tk.StringVar(), "Tackling": tk.StringVar(),
            "Reliability": tk.StringVar(), "Influence": tk.StringVar(),
            "Attitude": tk.StringVar(), "Experience": tk.StringVar(),
            "Speed": tk.StringVar(), "Marking": tk.StringVar(),
        }
        layout = [
            ("Passing", "Shooting"),
            ("Control", None),
            ("Fitness", None),
            ("Stamina", "Heading"),
            ("Vision", "Tackling"),
            ("Reliability", "Influence"),
            ("Attitude", "Experience"),
            ("Speed", "Marking"),
        ]
        r = 0
        for a, b in layout:
            if b is None:
                self._row(f, r, a, ttk.Entry(f, textvariable=self.stats_vars[a])); r += 1
            else:
                rowf = ttk.Frame(f)
                ea = ttk.Entry(rowf, textvariable=self.stats_vars[a], width=6)
                eb = ttk.Entry(rowf, textvariable=self.stats_vars[b], width=6)
                ttk.Label(rowf, text=a).pack(side=tk.LEFT)
                ea.pack(side=tk.LEFT, padx=(6, 12))
                ttk.Label(rowf, text=b).pack(side=tk.LEFT)
                eb.pack(side=tk.LEFT, padx=(6, 0))
                self._row(f, r, f"{a} / {b}", rowf); r += 1

    def _build_season_tab(self):
        f = self.tab_season
        self.v_apps = tk.StringVar()
        self.v_goals = tk.StringVar()
        self.v_cup_goals = tk.StringVar()
        self.v_mom = tk.StringVar()
        self.v_sub_apps = tk.StringVar()
        r = 0
        self._row(f, r, "League apps (0x18)", ttk.Entry(f, textvariable=self.v_apps)); r += 1
        self._row(f, r, "League goals (0x1A)", ttk.Entry(f, textvariable=self.v_goals)); r += 1
        self._row(f, r, "Cup goals (0x1B)", ttk.Entry(f, textvariable=self.v_cup_goals)); r += 1
        self._row(f, r, "MoM (0x25)", ttk.Entry(f, textvariable=self.v_mom)); r += 1
        self._row(f, r, "Sub apps (0x27)", ttk.Entry(f, textvariable=self.v_sub_apps)); r += 1

    def _build_discipline_tab(self):
        f = self.tab_discipline
        self.v_red = tk.StringVar()
        self.v_yellow = tk.StringVar()
        self.v_hattricks = tk.StringVar()
        self.v_pens = tk.StringVar()
        self.v_pen_points = tk.StringVar()
        self.v_weeks_susp = tk.StringVar()
        r = 0
        self._row(f, r, "Red cards (0x21 hi)", ttk.Entry(f, textvariable=self.v_red)); r += 1
        self._row(f, r, "Yellow cards (0x21 lo)", ttk.Entry(f, textvariable=self.v_yellow)); r += 1
        self._row(f, r, "Hat tricks (0x2C hi)", ttk.Entry(f, textvariable=self.v_hattricks)); r += 1
        self._row(f, r, "Penalties scored (0x2C lo)", ttk.Entry(f, textvariable=self.v_pens)); r += 1
        self._row(f, r, "Penalty points (0x36)", ttk.Entry(f, textvariable=self.v_pen_points)); r += 1
        self._row(f, r, "Weeks suspended (0x3D)", ttk.Entry(f, textvariable=self.v_weeks_susp)); r += 1
        ttk.Label(f, text="Note: “OFF” is match-only (sent off). Do not force it in saved roster data.").grid(row=r, column=0, columnspan=2, sticky="w", pady=(10, 0))

    def _build_meta_tab(self):
        f = self.tab_meta
        self.v_global_id = tk.StringVar()
        self.v_transfer = tk.StringVar()
        self.v_negmod = tk.StringVar()
        self.v_flags = tk.StringVar()
        self.v_x16 = tk.StringVar()
        self.v_x19 = tk.StringVar()
        self.v_x29 = tk.StringVar()
        self.v_x3c = tk.StringVar()

        r = 0
        self._row(f, r, "Global player ID (0x17)", ttk.Entry(f, textvariable=self.v_global_id, state="readonly")); r += 1
        self._row(f, r, "Transfer flag (0x2F)", ttk.Entry(f, textvariable=self.v_transfer)); r += 1
        self._row(f, r, "Negative score mod (0x35)", ttk.Entry(f, textvariable=self.v_negmod)); r += 1
        self._row(f, r, "Player flags (0x3B) hex", ttk.Entry(f, textvariable=self.v_flags)); r += 1

        ttk.Separator(f, orient=tk.HORIZONTAL).grid(row=r, column=0, columnspan=2, sticky="ew", pady=10); r += 1
        ttk.Label(f, text="Engine internals (read-only)").grid(row=r, column=0, columnspan=2, sticky="w"); r += 1

        self._row(f, r, "0x16", ttk.Entry(f, textvariable=self.v_x16, state="readonly")); r += 1
        self._row(f, r, "0x19", ttk.Entry(f, textvariable=self.v_x19, state="readonly")); r += 1
        self._row(f, r, "0x29", ttk.Entry(f, textvariable=self.v_x29, state="readonly")); r += 1
        self._row(f, r, "0x3C", ttk.Entry(f, textvariable=self.v_x3c, state="readonly")); r += 1

    # ---------- Player file + mapping ----------
    def mapping_path_for_player(self, player_path: Path) -> Path:
        return player_path.with_suffix(player_path.suffix + ".clubmap.json")

    def open_player_file(self):
        p = filedialog.askopenfilename(
            title="Open PLAYER*.DAT",
            filetypes=[("DAT files", "*.DAT"), ("All files", "*.*")]
        )
        if not p:
            return
        try:
            raw = Path(p).read_bytes()
        except Exception as e:
            messagebox.showerror("Open failed", str(e))
            return
        if len(raw) % REC_SIZE != 0:
            messagebox.showerror("Invalid file", f"File size {len(raw)} is not a multiple of {REC_SIZE}.")
            return
        self.player_path = Path(p)
        self.data = bytearray(raw)

        recs = len(self.data) // REC_SIZE
        squads = len(self.data) // SQUAD_BYTES
        league_name = "Unknown"

        # Load existing club->offset map if present (user overrides)
        mp = self.mapping_path_for_player(self.player_path)
        loaded_map = {}
        if mp.exists():
            try:
                loaded_map = {k: int(v) for k, v in json.loads(mp.read_text()).items()}
            except Exception:
                loaded_map = {}

        # Determine playable club list + default squad mapping
        default_map = {}
        if squads == (PL_LAST_IDX - PL_FIRST_IDX + 1):
            league_name = "Premier League"
            self.clubs = [c for c in self.clubs_full if PL_FIRST_IDX <= c[2] <= PL_LAST_IDX]
            default_map = {c[0]: (i * SQUAD_BYTES) for i, c in enumerate(self.clubs)}
        elif squads == (DIV1_LAST_IDX - DIV1_FIRST_IDX + 1):
            league_name = "1st Division"
            self.clubs = [c for c in self.clubs_full if DIV1_FIRST_IDX <= c[2] <= DIV1_LAST_IDX]
            default_map = {c[0]: (i * SQUAD_BYTES) for i, c in enumerate(self.clubs)}
        else:
            # Unknown/combined file — keep dropdown empty (no non-playable clubs)
            self.clubs = []
            default_map = {}

        # Merge: defaults first, then loaded overrides
        self.club_to_offset = dict(default_map)
        self.club_to_offset.update(loaded_map)

        # Persist merged mapping for known leagues so “not mapped” never appears
        if default_map:
            try:
                mp.write_text(json.dumps(self.club_to_offset, indent=2))
            except Exception:
                pass

        # Refresh dropdown
        self.club_combo["values"] = self._club_combo_values()
        if self.clubs:
            self.club_combo.current(0)
        else:
            self.club_combo.set("")
            self.player_list.delete(0, tk.END)

        self.status_var.set(
            f"Loaded {self.player_path.name} — {recs} players ({squads} squads). Detected: {league_name}. Select a team by name."
        )
        self.file_menu.entryconfig("Save", state="normal")
        self.file_menu.entryconfig("Save As...", state="normal")

        self.player_list.delete(0, tk.END)
        self.apply_btn.config(state="disabled")
        self.revert_btn.config(state="disabled")

        # Auto-load first club (if known league)
        self.on_select_club()

    def save_player_file(self):
        if not self.player_path or self.data is None:
            return
        try:
            self.player_path.write_bytes(bytes(self.data))
            # save mapping alongside
            mp = self.mapping_path_for_player(self.player_path)
            mp.write_text(json.dumps(self.club_to_offset, indent=2))
            self.status_var.set(f"Saved {self.player_path.name} (and {mp.name})")
        except Exception as e:
            messagebox.showerror("Save failed", str(e))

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
        try:
            Path(p).write_bytes(bytes(self.data))
            self.status_var.set(f"Saved as {Path(p).name}")
        except Exception as e:
            messagebox.showerror("Save As failed", str(e))

    # ---------- Club selection + mapping ----------
    def selected_club_name(self) -> str | None:
        idx = self.club_combo.current()
        if idx < 0 or idx >= len(self.clubs):
            return None
        return self.clubs[idx][0]

    def on_select_club(self):
        if self.data is None:
            return
        club = self.selected_club_name()
        if not club:
            return
        self.current_club = club
        if club in self.club_to_offset:
            off = self.club_to_offset[club]
            self.populate_player_list(off)
            self.status_var.set(f"{club} mapped to {off:#010x}.")
        else:
            self.player_list.delete(0, tk.END)
            self.status_var.set(f"{club} is not mapped yet. Click Map… to assign its squad start offset.")

    def map_selected_club(self):
        """
        Assign the selected club name to a squad start offset in the currently-open PLAYER file.
        You can paste the offsets you already discovered (e.g. 0x00004600).
        """
        if self.data is None or not self.player_path:
            messagebox.showinfo("No file", "Open a PLAYER*.DAT file first.")
            return
        club = self.selected_club_name()
        if not club:
            return

        dlg = tk.Toplevel(self.root)
        dlg.title(f"Map club: {club}")
        dlg.grab_set()

        v_off = tk.StringVar(value=self._suggest_offset_for_unmapped())

        ttk.Label(dlg, text="Squad start offset (hex, aligned)").grid(row=0, column=0, sticky="w", padx=8, pady=8)
        ttk.Entry(dlg, textvariable=v_off, width=28).grid(row=0, column=1, sticky="ew", padx=8, pady=8)

        ttk.Label(dlg, text=f"Must be aligned to {SQUAD_BYTES:#x} (20×0x40). Example: 0x00004600").grid(
            row=1, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 8)
        )

        dlg.grid_columnconfigure(1, weight=1)

        def ok():
            try:
                off = int(v_off.get().strip(), 16)
            except Exception:
                messagebox.showerror("Invalid", "Offset must be hex like 0x00004600")
                return
            if off % SQUAD_BYTES != 0:
                messagebox.showerror("Invalid", f"Offset must be aligned to squad size {SQUAD_BYTES:#x}.")
                return
            if off < 0 or off + SQUAD_BYTES > len(self.data):
                messagebox.showerror("Invalid", "Offset is out of bounds for this PLAYER file.")
                return
            self.club_to_offset[club] = off
            # persist immediately (so mapping survives crashes)
            try:
                mp = self.mapping_path_for_player(self.player_path)
                mp.write_text(json.dumps(self.club_to_offset, indent=2))
            except Exception:
                pass

            dlg.destroy()
            self.populate_player_list(off)
            self.status_var.set(f"Mapped {club} -> {off:#010x}.")

        ttk.Button(dlg, text="Map", command=ok).grid(row=2, column=0, padx=8, pady=10)
        ttk.Button(dlg, text="Cancel", command=dlg.destroy).grid(row=2, column=1, padx=8, pady=10, sticky="e")

    def _suggest_offset_for_unmapped(self):
        # Suggest next unmapped squad boundary to reduce typing
        if self.data is None:
            return "0x00000000"
        used = set(self.club_to_offset.values())
        for off in range(0, len(self.data), SQUAD_BYTES):
            if off not in used:
                return f"0x{off:08X}"
        return "0x00000000"

    # ---------- Player list + editing ----------
    def populate_player_list(self, squad_start_off: int):
        self.player_list.delete(0, tk.END)
        self.current_player_rec_index = None

        base_rec = squad_start_off // REC_SIZE
        for i in range(SQUAD_SIZE):
            rec_idx = base_rec + i
            rec_off = rec_idx * REC_SIZE
            rec = bytes(self.data[rec_off:rec_off + REC_SIZE])
            fn = get_ascii(rec, 0x0C, 6)
            sn = get_ascii(rec, 0x00, 12)
            disp = f"{i:02d}  {fn} {sn}".strip()
            self.player_list.insert(tk.END, disp)

        self.apply_btn.config(state="disabled")
        self.revert_btn.config(state="disabled")

    def on_select_player(self):
        if self.data is None:
            return
        sel = self.player_list.curselection()
        if not sel:
            return
        i = sel[0]
        club = self.current_club
        if not club or club not in self.club_to_offset:
            return
        base_rec = self.club_to_offset[club] // REC_SIZE
        rec_idx = base_rec + i
        self.current_player_rec_index = rec_idx
        self.load_player(rec_idx)
        self.apply_btn.config(state="normal")
        self.revert_btn.config(state="normal")

    def _rec_slice(self, rec_index: int) -> slice:
        off = rec_index * REC_SIZE
        return slice(off, off + REC_SIZE)

    def load_player(self, rec_index: int):
        rec = bytes(self.data[self._rec_slice(rec_index)])

        # Basic
        self.v_first.set(get_ascii(rec, 0x0C, 6))
        self.v_surname.set(get_ascii(rec, 0x00, 12))
        self.v_wages.set(str(u16le(rec[0x12:0x14])))
        self.v_value.set(str(u16le(rec[0x14:0x16])))
        pos = rec[0x1C]
        self.v_pos.set(POS_LABELS.get(pos, f"0x{pos:02X}"))
        st = rec[0x1D]
        self.v_status.set(STATUS_LABELS.get(st, f"0x{st:02X}"))

        age = AGE_BASE - rec[0x1E]
        self.v_age.set(str(age))
        self.v_caps.set(str(rec[0x1F]))

        fresh_ui = rec[0x2A] / 2.0
        self.v_fresh.set(str(int(fresh_ui)) if float(fresh_ui).is_integer() else str(fresh_ui))

        # Season
        self.v_apps.set(str(rec[0x18]))
        self.v_goals.set(str(rec[0x1A]))
        self.v_cup_goals.set(str(rec[0x1B]))
        self.v_mom.set(str(rec[0x25]))
        self.v_sub_apps.set(str(rec[0x27]))

        # Discipline
        red, yellow = get_packed_pair(rec[0x21])
        self.v_red.set(str(red))
        self.v_yellow.set(str(yellow))
        ht, pens = get_packed_pair(rec[0x2C])
        self.v_hattricks.set(str(ht))
        self.v_pens.set(str(pens))
        self.v_pen_points.set(str(rec[0x36]))
        self.v_weeks_susp.set(str(rec[0x3D]))

        # Attributes
        passing, shooting = get_packed_pair(rec[0x20])
        self.stats_vars["Passing"].set(str(passing))
        self.stats_vars["Shooting"].set(str(shooting))
        self.stats_vars["Control"].set(str(rec[0x22]))
        self.stats_vars["Fitness"].set(str(rec[0x23]))
        stamina, heading = get_packed_pair(rec[0x24])
        self.stats_vars["Stamina"].set(str(stamina))
        self.stats_vars["Heading"].set(str(heading))
        vision, tackling = get_packed_pair(rec[0x26])
        self.stats_vars["Vision"].set(str(vision))
        self.stats_vars["Tackling"].set(str(tackling))
        reliability, influence = get_packed_pair(rec[0x28])
        self.stats_vars["Reliability"].set(str(reliability))
        self.stats_vars["Influence"].set(str(influence))
        attitude, experience = get_packed_pair(rec[0x2B])
        self.stats_vars["Attitude"].set(str(attitude))
        self.stats_vars["Experience"].set(str(experience))
        speed, marking = get_packed_pair(rec[0x2D])
        self.stats_vars["Speed"].set(str(speed))
        self.stats_vars["Marking"].set(str(marking))

        # Meta
        self.v_global_id.set(str(rec[0x17]))
        self.v_transfer.set(str(rec[0x2F]))
        self.v_negmod.set(str(rec[0x35]))
        self.v_flags.set(f"0x{rec[0x3B]:02X}")

        # Internals (read-only)
        self.v_x16.set(f"{rec[0x16]} (0x{rec[0x16]:02X})")
        self.v_x19.set(f"{rec[0x19]} (0x{rec[0x19]:02X})")
        self.v_x29.set(f"{rec[0x29]} (0x{rec[0x29]:02X})")
        self.v_x3c.set(f"{rec[0x3C]} (0x{rec[0x3C]:02X})")

        fn = self.v_first.get().strip()
        sn = self.v_surname.get().strip()
        self.status_var.set(f"Editing record {rec_index} — {fn} {sn}".strip())

    def reload_current_player(self):
        if self.current_player_rec_index is None:
            return
        self.load_player(self.current_player_rec_index)

    def apply_changes(self):
        if self.data is None or self.current_player_rec_index is None:
            return
        rec = self.data[self._rec_slice(self.current_player_rec_index)]

        try:
            set_ascii(rec, 0x00, 12, self.v_surname.get())
            set_ascii(rec, 0x0C, 6, self.v_first.get())
            set_u16le(rec, 0x12, int(self.v_wages.get() or 0))
            set_u16le(rec, 0x14, int(self.v_value.get() or 0))

            if self.v_pos.get() in INV_POS:
                rec[0x1C] = INV_POS[self.v_pos.get()]
            if self.v_status.get() in INV_STATUS:
                rec[0x1D] = INV_STATUS[self.v_status.get()]

            age = max(15, min(60, int(float(self.v_age.get() or 0))))
            rec[0x1E] = max(0, min(255, AGE_BASE - age))
            rec[0x1F] = max(0, min(255, int(self.v_caps.get() or 0)))

            fresh_ui = float(self.v_fresh.get() or 0)
            rec[0x2A] = max(0, min(255, int(round(fresh_ui * 2))))

            rec[0x18] = max(0, min(255, int(self.v_apps.get() or 0)))
            rec[0x1A] = max(0, min(255, int(self.v_goals.get() or 0)))
            rec[0x1B] = max(0, min(255, int(self.v_cup_goals.get() or 0)))
            rec[0x25] = max(0, min(255, int(self.v_mom.get() or 0)))
            rec[0x27] = max(0, min(255, int(self.v_sub_apps.get() or 0)))

            set_packed_pair(rec, 0x21, int(self.v_red.get() or 0), int(self.v_yellow.get() or 0))
            set_packed_pair(rec, 0x2C, int(self.v_hattricks.get() or 0), int(self.v_pens.get() or 0))
            rec[0x36] = max(0, min(255, int(self.v_pen_points.get() or 0)))
            rec[0x3D] = max(0, min(255, int(self.v_weeks_susp.get() or 0)))

            def stat(name): return max(0, min(10, int(self.stats_vars[name].get() or 0)))
            set_packed_pair(rec, 0x20, stat("Passing"), stat("Shooting"))
            rec[0x22] = stat("Control")
            rec[0x23] = stat("Fitness")
            set_packed_pair(rec, 0x24, stat("Stamina"), stat("Heading"))
            set_packed_pair(rec, 0x26, stat("Vision"), stat("Tackling"))
            set_packed_pair(rec, 0x28, stat("Reliability"), stat("Influence"))
            set_packed_pair(rec, 0x2B, stat("Attitude"), stat("Experience"))
            set_packed_pair(rec, 0x2D, stat("Speed"), stat("Marking"))

            rec[0x2F] = max(0, min(255, int(self.v_transfer.get() or 0)))
            rec[0x35] = max(0, min(255, int(self.v_negmod.get() or 0)))

            flags_s = self.v_flags.get().strip().lower()
            flags = int(flags_s, 16) if flags_s.startswith("0x") else int(flags_s or 0)
            rec[0x3B] = max(0, min(255, flags))

        except Exception as e:
            messagebox.showerror("Apply failed", f"Could not apply changes:\n{e}")
            return

        # Refresh
        self.load_player(self.current_player_rec_index)

        # Update list display
        sel = self.player_list.curselection()
        if sel:
            i = sel[0]
            disp = f"{i:02d}  {self.v_first.get().strip()} {self.v_surname.get().strip()}".strip()
            self.player_list.delete(i)
            self.player_list.insert(i, disp)
            self.player_list.selection_set(i)

        self.status_var.set("Changes applied (remember to Save).")

def main():
    root = tk.Tk()
    try:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    TMGui(root)
    root.geometry("1020x680")
    root.mainloop()

if __name__ == "__main__":
    main()
