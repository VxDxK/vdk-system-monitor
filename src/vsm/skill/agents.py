"""Standard skill search directories for supported clients."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Agent:
    project: str
    home: str

    def roots(self, project: Path) -> tuple[Path, Path]:
        user = Path.home() / self.home
        if self.project == ".opencode":
            config = os.environ.get("XDG_CONFIG_HOME")
            if config:
                user = Path(config) / "opencode"
        return user / "skills", project / self.project / "skills"


AGENTS = {
    "opencode": Agent(".opencode", ".config/opencode"),
    "codex": Agent(".agents", ".agents"),
    "claude": Agent(".claude", ".claude"),
}


def discovery_roots(agent: str, project: Path) -> set[Path]:
    names = AGENTS if agent == "opencode" else (agent,)
    return {
        root
        for name in names
        for directory in (project, *project.parents)
        for root in AGENTS[name].roots(directory)
    }
