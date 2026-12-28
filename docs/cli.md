# Command-line reference

Install the package to obtain `vsm`, or use `python -m vsm` in the installed
environment. The CLI includes API documentation, controller diagnostics and Skill management.

```text
vsm [--help] [--version]
vsm doctor [--artifacts PATH] [--json]
vsm skill {list,install,update,status,doctor,uninstall} ...
vsm docs [CATEGORY] [NAME] [--brief] [-s TEXT ...] [--compact | --json] [--related]
```

## Controller diagnostics

Run `vsm doctor --json` with the interpreter and permissions intended for the
experiment. The report contains `ok`, `python`, `vsm`, `artifacts` and
`asyncio_wakeup`. Both checks run independently. The command writes the report
to stdout even on a failed check and returns 0 only when both checks pass.

- The bundle comes from `--artifacts PATH`, then `VSM_ARTIFACTS`, then the
  imported checkout. The command checks manifest entries, file hashes and ELF
  metadata for every declared variant and lists the target triples. It expects
  targetctl and rfpoll for the Host CPU recipe. A partial bundle may still work
  for other measurements. No native binary is executed. Target compatibility,
  loader dependencies and permissions remain runtime checks.
- A child Python process measures three worker-to-event-loop callback delays.
  A fallback timer wakes the selector about 300 ms after each callback is sent.
  All delays below 100 ms yield `ok`. A median of at least 200 ms yields
  `delayed`. Other timings and the four-second child timeout yield
  `inconclusive`. A failed probe yields `error`. A slow callback alone cannot
  establish which execution restriction or workload caused it.

`vsm skill doctor` checks the [installed Skill](agent-skills.md) and its bindings.
It does not run the callback probe. Documentation and offline rendering work
without native tools.

## Capability documentation

Categories are `actions`, `processors`, `connections`, `binaries`,
`runtime`, `processing`, `charts`, `network`, `errors`, `recipes`, and `all`. Omitting the category selects `all`. Listings show names and one-line descriptions,
sorted alphabetically within each category. `--brief` shows names only, retaining
category headings. Named detail requires one category and cannot be combined with
`all`, `--brief`, or search.

```bash
vsm docs actions cpu_freq
vsm docs actions --brief
vsm docs processors -s latency -s throughput
vsm docs connections ssh
vsm docs binaries rfpoll
```

`-s`/`--search` is a case-insensitive literal substring search over names,
qualified Python names, signatures, and documentation. Repeating the flag matches
any term. No matches is a successful empty listing with an explanatory message.
There is no regex interpretation, paging, color, or terminal-specific output.

Documentation describes implementations, not detected target availability or
proof of real-hardware verification. No connections, collection, deployment,
native execution, or artifacts manifest are required. Binary documentation is an
integration overview; each native executable's `--help` supplies its full CLI.
See [capabilities](capabilities.md) and [native contracts](native-contracts.md)
for measurement and deployment contracts.

## Source of documentation

The action and processor registries supply their inventories. The connection
registry lists Host and SSH. Python class docstrings supply descriptions and
limitations; an adjacent block of `#` or `#:` comments immediately before a class
(or its decorators) is also accepted. Dataclasses' automatic signature docstrings
are not treated as authored descriptions.

Parameter types, required status, and defaults come from constructor signatures.
Comments immediately before annotated class fields and trailing field comments
supply parameter explanations, including those inherited from base classes.
Default factories are described without being called. Private parameters and
ClassVar fields are excluded. For example, documentation lives with its code:

```python
@dataclass(frozen=True, kw_only=True)
class Example:
    """Describe the capability, required permissions, and limitations here."""

    #: Sampling interval in milliseconds.
    interval: int = 250
```

Internal comments inside method bodies are not copied into documentation.
Details show shared base-class documentation and derive invocation patterns
from action methods or processor/connection interfaces. Variables in these
patterns must already be bound in the surrounding Python experiment.

Native names and descriptions come from `binary-utils/src/bin/*.rs`: module-level
`//!` comments and the clap `about` declaration. The wheel packages the same Rust
sources as resources so this works outside the checkout with no executable
artifacts. Keep usage examples and integration notes beside the Rust code.
There is no separately authored CLI capability catalogue.

## Adding commands

The console entry point is `vsm.cli.main:main`; `vsm.__main__` is a thin wrapper.
Each command module defines `register(subparsers)`, creates its parser, and sets
its handler with `set_defaults(handler=...)`. The handler accepts the parsed
Namespace and returns an integer exit status. Register new command modules
explicitly in the dispatcher. Keep command-specific imports deferred until the
handler runs, so root help and version stay lightweight.

Experiment execution and processing use the Python API. The CLI does not expose
`run`, `process`, conversion commands, or external plugin discovery.

## Exit status and streams

| Code | Meaning |
|---|---|
| 0 | Successful command or diagnostic checks |
| 1 | Operational failure or unsuccessful diagnostic checks |
| 2 | Invalid command, category, name, option, or option combination |
| 130 | Interrupted command |

Reports go to stdout. Usage errors and unhandled operational failures go to stderr.
Expected operational errors have concise messages without a traceback.

## Scenario authoring

Use a named query for runtime and output details or to read a complete recipe.

```bash
vsm docs overview
vsm docs runtime connection
vsm docs runtime log_ref
vsm docs network endpoint
vsm docs network traffic_role
vsm docs errors cleanup_unknown
vsm docs charts line
vsm docs runtime run
vsm docs processing dataset
vsm docs charts export_charts
vsm docs recipes cpu_html
vsm docs recipes phased_experiment
vsm docs actions proc_stat --compact
vsm docs processors time --related
vsm docs actions launch --json
vsm docs recipes --brief --json
```

`runtime`, `processing`, `charts`, `network`, `errors`, and `recipes` support the same listings and
search as the original categories and are included in `all`. Named `--compact`
queries present concise API details and associated action or processor names.
`--related` is available for named actions and processors and resolves those
names to imports and a processing example. The example assumes an active run,
a connected device and already bound required arguments. The associations describe built-in log
contracts and are explicit, including CopyFile to TimeProcessor.

`--json` emits one object for named detail or one array for a listing.
A named API object includes its kind, import and signature. Parameters carry
their name, kind, type, required flag and description. Defaults use Python
representations or a default factory indicator. Calls pair examples with result
types. Methods include usage signatures, parameters, result and kind, including
properties and class methods. `--related` adds a workflow to the JSON object.
Named action and processor objects include registered relations. A named recipe
includes its Python source. A brief listing includes only category and name.
JSON and compact output are mutually exclusive.

See [Agent Skills](agent-skills.md) for installing the packaged Skill and
binding it to a virtual environment.
