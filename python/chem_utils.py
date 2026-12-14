import re

_SUB_MAP = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_SUP_MAP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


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


def parse_shift_bounds(shift_raw) -> tuple[float, float] | None:
    """Parses single shifts ('1.56') or ranges ('1.25-1.32') into (low, high) floats."""
    if shift_raw is None:
        return None
    s = str(shift_raw).strip().replace(",", ".")
    try:
        val = float(s)
        return (val, val)
    except ValueError:
        nums = [float(x) for x in re.findall(r"-?\d+\.?\d*", s)]
        if len(nums) >= 2:
            return (min(nums[0], nums[1]), max(nums[0], nums[1]))
        if len(nums) == 1:
            return (nums[0], nums[0])
        return None