"""Read the same packaged resources for the installer and CLI recipes."""

from collections.abc import Iterator
from importlib.resources import files
from importlib.resources.abc import Traversable

NAME = "vsm-scenarios"


def _resources() -> Traversable:
    return files("vsm").joinpath("skills", NAME)


def _walk(root: Traversable, prefix: str = "") -> Iterator[tuple[str, bytes]]:
    for item in sorted(root.iterdir(), key=lambda entry: entry.name):
        name = prefix + item.name
        if item.name.startswith((".", "__")):
            continue
        if item.is_dir():
            yield from _walk(item, name + "/")
        elif item.name.endswith((".md", ".py")):
            yield name, item.read_bytes()


def bundle() -> dict[str, bytes]:
    return dict(_walk(_resources()))


def recipes() -> Iterator[tuple[str, str]]:
    for item in _resources().joinpath("recipes").iterdir():
        if item.name.endswith(".py"):
            yield item.name.removesuffix(".py"), item.read_text(encoding="utf-8")
