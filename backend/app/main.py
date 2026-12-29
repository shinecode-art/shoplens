import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from starlette.concurrency import run_in_threadpool

from .ask import Answer, AskFailed, ask
from .config import settings
from .importer import FIELDS, ImportFailed, clean_rows, guess_mapping, read_table
from .reports import questions, summary
from .sample import sample_csv
from .sandbox import MAX_SQL, QueryFailed, Result, run_sql
from .store import Store

log = logging.getLogger(__name__)
PURGE_EVERY = 15 * 60
MAPPING = TypeAdapter(dict[str, int | None])


class Query(BaseModel):
    sql: str = Field(min_length=1, max_length=MAX_SQL)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class DailyLimit:
    """Counts in memory, so it starts again when the server restarts."""

    def __init__(self, limit: int):
        self.limit = limit
        self.day = 0
        self.used = 0

    def take(self) -> bool:
        today = int(time.time() // 86400)
        if today != self.day:
            self.day, self.used = today, 0
        if self.used >= self.limit:
            return False
        self.used += 1
        return True


def create_app(store: Store | None = None, answer: Callable[..., Awaitable[Answer]] = ask) -> FastAPI:
    db = store or Store(settings.data_dir, settings.ttl_hours)
    limit = DailyLimit(settings.max_questions_per_day)

    async def purge_forever() -> None:
        while True:
            try:
                await run_in_threadpool(db.purge)
            except Exception:
                log.exception("Could not delete expired uploads")
            await asyncio.sleep(PURGE_EVERY)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        purger = asyncio.create_task(purge_forever())
        yield
        purger.cancel()

    app = FastAPI(title="ShopLens API", lifespan=lifespan)

    def read_upload(file: UploadFile) -> tuple[list[str], list[list]]:
        data = file.file.read(settings.max_file_bytes + 1)
        if len(data) > settings.max_file_bytes:
            raise HTTPException(413, f"The file is larger than {settings.max_file_bytes // 1024 // 1024} MB.")
        try:
            return read_table(data, settings.max_rows)
        except ImportFailed as error:
            raise HTTPException(422, str(error)) from error

    def save(body: list[list], mapping: dict[str, int | None], name: str) -> dict:
        try:
            rows, report = clean_rows(body, mapping)
        except ImportFailed as error:
            raise HTTPException(422, str(error)) from error
        columns = [
            name
            for name in ("order_id", "sold_on", "product", "quantity", "amount", "channel")
            if mapping.get(name) is not None
        ]
        return db.create(rows, columns, report.as_dict(), name)

    def find(dataset_id: str) -> tuple[dict, Path]:
        found = db.get(dataset_id)
        if found is None:
            raise HTTPException(404, "This upload does not exist or has expired.")
        return found

    def overview(info: dict, path: Path) -> dict:
        cards = []
        for item in questions(info["columns"]):
            cards.append({**item, "result": run_sql(path, item["sql"])})
        return {**info, "summary": summary(path, info["columns"]), "cards": cards}

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/inspect")
    def inspect(file: UploadFile) -> dict:
        headers, body = read_upload(file)
        preview = [["" if cell is None else str(cell)[:80] for cell in row] for row in body[:3]]
        return {"headers": headers, "preview": preview, "mapping": guess_mapping(headers), "rows": len(body)}

    @app.post("/api/datasets", status_code=201)
    def create(file: UploadFile, mapping: Annotated[str, Form(max_length=2000)]) -> dict:
        try:
            chosen = MAPPING.validate_python(json.loads(mapping))
        except (ValidationError, ValueError) as error:
            raise HTTPException(422, "The chosen columns could not be read.") from error
        if not set(chosen) <= set(FIELDS):
            raise HTTPException(422, "The chosen columns could not be read.")
        headers, body = read_upload(file)
        if any(index is not None and not 0 <= index < len(headers) for index in chosen.values()):
            raise HTTPException(422, "A chosen column is not in the file.")
        info = save(body, chosen, (file.filename or "Your file")[:100])
        return overview(*find(info["id"]))

    @app.post("/api/datasets/sample", status_code=201)
    def create_sample() -> dict:
        headers, body = read_table(sample_csv(), settings.max_rows)
        info = save(body, guess_mapping(headers), "Example shop")
        return overview(*find(info["id"]))

    @app.get("/api/datasets/{dataset_id}")
    def read(dataset_id: str) -> dict:
        return overview(*find(dataset_id))

    @app.delete("/api/datasets/{dataset_id}", status_code=204)
    def remove(dataset_id: str) -> None:
        if not db.delete(dataset_id):
            raise HTTPException(404, "This upload does not exist or has expired.")

    @app.post("/api/datasets/{dataset_id}/query")
    def query(dataset_id: str, body: Query) -> Result:
        _, path = find(dataset_id)
        try:
            return run_sql(path, body.sql)
        except QueryFailed as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/api/datasets/{dataset_id}/ask")
    async def ask_question(dataset_id: str, body: Question) -> Answer:
        info, path = await run_in_threadpool(find, dataset_id)
        if not limit.take():
            raise HTTPException(429, "The daily limit for free-form questions was reached. Try again tomorrow.")
        try:
            return await answer(body.question, info, path)
        except AskFailed as error:
            raise HTTPException(503, str(error)) from error

    return app


app = create_app()
