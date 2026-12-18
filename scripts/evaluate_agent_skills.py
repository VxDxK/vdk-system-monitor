"""Prepare and review paired agent submissions without running generated scripts."""

import argparse
import ast
import inspect
import json
from importlib import import_module
from importlib.metadata import version
from pathlib import Path

import vsm

CASES = json.loads(Path(__file__).with_name("agent_skill_cases.json").read_text(encoding="utf-8"))
ARMS = ("A", "B")


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=False)
    write_json(
        root / "session.json", {"client": "", "model": "", "wheel": "", "vsm": version("vsm")}
    )
    for arm in ARMS:
        reviews = root / "reviews" / arm
        reviews.mkdir(parents=True)
        for case in CASES:
            name = f"{case['id']:02}"
            workspace = root / arm / name
            workspace.mkdir(parents=True)
            (workspace / "prompt.txt").write_text(case["prompt"] + "\n", encoding="utf-8")
            write_json(
                reviews / f"{name}.json",
                {
                    "criterion": case["criterion"],
                    "verdict": "pending",
                    "skill_loaded": None,
                    "docs_calls": [],
                    "corrections": None,
                    "execution": "untested",
                    "notes": "",
                },
            )


def public_module(name: str):
    # Restrict inspection to modules shipped by the installed vsm package.
    parts = name.split(".")
    if parts[0] != "vsm" or any(part.startswith("_") for part in parts):
        return None
    path = Path(vsm.__file__).parent.joinpath(*parts[1:])
    if len(parts) == 1 or path.with_suffix(".py").is_file() or (path / "__init__.py").is_file():
        return import_module(name)
    return None


class DatasetChecks(ast.NodeVisitor):
    """Recognize common Dataset bindings in a single lexical scope."""

    def __init__(self, symbols, issues):
        self.symbols = symbols
        self.issues = issues
        self.groups = set()
        self.items = set()

    def visit_FunctionDef(self, node):
        local = DatasetChecks(self.symbols, self.issues)
        for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs):
            if local.is_dataset_type(arg.annotation):
                local.items.add(arg.arg)
        local.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def is_dataset_type(self, node):
        from vsm.processing import Dataset

        return isinstance(node, ast.Name) and self.symbols.get(node.id) is Dataset

    def is_item(self, node):
        if isinstance(node, ast.Name):
            return node.id in self.items
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
            return node.value.id in self.groups and not isinstance(node.slice, ast.Slice)
        if isinstance(node, ast.Call):
            return self.is_dataset_type(node.func) or (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "from_csv"
                and self.is_dataset_type(node.func.value)
            )
        return False

    def visit_Assign(self, node):
        from vsm.processing import process

        self.generic_visit(node)
        call = node.value.value if isinstance(node.value, ast.Await) else node.value
        group = (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and self.symbols.get(call.func.id) is process
        )
        item = self.is_item(node.value)
        for target in node.targets:
            if isinstance(target, ast.Name):
                self.groups.discard(target.id)
                self.items.discard(target.id)
                if group:
                    self.groups.add(target.id)
                if item:
                    self.items.add(target.id)

    def visit_For(self, node):
        target, source = node.target, node.iter
        if (
            isinstance(source, ast.Call)
            and isinstance(source.func, ast.Name)
            and source.func.id == "enumerate"
            and source.args
            and isinstance(target, ast.Tuple)
            and len(target.elts) == 2
        ):
            target, source = target.elts[1], source.args[0]
        if isinstance(target, ast.Name):
            self.items.discard(target.id)
            if isinstance(source, ast.Name) and source.id in self.groups:
                self.items.add(target.id)
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if node.attr == "name" and self.is_item(node.value):
            self.issues.append(
                f"{node.lineno}: review Dataset.name (use data_label or group_label)"
            )
        self.generic_visit(node)


def inspect_source(source: str) -> list[str]:
    try:
        tree = ast.parse(source)
        compile(tree, "scenario.py", "exec")
    except (SyntaxError, ValueError) as error:
        return [f"syntax: {error}"]
    issues = []
    symbols = {}
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        for alias in node.names:
            module = node.module if isinstance(node, ast.ImportFrom) else alias.name
            if not module or module.split(".")[0] != "vsm":
                continue
            value = public_module(module)
            if value is None:
                issues.append(f"{node.lineno}: unknown or private module {module}")
            elif isinstance(node, ast.ImportFrom):
                if alias.name == "*":
                    issues.append(f"{node.lineno}: review wildcard import")
                elif hasattr(value, alias.name):
                    symbols[alias.asname or alias.name] = getattr(value, alias.name)
                elif public_module(f"{module}.{alias.name}") is None:
                    issues.append(f"{node.lineno}: missing {module}.{alias.name}")
            elif alias.asname:
                symbols[alias.asname] = value

    DatasetChecks(symbols, issues).visit(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncWith):
            for item in node.items:
                context = item.context_expr
                if not (
                    isinstance(context, ast.Call)
                    and isinstance(context.func, ast.Attribute)
                    and context.func.attr == "use"
                    and isinstance(item.optional_vars, ast.Name)
                ):
                    continue
                for child in ast.walk(node):
                    if (
                        isinstance(child, ast.Attribute)
                        and child.attr == "log"
                        and isinstance(child.value, ast.Name)
                        and child.value.id == item.optional_vars.id
                    ):
                        issues.append(f"{child.lineno}: review log access before scope exit")
        if not isinstance(node, ast.Call):
            continue
        target = None
        if isinstance(node.func, ast.Name):
            target = symbols.get(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name):
                owner = symbols.get(node.func.value.id)
                if owner is not None and not node.func.attr.startswith("_"):
                    target = getattr(owner, node.func.attr, None)
            parent = parents.get(node)
            if node.func.attr == "use" and not isinstance(parent, (ast.withitem, ast.Call)):
                issues.append(f"{node.lineno}: review device.use scope")
            if node.func.attr in ("do", "connect", "wait") and isinstance(
                parent, (ast.Assign, ast.Expr)
            ):
                issues.append(f"{node.lineno}: review missing await on {node.func.attr}")
        if (
            not callable(target)
            or any(isinstance(arg, ast.Starred) for arg in node.args)
            or any(keyword.arg is None for keyword in node.keywords)
        ):
            continue
        try:
            shape = inspect.signature(target)
        except ValueError, TypeError:
            continue
        try:
            shape.bind(*node.args, **{keyword.arg: keyword.value for keyword in node.keywords})
        except TypeError as error:
            issues.append(f"{node.lineno}: {ast.unparse(node.func)}: {error}")
    return issues


def check(root: Path) -> list[dict]:
    results = []
    for arm in ARMS:
        for case in CASES:
            name = f"{case['id']:02}"
            folder = root / arm / name
            script = folder / "scenario.py"
            response = folder / "response.md"
            source = script.read_text(encoding="utf-8") if script.is_file() else ""
            text = response.read_text(encoding="utf-8") if response.is_file() else ""
            submitted = bool(source.strip() or text.strip())
            issues = inspect_source(source) if source.strip() else []
            if submitted and not source.strip() and case["id"] != 20:
                issues.append("review missing script")
            results.append({"arm": arm, "case": name, "submitted": submitted, "issues": issues})
    write_json(root / "checks.json", results)
    return results


def report(root: Path, results: list[dict]) -> str:
    session = json.loads((root / "session.json").read_text(encoding="utf-8"))
    lines = [
        "# vsm agent evaluation",
        "",
        " · ".join(f"{key} {value or 'unspecified'}" for key, value in session.items()),
        "",
        "| Case | A (CLI) | B (CLI and Skill) |",
        "|---|---|---|",
    ]
    scores = {arm: [] for arm in ARMS}
    for result in results:
        arm, name = result["arm"], result["case"]
        path = root / "reviews" / arm / f"{name}.json"
        review = json.loads(path.read_text(encoding="utf-8"))
        verdict = review["verdict"]
        if verdict not in ("pass", "fail", "pending"):
            raise ValueError(f"{path}: invalid verdict")
        if not result["submitted"]:
            verdict = "missing"
        elif result["issues"] and verdict == "pass" and not review["notes"].strip():
            verdict = "pending"
        scores[arm].append(verdict)
    for case, a, b in zip(CASES, scores["A"], scores["B"], strict=True):
        lines.append(f"| {case['id']} | {a} | {b} |")
    for arm, values in scores.items():
        flagged = sum(bool(item["issues"]) for item in results if item["arm"] == arm)
        lines.extend(
            [
                "",
                (
                    f"**{arm}** — {values[:20].count('pass')}/20 passed, "
                    f"CPU HTML regression {values[20]}, "
                    f"{values[:5].count('pass')}/5 basic, {values.count('pending')} pending, "
                    f"{values.count('missing')} missing, {flagged} flagged by static checks."
                ),
            ]
        )
    summary = "\n".join(lines) + "\n"
    (root / "report.md").write_text(summary, encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("prepare").add_argument("--output", type=Path, required=True)
    for command in ("check", "report"):
        commands.add_parser(command).add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "list":
            for case in CASES:
                print(f"{case['id']:02} {case['prompt']}")
        elif args.command == "prepare":
            prepare(args.output)
        else:
            if not (args.input / "session.json").is_file():
                parser.error("select an evaluation directory created with prepare")
            results = check(args.input)
            if args.command == "report":
                print(report(args.input, results), end="")
            else:
                print(
                    f"Checked {sum(item['submitted'] for item in results)} submissions. See {args.input / 'checks.json'}"
                )
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
