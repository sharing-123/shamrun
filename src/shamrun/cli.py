"""shamrun -n 50 --data train.csv --target y --claim "p < 0.05" -- python pipeline.py {data}"""
from __future__ import annotations

import argparse
import sys

from . import __version__
from .audit import audit_command
from .decide import DecisionError
from .nulls import NULLS, ShamError

_NOTES = """nulls, and the hypothesis each one tests
""" + "\n".join(f"  {k:<9} {v}" for k, v in NULLS.items()) + """

exit codes
  0  no excess of false findings was shown
  1  the false finding rate is above --max-rate, or cannot be shown to be below it under --strict
  2  the audit could not be done
"""


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="shamrun", usage="shamrun [options] --data FILE --target COLUMN -- command {data}\n       shamrun demo",
        description="Rerun a program on data with the signal destroyed and count how often it still finds something.",
        epilog=_NOTES, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"shamrun {__version__}")
    a = p.add_argument
    a("--data", required=True, metavar="FILE", help="CSV, TSV or parquet file. It is read and never written")
    a("--target", required=True, action="append", metavar="COLUMN", help="column to scramble, repeat it to move several together")
    a("-n", type=int, default=50, metavar="N", help="number of sham runs (default 50)")
    g = p.add_argument_group("what counts as a finding")
    a = g.add_argument
    a("--claim", metavar="RULE", help='rule over the JSON output, such as "p < 0.05 and effect > 0"')
    a("--claim-regex", metavar="PATTERN", help="a finding is any output that matches")
    a("--claim-exit", type=int, metavar="CODE", help="a finding is this exit code")
    a("--metric", metavar="FIELD", help="JSON field with the score, compared between real and sham data")
    a("--metric-regex", metavar="PATTERN", help="pattern whose first group is the score")
    a("--lower-is-better", action="store_true", help="for losses and p-values")
    g = p.add_argument_group("design of the sham")
    a = g.add_argument
    a("--null", choices=list(NULLS), default="permute", help="how the signal is destroyed (default permute)")
    a("--block", metavar="COLUMN", help="shuffle inside these groups, or treat each as its own series")
    a("--cluster", metavar="COLUMN", help="unit that moves as a whole")
    a("--time", metavar="COLUMN", help="order of the rows, file order if absent")
    a("--length", type=int, metavar="ROWS", help="chunk length for the chunks null")
    a("--covariate", action="append", metavar="COLUMN", help="keep the linear effect of this column, may be repeated")
    g = p.add_argument_group("running")
    a = g.add_argument
    a("-j", "--jobs", type=int, metavar="N", help="runs at a time (default half the cores, at most 8)")
    a("--timeout", type=float, metavar="SECONDS", help="give up on a run after this long")
    a("--cost", metavar="FIELD", help="JSON field with what a run cost")
    a("--max-cost", type=float, metavar="AMOUNT", help="start no run that could take the total past this")
    a("--sep", help="column separator of the CSV")
    a("--cache", default=".shamrun", metavar="DIR", help="where outputs are kept so an audit can resume")
    a("--no-cache", action="store_true", help="keep nothing on disk")
    a("--fresh", action="store_true", help="ignore saved runs, needed after editing a module your script imports")
    g = p.add_argument_group("result")
    a = g.add_argument
    a("--max-rate", type=float, default=0.05, metavar="RATE", help="false finding rate you accept (default 0.05)")
    a("--strict", action="store_true", help="exit 1 unless the rate is shown to be below --max-rate")
    a("--json", action="store_true", help="print the report as JSON")
    a("-q", "--quiet", action="store_true", help="no progress on stderr")
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["demo"]:
        from .demo import run
        return run(argv[1:])
    parser = _parser()
    cut = argv.index("--") if "--" in argv else len(argv)
    args, command = parser.parse_args(argv[:cut]), argv[cut + 1:]
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    if not command:
        parser.error("put the command after a bare --, for example -- python pipeline.py {data}")
    show = not args.quiet and sys.stderr.isatty()

    def tick(done: int, n: int) -> None:
        print(f"\r{done}/{n} sham runs", end="\n" if done == n else "", file=sys.stderr, flush=True)

    try:
        report = audit_command(
            command, args.data, args.target, claim=args.claim, metric=args.metric, claim_regex=args.claim_regex,
            claim_exit=args.claim_exit, metric_regex=args.metric_regex, cost=args.cost, n=args.n, null=args.null,
            block=args.block, cluster=args.cluster, time=args.time, length=args.length, covariates=args.covariate,
            lower_is_better=args.lower_is_better, max_rate=args.max_rate, workers=args.jobs, timeout=args.timeout,
            max_cost=args.max_cost, sep=args.sep, cache=None if args.no_cache else args.cache, fresh=args.fresh,
            tick=tick if show else None)
    except (ShamError, DecisionError, OSError) as e:
        print(f"shamrun could not finish. {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted. Finished runs are saved, and the same command picks up from there."
              if not args.no_cache else "\nInterrupted.", file=sys.stderr)
        return 130
    print(report.to_json() if args.json else report)
    if report.verdict == "failed":
        return 2
    return int(report.verdict == "excess" or (args.strict and report.verdict != "ok"))


if __name__ == "__main__":
    sys.exit(main())
