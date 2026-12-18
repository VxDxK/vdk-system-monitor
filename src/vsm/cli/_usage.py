"""Public Python usage shared by text examples and structured docs."""

import inspect
from annotationlib import Format
from collections.abc import Callable
from dataclasses import MISSING, fields, is_dataclass
from enum import Enum
from typing import is_protocol

from vsm.cli._catalogue import Entry
from vsm.cli._source import parameter_docs


def _signature(value: Callable) -> inspect.Signature:
    shape = inspect.signature(value, annotation_format=Format.STRING)
    params = list(shape.parameters.values())
    if params and params[0].name in ("self", "cls"):
        shape = shape.replace(parameters=params[1:])
    return shape


def parameter_facts(value: Callable) -> list[dict]:
    docs = parameter_docs(value) if isinstance(value, type) else {}
    factories = (
        {field.name for field in fields(value) if field.default_factory is not MISSING}
        if is_dataclass(value)
        else set()
    )
    result = []
    for name, param in _signature(value).parameters.items():
        if name.startswith("_"):
            continue
        required = param.default is param.empty and param.kind not in (
            param.VAR_POSITIONAL,
            param.VAR_KEYWORD,
        )
        item = {
            "name": name,
            "kind": param.kind.name,
            "required": required,
            "type": None if param.annotation is param.empty else str(param.annotation),
            "description": docs.get(name, ""),
        }
        if name in factories:
            item["default_factory"] = True
        elif param.default is not param.empty:
            item["default"] = repr(param.default)
        result.append(item)
    return result


def constructor(value: Callable) -> str:
    args = [
        name if p.kind == p.POSITIONAL_ONLY else f"{name}={name}"
        for name, p in _signature(value).parameters.items()
        if p.default is p.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)
    ]
    return f"{value.__name__}({', '.join(args)})"


def _method(value: type, name: str) -> dict:
    raw = inspect.getattr_static(value, name)
    member = raw.fget if isinstance(raw, property) else getattr(value, name)
    shape = _signature(member)
    result = str(shape.return_annotation)
    if isinstance(raw, property):
        kind = "property"
        display = f"{name}: {result}"
    else:
        kind = "classmethod" if isinstance(raw, classmethod) else "method"
        display = name + str(shape)
        if inspect.iscoroutinefunction(member):
            display = "await " + display
        elif "AbstractAsyncContextManager[" in result:
            display = "async with " + display
    return {
        "kind": kind,
        "signature": display,
        "result": result,
        "parameters": parameter_facts(member),
        "description": inspect.getdoc(member) or "",
    }


def _return_type(method: Callable, *, scoped: bool = False) -> str:
    result = str(_signature(method).return_annotation)
    if scoped and result.startswith("AbstractAsyncContextManager["):
        return result.removeprefix("AbstractAsyncContextManager[")[:-1]
    return result


def _calls(entry: Entry) -> list[dict[str, str]]:
    value = entry.implementation
    call = constructor(value)
    calls = []
    if entry.category == "actions":
        if hasattr(value, "run"):
            calls.append(
                {"example": f"result = await device.do({call})", "result": _return_type(value.run)}
            )
        if hasattr(value, "open"):
            calls.append(
                {
                    "example": f"async with device.use({call}) as resource:\n    ...",
                    "result": _return_type(value.open, scoped=True),
                }
            )
    elif entry.category == "connections":
        calls.append({"example": f"device = await run.connect({call})", "result": "Device"})
    elif entry.category == "processors":
        calls.append(
            {
                "example": f"datasets = {call}.process(source, params=Params())",
                "result": _return_type(value.process),
            }
        )
    elif inspect.isfunction(value):
        prefix = "await " if inspect.iscoroutinefunction(value) else ""
        calls.append({"example": prefix + call, "result": str(_signature(value).return_annotation)})
    return calls


def api_facts(entry: Entry) -> dict:
    value = entry.implementation
    data = {"import": f"from {value.__module__} import {value.__name__}"}
    if entry.category == "errors":
        data.update(kind="exception", signature=value.__name__)
    elif isinstance(value, type) and issubclass(value, Enum):
        data.update(
            kind="enum", signature=value.__name__, members=[member.name for member in value]
        )
    elif is_protocol(value):
        data.update(kind="protocol", signature=value.__name__)
    else:
        data.update(
            kind="class" if isinstance(value, type) else "function",
            signature=value.__name__ + str(_signature(value)),
            parameters=parameter_facts(value),
            calls=_calls(entry),
        )
    data["methods"] = {name: _method(value, name) for name in entry.methods}
    return data
