import json
import os
import time

import pytest
from fastapi.testclient import TestClient

from app.ask import Answer, AskFailed
from app.config import settings
from app.main import DailyLimit, create_app
from app.store import Store

CSV = b"""Order ID,Date,Product,Qty,Total,Channel
A1,2026-01-05,Kaya,2,20,Online
A1,2026-01-05,Kopi,1,10,Online
A2,2026-02-07,Kaya,1,10,Bazaar
"""


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "data", ttl_hours=24)


@pytest.fixture
def client(store):
    with TestClient(create_app(store)) as client:
        yield client


def upload(client, data=CSV, **changes):
    files = {"file": ("shop.csv", data, "text/csv")}
    found = client.post("/api/inspect", files=files).json()
    mapping = json.dumps(found["mapping"] | changes)
    return client.post("/api/datasets", files=files, data={"mapping": mapping})


def test_upload_overview_and_delete(client, store):
    shop = upload(client).json()
    # Two rows share one order, so there are two orders and the average is 40 / 2.
    assert shop["summary"] == {"sales": 40.0, "orders": 2, "average_order": 20.0}
    assert (shop["first_date"], shop["last_date"]) == ("2026-01-05", "2026-02-07")
    cards = {card["title"]: card["result"]["rows"] for card in shop["cards"]}
    assert cards["How much did I sell each month?"] == [["2026-01", 30.0], ["2026-02", 10.0]]
    assert cards["Which products earn the most?"] == [["Kaya", 30.0], ["Kopi", 10.0]]
    assert cards["Which products sell the most units?"] == [["Kaya", 3.0], ["Kopi", 1.0]]
    assert cards["Where do my sales come from?"] == [["Online", 30.0], ["Bazaar", 10.0]]
    assert cards["Which days of the week are busiest?"] == [["Monday", 30.0], ["Saturday", 10.0]]

    url = f"/api/datasets/{shop['id']}"
    assert client.get(url).json() == shop
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.delete(url).status_code == 404
    assert list(store.folder.iterdir()) == []


def test_optional_columns_can_be_missing(client):
    shop = upload(client, order_id=None, quantity=None, channel=None).json()
    assert shop["columns"] == ["sold_on", "product", "amount"]
    assert shop["summary"]["orders"] == 3
    assert len(shop["cards"]) == 3


def test_custom_sql_runs_and_is_contained(client):
    url = f"/api/datasets/{upload(client).json()['id']}/query"
    assert client.post(url, json={"sql": "SELECT count(*) AS n FROM sales"}).json() == {
        "columns": ["n"], "rows": [[3]], "truncated": False,
    }  # fmt: skip
    refused = client.post(url, json={"sql": "DELETE FROM sales"})
    assert refused.status_code == 422
    assert client.post(url, json={"sql": "SELECT count(*) FROM sales"}).json()["rows"] == [[3]]


def test_bad_requests(client):
    files = {"file": ("shop.csv", CSV, "text/csv")}
    for mapping in ("nonsense", "[]", '{"other": 1}', '{"sold_on": 99}', '{"sold_on": -1}', "{}"):
        assert client.post("/api/datasets", files=files, data={"mapping": mapping}).status_code == 422
    big = {"file": ("shop.csv", b"a" * (settings.max_file_bytes + 1), "text/csv")}
    assert client.post("/api/inspect", files=big).status_code == 413
    for bad in ("nope", "..%2F..%2Fsecret", "a" * 43):
        assert client.get(f"/api/datasets/{bad}").status_code == 404


def test_asking(store, monkeypatch):
    monkeypatch.setattr(settings, "max_questions_per_day", 2)

    async def fake(question, info, path):
        if question == "fail":
            raise AskFailed("The AI service is busy.")
        return Answer(answerable=False, sql="", explanation=f"No costs in {info['name']}", result=None)

    with TestClient(create_app(store, fake)) as client:
        url = f"/api/datasets/{upload(client).json()['id']}/ask"
        assert client.post(url, json={"question": "What is my profit?"}).json()["explanation"] == "No costs in shop.csv"
        failed = client.post(url, json={"question": "fail"})
        assert (failed.status_code, failed.json()["detail"]) == (503, "The AI service is busy.")
        assert client.post(url, json={"question": "One more?"}).status_code == 429


def test_expired_uploads_are_hidden_and_deleted(client, store):
    shop = upload(client).json()
    for path in store.folder.iterdir():
        os.utime(path, (0, time.time() - 25 * 3600))
        if path.suffix == ".json":
            path.write_text(path.read_text().replace(str(shop["expires_at"]), "1"))
            os.utime(path, (0, time.time() - 25 * 3600))
    assert client.get(f"/api/datasets/{shop['id']}").status_code == 404
    store.purge()
    assert list(store.folder.iterdir()) == []


def test_sample_is_stable_and_complete(client):
    shop = client.post("/api/datasets/sample").json()
    # Fixed numbers, because a sample that changes between runs looks stable within one run.
    assert shop["summary"] == {"sales": 14222.9, "orders": 335, "average_order": 42.46}
    report = shop["report"]
    assert report["imported"] > 200
    assert report["skipped"] == {}
    assert list(report["excluded"]) == ["Cancelled"]
    assert len(shop["cards"]) == 5


def test_refunds_and_missing_details_are_counted_correctly(client):
    data = b"""Order ID,Date,Product,Qty,Total,Channel
A1,2026-01-05,Kaya,1,20.00,Online
,2026-01-06,Kopi,1,10.00,
,2026-01-07,Kopi,1,5.00-,
"""
    shop = upload(client, data).json()
    # Each row without an order number is one order.
    assert shop["summary"] == {"sales": 25.0, "orders": 3, "average_order": 8.33}
    cards = {card["title"]: card["result"]["rows"] for card in shop["cards"]}
    assert cards["Where do my sales come from?"] == [["Online", 20.0], ["Not given", 5.0]]


def test_the_daily_limit_starts_again_the_next_day(monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr("app.main.time.time", lambda: now)
    limit = DailyLimit(2)
    assert [limit.take() for _ in range(3)] == [True, True, False]
    now += 86_400
    assert limit.take()


def test_a_damaged_upload_is_treated_as_missing(client, store):
    shop = upload(client).json()
    (store.folder / f"{shop['id']}.json").write_text("{")
    assert client.get(f"/api/datasets/{shop['id']}").status_code == 404
