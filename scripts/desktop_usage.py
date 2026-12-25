#!/usr/bin/env python3
"""Sample an existing desktop container (Python 3, private cgroup v2)."""

import argparse
import inspect
import subprocess


def monitor(duration, interval):
    import os
    import time
    from pathlib import Path

    cg = Path("/sys/fs/cgroup")
    if "0::/" not in Path("/proc/self/cgroup").read_text().splitlines():
        raise SystemExit("Expected a private cgroup v2 root for container metrics")
    hz = os.sysconf("SC_CLK_TCK")
    page = os.sysconf("SC_PAGE_SIZE")
    browsers = {"chrome", "chromium", "chromium-browse", "google-chrome", "firefox", "firefox-esr"}

    def group(proc, name):
        if name in browsers:
            return "browser"
        if name.startswith("selkies"):
            return "selkies"
        if name.startswith("python"):
            args = (proc / "cmdline").read_bytes().split(b"\0", 4)
            for arg in args[:4]:
                if os.path.basename(arg).startswith(b"selkies"):
                    return "selkies"

    def snapshot():
        stat = dict(line.split() for line in (cg / "cpu.stat").read_text().splitlines())
        counters = [int(stat[k]) for k in ("usage_usec", "nr_throttled", "throttled_usec")]
        now = time.monotonic()
        memory = {"container": int((cg / "memory.current").read_text()), "browser": 0, "selkies": 0}
        ticks = {}
        for proc in Path("/proc").glob("[0-9]*"):
            try:
                head, fields = (proc / "stat").read_bytes().rsplit(b") ", 1)
                kind = group(proc, head.split(b"(", 1)[1].decode(errors="replace"))
            except (FileNotFoundError, ProcessLookupError, PermissionError):
                continue
            if kind:
                # Fields start at state (3). Include starttime (22) to handle PID reuse.
                f = fields.split()
                ticks[kind, proc.name, f[19]] = int(f[11]) + int(f[12])
                memory[kind] += int(f[21]) * page
        return now, counters, ticks, memory

    def report(label, seconds, cpu, memory, count, throttled):
        values = "  ".join(
            f"{key}={100 * cpu[key] / seconds:.1f}%/{memory[key] / 2**20:.1f}MiB"
            for key in cpu
        )
        print(f"{label} {seconds:.2f}s  {values}  throttled={count} periods/{throttled / 1000:.1f}ms")

    start, initial, prev_ticks, prev_mem = snapshot()
    prev_time, prev = start, initial
    total = dict.fromkeys(prev_mem, 0.0)
    integral = dict.fromkeys(prev_mem, 0.0)
    while prev_time < start + duration:
        target = min(prev_time + interval, start + duration)
        time.sleep(max(0, target - time.monotonic()))
        now, counters, ticks, memory = snapshot()
        dt = now - prev_time
        cpu = dict.fromkeys(memory, 0.0)
        cpu["container"] = (counters[0] - prev[0]) / 1e6
        for key, value in ticks.items():
            cpu[key[0]] += (value - prev_ticks.get(key, 0)) / hz
        for kind in memory:
            total[kind] += cpu[kind]
            integral[kind] += (prev_mem[kind] + memory[kind]) * dt / 2
        report("sample", dt, cpu, memory, counters[1] - prev[1], counters[2] - prev[2])
        prev_time, prev, prev_ticks, prev_mem = now, counters, ticks, memory

    elapsed = prev_time - start
    average = {key: value / elapsed for key, value in integral.items()}
    report("average", elapsed, total, average, prev[1] - initial[1], prev[2] - initial[2])


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="100% CPU = one core. Memory is cgroup usage or summed process RSS "
               "(shared pages may repeat). Throttling is cumulative over each row.",
    )
    parser.add_argument("container", help="running desktop container name or ID")
    parser.add_argument("--duration", type=int, default=30, help="total seconds (default 30)")
    parser.add_argument("--interval", type=int, default=2, help="sample seconds (default 2)")
    args = parser.parse_args()
    if min(args.duration, args.interval) < 1:
        parser.error("duration and interval must be positive")
    # Send only the sampler over stdin. Isolate Python and disable bytecode writes.
    code = inspect.getsource(monitor) + f"\nmonitor({args.duration}, {args.interval})\n"
    try:
        return subprocess.run(
            ["docker", "exec", "-i", "--", args.container, "python3", "-I", "-B", "-S", "-u", "-"],
            input=code, text=True,
        ).returncode
    except OSError as exc:
        parser.exit(1, f"docker exec failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
