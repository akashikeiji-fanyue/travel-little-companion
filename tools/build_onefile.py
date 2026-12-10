"""把整个游戏打包成一个文件：python tools/build_onefile.py

给那些每次都是全新沙盒、只方便取一个文件的 LLM 用。生成的文件只含 ASCII 字符。
改过代码、参数或数据之后要重新运行一次；测试会检查它有没有过期。
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "little_companion_onefile.py"
MODULES = ["__init__", "storage", "engine", "__main__"]
DATA = ["config/balance.json", "data/destinations.json", "data/trip_events.json", "data/home.json"]

TEMPLATE = '''#!/usr/bin/env python3
# Little Companion (travel bird) -- single-file edition. GENERATED FILE, DO NOT EDIT.
# Source and rules: https://github.com/akashikeiji-fanyue/travel-little-companion
# Read docs/PET_RULES.md there before playing.
#
# Usage:  python little_companion_onefile.py --save pet_state.json status
# Same actions as "python -m little_companion": status adopt feed pet send mailbox write history
import json, sys, types
from pathlib import Path

_SOURCES = {sources}
_DATA = {data}


def _load():
    here = Path(__file__).resolve().parent
    pkg = types.ModuleType("little_companion")
    pkg.__path__ = []
    sys.modules["little_companion"] = pkg
    for name in {modules!r}:
        full = "little_companion" if name == "__init__" else "little_companion." + name
        mod = pkg if name == "__init__" else types.ModuleType(full)
        mod.__package__ = "little_companion"
        mod.__file__ = str(here / "little_companion" / (name + ".py"))
        sys.modules[full] = mod
        if name == "__main__":
            mod.__name__ = "little_companion.__main__"
        exec(compile(_SOURCES[name], mod.__file__, "exec"), mod.__dict__)
        if name != "__init__":
            setattr(pkg, name, mod)
        if name == "storage":
            mod.EMBEDDED_DATA = _DATA
    return sys.modules["little_companion.__main__"]


if __name__ == "__main__":
    sys.exit(_load().main())
'''


def _dict_literal(items: dict) -> str:
    body = "".join(f"    {json.dumps(k)}: {json.dumps(v)},\n" for k, v in items.items())
    return "{\n" + body + "}"


def build() -> str:
    sources = {m: (ROOT / "little_companion" / f"{m}.py").read_text(encoding="utf-8") for m in MODULES}
    data = {d: (ROOT / d).read_text(encoding="utf-8") for d in DATA}
    return TEMPLATE.format(sources=_dict_literal(sources), data=_dict_literal(data), modules=MODULES)


if __name__ == "__main__":
    OUT.write_text(build(), encoding="ascii")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
