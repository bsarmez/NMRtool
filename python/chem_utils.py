import re

_SUB_MAP = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_SUP_MAP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")

CITATIONS = {
    "fulmer2010": {
        "short": "Fulmer et al., 2010",
        "acs": (
            "Fulmer, G. R.; Miller, A. J. M.; Sherden, N. H.; Gottlieb, H. E.; "
            "Nudelman, A.; Stoltz, B. M.; Bercaw, J. E.; Goldberg, K. I. "
            "NMR Chemical Shifts of Trace Impurities: Common Laboratory Solvents, "
            "Organics, and Gases in Deuterated Solvents Relevant to the Organometallic Chemist. "
            "Organometallics 2010, 29 (9), 2176–2179. https://doi.org/10.1021/om100106e"
        ),
        "acs_html": (
            "Fulmer, G. R.; Miller, A. J. M.; Sherden, N. H.; Gottlieb, H. E.; "
            "Nudelman, A.; Stoltz, B. M.; Bercaw, J. E.; Goldberg, K. I. "
            "NMR Chemical Shifts of Trace Impurities: Common Laboratory Solvents, "
            "Organics, and Gases in Deuterated Solvents Relevant to the Organometallic Chemist. "
            "<i>Organometallics</i> <b>2010</b>, <i>29</i> (9), 2176–2179. "
            '<a href="https://doi.org/10.1021/om100106e">https://doi.org/10.1021/om100106e</a>'
        ),
    },
    "babij2016": {
        "short": "Babij et al., 2016",
        "acs": (
            "Babij, N. R.; McCusker, E. O.; Whiteker, G. T.; Canturk, B.; Choy, N.; "
            "Creemer, L. C.; De Amicis, C. V.; Hewlett, N. M.; Johnson, P. L.; "
            "Knobelsdorf, J. A.; Li, F.; Lorsbach, B. A.; Nugent, B. M.; Ryan, S. J.; "
            "Smith, M. R.; Yang, Q. NMR Chemical Shifts of Trace Impurities: "
            "Industrially Preferred Solvents Used in Process and Green Chemistry. "
            "Org. Process Res. Dev. 2016, 20 (3), 661–667. https://doi.org/10.1021/acs.oprd.5b00417"
        ),
        "acs_html": (
            "Babij, N. R.; McCusker, E. O.; Whiteker, G. T.; Canturk, B.; Choy, N.; "
            "Creemer, L. C.; De Amicis, C. V.; Hewlett, N. M.; Johnson, P. L.; "
            "Knobelsdorf, J. A.; Li, F.; Lorsbach, B. A.; Nugent, B. M.; Ryan, S. J.; "
            "Smith, M. R.; Yang, Q. NMR Chemical Shifts of Trace Impurities: "
            "Industrially Preferred Solvents Used in Process and Green Chemistry. "
            "<i>Org. Process Res. Dev.</i> <b>2016</b>, <i>20</i> (3), 661–667. "
            '<a href="https://doi.org/10.1021/acs.oprd.5b00417">https://doi.org/10.1021/acs.oprd.5b00417</a>'
        ),
    },
}


def resolve_citation(raw_source: str | None) -> dict[str, str]:
    s = (raw_source or "").lower()
    return CITATIONS["babij2016"] if "babij" in s else CITATIONS["fulmer2010"]

def to_subscript(text: str) -> str:
    return text.translate(_SUB_MAP) if text else ""


def to_superscript(text: str) -> str:
    return text.translate(_SUP_MAP) if text else ""


def format_atom_group(text: str) -> str:
    """
    Converts stoichiometric counts to subscripts (CH2 -> CH₂) while preserving
    parenthetical positional indicators like (2,3) or (1,4) in normal text.
    """
    if not text:
        return ""
    parts = re.split(r"(\([^)]+\))", text)
    return "".join(
        part if (part.startswith("(") and part.endswith(")")) else to_subscript(part)
        for part in parts
    )


def parse_shift_bounds(raw: str | None) -> tuple[float, float] | None:
    """Parse a single shift ('1.56') or range ('7.47-7.37', '1.25–1.32') into (min, max)."""
    if raw is None:
        return None
    s = str(raw).strip().replace(",", ".")
    if not s:
        return None

    # Split only on dashes immediately following a digit so negative shifts stay intact
    chunks = re.sub(r"(\d)\s*[-–—−]\s*", r"\1|", s).split("|")
    nums: list[float] = []
    for chunk in chunks:
        m = re.search(r"-?\d+(?:\.\d+)?", chunk)
        if m:
            nums.append(float(m.group(0)))

    if not nums:
        return None
    if len(nums) == 1:
        return (nums[0], nums[0])
    return (min(nums[0], nums[1]), max(nums[0], nums[1]))

