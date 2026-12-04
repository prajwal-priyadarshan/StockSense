"""The prompts sent to the model, kept as versioned files. Changing what a prompt says means
adding `<id>@v<n+1>.md`, so whatever a model produced can be traced to the words that asked for
it."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_FOLDER = Path(__file__).resolve().parent
_NAME = re.compile(r"^(?P<id>.+)@v(?P<version>\d+)\.md$")


@dataclass(frozen=True)
class Prompt:
    prompt_id: str
    version: int
    text: str


def load_prompt(prompt_id: str) -> Prompt:
    """The newest version of a prompt."""
    versions = {
        int(match["version"]): path
        for path in _FOLDER.glob("*.md")
        if (match := _NAME.match(path.name)) and match["id"] == prompt_id
    }
    if not versions:
        raise LookupError(f"no prompt called {prompt_id}")
    newest = max(versions)
    return Prompt(prompt_id, newest, versions[newest].read_text(encoding="utf-8").strip())
