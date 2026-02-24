import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

# --- Constants ---
REC_SIZE = 0x40
SQUAD_SIZE = 20
SQUAD_BYTES = REC_SIZE * SQUAD_SIZE  # 0x500
AGE_BASE = 94

# CLUBS.DAT: 16-byte records = 15 ASCII (space padded) + 1 byte (rep/level/unknown)
CLUB_REC_SIZE = 16

# TEAM*.DAT (0x200 bytes per club)
TEAM_REC_SIZE = 0x200
TEAM_OFF_MANAGER = 0x00
TEAM_LEN_MANAGER = 20
TEAM_OFF_STADIUM = 0x2A
TEAM_LEN_STADIUM = 16
TEAM_OFF_CITY = 0x3A
TEAM_LEN_CITY = 16
TEAM_OFF_NICK = 0x4A
TEAM_LEN_NICK = 16
TEAM_OFF_REP = 0x9B
TEAM_OFF_COL1 = 0x9C
TEAM_OFF_COL2 = 0x9D
TEAM_OFF_BUDGET = 0xDC  # 2 bytes, big-endian, £000s

# MANAGERS.DAT (record size inferred; common saves are 0x80)
MAN_OFF_NAME = 0x00
MAN_LEN_NAME = 20
MAN_OFF_REP = 0x14
MAN_OFF_CLASS = 0x15
MAN_OFF_STREAK_W = 0x3E
MAN_OFF_STREAK_L = 0x3F
MAN_OFF_LOSSES_A = 0x28
MAN_OFF_LOSSES_B = 0x2C
MAN_OFF_WINS = 0x56
MAN_OFF_DRAWS = 0x58

# User-provided playable club ranges inside CLUBS.DAT (byte offsets)
PL_START_OFF = 0x0000
PL_END_OFF   = 0x0150  # inclusive start offsets; last club starts at 0x0150
DIV1_START_OFF = 0x0160
DIV1_END_OFF   = 0x02D0

def off_to_idx(off: int) -> int:
    return off // CLUB_REC_SIZE

PL_FIRST_IDX = off_to_idx(PL_START_OFF)
PL_LAST_IDX  = off_to_idx(PL_END_OFF)
DIV1_FIRST_IDX = off_to_idx(DIV1_START_OFF)
DIV1_LAST_IDX  = off_to_idx(DIV1_END_OFF)

# --- Helpers ---
def u16le(b: bytes) -> int:
    return b[0] | (b[1] << 8)

def set_u16le(buf: bytearray, off: int, val: int):
    val = max(0, min(65535, int(val)))
    buf[off] = val & 0xFF
    buf[off+1] = (val >> 8) & 0xFF


def u16be(b: bytes, off: int) -> int:
    return (b[off] << 8) | b[off+1]

def set_u16be(buf: bytearray, off: int, val: int) -> None:
    val = max(0, min(65535, int(val)))
    buf[off] = (val >> 8) & 0xFF
    buf[off+1] = val & 0xFF

def get_ascii(buf: bytes, off: int, ln: int) -> str:
    return buf[off:off+ln].decode("ascii", errors="ignore").rstrip(" ")

def set_ascii(buf: bytearray, off: int, ln: int, s: str):
    s = (s or "")[:ln]
    raw = s.encode("ascii", errors="ignore")
    raw = raw + b" " * (ln - len(raw))
    buf[off:off+ln] = raw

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

# --- Labels ---
POS_LABELS = {
    0x01: "GK", 0x02: "DEF", 0x03: "M/D", 0x04: "MID", 0x05: "M/A", 0x06: "ATT", 0x07: "Vacant"
}
STATUS_LABELS = {
    0x01: "Role 1", 0x02: "Role 2", 0x03: "Sweeper", 0x04: "Role 4", 0x05: "Role 5", 0x06: "Role 6",
    0x07: "Unknown (avoid)",
    0x08: "Sub", 0x09: "Reserve", 0x0B: "Injured", 0x0C: "Vacant",
    # OFF is match-only (sent off) and is intentionally not offered here.
}
INV_POS = {v: k for k, v in POS_LABELS.items()}
INV_STATUS = {v: k for k, v in STATUS_LABELS.items()}

# --- CLUBS.DAT parsing (playable only) ---
def read_clubs_dat(path: Path) -> list[tuple[str, int, int]]:
    """
    Returns list of (name, rep_byte, clubs_index) for ALL records in CLUBS.DAT.
    We'll filter to playable league ranges after detecting the PLAYER file.
    """
    raw = path.read_bytes()
    clubs = []
    n = len(raw) // CLUB_REC_SIZE
    for i in range(n):
        rec = raw[i*CLUB_REC_SIZE:(i+1)*CLUB_REC_SIZE]
        name = rec[:15].decode("ascii", errors="ignore").rstrip(" ")
        rep = rec[15]
        clubs.append((name, rep, i))

    # Quirk: first PL slot labeled "RAYL" but is Arsenal.
    # If first PL entry is RAYL and there is also an ARSENAL later, rename first one to ARSENAL and drop duplicate later.
    pl_slice = [c for c in clubs if PL_FIRST_IDX <= c[2] <= PL_LAST_IDX]
    if pl_slice and pl_slice[0][0] == "RAYL":
        has_arsenal = any(c[0] == "ARSENAL" for c in pl_slice[1:])
        if has_arsenal:
            rayl_name, rayl_rep, rayl_idx = pl_slice[0]
            # rename in master list
            clubs[rayl_idx] = ("ARSENAL", rayl_rep, rayl_idx)
            # remove later ARSENAL within PL range by blanking name (we'll filter blanks out)
            for (nm, rp, idx) in pl_slice[1:]:
                if nm == "ARSENAL":
                    clubs[idx] = ("", rp, idx)

    return clubs

def playable_clubs_for_league(all_clubs: list[tuple[str,int,int]], league: str) -> list[tuple[str,int,int]]:
    if league == "Premier League":
        lo, hi = PL_FIRST_IDX, PL_LAST_IDX
    elif league == "1st Division":
        lo, hi = DIV1_FIRST_IDX, DIV1_LAST_IDX
    else:
        return []
    out = [c for c in all_clubs if lo <= c[2] <= hi and c[0] != ""]
    # Ensure order by clubs_index
    out.sort(key=lambda x: x[2])
    return out

# --- GUI ---
class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Tactical Manager GUI Player Editor")

        # Load CLUBS.DAT once (required)
        self.clubs_path = self._find_clubs_dat()
        if not self.clubs_path:
            messagebox.showerror("Missing CLUBS.DAT", "Could not find CLUBS.DAT next to the script or in the same folder.")
            raise SystemExit(1)
        self.all_clubs = read_clubs_dat(self.clubs_path)

        # Player file state
        self.player_path: Path | None = None
        self.data: bytearray | None = None
        self.league_name: str | None = None
        self.playable_clubs: list[tuple[str,int,int]] = []  # (name, rep, idx)
        self.club_to_offset: dict[str,int] = {}

        self.current_club: str | None = None
        self.current_player_index: int | None = None

        self._build_ui()

    def _find_clubs_dat(self) -> Path | None:
        # Prefer same directory as script, else cwd.
        here = Path(__file__).resolve().parent
        for p in [here/"CLUBS.DAT", Path.cwd()/ "CLUBS.DAT"]:
            if p.exists():
                return p
        # Also support the sandbox path when running inside this environment
        p = Path("/mnt/data/CLUBS.DAT")
        if p.exists():
            return p
        return None

    # ---- UI ----
    def _build_ui(self):
        menubar = tk.Menu(self.root)
        fm = tk.Menu(menubar, tearoff=0)
        fm.add_command(label="Open PLAYER*.DAT…", command=self.open_player_file)
        fm.add_command(label="Save", command=self.save_player_file, state="disabled")
        fm.add_command(label="Save As…", command=self.save_as, state="disabled")
        fm.add_separator()
        fm.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=fm)
        self.file_menu = fm
        self.root.config(menu=menubar)

        outer = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        outer.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(outer, padding=8)
        outer.add(left, weight=1)

        team_frame = ttk.LabelFrame(left, text="Team (playable only)", padding=8)
        team_frame.pack(fill=tk.X)

        self.team_var = tk.StringVar()
        self.team_combo = ttk.Combobox(team_frame, state="readonly", textvariable=self.team_var, values=[])
        self.team_combo.pack(fill=tk.X, expand=True)
        self.team_combo.bind("<<ComboboxSelected>>", lambda e: self.on_select_team())

        list_frame = ttk.LabelFrame(left, text="Players (20-man squad)", padding=8)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=(8,0))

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

        self.tab_basic = ttk.Frame(self.tabs, padding=10)
        self.tab_attr = ttk.Frame(self.tabs, padding=10)
        self.tab_season = ttk.Frame(self.tabs, padding=10)
        self.tab_disc = ttk.Frame(self.tabs, padding=10)
        self.tab_meta = ttk.Frame(self.tabs, padding=10)

        self.tabs.add(self.tab_basic, text="Basic")
        self.tabs.add(self.tab_attr, text="Attributes")
        self.tabs.add(self.tab_season, text="Season")
        self.tabs.add(self.tab_disc, text="Discipline")
        self.tabs.add(self.tab_meta, text="Meta / Internals")

        self._build_basic_tab()
        self._build_attr_tab()
        self._build_season_tab()
        self._build_disc_tab()
        self._build_meta_tab()

        btns = ttk.Frame(right)
        btns.pack(fill=tk.X, pady=(8,0))
        self.apply_btn = ttk.Button(btns, text="Apply changes", command=self.apply_changes, state="disabled")
        self.apply_btn.pack(side=tk.LEFT)
        self.revert_btn = ttk.Button(btns, text="Revert", command=self.reload_current_player, state="disabled")
        self.revert_btn.pack(side=tk.LEFT, padx=(8,0))

        self.status_var = tk.StringVar(value="Open PLAYER1/PLAYER1S (PL) or PLAYER2 (1st Division).")
        ttk.Label(self.root, textvariable=self.status_var, anchor="w").pack(fill=tk.X)

    def _row(self, parent, r, label, widget):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=(0,8), pady=2)
        widget.grid(row=r, column=1, sticky="ew", pady=2)
        parent.grid_columnconfigure(1, weight=1)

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
        self.v_fresh = tk.StringVar()

        r=0
        self._row(f, r, "First name", ttk.Entry(f, textvariable=self.v_first)); r+=1
        self._row(f, r, "Surname", ttk.Entry(f, textvariable=self.v_surname)); r+=1
        self._row(f, r, "Wages (u16)", ttk.Entry(f, textvariable=self.v_wages)); r+=1
        self._row(f, r, "Value (u16)", ttk.Entry(f, textvariable=self.v_value)); r+=1

        self._row(f, r, "Position (0x1C)", ttk.Combobox(f, textvariable=self.v_pos, state="readonly", values=list(POS_LABELS.values()))); r+=1
        self._row(f, r, "Role/Status (0x1D)", ttk.Combobox(f, textvariable=self.v_status, state="readonly", values=list(STATUS_LABELS.values()))); r+=1

        self._row(f, r, "Age", ttk.Entry(f, textvariable=self.v_age)); r+=1
        self._row(f, r, "International caps", ttk.Entry(f, textvariable=self.v_caps)); r+=1
        self._row(f, r, "Freshness (UI units)", ttk.Entry(f, textvariable=self.v_fresh)); r+=1

        ttk.Label(f, text="Freshness stored doubled at 0x2A; UI ≈ value/2").grid(row=r, column=0, columnspan=2, sticky="w", pady=(10,0))

    def _build_attr_tab(self):
        f = self.tab_attr
        self.stats = {k: tk.StringVar() for k in [
            "Passing","Shooting","Control","Fitness","Stamina","Heading","Vision","Tackling",
            "Reliability","Influence","Attitude","Experience","Speed","Marking"
        ]}
        layout = [
            ("Passing","Shooting"),
            ("Control",None),
            ("Fitness",None),
            ("Stamina","Heading"),
            ("Vision","Tackling"),
            ("Reliability","Influence"),
            ("Attitude","Experience"),
            ("Speed","Marking"),
        ]
        r=0
        for a,b in layout:
            if b is None:
                self._row(f, r, a, ttk.Entry(f, textvariable=self.stats[a])); r+=1
            else:
                rowf = ttk.Frame(f)
                ttk.Label(rowf, text=a).pack(side=tk.LEFT)
                ttk.Entry(rowf, textvariable=self.stats[a], width=6).pack(side=tk.LEFT, padx=(6,12))
                ttk.Label(rowf, text=b).pack(side=tk.LEFT)
                ttk.Entry(rowf, textvariable=self.stats[b], width=6).pack(side=tk.LEFT, padx=(6,0))
                self._row(f, r, f"{a}/{b}", rowf); r+=1

    def _build_season_tab(self):
        f = self.tab_season
        self.v_apps = tk.StringVar()
        self.v_goals = tk.StringVar()
        self.v_cup = tk.StringVar()
        self.v_mom = tk.StringVar()
        self.v_subapps = tk.StringVar()
        r=0
        self._row(f, r, "League apps (0x18)", ttk.Entry(f, textvariable=self.v_apps)); r+=1
        self._row(f, r, "League goals (0x1A)", ttk.Entry(f, textvariable=self.v_goals)); r+=1
        self._row(f, r, "Cup goals (0x1B)", ttk.Entry(f, textvariable=self.v_cup)); r+=1
        self._row(f, r, "MoM (0x25)", ttk.Entry(f, textvariable=self.v_mom)); r+=1
        self._row(f, r, "Sub apps (0x27)", ttk.Entry(f, textvariable=self.v_subapps)); r+=1

    def _build_disc_tab(self):
        f = self.tab_disc
        self.v_red = tk.StringVar()
        self.v_yellow = tk.StringVar()
        self.v_hat = tk.StringVar()
        self.v_pens = tk.StringVar()
        self.v_penpts = tk.StringVar()
        self.v_susp = tk.StringVar()
        r=0
        self._row(f, r, "Red cards (0x21 hi)", ttk.Entry(f, textvariable=self.v_red)); r+=1
        self._row(f, r, "Yellow cards (0x21 lo)", ttk.Entry(f, textvariable=self.v_yellow)); r+=1
        self._row(f, r, "Hat tricks (0x2C hi)", ttk.Entry(f, textvariable=self.v_hat)); r+=1
        self._row(f, r, "Pens scored (0x2C lo)", ttk.Entry(f, textvariable=self.v_pens)); r+=1
        self._row(f, r, "Penalty points (0x36)", ttk.Entry(f, textvariable=self.v_penpts)); r+=1
        self._row(f, r, "Weeks suspended (0x3D)", ttk.Entry(f, textvariable=self.v_susp)); r+=1
        ttk.Label(f, text="OFF = sent off (match-only). Do not set via editor.").grid(row=r, column=0, columnspan=2, sticky="w", pady=(10,0))

    def _build_meta_tab(self):
        f = self.tab_meta
        self.v_gid = tk.StringVar()
        self.v_transfer = tk.StringVar()
        self.v_neg = tk.StringVar()
        self.v_flags = tk.StringVar()

        self.v_x16 = tk.StringVar()
        self.v_x19 = tk.StringVar()
        self.v_x29 = tk.StringVar()
        self.v_x3c = tk.StringVar()
        r=0
        self._row(f, r, "Global ID (0x17)", ttk.Entry(f, textvariable=self.v_gid, state="readonly")); r+=1
        self._row(f, r, "Transfer flag (0x2F)", ttk.Entry(f, textvariable=self.v_transfer)); r+=1
        self._row(f, r, "Neg score mod (0x35)", ttk.Entry(f, textvariable=self.v_neg)); r+=1
        self._row(f, r, "Flags (0x3B) hex", ttk.Entry(f, textvariable=self.v_flags)); r+=1

        ttk.Separator(f, orient=tk.HORIZONTAL).grid(row=r, column=0, columnspan=2, sticky="ew", pady=10); r+=1
        ttk.Label(f, text="Engine internals (read-only)").grid(row=r, column=0, columnspan=2, sticky="w"); r+=1
        self._row(f, r, "0x16", ttk.Entry(f, textvariable=self.v_x16, state="readonly")); r+=1
        self._row(f, r, "0x19", ttk.Entry(f, textvariable=self.v_x19, state="readonly")); r+=1
        self._row(f, r, "0x29", ttk.Entry(f, textvariable=self.v_x29, state="readonly")); r+=1
        self._row(f, r, "0x3C", ttk.Entry(f, textvariable=self.v_x3c, state="readonly")); r+=1

    # ---- File operations ----
    def open_player_file(self):
        p = filedialog.askopenfilename(
            title="Open PLAYER1/PLAYER1S (PL) or PLAYER2 (1st Division)",
            filetypes=[("DAT files", "*.DAT"), ("All files", "*.*")]
        )
        if not p:
            return
        raw = Path(p).read_bytes()
        if len(raw) % REC_SIZE != 0:
            messagebox.showerror("Invalid file", f"File size {len(raw)} is not a multiple of {REC_SIZE}.")
            return

        self.player_path = Path(p)
        self.data = bytearray(raw)

        squads = len(self.data) // SQUAD_BYTES
        if squads == (PL_LAST_IDX - PL_FIRST_IDX + 1):
            self.league_name = "Premier League"
        elif squads == (DIV1_LAST_IDX - DIV1_FIRST_IDX + 1):
            self.league_name = "1st Division"
        else:
            self.league_name = None
            self.playable_clubs = []
            self.club_to_offset = {}
            self.team_combo["values"] = []
            self.team_combo.set("")
            self.player_list.delete(0, tk.END)
            self.apply_btn.config(state="disabled")
            self.revert_btn.config(state="disabled")
            messagebox.showerror(
                "Unsupported file",
                f"Opened file contains {squads} squads. This editor only supports PL (22 squads) and 1st Division (24 squads)."
            )
            return

        # Populate playable clubs list (and only those)
        self.playable_clubs = playable_clubs_for_league(self.all_clubs, self.league_name)
        expected = squads
        if len(self.playable_clubs) != expected:
            # Defensive: still proceed, but warn
            messagebox.showwarning(
                "CLUBS.DAT mismatch",
                f"Detected {self.league_name} ({squads} squads) but found {len(self.playable_clubs)} clubs in CLUBS.DAT range. "
                "Club ordering may be off."
            )

        # Auto-map clubs sequentially to squad offsets
        self.club_to_offset = {name: i*SQUAD_BYTES for i, (name, rep, idx) in enumerate(self.playable_clubs)}

        # Update dropdown
        self.team_combo["values"] = [name for (name, rep, idx) in self.playable_clubs]
        if self.playable_clubs:
            self.team_combo.current(0)
            self.on_select_team()

        self.file_menu.entryconfig("Save", state="normal")
        self.file_menu.entryconfig("Save As…", state="normal")
        self.status_var.set(f"Loaded {self.player_path.name}. Detected: {self.league_name} ({squads} squads).")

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
        if self.data is None:
            return
        club = self.team_var.get()
        if not club or club not in self.club_to_offset:
            return
        self.current_club = club
        self._load_team_for_current_club()

        if self.data is None:
            return

        self._populate_player_list(self.club_to_offset[club])
        self.status_var.set(f"{club} — {self.league_name}")

    def _populate_player_list(self, squad_off: int):
        self.player_list.delete(0, tk.END)
        base_rec = squad_off // REC_SIZE
        for i in range(SQUAD_SIZE):
            rec_idx = base_rec + i
            rec_off = rec_idx * REC_SIZE
            rec = bytes(self.data[rec_off:rec_off+REC_SIZE])
            fn = get_ascii(rec, 0x0C, 6)
            sn = get_ascii(rec, 0x00, 12)
            self.player_list.insert(tk.END, f"{i:02d}  {fn} {sn}".strip())
        self.apply_btn.config(state="disabled")
        self.revert_btn.config(state="disabled")
        self.current_player_index = None

    def on_select_player(self):
        if self.data is None or not self.current_club:
            return
        sel = self.player_list.curselection()
        if not sel:
            return
        i = sel[0]
        base_rec = self.club_to_offset[self.current_club] // REC_SIZE
        rec_idx = base_rec + i
        self.current_player_index = rec_idx
        self._load_player(rec_idx)
        self.apply_btn.config(state="normal")
        self.revert_btn.config(state="normal")

    def _rec_slice(self, rec_index: int) -> slice:
        off = rec_index * REC_SIZE
        return slice(off, off+REC_SIZE)

    def _load_player(self, rec_index: int):
        rec = bytes(self.data[self._rec_slice(rec_index)])

        self.v_first.set(get_ascii(rec, 0x0C, 6))
        self.v_surname.set(get_ascii(rec, 0x00, 12))
        self.v_wages.set(str(u16le(rec[0x12:0x14])))
        self.v_value.set(str(u16le(rec[0x14:0x16])))

        self.v_pos.set(POS_LABELS.get(rec[0x1C], f"0x{rec[0x1C]:02X}"))
        self.v_status.set(STATUS_LABELS.get(rec[0x1D], f"0x{rec[0x1D]:02X}"))

        self.v_age.set(str(AGE_BASE - rec[0x1E]))
        self.v_caps.set(str(rec[0x1F]))
        self.v_fresh.set(str(rec[0x2A]//2))

        # season
        self.v_apps.set(str(rec[0x18]))
        self.v_goals.set(str(rec[0x1A]))
        self.v_cup.set(str(rec[0x1B]))
        self.v_mom.set(str(rec[0x25]))
        self.v_subapps.set(str(rec[0x27]))

        # discipline
        red, yellow = get_packed_pair(rec[0x21])
        self.v_red.set(str(red))
        self.v_yellow.set(str(yellow))
        ht, pens = get_packed_pair(rec[0x2C])
        self.v_hat.set(str(ht))
        self.v_pens.set(str(pens))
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

        # internals read-only
        self.v_x16.set(f"{rec[0x16]} (0x{rec[0x16]:02X})")
        self.v_x19.set(f"{rec[0x19]} (0x{rec[0x19]:02X})")
        self.v_x29.set(f"{rec[0x29]} (0x{rec[0x29]:02X})")
        self.v_x3c.set(f"{rec[0x3C]} (0x{rec[0x3C]:02X})")

    def reload_current_player(self):
        if self.current_player_index is None:
            return
        self._load_player(self.current_player_index)

    def apply_changes(self):
        if self.data is None or self.current_player_index is None:
            return
        rec = self.data[self._rec_slice(self.current_player_index)]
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
            rec[0x35] = max(0, min(255, int(self.v_neg.get() or 0)))

            flags_s = self.v_flags.get().strip().lower()
            flags = int(flags_s, 16) if flags_s.startswith("0x") else int(flags_s or 0)
            rec[0x3B] = max(0, min(255, flags))

        except Exception as e:
            messagebox.showerror("Apply failed", str(e))
            return

        self._load_player(self.current_player_index)
        self.status_var.set("Changes applied (remember to Save).")
    # ---------------- TEAM TAB ----------------
    def _build_team_tab(self, parent):
        frm = ttk.Frame(parent, padding=10)
        frm.pack(fill="both", expand=True)

        self.team_file_path = None
        self.team_raw = None
        self.team_is_prem = True  # TEAM1 vs TEAM2

        self.t_manager = tk.StringVar()
        self.t_stadium = tk.StringVar()
        self.t_city = tk.StringVar()
        self.t_nick = tk.StringVar()
        self.t_rep = tk.IntVar(value=0)
        self.t_col1 = tk.IntVar(value=0)
        self.t_col2 = tk.IntVar(value=0)
        self.t_budget = tk.IntVar(value=0)  # £000s

        row = 0
        ttk.Label(frm, text="TEAM*.DAT (per-club data: manager/stadium/city/nickname/rep/colours/budget)", font=("TkDefaultFont", 10, "bold")).grid(row=row, column=0, columnspan=4, sticky="w"); row += 1

        def lab_entry(label, var, width=26):
            nonlocal row
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w", padx=(0,6), pady=3)
            e = ttk.Entry(frm, textvariable=var, width=width)
            e.grid(row=row, column=1, sticky="w", pady=3)
            row += 1
            return e

        lab_entry("Manager name (0x00, 20):", self.t_manager, width=32)
        lab_entry("Stadium (0x2A, 16):", self.t_stadium, width=24)
        lab_entry("City/Area (0x3A, 16):", self.t_city, width=24)
        lab_entry("Nickname (0x4A, 16):", self.t_nick, width=24)

        # numeric fields
        ttk.Label(frm, text="Club reputation (0x9B):").grid(row=row, column=0, sticky="w", padx=(0,6), pady=3)
        ttk.Spinbox(frm, from_=0, to=255, textvariable=self.t_rep, width=8).grid(row=row, column=1, sticky="w", pady=3); row += 1

        ttk.Label(frm, text="Header colour 1 (0x9C):").grid(row=row, column=0, sticky="w", padx=(0,6), pady=3)
        ttk.Spinbox(frm, from_=0, to=255, textvariable=self.t_col1, width=8).grid(row=row, column=1, sticky="w", pady=3); row += 1

        ttk.Label(frm, text="Header colour 2 (0x9D):").grid(row=row, column=0, sticky="w", padx=(0,6), pady=3)
        ttk.Spinbox(frm, from_=0, to=255, textvariable=self.t_col2, width=8).grid(row=row, column=1, sticky="w", pady=3); row += 1

        ttk.Label(frm, text="Transfer budget £000s (0xDC, BE u16):").grid(row=row, column=0, sticky="w", padx=(0,6), pady=3)
        ttk.Spinbox(frm, from_=0, to=65535, textvariable=self.t_budget, width=10).grid(row=row, column=1, sticky="w", pady=3); row += 1

        btns = ttk.Frame(frm)
        btns.grid(row=row, column=0, columnspan=4, sticky="w", pady=(10,0))
        self.btn_apply_team = ttk.Button(btns, text="Apply team changes", command=self.apply_team_changes, state="disabled")
        self.btn_apply_team.pack(side="left", padx=(0,8))
        self.btn_reload_team = ttk.Button(btns, text="Reload team for club", command=self.reload_current_team, state="disabled")
        self.btn_reload_team.pack(side="left")

        self.team_status = tk.StringVar(value="No TEAM*.DAT loaded.")
        ttk.Label(frm, textvariable=self.team_status).grid(row=row+1, column=0, columnspan=4, sticky="w", pady=(8,0))

    def _team_index_for_current_club(self) -> int | None:
        club = self.team_var.get()
        if not club:
            return None
        # CLUBS.DAT first 22 records = PL, next 24 = Div1. We only map PL+Div1 in dropdown.
        if club not in self.club_to_team_index:
            return None
        return self.club_to_team_index[club]

    def _team_slice(self, idx: int) -> slice:
        start = idx * TEAM_REC_SIZE
        return slice(start, start + TEAM_REC_SIZE)

    def _load_team_for_current_club(self):
        if self.team_raw is None:
            return
        t_idx = self._team_index_for_current_club()
        if t_idx is None:
            return
        self._load_team_record(t_idx)

    def _load_team_record(self, t_idx: int):
        rec = self.team_raw[self._team_slice(t_idx)]
        self.t_manager.set(get_ascii(rec, TEAM_OFF_MANAGER, TEAM_LEN_MANAGER))
        self.t_stadium.set(get_ascii(rec, TEAM_OFF_STADIUM, TEAM_LEN_STADIUM))
        self.t_city.set(get_ascii(rec, TEAM_OFF_CITY, TEAM_LEN_CITY))
        self.t_nick.set(get_ascii(rec, TEAM_OFF_NICK, TEAM_LEN_NICK))
        self.t_rep.set(rec[TEAM_OFF_REP])
        self.t_col1.set(rec[TEAM_OFF_COL1])
        self.t_col2.set(rec[TEAM_OFF_COL2])
        self.t_budget.set(u16be(rec, TEAM_OFF_BUDGET))
        self.team_status.set(f"Loaded team record #{t_idx+1} from {'TEAM1' if self.team_is_prem else 'TEAM2'}.DAT")
        self.btn_apply_team.config(state="normal")
        self.btn_reload_team.config(state="normal")

    def apply_team_changes(self):
        if self.team_raw is None:
            return
        t_idx = self._team_index_for_current_club()
        if t_idx is None:
            return
        rec_slice = self._team_slice(t_idx)
        rec = bytearray(self.team_raw[rec_slice])

        set_ascii(rec, TEAM_OFF_MANAGER, TEAM_LEN_MANAGER, self.t_manager.get())
        set_ascii(rec, TEAM_OFF_STADIUM, TEAM_LEN_STADIUM, self.t_stadium.get())
        set_ascii(rec, TEAM_OFF_CITY, TEAM_LEN_CITY, self.t_city.get())
        set_ascii(rec, TEAM_OFF_NICK, TEAM_LEN_NICK, self.t_nick.get())

        rec[TEAM_OFF_REP] = max(0, min(255, int(self.t_rep.get())))
        rec[TEAM_OFF_COL1] = max(0, min(255, int(self.t_col1.get())))
        rec[TEAM_OFF_COL2] = max(0, min(255, int(self.t_col2.get())))
        set_u16be(rec, TEAM_OFF_BUDGET, int(self.t_budget.get()))

        self.team_raw[rec_slice] = rec
        self.team_status.set("Team changes applied (remember to Save TEAM*.DAT).")

    def reload_current_team(self):
        self._load_team_for_current_club()

    def open_team_file(self, is_prem: bool):
        path = filedialog.askopenfilename(title=f"Open {'TEAM1' if is_prem else 'TEAM2'}.DAT", filetypes=[("DAT files","*.DAT"),("All files","*.*")])
        if not path:
            return
        raw = Path(path).read_bytes()
        if len(raw) % TEAM_REC_SIZE != 0:
            messagebox.showerror("TEAM*.DAT", f"File size {len(raw)} is not a multiple of TEAM_REC_SIZE (0x200).")
            return
        self.team_file_path = path
        self.team_raw = bytearray(raw)
        self.team_is_prem = is_prem
        self.team_status.set(f"Loaded {'TEAM1' if is_prem else 'TEAM2'}.DAT ({len(raw)//TEAM_REC_SIZE} teams). Select a club to view/edit.")
        self.btn_apply_team.config(state="normal")
        self.btn_reload_team.config(state="normal")
        self._load_team_for_current_club()

    def save_team_file(self):
        if not self.team_file_path or self.team_raw is None:
            return
        Path(self.team_file_path).write_bytes(self.team_raw)
        messagebox.showinfo("Save TEAM*.DAT", "Saved successfully.")

    def save_team_as(self):
        if self.team_raw is None:
            return
        path = filedialog.asksaveasfilename(defaultextension=".DAT", filetypes=[("DAT files","*.DAT"),("All files","*.*")])
        if not path:
            return
        Path(path).write_bytes(self.team_raw)
        self.team_file_path = path
        messagebox.showinfo("Save TEAM*.DAT", "Saved successfully.")

    # ---------------- MANAGER TAB ----------------
    def _infer_manager_rec_size(self, raw: bytes) -> int:
        for sz in (0x80, 0x60, 0x70, 0x90, 0xA0):
            if sz and len(raw) % sz == 0:
                return sz
        return 0x80 if len(raw) >= 0x80 else len(raw)

    def _build_manager_tab(self, parent):
        frm = ttk.Frame(parent, padding=10)
        frm.pack(fill="both", expand=True)

        self.man_file_path = None
        self.man_raw = None
        self.man_rec_size = 0x80
        self.man_index = None

        left = ttk.Frame(frm)
        left.pack(side="left", fill="y", padx=(0,12))
        right = ttk.Frame(frm)
        right.pack(side="left", fill="both", expand=True)

        ttk.Label(left, text="Managers", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        self.man_list = tk.Listbox(left, height=22, width=28)
        self.man_list.pack(fill="y", expand=False)
        self.man_list.bind("<<ListboxSelect>>", lambda e: self.on_select_manager())

        self.m_name = tk.StringVar()
        self.m_rep = tk.IntVar(value=0)
        self.m_class = tk.IntVar(value=0)
        self.m_streak_w = tk.IntVar(value=0)
        self.m_streak_l = tk.IntVar(value=0)
        self.m_losses_a = tk.IntVar(value=0)
        self.m_losses_b = tk.IntVar(value=0)
        self.m_wins = tk.IntVar(value=0)
        self.m_draws = tk.IntVar(value=0)

        row = 0
        ttk.Label(right, text="MANAGERS.DAT (manager name/rep/class + season stats)", font=("TkDefaultFont", 10, "bold")).grid(row=row, column=0, columnspan=3, sticky="w"); row += 1

        def lab_entry(label, var, width=28):
            nonlocal row
            ttk.Label(right, text=label).grid(row=row, column=0, sticky="w", padx=(0,6), pady=3)
            e = ttk.Entry(right, textvariable=var, width=width)
            e.grid(row=row, column=1, sticky="w", pady=3)
            row += 1
            return e

        def lab_spin(label, var, maxv=255):
            nonlocal row
            ttk.Label(right, text=label).grid(row=row, column=0, sticky="w", padx=(0,6), pady=3)
            ttk.Spinbox(right, from_=0, to=maxv, textvariable=var, width=10).grid(row=row, column=1, sticky="w", pady=3)
            row += 1

        lab_entry("Name (0x00, 20):", self.m_name, width=32)
        lab_spin("Reputation (0x14):", self.m_rep)
        lab_spin("Class/Status (0x15):", self.m_class)
        lab_spin("Successive wins (0x3E):", self.m_streak_w)
        lab_spin("Successive losses (0x3F):", self.m_streak_l)
        lab_spin("Season losses A (0x28):", self.m_losses_a)
        lab_spin("Season losses B (0x2C):", self.m_losses_b)
        lab_spin("Season wins (0x56):", self.m_wins)
        lab_spin("Season draws (0x58):", self.m_draws)

        btns = ttk.Frame(right)
        btns.grid(row=row, column=0, columnspan=3, sticky="w", pady=(10,0))
        self.btn_apply_mgr = ttk.Button(btns, text="Apply manager changes", command=self.apply_manager_changes, state="disabled")
        self.btn_apply_mgr.pack(side="left", padx=(0,8))

        self.mgr_status = tk.StringVar(value="No MANAGERS.DAT loaded.")
        ttk.Label(right, textvariable=self.mgr_status).grid(row=row+1, column=0, columnspan=3, sticky="w", pady=(8,0))

    def open_managers_file(self):
        path = filedialog.askopenfilename(title="Open MANAGERS.DAT", filetypes=[("DAT files","*.DAT"),("All files","*.*")])
        if not path:
            return
        raw = Path(path).read_bytes()
        rec_size = self._infer_manager_rec_size(raw)
        if rec_size == 0 or len(raw) % rec_size != 0:
            messagebox.showerror("MANAGERS.DAT", f"Could not infer a clean record size. File size={len(raw)}.")
            return
        self.man_file_path = path
        self.man_raw = bytearray(raw)
        self.man_rec_size = rec_size
        self.man_index = None
        self.man_list.delete(0, "end")
        count = len(raw) // rec_size
        for i in range(count):
            rec = self.man_raw[i*rec_size:(i+1)*rec_size]
            nm = get_ascii(rec, MAN_OFF_NAME, MAN_LEN_NAME) or f"MANAGER {i+1}"
            self.man_list.insert("end", f"{i+1:02d} {nm}")
        self.mgr_status.set(f"Loaded MANAGERS.DAT ({count} records, rec=0x{rec_size:02X}).")
        self.btn_apply_mgr.config(state="disabled")

    def save_managers_file(self):
        if not self.man_file_path or self.man_raw is None:
            return
        Path(self.man_file_path).write_bytes(self.man_raw)
        messagebox.showinfo("Save MANAGERS.DAT", "Saved successfully.")

    def on_select_manager(self):
        if self.man_raw is None:
            return
        sel = self.man_list.curselection()
        if not sel:
            return
        idx = int(sel[0])
        self.man_index = idx
        self._load_manager_record(idx)

    def _load_manager_record(self, idx: int):
        rec = self.man_raw[idx*self.man_rec_size:(idx+1)*self.man_rec_size]
        self.m_name.set(get_ascii(rec, MAN_OFF_NAME, MAN_LEN_NAME))
        self.m_rep.set(rec[MAN_OFF_REP])
        self.m_class.set(rec[MAN_OFF_CLASS])
        self.m_streak_w.set(rec[MAN_OFF_STREAK_W])
        self.m_streak_l.set(rec[MAN_OFF_STREAK_L])
        self.m_losses_a.set(rec[MAN_OFF_LOSSES_A])
        self.m_losses_b.set(rec[MAN_OFF_LOSSES_B])
        self.m_wins.set(rec[MAN_OFF_WINS])
        self.m_draws.set(rec[MAN_OFF_DRAWS])
        self.btn_apply_mgr.config(state="normal")

    def apply_manager_changes(self):
        if self.man_raw is None or self.man_index is None:
            return
        idx = self.man_index
        start = idx*self.man_rec_size
        rec = bytearray(self.man_raw[start:start+self.man_rec_size])

        set_ascii(rec, MAN_OFF_NAME, MAN_LEN_NAME, self.m_name.get())
        rec[MAN_OFF_REP] = max(0, min(255, int(self.m_rep.get())))
        rec[MAN_OFF_CLASS] = max(0, min(255, int(self.m_class.get())))
        rec[MAN_OFF_STREAK_W] = max(0, min(255, int(self.m_streak_w.get())))
        rec[MAN_OFF_STREAK_L] = max(0, min(255, int(self.m_streak_l.get())))
        rec[MAN_OFF_LOSSES_A] = max(0, min(255, int(self.m_losses_a.get())))
        rec[MAN_OFF_LOSSES_B] = max(0, min(255, int(self.m_losses_b.get())))
        rec[MAN_OFF_WINS] = max(0, min(255, int(self.m_wins.get())))
        rec[MAN_OFF_DRAWS] = max(0, min(255, int(self.m_draws.get())))

        self.man_raw[start:start+self.man_rec_size] = rec
        # update list label
        try:
            self.man_list.delete(idx)
            self.man_list.insert(idx, f"{idx+1:02d} {get_ascii(rec, MAN_OFF_NAME, MAN_LEN_NAME) or f'MANAGER {idx+1}'}")
        except Exception:
            pass
        self.mgr_status.set("Manager changes applied (remember to Save MANAGERS.DAT).")


def main():
    root = tk.Tk()
    try:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    app = App(root)
    root.geometry("1040x700")
    root.mainloop()

if __name__ == "__main__":
    main()
