import sys
import importlib
from contextlib import contextmanager

_CANONICAL_PREFIX = "layer4_agent.app"
_ALIAS_PREFIX = "app"

@contextmanager
def layer4_app_namespace():
    canonical_pkg = importlib.import_module(_CANONICAL_PREFIX)

    original_app = sys.modules.get(_ALIAS_PREFIX)
    sys.modules[_ALIAS_PREFIX] = canonical_pkg

    canon_dot = _CANONICAL_PREFIX + "."
    alias_dot = _ALIAS_PREFIX + "."

    for name, mod in list(sys.modules.items()):
        if name.startswith(canon_dot):
            alias = _ALIAS_PREFIX + "." + name[len(canon_dot):]
            if alias not in sys.modules:
                sys.modules[alias] = mod

    try:
        yield
    finally:
        # Step 2: mirror anything freshly loaded ONLY under the alias back
        # into the canonical namespace, before we tear the alias down.
        for name, mod in list(sys.modules.items()):
            if name.startswith(alias_dot):
                canonical_name = canon_dot + name[len(alias_dot):]
                if canonical_name not in sys.modules:
                    sys.modules[canonical_name] = mod

        # Step 3: strip every 'app' / 'app.*' key touched in this context —
        # including ones created fresh inside the block — then restore
        # whatever 'app' pointed to before we started (if anything).
        for name in list(sys.modules.keys()):
            if name == _ALIAS_PREFIX or name.startswith(alias_dot):
                sys.modules.pop(name, None)

        if original_app is not None:
            sys.modules[_ALIAS_PREFIX] = original_app