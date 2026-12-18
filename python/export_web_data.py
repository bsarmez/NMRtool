import base64
import json
import shutil
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def find_file(filename: str) -> Path:
    candidates = [
        BASE_DIR / filename,
        BASE_DIR / "data" / filename,
        Path(__file__).resolve().parent / filename,
    ]
    for path in candidates:
        if path.exists():
            return path
    matches = list(BASE_DIR.rglob(filename))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"Could not find {filename} under {BASE_DIR}")


def find_stylesheet(template_html: Path, output_html: Path, filename: str = "styles.css") -> Path | None:
    candidates = [
        template_html.parent / filename,
        BASE_DIR / filename,
        BASE_DIR / "data" / filename,
        Path(__file__).resolve().parent / filename,
        output_html.parent / filename,
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def export_sqlite_to_web(db_path: Path, template_html: Path, output_html: Path) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    shift_cols = [r[1] for r in cur.execute("PRAGMA table_info(shifts)")]
    has_source = "source" in shift_cols

    if has_source:
        rows = cur.execute("""
            SELECT impurity, solvent, nucleus, atom_group, multiplicity, shift, cas_number,
                   COALESCE(source, 'Fulmer et al., 2010')
            FROM shifts
            WHERE shift IS NOT NULL
        """).fetchall()
    else:
        rows = cur.execute("""
            SELECT impurity, solvent, nucleus, atom_group, multiplicity, shift, cas_number,
                   'Fulmer et al., 2010'
            FROM shifts
            WHERE shift IS NOT NULL
        """).fetchall()

    shifts = []
    source_counts = {}
    for imp, solv, nuc, grp, mult, shift, cas, src in rows:
        shifts.append({
            "impurity": imp,
            "solvent": solv,
            "nucleus": nuc,
            "atom_group": grp,
            "multiplicity": mult,
            "shift": shift,
            "cas_number": cas,
            "source": src,
        })
        source_counts[src] = source_counts.get(src, 0) + 1

    prop_rows = cur.execute("""
        SELECT cas_number, formula, melting_point, boiling_point, density, flash_point, structure_image
        FROM properties
    """).fetchall()
    conn.close()

    properties = {}
    for cas, formula, mp, bp, dens, fp, img_blob in prop_rows:
        if not cas:
            continue
        img_uri = ""
        if img_blob:
            b64 = base64.b64encode(img_blob).decode("ascii")
            img_uri = f"data:image/png;base64,{b64}"
        properties[cas] = {
            "formula": formula or "",
            "melting_point": mp or "",
            "boiling_point": bp or "",
            "density": dens or "",
            "flash_point": fp or "",
            "image": img_uri,
        }

    payload = json.dumps({"shifts": shifts, "properties": properties}, ensure_ascii=False)

    html = template_html.read_text(encoding="utf-8")
    placeholder = "__NMR_DATA_PLACEHOLDER__"
    if placeholder not in html:
        raise ValueError(f"Placeholder {placeholder} not found in {template_html}")

    output_html.parent.mkdir(parents=True, exist_ok=True)
    output_html.write_text(html.replace(placeholder, payload), encoding="utf-8")

    css_src = find_stylesheet(template_html, output_html, "styles.css")
    css_dst = output_html.parent / "styles.css"
    css_status = "WARNING: styles.css not found (make sure it sits next to nmr_template.html or in docs/)"
    if css_src is not None:
        if css_src.resolve() != css_dst.resolve():
            shutil.copy2(css_src, css_dst)
            css_status = f"Stylesheet copied: {css_src} -> {css_dst}"
        else:
            css_status = f"Stylesheet in place: {css_dst}"

    print(f"Database read:   {db_path}")
    print(f"Template used:   {template_html}")
    print(f"HTML written to: {output_html}")
    print(css_status)
    print(f"Exported shifts by source: {source_counts}")


if __name__ == "__main__":
    db_file = find_file("nmr_impurities_updated.sqlite")
    tpl_file = find_file("nmr_template.html")
    out_file = BASE_DIR / "docs" / "index.html"
    export_sqlite_to_web(db_file, tpl_file, out_file)
