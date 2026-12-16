"""Enterprise services package (preserving legacy services.py exports)."""

import importlib.util
from pathlib import Path

_legacy_path = Path(__file__).resolve().parent.parent / 'services.py'
if _legacy_path.exists():
    _spec = importlib.util.spec_from_file_location('apps.enterprise._legacy_services', _legacy_path)
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    for _name in dir(_mod):
        if not _name.startswith('_'):
            globals()[_name] = getattr(_mod, _name)
