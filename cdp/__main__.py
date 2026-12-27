"""python -m cdp run|ask|count|serve"""
import argparse
import json
import sys
from pathlib import Path

import duckdb

from .ingest import InputError
from .pipeline import run
from .query import RESEARCH_QUESTION, Cohort, count


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cdp")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run", help="build the research store from a data folder")
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--out", default=Path("out"), type=Path)
    p.add_argument("--key-file", default=Path(".secrets/pseudonym.key"), type=Path)
    p.add_argument("--no-date-shift", action="store_true")
    p.add_argument("--as-of", help="reject events dated after this day (default: today)")
    for name in ("ask", "count", "serve"):
        s = sub.add_parser(name)
        s.add_argument("--out", default=Path("out"), type=Path)
        if name == "count":
            s.add_argument("query", help="cohort as JSON")
        if name == "serve":
            s.add_argument("--host", default="127.0.0.1")
            s.add_argument("--port", default=8000, type=int)
    args = parser.parse_args(argv)

    try:
        if args.command == "run":
            report = run(args.data, args.out, args.key_file, not args.no_date_shift, args.as_of)
            print(json.dumps(report, indent=2))
        elif args.command == "serve":
            import uvicorn

            from .api import create_app
            uvicorn.run(create_app(args.out), host=args.host, port=args.port)
        else:
            cohort = RESEARCH_QUESTION if args.command == "ask" else Cohort.model_validate_json(args.query)
            with duckdb.connect(str(args.out / "research.duckdb"), read_only=True) as con:
                print(json.dumps(count(con, cohort), indent=2))
    except (InputError, ValueError, OSError, duckdb.Error) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
