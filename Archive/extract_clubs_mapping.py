import os

CLUBS_PATH = "CLUBS.DAT"
RECORD_SIZE = 0x20   # 32 bytes per club record (TM94)
NAME_OFFSET = 0x00
NAME_LEN = 20

def read_name(rec):
    raw = rec[NAME_OFFSET:NAME_OFFSET+NAME_LEN]
    return raw.rstrip(b"\x00 ").decode("ascii", errors="ignore")

def main():
    if not os.path.exists(CLUBS_PATH):
        print("CLUBS.DAT not found")
        return

    with open(CLUBS_PATH, "rb") as f:
        data = f.read()

    total = len(data) // RECORD_SIZE
    print(f"Total CLUBS records: {total}\n")

    for idx in range(total):
        rec = data[idx*RECORD_SIZE:(idx+1)*RECORD_SIZE]
        name = read_name(rec)
        if name:
            print(f"{idx:03d}  {name}")

if __name__ == "__main__":
    main()
