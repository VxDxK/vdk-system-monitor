from dataclasses import dataclass

from vsm.action.action import ActionContext
from vsm.models import CommandFailed, Completed, Exec, FileOutput


@dataclass(frozen=True, kw_only=True)
class StressNg:
    """Run the target's installed stress-ng and save its stdout and stderr."""

    #: Arguments passed directly to stress-ng, including the workload and timeout.
    args: tuple[str, ...]

    async def run(self, ctx: ActionContext) -> Completed:
        binary = await ctx.connection.executable("stress-ng")
        stdout = ctx.output_path("stdout.log")
        stderr = ctx.output_path("stderr.log")
        try:
            return await ctx.connection.run(
                Exec(argv=(str(binary), *self.args)),
                stdout=FileOutput(stdout),
                stderr=FileOutput(stderr),
            )
        except CommandFailed as error:
            error.add_note(f"stress-ng logs: {stdout}, {stderr}")
            raise
