import pyarrow.parquet as pq
import pytest

from hfx_transit import storage
from hfx_transit.guard import StorageGuard, StorageUnavailable
from hfx_transit.schemas import GAPS
from hfx_transit.storage import (
    remove_stale_temp_files,
    write_parquet_atomic,
)

ROW = {
    "feed": "alerts",
    "gap_start": 1,
    "gap_end": 2,
    "duration_seconds": 1,
    "reason": "timeout",
    "detail": "",
}


def test_write_leaves_only_the_finished_file(tmp_path):
    dest = tmp_path / "gaps" / "part.parquet"
    write_parquet_atomic([ROW], GAPS, dest, StorageGuard(tmp_path))
    assert pq.read_table(dest).to_pylist() == [ROW]
    assert [p.name for p in dest.parent.iterdir()] == ["part.parquet"]


def test_failed_write_leaves_no_file_behind(tmp_path, monkeypatch):
    def fail_halfway(_table, path, **_kwargs):
        path.write_bytes(b"PAR1 partial")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(storage.pq, "write_table", fail_halfway)
    with pytest.raises(StorageUnavailable) as error:
        write_parquet_atomic([ROW], GAPS, tmp_path / "part.parquet", StorageGuard(tmp_path))
    assert error.value.reason == "disk_write_error"
    assert list(tmp_path.iterdir()) == []


def test_unmounted_drive_is_detected(tmp_path):
    root = tmp_path / "data"
    guard = StorageGuard(root)
    root.rmdir()
    with pytest.raises(StorageUnavailable) as error:
        guard.check()
    assert error.value.reason == "ssd_disconnected"


def test_empty_folder_left_by_an_unmount_is_not_trusted(tmp_path):
    guard = StorageGuard(tmp_path)
    guard.device += 1  # The path still exists, but on a different volume.
    with pytest.raises(StorageUnavailable):
        write_parquet_atomic([ROW], GAPS, tmp_path / "part.parquet", guard)
    assert list(tmp_path.iterdir()) == []


def test_cleanup_removes_only_temp_files(tmp_path):
    (tmp_path / ".part.parquet.tmp").write_bytes(b"partial")
    (tmp_path / "part.parquet").write_bytes(b"finished")
    assert remove_stale_temp_files(tmp_path) == 1
    assert [p.name for p in tmp_path.iterdir()] == ["part.parquet"]
