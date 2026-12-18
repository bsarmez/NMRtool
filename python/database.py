import sqlite3
import sys
from pathlib import Path

from chem_utils import parse_shift_bounds


class NMRDatabase:
    def __init__(self, db_path: str | Path | None = None):
        if db_path is None:
            if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
                base_dir = Path(sys._MEIPASS)
            else:
                base_dir = Path(__file__).resolve().parent
            self.db_path = base_dir / "data" / "nmr_impurities_updated.sqlite"
        else:
            self.db_path = Path(db_path)

        if not self.db_path.exists():
            raise FileNotFoundError(f"Database file not found at: {self.db_path}")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _has_source_column(
        self,
        table: str = "shifts",
        conn: sqlite3.Connection | None = None,
    ) -> bool:
        if table not in {"shifts", "properties"}:
            raise ValueError(f"Unsupported table name: {table}")
        if conn is not None:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
            return "source" in cols
        with self._connect() as tmp_conn:
            cols = [r[1] for r in tmp_conn.execute(f"PRAGMA table_info({table})")]
            return "source" in cols

    def get_solvents(self) -> list[str]:
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT solvent FROM shifts WHERE solvent IS NOT NULL ORDER BY solvent")
            return [row[0] for row in cursor.fetchall()]

    def search_shifts(self, nucleus: str, solvent: str, target_shift: float, tolerance: float) -> list[tuple]:
        low = target_shift - tolerance
        high = target_shift + tolerance

        with self._connect() as conn:
            has_source = self._has_source_column("shifts", conn)
            source_expr = (
                "COALESCE(source, 'Fulmer et al., 2010')"
                if has_source
                else "'Fulmer et al., 2010'"
            )
            query = f"""
                SELECT impurity, atom_group, multiplicity, shift, cas_number, {source_expr}
                FROM shifts
                WHERE nucleus = ? AND solvent = ? AND impurity IS NOT NULL
            """
            cursor = conn.cursor()
            cursor.execute(query, (nucleus, solvent))
            rows = cursor.fetchall()

        matched = []
        for row in rows:
            bounds = parse_shift_bounds(row[3])
            if bounds is None:
                continue
            s_low, s_high = bounds
            # Match if the shift or shift range overlaps [target - tol, target + tol]
            if s_high >= low and s_low <= high:
                midpoint = (s_low + s_high) / 2.0
                matched.append((midpoint, row))

        matched.sort(key=lambda item: item[0])
        return [item[1] for item in matched]

    def get_impurity_shifts(self, impurity_name: str, solvent: str, nucleus: str) -> list[tuple]:
        with self._connect() as conn:
            has_source = self._has_source_column("shifts", conn)
            source_expr = (
                "COALESCE(source, 'Fulmer et al., 2010')"
                if has_source
                else "'Fulmer et al., 2010'"
            )
            query = f"""
                SELECT atom_group, multiplicity, shift, {source_expr}
                FROM shifts
                WHERE impurity = ? AND solvent = ? AND nucleus = ?
            """
            cursor = conn.cursor()
            cursor.execute(query, (impurity_name, solvent, nucleus))
            return cursor.fetchall()

    def get_properties(self, cas_number: str | None) -> dict | None:
        if not cas_number:
            return None
        with self._connect() as conn:
            has_source = self._has_source_column("properties", conn)
            source_expr = (
                "COALESCE(source, 'Fulmer et al., 2010')"
                if has_source
                else "'Fulmer et al., 2010'"
            )
            query = f"""
                SELECT formula, melting_point, boiling_point, density, flash_point, structure_image, {source_expr}
                FROM properties
                WHERE cas_number = ?
            """
            cursor = conn.cursor()
            cursor.execute(query, (cas_number,))
            row = cursor.fetchone()
            if not row:
                return None
            return {
                "formula": row[0],
                "melting_point": row[1],
                "boiling_point": row[2],
                "density": row[3],
                "flash_point": row[4],
                "image_blob": row[5],
                "source": row[6],
            }