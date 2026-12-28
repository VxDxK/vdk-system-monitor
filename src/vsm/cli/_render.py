"""Deterministic plain-text documentation, without target access."""

from __future__ import annotations

import inspect

from vsm.cli._catalogue import Entry
from vsm.cli._source import source_docs
from vsm.cli._usage import api_facts, constructor, parameter_facts


def parameters(cls: type) -> list[str]:
    result = []
    for item in parameter_facts(cls):
        default = "required" if item["required"] else "optional"
        if "default" in item:
            default = f"default: {item['default']}"
        elif item.get("default_factory"):
            default = "default factory (not evaluated)"
        result.append(f"  {item['name']}: {item['type']} ({default})")
        if item["description"]:
            result.append("    " + item["description"].replace("\n", "\n    "))
    return result


def _usage(data: dict, *, full: bool) -> list[str]:
    lines = []
    for member in data["methods"].values():
        lines.append(member["signature"])
        if full and member["description"]:
            lines.append(member["description"])
    if "members" in data:
        lines.append("Members: " + ", ".join(data["members"]))
    for call in data.get("calls", ()):
        lines.append(f"{call['example']}\nResult: {call['result']}")
    return lines


def detail(entry: Entry) -> str:
    lines = [f"{entry.category}: {entry.name}", entry.documentation]
    cls = entry.implementation
    if entry.source is not None:
        lines.append(entry.source.rstrip())
    if cls is None:
        return "\n\n".join(lines)
    data = facts(entry)
    lines += [f"Import: {data['import']}", f"Signature: {data['signature']}"]
    if data.get("parameters"):
        lines.append("Parameters:\n" + "\n".join(parameters(cls)))
    if entry.category in ("actions", "connections", "processors"):
        for base in cls.__mro__[1:-1]:
            doc = source_docs(base).description
            if doc:
                lines.append(f"Shared behavior ({base.__name__}):\n{inspect.cleandoc(doc)}")
    if entry.category == "processors":
        from vsm.processing import Params

        lines.append("Processing options:\n" + "\n".join(parameters(Params)))
        lines.append(source_docs(Params).description)
        lines.append("from vsm.processing import Params")
    if data.get("calls"):
        lines.append("Example calls with required variables already bound")
    lines.extend(_usage(data, full=True))
    return "\n\n".join(lines)


def listing(category: str, items: list[Entry], *, brief: bool) -> str:
    lines = [category + ":"]
    lines.extend(item.name if brief else f"  {item.name}: {item.summary}" for item in items)
    if not items:
        lines.append("  No matching capabilities.")
    return "\n".join(lines) + "\n"


def facts(entry: Entry) -> dict[str, object]:
    from vsm.cli._relations import related

    data = {"name": entry.name, "category": entry.category, "summary": entry.summary}
    if entry.implementation is not None:
        data.update(api_facts(entry))
    links = related(entry)
    if links is not None:
        category, names = links
        data["related"] = {category: list(names)}
    if entry.source is not None:
        data["source"] = entry.source
    return data


def compact(entry: Entry) -> str:
    data = facts(entry)
    lines = [f"{entry.category}: {entry.name}", entry.summary]
    if entry.implementation is not None:
        lines.extend([str(data["import"]), str(data["signature"])])
        lines.extend(_usage(data, full=False))
        lines.extend(
            f"{category}: {', '.join(names) or 'none registered'}"
            for category, names in data.get("related", {}).items()
        )
    if entry.category in ("actions", "connections", "processors") and isinstance(
        entry.implementation, type
    ):
        notes = [
            paragraph.replace("\n", " ")
            for doc in (
                entry.documentation,
                *(source_docs(base).description for base in entry.implementation.__mro__[1:-1]),
            )
            for paragraph in doc.split("\n\n")
            if paragraph and paragraph != entry.summary
        ]
        lines.extend(notes[:2])
    if entry.source is not None:
        lines.append(entry.source.rstrip())
    return "\n".join(lines)


def related_text(entry: Entry) -> str:
    from vsm.cli._catalogue import entries
    from vsm.cli._relations import related

    category, names = related(entry)
    registered = {item.name: item for item in entries(category)} if names else {}
    lines = [f"Related {category}:"]
    lines.extend(f"  {name}: {facts(registered[name])['import']}" for name in names)
    if not names:
        lines.append("  None registered.")
    for name in names:
        action, processor = (
            (entry, registered[name]) if category == "processors" else (registered[name], entry)
        )
        action_call = constructor(action.implementation)
        if hasattr(action.implementation, "open"):
            lines.append(
                f"async with device.use({action_call}) as capture:\n    ...  # run workload here\nsource = capture.log"
            )
        else:
            lines.append(f"source = await device.do({action_call})")
        lines.extend(
            [
                "from vsm.processing import Params, process",
                f"datasets = await process({constructor(processor.implementation)}, source, params=Params())",
                "from vsm.output.charts import export_charts",
                'export_charts(datasets, run.output / "charts.html")',
            ]
        )
    return "\n".join(lines)
