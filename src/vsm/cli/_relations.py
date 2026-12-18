"""Document the processor contracts of built-in action results."""

from vsm.cli._catalogue import Entry

ACTION_PROCESSORS: dict[str, tuple[str, ...]] = {
    "battery_level": ("battery_level",),
    "copy_file": ("time",),
    "cpu_freq": ("cpu_freq",),
    "cpu_throttle": ("cpu_throttle",),
    "cpu_time_in_state": ("cpu_time_in_state",),
    "ddr_freq": ("ddr_freq",),
    "disk_io": ("disk_io",),
    "fans": ("fans",),
    "filesystem_usage": ("filesystem_usage",),
    "fio": ("fio",),
    "frame_count": ("frame_count",),
    "gpu_freq": ("gpu_freq",),
    "iperf": ("iperf",),
    "load_average": ("load_average",),
    "meminfo": ("meminfo",),
    "net_dev": ("net_dev",),
    "net_snmp": ("net_snmp",),
    "net_udp": ("net_udp",),
    "npu_freq": ("npu_freq",),
    "pid_stat": ("pid_stat",),
    "ping": ("ping",),
    "proc_stat": ("proc_stat",),
    "process_io": ("process_io",),
    "rup": ("rup",),
    "smaps": ("smaps",),
    "socket_stat": ("socket_stat",),
    "ss": ("ss",),
    "swap": ("swap",),
    "temperature": ("temperature",),
    "top": ("top",),
    "traffic_generator": ("traffic_generator",),
    "uptime": ("uptime",),
    "wifi_conn_info": ("wifi_conn_info",),
}


def related(entry: Entry) -> tuple[str, tuple[str, ...]] | None:
    if entry.category == "actions":
        return "processors", ACTION_PROCESSORS.get(entry.name, ())
    if entry.category == "processors":
        return "actions", tuple(
            name for name, processors in ACTION_PROCESSORS.items() if entry.name in processors
        )
    return None
