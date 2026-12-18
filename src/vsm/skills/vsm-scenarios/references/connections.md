# Connections and native artifacts

The controller runs Python and holds the artifacts bundle. Linux targets run
the selected native binaries and do not require Python. Pass
`Run(output, binaries=BinaryProvider(artifacts))` with a trusted controller
directory. With `artifacts=None`, vsm uses `VSM_ARTIFACTS` or the imported
checkout. For a wheel supply the directory explicitly or via the environment.
See [execution diagnostics](execution-environment.md) for Skill bindings.

Host and SSH need targetctl for process and workspace ownership. Individual measurements may need other binaries, Linux
sources, or permissions.

Use `SSH(destination=..., username=..., port=...)` and retain host-key
verification. Use a configured known-hosts file or SSH defaults. Pass keys and
other credentials as local configuration. Device labels are descriptive.

Use `device.connection.path(...)` for a device-bound path and connection
methods for target access. Keep controller paths as `pathlib.Path`. Use
`Exec(argv=(...))` for ordinary target commands. If SSH transport fails, report
unknown cleanup and retained recovery data when vsm reports them.
