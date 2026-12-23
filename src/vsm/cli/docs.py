"""Capability documentation command; discovery is deferred until dispatch."""

from __future__ import annotations

import argparse
import json

CATEGORIES = (
    "actions",
    "processors",
    "connections",
    "binaries",
    "runtime",
    "processing",
    "charts",
    "network",
    "errors",
    "recipes",
    "all",
)


def register(commands: argparse._SubParsersAction) -> None:
    parser = commands.add_parser("docs", help="Browse built-in capability documentation.")
    parser.add_argument("category", nargs="?", choices=(*CATEGORIES, "overview"), default="all")
    parser.add_argument("name", nargs="?", help="Registered name for full documentation.")
    parser.add_argument("--brief", action="store_true", help="Print registered names only.")
    parser.add_argument(
        "-s",
        "--search",
        action="append",
        default=[],
        metavar="TEXT",
        help="Case-insensitive literal search; repeat to match any term.",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--compact", action="store_true", help="Print concise named details.")
    output.add_argument("--json", action="store_true", help="Print structured documentation.")
    parser.add_argument("--related", action="store_true", help="Show linked actions or processors.")
    parser.set_defaults(handler=run, docs_parser=parser)


def run(options: argparse.Namespace) -> int:
    if options.category == "overview":
        if options.name or options.brief or options.compact or options.search or options.related:
            options.docs_parser.error("overview accepts only --json")
        overview = [
            "Use cli() for arguments and asyncio.run(main(...)) to start the experiment.",
            "In async main(), enter async with Run(output) as run using a fresh path.",
            "Run discovers VSM_ARTIFACTS or the imported checkout's artifacts/ from any working directory.",
            "Before live collection, check vsm doctor --json. Use --artifacts only for an override.",
            "Connect with device = await run.connect(Host()) or use an SSH backend.",
            "Use await device.do(action) for results or async with device.use(action) as resource for scoped work.",
            "Read capture.log after scope exit. Use await process(processor, log, params=Params()).",
            "Use export_charts(datasets, report) for HTML and dataset.to_csv(path) for requested CSV.",
            "Find components with vsm docs actions -s cpu, then vsm docs actions proc_stat --compact --related.",
            "See vsm docs recipes cpu_html for Host CPU to HTML or basic_monitoring for CSV and HTML.",
        ]
        if options.json:
            print(json.dumps({"workflow": overview, "categories": CATEGORIES[:-1]}))
        else:
            print(*overview, sep="\n")
            print("Categories: " + ", ".join(CATEGORIES[:-1]))
        return 0
    if options.name and (options.category == "all" or options.brief or options.search):
        options.docs_parser.error(
            "NAME requires one category and cannot be combined with --brief or --search"
        )
    if options.compact and not options.name:
        options.docs_parser.error("--compact requires NAME")
    if options.related and (not options.name or options.category not in ("actions", "processors")):
        options.docs_parser.error("--related requires a named action or processor")
    from vsm.cli._catalogue import entries
    from vsm.cli._render import compact, detail, facts, listing, related_text

    categories = CATEGORIES[:-1] if options.category == "all" else (options.category,)
    records = []
    for category in categories:
        items = sorted(entries(category), key=lambda entry: entry.name)
        if options.name:
            item = next((item for item in items if item.name == options.name), None)
            if item is None:
                options.docs_parser.error(
                    f"unknown {category} name: {options.name}; use 'vsm docs {category}' to list names"
                )
            if options.json:
                record = facts(item)
                record["description"] = item.documentation
                if options.related:
                    record["workflow"] = related_text(item)
                if item.source is None:
                    record["detail"] = detail(item)
                print(json.dumps(record, ensure_ascii=False))
                return 0
            print(compact(item) if options.compact else detail(item))
            if options.related:
                print()
                print(related_text(item))
        else:
            terms = [term.casefold() for term in options.search]
            selected = []
            for item in items:
                if terms:
                    text = detail(item).casefold()
                    if not any(term in text for term in terms):
                        continue
                selected.append(item)
            if options.json:
                records.extend(
                    {"category": category, "name": item.name}
                    | ({} if options.brief else {"summary": item.summary})
                    for item in selected
                )
            else:
                print(listing(category, selected, brief=options.brief))
    if options.json:
        print(json.dumps(records, ensure_ascii=False))
    return 0
