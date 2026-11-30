"""CLI.  python run.py [--mock] {validate,calibrate,junction,diagnose,main,all,dashboard,report}"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

import config

ROOT = Path(__file__).parent


async def _with_dashboard(coro, results_dir, mock):
    import dashboard

    async def refresher():
        while True:
            await asyncio.sleep(15)
            try:
                dashboard.build(results_dir, mock)
            except Exception as e:  # never let the dashboard kill a run
                print("dashboard error:", e, file=sys.stderr)

    task = asyncio.create_task(refresher())
    try:
        await coro
    finally:
        task.cancel()
        dashboard.build(results_dir, mock)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["validate", "calibrate", "junction", "diagnose", "main", "all", "dashboard", "report",
                                    "F1", "F2", "F3", "F4", "H12", "H12C3", "NCJ", "NC12", "NC12C3"])
    ap.add_argument("--view", default="doors", choices=["doors", "compass"],
                    help="no-coordinate view for NCJ / NC12 / NC12C3")
    ap.add_argument("--mock", action="store_true", help="random agent, no API calls (pipeline test)")
    args = ap.parse_args()
    results_dir = ROOT / ("results_mock" if args.mock else "results")
    results_dir.mkdir(exist_ok=True)

    if args.cmd == "validate":
        from maze import validate
        sys.exit(1 if validate() else 0)
    if args.cmd in ("dashboard", "report"):
        import analysis
        import dashboard
        dashboard.build(results_dir, args.mock)
        if args.cmd == "report":
            print(json.dumps(analysis.summary(results_dir), ensure_ascii=False, indent=1))
        print("dashboard:", results_dir / "dashboard.html")
        return

    from llm import LLM
    import runner
    llm = LLM(results_dir, mock=args.mock)
    status = runner.Status(results_dir, args.mock)
    names = ["junction", "diagnose", "main"] if args.cmd == "all" else [args.cmd]

    async def go():
        if args.cmd.startswith(("F", "H", "NC")):
            await runner.followup(llm, results_dir, status, args.cmd, view=args.view)
            print(args.cmd, f"spent ${llm.ledger.data['spent_usd']:.3f}")
            return
        for n in names:
            await runner.EXPERIMENTS[n](llm, results_dir, status)
            print(n, status.data["experiments"][n]["state"], f"spent ${llm.ledger.data['spent_usd']:.3f}")

    asyncio.run(_with_dashboard(go(), results_dir, args.mock))


if __name__ == "__main__":
    main()
