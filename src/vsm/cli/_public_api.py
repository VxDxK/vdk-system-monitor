"""Selected public API used to compose vsm scenarios."""

import ast
from collections.abc import Callable


def public_items(category: str) -> dict[str, tuple[Callable, tuple[str, ...], str]]:
    if category == "runtime":
        from vsm.action.capture import Capture
        from vsm.binary import BinaryProvider
        from vsm.connection.connection import Connection
        from vsm.connection.process import Process
        from vsm.models import (
            Completed,
            Exec,
            LogRef,
            ProcessIdentity,
            ProcessSet,
            Shell,
            TargetPath,
        )
        from vsm.runtime import Device, Run, TaskHandle

        return {
            "connection": (
                Connection,
                (
                    "device_id",
                    "target",
                    "tmp_dir",
                    "path",
                    "run",
                    "launch",
                    "push",
                    "pull",
                    "executable",
                    "read_bytes",
                    "write_bytes",
                    "glob",
                    "discover_processes",
                    "validate_processes",
                    "sample_clock",
                    "calibrate_clock",
                ),
                "Use device.connection for target commands, transfers, paths and discovery.",
            ),
            "process_identity": (
                ProcessIdentity,
                (),
                "Pinned target identity from await process.identity().",
            ),
            "log_ref": (
                LogRef,
                (),
                "Finalized log with schema, source identity, completeness and metadata.",
            ),
            "completed": (Completed, (), "Command result with exit status and captured output."),
            "run": (
                Run,
                (
                    "connect",
                    "spawn",
                    "set_phase",
                    "restore_phase",
                    "clear_phase",
                    "phase_intervals",
                ),
                (
                    "Own an experiment, its new output directory, connections, and supervised tasks. "
                    "Enter with async with Run(output) as run. The default provider discovers native tools."
                ),
            ),
            "device": (
                Device,
                ("do", "use", "id"),
                "Run actions on a device returned by Run.connect.",
            ),
            "task_handle": (
                TaskHandle,
                ("done", "join", "cancel_and_wait"),
                "Await a task returned by run.spawn.",
            ),
            "capture": (
                Capture,
                ("log", "wait", "processes"),
                "Access a collector returned by device.use. Read log after scope exit.",
            ),
            "binary_provider": (
                BinaryProvider,
                (),
                "Use an explicit directory, VSM_ARTIFACTS, or the imported checkout's artifacts/ in that order.",
            ),
            "process": (
                Process,
                ("target_pid", "identity", "processes", "wait", "stop"),
                "Control an owned process returned by a scoped launch.",
            ),
            "process_set": (
                ProcessSet,
                (),
                "Immutable selection of process identities. Iterate or slice it directly.",
            ),
            "exec": (Exec, (), "Run a target command as argv through a connection."),
            "shell": (Shell, (), "Run an explicit shell script through a connection."),
            "target_path": (
                TargetPath,
                ("name", "parent"),
                "Device-bound POSIX path. Use the connection for target I/O.",
            ),
        }
    if category == "processing":
        from vsm.processing import Column, Dataset, Params, Provenance, process

        return {
            "dataset": (
                Dataset,
                ("to_csv", "from_csv"),
                "A dataframe with units, provenance, and chart descriptions.",
            ),
            "params": (Params, (), ""),
            "process": (
                process,
                (),
                "Process a finalized LogRef asynchronously using a worker thread.",
            ),
            "column": (Column, (), "Describe a dataset column and its unit."),
            "provenance": (Provenance, (), "Describe a dataset's source log."),
        }
    if category == "network":
        from vsm.util.network import (
            BindEndpoint,
            Endpoint,
            ProbeProtocol,
            ProbeRole,
            TrafficProtocol,
            TrafficRole,
        )

        return {
            "endpoint": (
                Endpoint,
                ("parse",),
                "Remote IP address and positive port. Parse host:port or [IPv6]:port.",
            ),
            "bind_endpoint": (
                BindEndpoint,
                ("parse",),
                "Local address. Port zero requests an ephemeral port.",
            ),
            "probe_protocol": (ProbeProtocol, (), "Transport for Rup."),
            "probe_role": (ProbeRole, (), "Client or server for Rup."),
            "traffic_protocol": (TrafficProtocol, (), "Transport for TrafficGenerator."),
            "traffic_role": (TrafficRole, (), "Producer or consumer for TrafficGenerator."),
        }
    if category == "errors":
        from vsm import models

        return {
            "monitor_error": (models.MonitorError, (), "Base class for vsm monitoring failures."),
            "capability_unavailable": (
                models.CapabilityUnavailable,
                (),
                "Check target tools, permissions and native bundle compatibility.",
            ),
            "collection_sources_unavailable": (
                models.CollectionSourcesUnavailable,
                (),
                "Report missing optional sources at collector entry. Propagate required-source failures.",
            ),
            "ownership_error": (
                models.OwnershipError,
                (),
                "Check device identity, scope lifetime, finalization and resource claims.",
            ),
            "output_limit_exceeded": (
                models.OutputLimitExceeded,
                (),
                "Use a file sink for large command output.",
            ),
            "cleanup_unknown": (
                models.CleanupUnknown,
                (),
                "Retain recovery evidence and verify remote cleanup before retrying.",
            ),
            "command_failed": (
                models.CommandFailed,
                (),
                "Inspect error.result.exit_code and error.result.stderr.",
            ),
            "targetctl_protocol_error": (
                models.TargetctlProtocolError,
                (),
                "Check the targetctl bundle and helper diagnostics.",
            ),
        }
    from vsm.chart.bar import Bar
    from vsm.chart.box import Box
    from vsm.chart.line import Line
    from vsm.chart.phase_timeline import PhaseTimeline
    from vsm.chart.table import Table
    from vsm.output.charts import Backend, ExportOptions, ImageFormat, Layout, export_charts
    from vsm.output.phases import phase_dataset

    return {
        "line": (Line, (), "Plot a time series using explicit dataset columns."),
        "bar": (Bar, (), "Compare categories using explicit dataset columns."),
        "box": (Box, (), "Display the distribution of a metric."),
        "table": (Table, (), "Present dataset values in a table."),
        "phase_timeline": (
            PhaseTimeline,
            (),
            "Render completed phase intervals from phase_dataset.",
        ),
        "export_charts": (export_charts, (), "Render datasets as interactive or static charts."),
        "phase_dataset": (phase_dataset, (), ""),
        "export_options": (
            ExportOptions,
            (),
            "Configure the chart backend, layout, and image output.",
        ),
        "backend": (Backend, (), "Select Plotly or Matplotlib."),
        "layout": (Layout, (), "Select the presentation layout."),
        "image_format": (ImageFormat, (), "Select a static image format."),
    }


def recipe_description(source: str) -> str:
    return ast.get_docstring(ast.parse(source)) or "Example scenario."
