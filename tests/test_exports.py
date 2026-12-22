import csv

import duckdb
import pytest

from hfx_transit.exports import export_marts


def _warehouse(path):
    with duckdb.connect(str(path)) as con:
        con.sql("create schema marts")
        con.sql(
            "create table marts.dim_routes as "
            "select * from (values ('2', 'B'), ('1', 'A')) as t (route_id, route_label)"
        )
        con.sql("create table marts.fct_stop_events as select 1 as stop_event_id")
        con.sql("create view marts.some_view as select 1 as x")


def test_every_mart_table_is_written_sorted_except_the_stop_events(tmp_path):
    db, out = tmp_path / "w.duckdb", tmp_path / "exports"
    _warehouse(db)
    out.mkdir()
    (out / "old_table.csv").write_text("x\n1\n")

    counts = export_marts(db, out)

    assert counts == {"dim_routes": 2}
    assert sorted(p.name for p in out.iterdir()) == ["dim_routes.csv"]
    with (out / "dim_routes.csv").open() as handle:
        assert list(csv.reader(handle)) == [["route_id", "route_label"], ["1", "A"], ["2", "B"]]


def test_a_database_without_marts_is_an_error(tmp_path):
    db = tmp_path / "empty.duckdb"
    duckdb.connect(str(db)).close()
    with pytest.raises(Exception, match="mart|marts"):
        export_marts(db, tmp_path / "exports")
