import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def find_file(filename: str) -> Path:
    candidates = [
        BASE_DIR / "data" / filename,
        BASE_DIR / filename,
        Path(__file__).resolve().parent / filename,
    ]
    for path in candidates:
        if path.exists():
            return path
    matches = list(BASE_DIR.rglob(filename))
    if matches:
        return matches[0]
    found = [str(p.relative_to(BASE_DIR)) for p in BASE_DIR.rglob("*.sqlite")]
    raise FileNotFoundError(
        f"Could not find {filename} under {BASE_DIR}. Found .sqlite files: {found}"
    )


UPDATED_DB = find_file("nmr_impurities_updated.sqlite")
ORIGINAL_DB = find_file("nmr_impurities.sqlite")

print(f"Using updated DB:  {UPDATED_DB}")
print(f"Using original DB: {ORIGINAL_DB}")

conn = sqlite3.connect(UPDATED_DB)
cur = conn.cursor()

# 1. Add `source` column if missing
shift_cols = [r[1] for r in cur.execute("PRAGMA table_info(shifts)")]
prop_cols = [r[1] for r in cur.execute("PRAGMA table_info(properties)")]

if "source" not in shift_cols:
    cur.execute("ALTER TABLE shifts ADD COLUMN source TEXT")
if "source" not in prop_cols:
    cur.execute("ALTER TABLE properties ADD COLUMN source TEXT")

# 2. Load original Fulmer et al. (2010) shift entries
orig_conn = sqlite3.connect(ORIGINAL_DB)
fulmer_rows = set(
    orig_conn.execute(
        "SELECT impurity, atom_group, multiplicity, solvent, shift, nucleus, cas_number FROM shifts"
    ).fetchall()
)
orig_conn.close()

# 3. Tag each row in shifts
rows = cur.execute(
    "SELECT rowid, impurity, atom_group, multiplicity, solvent, shift, nucleus, cas_number FROM shifts"
).fetchall()

for row in rows:
    rowid, key = row[0], row[1:]
    src = "Fulmer et al., 2010" if key in fulmer_rows else "Babij et al., 2016"
    cur.execute("UPDATE shifts SET source = ? WHERE rowid = ?", (src, rowid))

# 4. Sync properties.source from shifts.source
cur.execute("""
    UPDATE properties
    SET source = (
        SELECT GROUP_CONCAT(DISTINCT s.source)
        FROM shifts s
        WHERE s.cas_number = properties.cas_number
    )
""")

conn.commit()

print("\nUpdated row counts by source:")
for src, cnt in cur.execute("SELECT source, COUNT(*) FROM shifts GROUP BY source"):
    print(f"  {src}: {cnt}")

conn.close()