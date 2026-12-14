import importlib
import pkgutil
from pathlib import Path


def register_all_features(app) -> None:
    """Auto-discover and register all feature modules in python/features/."""
    pkg_dir = Path(__file__).resolve().parent
    for module_info in pkgutil.iter_modules([str(pkg_dir)]):
        if module_info.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{__name__}.{module_info.name}")
        if hasattr(mod, "register"):
            mod.register(app)