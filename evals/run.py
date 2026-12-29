"""Asks the real AI every question and prints the score. This makes paid AI calls.

From the backend folder:  python ../evals/run.py [--only CASE_ID]
"""

import argparse
import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "backend")]

from cases import CASES, Case  # noqa: E402
from score import passed  # noqa: E402

from app.ask import AskFailed, ask  # noqa: E402
from app.config import settings  # noqa: E402
from app.importer import clean_rows, guess_mapping, read_table  # noqa: E402
from app.sample import sample_csv  # noqa: E402
from app.store import Store  # noqa: E402

TIMEOUT_SECONDS = 120


def sample_shop(folder: Path) -> tuple[dict, Path]:
    headers, body = read_table(sample_csv(), settings.max_rows)
    rows, report = clean_rows(body, guess_mapping(headers))
    columns = ["order_id", "sold_on", "product", "quantity", "amount", "channel"]
    store = Store(folder, 24)
    return store.get(store.create(rows, columns, report.as_dict(), "Example shop")["id"])


async def run_case(case: Case, shop: tuple[dict, Path], slots: asyncio.Semaphore) -> dict:
    async with slots:
        started = time.monotonic()
        calls = []  # filled in even when a reply is unusable, because it is still billed

        def record(message) -> None:
            calls.append({"model": message.model, "usage": message.usage.model_dump()})

        row = {"id": case.id, "question": case.question, "calls": calls}
        try:
            answer = await asyncio.wait_for(ask(case.question, *shop, on_message=record), TIMEOUT_SECONDS)
            row |= {"passed": passed(case, answer, shop[1]), "output": answer.model_dump()}
        except (AskFailed, TimeoutError) as error:
            row["error"] = str(error) or "timed out"
        row["seconds"] = round(time.monotonic() - started, 1)
        print(f"{case.id:18} {row.get('error') or ('pass' if row['passed'] else 'FAIL')}  {row['seconds']}s")
        return row


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only")
    args = parser.parse_args()
    cases = [case for case in CASES if args.only in (None, case.id)]
    if not cases:
        parser.error("no matching case")

    with tempfile.TemporaryDirectory() as folder:
        shop, slots = sample_shop(Path(folder)), asyncio.Semaphore(4)
        rows = await asyncio.gather(*(run_case(case, shop, slots) for case in cases))
    calls = [call for row in rows for call in row["calls"]]
    report = {
        "model": settings.model,
        "effort": settings.effort,
        "questions": len(rows),
        "passed": sum(row.get("passed", False) for row in rows),
        "errors": sum("error" in row for row in rows),
        "answered_by": sorted({call["model"] for call in calls}),
        "input_tokens": sum(call["usage"]["input_tokens"] for call in calls),
        "output_tokens": sum(call["usage"]["output_tokens"] for call in calls),
        "rows": rows,
    }
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    path = results / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=2))
    print(f"Saved to {path}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
