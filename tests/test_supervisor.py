import ast
import json
import signal
import sys
from pathlib import Path

import pytest

from hfx_transit import guard, supervisor
from hfx_transit.supervisor import EXIT_CRASHED, EXIT_OK, EXIT_STORAGE, EXIT_TERMINATED, supervise


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(supervisor, "keep_mac_awake", lambda: None)
    monkeypatch.setattr(supervisor, "UNMOUNT_SETTLE_SECONDS", 0)
    monkeypatch.setattr(supervisor.syslog, "syslog", lambda *_args: None)
    handlers = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT)}
    yield
    for number, handler in handlers.items():
        signal.signal(number, handler)


def python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def marker_reason(settings) -> str:
    return json.loads(settings.exit_marker.read_text())["reason"]


def test_clean_stop_leaves_no_marker(settings):
    assert supervise(settings, python("pass")) == EXIT_OK
    assert not settings.exit_marker.exists()


def test_stray_signal_asks_launchd_for_a_restart(settings):
    """Zero would make launchd leave the collector off."""
    assert supervise(settings, python(f"raise SystemExit({EXIT_TERMINATED})")) == EXIT_TERMINATED
    assert EXIT_TERMINATED != EXIT_OK
    assert not settings.exit_marker.exists()


def test_bus_error_after_an_unplug_is_reported_as_a_disconnected_drive(settings):
    crash = (
        f"import os, signal; os.rmdir({str(settings.data_dir)!r}); "
        "os.kill(os.getpid(), signal.SIGBUS)"
    )
    assert supervise(settings, python(crash)) == EXIT_STORAGE
    assert marker_reason(settings) == "ssd_disconnected"


def test_crash_with_a_healthy_drive_is_reported_as_a_crash(settings):
    assert supervise(settings, python("raise SystemExit(1)")) == EXIT_CRASHED
    assert marker_reason(settings) == "collector_crashed"


def test_failed_write_with_a_healthy_drive_is_a_disk_error(settings):
    assert supervise(settings, python(f"raise SystemExit({EXIT_STORAGE})")) == EXIT_STORAGE
    assert marker_reason(settings) == "disk_write_error"


@pytest.mark.parametrize("module", [supervisor, guard])
def test_supervisor_needs_nothing_from_the_ssd(module):
    """A third party import here would bring back the bus error crash."""
    for node in ast.walk(ast.parse(Path(module.__file__).read_text())):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module]
        else:
            continue
        assert all(name.split(".")[0] in sys.stdlib_module_names for name in names)
