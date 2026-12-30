"""Runs the real SDK against a fake server, so the request and every failure path are checked for free."""

import asyncio
import json
import threading

import anthropic
import httpx2
import pytest

from app.ask import AskFailed, ask
from app.sandbox import run_sql
from app.store import Store


@pytest.fixture
def shop(tmp_path):
    store = Store(tmp_path, 24)
    rows = [("A1", "2026-01-05", "Secret Kaya", 2, 20.0, "Online"), ("A2", "2026-02-07", "Kopi", 1, 10.0, "Bazaar")]
    columns = ["order_id", "sold_on", "product", "quantity", "amount", "channel"]
    return store.get(store.create(rows, columns, {}, "shop.csv")["id"])


def reply(sql="SELECT count(*) AS n FROM sales", answerable=True, stop_reason="end_turn", text=None) -> bytes:
    text = text or json.dumps({"answerable": answerable, "sql": sql, "explanation": "Counts rows."})
    usage = {"input_tokens": 10, "output_tokens": 10}
    message = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": [],
        "stop_reason": None, "stop_sequence": None, "usage": usage,
    }  # fmt: skip
    events = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None}, "usage": usage},
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def call(shop, *replies):
    """Asks one question. Returns the answer and the requests that were sent."""
    waiting, sent = list(replies), []

    def respond(request):
        sent.append(json.loads(request.content))
        body = waiting.pop(0)
        if isinstance(body, Exception):
            raise body
        if isinstance(body, int):
            return httpx2.Response(body, json={"type": "error", "error": {"type": "api_error", "message": "detail"}})
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    async def go():
        http = anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(respond))
        async with anthropic.AsyncAnthropic(api_key="test", http_client=http, max_retries=0) as client:
            return await ask("How many sales?", *shop, client=client)

    return asyncio.run(go()), sent


def test_answer_and_what_is_sent(shop):
    answer, sent = call(shop, reply())
    assert answer.result.rows == [[2]]
    assert sent[0]["model"] == "claude-opus-5-6"
    assert sent[0]["fallbacks"] == "default"
    prompt = sent[0]["messages"][0]["content"]
    assert "How many sales?" in prompt
    assert "2026-01-05 to 2026-02-07" in prompt
    assert "Bazaar, Online" in prompt
    assert "Secret Kaya" not in json.dumps(sent)  # no sales rows leave the server


def test_unanswerable(shop):
    answer, _ = call(shop, reply(sql="", answerable=False))
    assert not answer.answerable
    assert answer.result is None


def test_a_failed_query_gets_one_second_try(shop):
    answer, sent = call(shop, reply(sql="SELECT profit FROM sales"), reply())
    assert answer.result.rows == [[2]]
    assert "no such column: profit" in sent[1]["messages"][0]["content"]

    with pytest.raises(AskFailed, match="No working query"):
        call(shop, reply(sql="DELETE FROM sales"), reply(sql="DELETE FROM sales"))


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (reply(stop_reason="max_tokens"), "rephrasing"),
        (reply(stop_reason="refusal"), "rephrasing"),
        (reply(text='{"answerable": tr'), "try again"),
        (401, "not set up"),
        (429, "busy"),
        (500, "returned an error"),
        (httpx2.ConnectError("detail"), "could not be reached"),
    ],
)
def test_failures_become_safe_messages(shop, body, message):
    with pytest.raises(AskFailed, match=message) as caught:
        call(shop, body)
    assert "detail" not in str(caught.value)


def test_queries_run_in_another_thread(shop, monkeypatch):
    threads = []

    def spy(path, sql):
        threads.append(threading.get_ident())
        return run_sql(path, sql)

    monkeypatch.setattr("app.ask.run_sql", spy)
    call(shop, reply(sql="SELECT profit FROM sales"), reply())
    assert len(threads) == 2
    assert threading.get_ident() not in threads


def test_the_second_try_can_say_there_is_no_answer(shop):
    answer, sent = call(shop, reply(sql="SELECT profit FROM sales"), reply(sql="", answerable=False))
    assert (answer.answerable, answer.result, len(sent)) == (False, None, 2)
