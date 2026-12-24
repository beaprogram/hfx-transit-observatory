"""Command line entry point: python -m hfx_transit <command>."""

from __future__ import annotations

import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler

from .config import Settings

LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"


def _log_to_console() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)


def _log_to_file(settings: Settings) -> None:
    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            settings.log_dir / "collector.log", maxBytes=5_000_000, backupCount=5
        )
    except OSError as exc:
        _log_to_console()
        logging.warning("Cannot open the log file, using the console: %s", exc)
        return
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, handlers=[handler])


def _collect(settings: Settings, _args: argparse.Namespace) -> int:
    from .supervisor import supervise

    return supervise(settings)


def _collect_worker(settings: Settings, _args: argparse.Namespace) -> int:
    from .collector import run_collector

    _log_to_file(settings)
    return run_collector(settings)


def _status(settings: Settings, _args: argparse.Namespace) -> int:
    from .status import print_status

    return print_status(settings)


def _fetch_static(settings: Settings, _args: argparse.Namespace) -> int:
    from .guard import StorageGuard
    from .static_feed import fetch_static

    _log_to_console()
    path = fetch_static(settings, StorageGuard(settings.data_dir))
    print(f"Saved {path}" if path else "The static schedule is already up to date.")
    return 0


def _fetch_weather(settings: Settings, _args: argparse.Namespace) -> int:
    from .weather import fetch_weather

    _log_to_console()
    for year, (days, last) in fetch_weather(settings).items():
        print(f"  {year}: {days} days with data, the last on {last or 'none yet'}")
    print(f"Saved in {settings.weather_dir}")
    return 0


def _load(settings: Settings, _args: argparse.Namespace) -> int:
    from .warehouse import load_warehouse

    _log_to_console()
    for table, count in load_warehouse(settings).items():
        print(f"  raw.{table:<22} {count:>10,} rows")
    print(f"Loaded {settings.db_path}")
    return 0


def _report(settings: Settings, _args: argparse.Namespace) -> int:
    from .config import PROJECT_ROOT
    from .report import write_report

    write_report(settings.db_path, PROJECT_ROOT / "README.md", PROJECT_ROOT / "docs" / "memo.md")
    print(f"Updated README.md and docs/memo.md from {settings.db_path}")
    return 0


def _limits_report(settings: Settings, _args: argparse.Namespace) -> int:
    import duckdb

    from .report import limits_report

    with duckdb.connect(str(settings.db_path), read_only=True) as con:
        print(limits_report(con))
    return 0


def _export(settings: Settings, args: argparse.Namespace) -> int:
    from pathlib import Path

    from .config import PROJECT_ROOT
    from .exports import export_marts

    out_dir = Path(args.out) if args.out else PROJECT_ROOT / "exports" / "latest"
    for table, count in export_marts(settings.db_path, out_dir).items():
        print(f"  {table:<34} {count:>8,} rows")
    print(f"Wrote {out_dir}")
    return 0


def _sample(settings: Settings, args: argparse.Namespace) -> int:
    from .sample import build_sample

    _log_to_console()
    for name, count in build_sample(settings, args.routes, args.start, args.end).items():
        print(f"  {name:<22} {count:>10,} rows")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hfx-transit")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collect", help="poll the realtime feeds until stopped").set_defaults(
        run=_collect
    )
    commands.add_parser("collect-worker", help="used by collect, do not run directly").set_defaults(
        run=_collect_worker
    )
    commands.add_parser("status", help="show collector health").set_defaults(run=_status)
    commands.add_parser("fetch-static", help="download the schedule if it changed").set_defaults(
        run=_fetch_static
    )
    commands.add_parser(
        "fetch-weather", help="download daily weather for Halifax from Environment Canada"
    ).set_defaults(run=_fetch_weather)
    commands.add_parser("load", help="load collected files into DuckDB").set_defaults(run=_load)
    commands.add_parser(
        "report", help="write the findings into README.md and docs/memo.md"
    ).set_defaults(run=_report)
    commands.add_parser(
        "limits-report", help="show how many routes, stops and segments each limit ranks"
    ).set_defaults(run=_limits_report)
    export = commands.add_parser("export", help="write the dbt marts to CSV for Power BI")
    export.add_argument("--out", help="folder for the CSV files, default exports/latest")
    export.set_defaults(run=_export)
    sample = commands.add_parser("sample", help="rebuild data/sample from collected data")
    sample.add_argument("--routes", nargs="+", default=["1", "4", "7A", "10A", "320"])
    sample.add_argument("--start", help="local time, for example 2026-12-16T06:00")
    sample.add_argument("--end", help="local time, for example 2026-12-16T10:00")
    sample.set_defaults(run=_sample)
    args = parser.parse_args(argv)
    return args.run(Settings(), args)


if __name__ == "__main__":
    sys.exit(main())
