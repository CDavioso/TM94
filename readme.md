# TM94 – Tactical Manager 94 (Reverse Engineering & Preservation Project)

This repository contains a preserved, fully portable build of *Tactical Manager 94* (TM94) along with a modern Python-based editor for the game's DATA files.  
The project aims to document, understand, and enhance the internal structure of TM94 while keeping the game fully playable through multiple DOSBox environments.

---

## 📂 Project Structure

TM94/
│
├── TacManag/  
│   ├── DATA/  
│   │   └── editor.py        # Current working editor  
│   └── (game files)  
│
├── DOSBox/
│   ├── DOSBox-0.74-3/                   # Standard DOSBox build  
│   │   ├── DOSBox.exe  
│   │   ├── dosbox-74-3-debug.exe        # Debugger-enabled build  
│   │   ├── run_tm94.bat                 # Standard launcher  
│   │   └── run_tm94 - debugger.bat      # Debugger launcher  
│   │
│   └── DOSBox-X/                        # DOSBox-X build  
│       ├── dosbox-x.exe  
│       └── run_tm94.bat  
│
├── archive/                             # Old editor versions (historical only)  
│   └── (previous iterations of editor.py)  
│
├── ROADMAP.md  
└── README.md

---

## ▶️ Running the Game

TM94 can be launched using **three different DOSBox environments**, depending on your needs.

All launchers automatically:

- mount the `TacManag` folder  
- switch to the correct drive  
- run the game executable (`TACTMAN.EXE`)  
- exit cleanly when the game closes  

---

### **Option 1 — DOSBox 0.74-3 (Standard Build)**

Recommended for normal gameplay.

1. Open:  
   `DOSBox/DOSBox-0.74-3/`
2. Run:  
   `run_tm94.bat`

---

### **Option 2 — DOSBox 0.74-3 (Debugger Build)**

Includes the DOSBox debugger for reverse engineering, breakpoints, memory inspection, etc.

1. Open:  
   `DOSBox/DOSBox-0.74-3/`
2. Run:  
   `run_tm94 - debugger.bat`

This launches:

dosbox-74-3-debug.exe


---

### **Option 3 — DOSBox-X**

A more advanced DOSBox fork with extended debugging, logging, and configuration options.

1. Open:  
   `DOSBox/DOSBox-X/`
2. Run:  
   `run_tm94.bat`

---

## 🛠️ Running the Editor

The editor is located in:

TacManag/DATA/editor.py

Run it with:

python editor.py


### Current editor capabilities

- Full parsing of TM94 DATA structures  
- Player and team data editing  
- Attribute validation  
- Saving modified data back into the game  
- Structural introspection tools  
- Experimental support for additional blocks  
- Improved error handling and data consistency checks  

The editor has evolved significantly from the early prototypes — see the `archive/` folder for historical versions.

---

## 🗃️ Archive Folder

The `archive/` directory contains older versions of the editor for historical interest.  
These files are **not used by the game** and are kept only for reference.

If desired, they can later be committed one-by-one to reconstruct a true Git history.

---

## 🧭 Roadmap

See `ROADMAP.md` for planned features and development notes.

---

## 📜 License

This project is for educational and preservation purposes only.