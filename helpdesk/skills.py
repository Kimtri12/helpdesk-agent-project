"""Tính năng 5: nạp Skill theo ba mức (progressive disclosure).

1. name + description của mọi Skill luôn nằm trong system prompt.
2. Thân SKILL.md chỉ vào context khi model gọi load_skill.
3. scripts/ do harness chạy ở bước kiểm; mã nguồn không vào context.
"""

from __future__ import annotations

import importlib.util
import re
from functools import lru_cache
from pathlib import Path
from types import ModuleType


class SkillLibrary:
    def __init__(self, root: Path):
        self.root = root
        self.skills: dict[str, tuple[str, str]] = {}  # name -> (description, body)
        for path in sorted(root.glob("*/SKILL.md")):
            _, front, body = path.read_text(encoding="utf-8").split("---", 2)
            meta = dict(re.findall(r"^(name|description): (.+)$", front, re.M))
            self.skills[meta["name"]] = (meta["description"], body.strip())

    def catalog(self) -> str:
        return "\n".join(f"- {name}: {desc}" for name, (desc, _) in self.skills.items())

    def body(self, name: str) -> str | None:
        return self.skills[name][1] if name in self.skills else None


@lru_cache(maxsize=None)
def load_script(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
