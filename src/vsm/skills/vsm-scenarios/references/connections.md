# Connections and native artifacts

Use `Run(output)` by default. Its BinaryProvider checks `VSM_ARTIFACTS` and
then the imported vsm checkout's `artifacts/`, even from a different working
directory. Linux targets receive the selected tools and need no Python.
For an explicit override use `Run(output, binaries=BinaryProvider(directory))`.
The directory is on the controller. A standalone wheel needs a separate bundle.
See [execution diagnostics](execution-environment.md) before requesting a path.

Host and SSH need targetctl for process and workspace ownership. Individual measurements may need other binaries, Linux
sources, or permissions.

Use `SSH(destination=..., username=..., port=...)` and retain host-key
verification. Use a configured known-hosts file or SSH defaults. Pass keys and
other credentials as local configuration. Device labels are descriptive.

Use `device.connection.path(...)` for a device-bound path and connection
methods for target access. Keep controller paths as `pathlib.Path`. Use
`Exec(argv=(...))` for ordinary target commands. If SSH transport fails, report
unknown cleanup and retained recovery data when vsm reports them.
