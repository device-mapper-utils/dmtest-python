import logging as log
import re
import subprocess
import time
import dmtest.dependency_tracker as dep

from typing import List, NamedTuple


class UnknownBlkTraceCode(Exception):
    pass


class BlkTraceEvent(NamedTuple):
    event_type: str
    start_sector: int
    len_sector: int


def parse_events(txt: str, complete: bool):
    if complete:
        pattern = r"C ([DRW])[AS]? (\d+) (\d+) (\d+)"
    else:
        pattern = r"Q ([DRW])[AS]? (\d+) (\d+) (\d+)"

    events = []
    for line in txt.splitlines():
        ms = re.search(pattern, line)
        if ms:
            gs = ms.groups()
            events.append(BlkTraceEvent(gs[0], int(gs[1]), int(gs[2])))

    return events


class BlkTrace:
    def __init__(self, devs: List[str], complete=False):
        self._complete = complete

        blktrace_cmd = ["blktrace", "-o", "-"]

        for dev in devs:
            blktrace_cmd.extend(["-d", dev])

        if complete:
            blktrace_cmd.extend(["-a", "complete"])
        else:
            blktrace_cmd.extend(["-a", "queue"])

        dep.add_exe("blktrace")
        dep.add_exe("blkparse")

        blkparse_cmd = ["blkparse", "-f", '"%a %d %S %N %c\n"', "-i", "-"]
        log.info(f"starting blkparse: {blkparse_cmd}")
        self._blkparse = subprocess.Popen(
            blkparse_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            universal_newlines=True,
        )

        log.info(f"starting blktrace: {blktrace_cmd}")
        try:
            self._blktrace = subprocess.Popen(
                blktrace_cmd,
                stdout=self._blkparse.stdin,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            self._blkparse.communicate()
            raise

    def stop_blktrace(self):
        self._blktrace.terminate()
        stdout, _ = self._blkparse.communicate()
        self._blktrace.wait()
        return stdout

    def __enter__(self):
        # A SIGTERM that arrives during blktrace's startup can be lost.
        # Give blktrace time to start, so it traces all test I/O and
        # stop_blktrace() can use SIGTERM.
        time.sleep(1)
        return self

    def __exit__(self, _exc_type, _exc_value, _traceback):
        stdout = self.stop_blktrace()
        log.info("completed blktrace")

        self._events = parse_events(stdout, self._complete)

    @property
    def events(self):
        return self._events
