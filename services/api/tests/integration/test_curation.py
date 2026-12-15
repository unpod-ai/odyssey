"""Curation UI phase 1: read auth, the conversation view, filters, export and
reports -- end to end against a real app and real shards, like test_api.py."""

from __future__ import annotations

import csv
import io
import json
import tempfile
import uuid
from pathlib import Path
from typing import List, Optional

import pytest
from fastapi.testclient import TestClient
from odyssey.jsonl import write_events
from odyssey.primitives import (
    JourneyEvent,
    JourneyHeader,
    Message,
    Signal,
    Terminal,
    ToolCall,
    ToolResponse,
    VoiceEvent,
)

from odyssey_api import deps
from odyssey_api.index import manager
from odyssey_api.main import create_app
from odyssey_api.repositories import read_keys
from odyssey_api.settings import Settings

ADMIN = "admin-secret"


@pytest.fixture(autouse=True)
def _reset_index_manager():
    manager.reset_for_tests()
    yield
    manager.reset_for_tests()


def _db_uri() -> str:
    tmp_db = f"{tempfile.gettempdir()}/{uuid.uuid4().hex}.sqlite3"
    return f"sqlite:////{tmp_db.lstrip('/')}"


def _settings(journeys_dir: Path, api_key: Optional[str] = ADMIN) -> Settings:
    return Settings(journeys_dir=journeys_dir, api_key=api_key, db_uri=_db_uri())


def _client(settings: Settings) -> TestClient:
    app = create_app()
    app.dependency_overrides[deps.get_settings_dep] = lambda: settings
    return TestClient(app)


def _auth(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


class _Seq:
    def __init__(self, jid: str) -> None:
        self.jid = jid
        self.n = 0
        self.events: List[JourneyEvent] = []

    def add(self, kind: str, model_id: Optional[str] = None, **payload) -> int:
        seq = self.n
        self.events.append(
            JourneyEvent(
                journey_id=self.jid,
                seq=seq,
                kind=kind,  # type: ignore[arg-type]
                event_id=f"{self.jid}-{seq}",
                ts=f"2026-12-01T00:00:{seq:02d}+00:00",
                model_id=model_id,
                **payload,
            )
        )
        self.n += 1
        return seq


def _write(
    journeys_dir: Path,
    jid: str,
    *,
    product: Optional[str] = "acme",
    date: str = "2026-12-01",
    regenerate: bool = True,
    terminate: bool = True,
    framework: Optional[str] = "livekit",
) -> None:
    """A support call: system, user, a tool round trip, an answer the caller
    regenerated, the winning answer, a thumbs up, a voice event, the end."""
    s = _Seq(jid)
    s.add("message", message=Message(role="system", content="You are a support agent."))
    s.add("message", message=Message(role="user", content="Where is order 42?"))
    s.add(
        "message",
        model_id="gpt-4o",
        message=Message(
            role="assistant",
            tool_calls=[ToolCall(name="lookup_order", arguments={"id": 42}, id="t1")],
            usage={"prompt_tokens": 100, "completion_tokens": 10},
            provider="openai",
            latency_ms=200.0,
        ),
    )
    s.add(
        "message",
        message=Message(
            role="tool",
            tool_response=ToolResponse(
                id="t1",
                name="lookup_order",
                arguments={"id": 42},
                response={"status": "shipped"},
            ),
        ),
    )
    first = s.add(
        "message",
        model_id="gpt-4o",
        message=Message(
            role="assistant",
            content="It was cancelled.",
            usage={"prompt_tokens": 120, "completion_tokens": 5},
            provider="openai",
        ),
    )
    if regenerate:
        s.add(
            "signal",
            signal=Signal(signal="regenerated", target_seq=first, regen_order=0),
        )
        win = s.add(
            "message",
            model_id="gpt-4o",
            message=Message(
                role="assistant",
                content="It shipped yesterday.",
                usage={"input_tokens": 130, "output_tokens": 7},
                provider="openai",
            ),
        )
        s.add("signal", signal=Signal(signal="thumbs_up", target_seq=win))
    s.add("voice", voice=VoiceEvent(voice_kind="barge_in"))
    if terminate:
        s.add("terminal", terminal=Terminal(termination_reason="ENV_DONE"))
    folder = journeys_dir / product / date if product else journeys_dir / date
    folder.mkdir(parents=True, exist_ok=True)
    write_events(
        folder / f"{jid}.jsonl",
        s.events,
        header=JourneyHeader(
            journey_id=jid, data_source="support", framework=framework
        ),
    )


@pytest.fixture
def corpus(tmp_path):
    d = tmp_path / "journeys"
    _write(d, "acme_ok")
    _write(d, "acme_plain", regenerate=False, framework="pipecat")
    _write(d, "acme_open", terminate=False, date="2026-12-02")
    _write(d, "globex_ok", product="globex")
    _write(d, "flat_ok", product=None)
    return d


# --- auth --------------------------------------------------------------------


def test_open_mode_says_so(corpus):
    client = _client(_settings(corpus, api_key=None))
    assert client.get("/auth/whoami").json() == {
        "mode": "open",
        "product_slug": None,
        "name": None,
    }
    assert client.get("/journeys").json()["total"] == 5


def test_creating_a_read_key_closes_an_open_api(corpus):
    settings = _settings(corpus, api_key=None)
    client = _client(settings)
    created = read_keys.create(settings.db_uri, "acme", "alice")
    assert client.get("/journeys").status_code == 401
    who = client.get("/auth/whoami", headers=_auth(created.plaintext)).json()
    assert who == {"mode": "product", "product_slug": "acme", "name": "alice"}


def test_a_wrong_key_is_rejected(corpus):
    client = _client(_settings(corpus))
    assert client.get("/journeys").status_code == 401
    assert client.get("/journeys", headers=_auth("nope")).status_code == 401
    assert client.get("/auth/whoami", headers=_auth(ADMIN)).json()["mode"] == "admin"


def test_a_product_key_sees_only_its_product(corpus):
    settings = _settings(corpus)
    client = _client(settings)
    key = read_keys.create(settings.db_uri, "acme", "alice").plaintext
    h = _auth(key)

    ids = {j["journey_id"] for j in client.get("/journeys", headers=h).json()["items"]}
    assert ids == {"acme_ok", "acme_plain", "acme_open"}
    # Asking for another product returns nothing, not an error.
    assert client.get("/journeys?product=globex", headers=h).json()["total"] == 0
    # Another tenant's journey and an unscoped one both look nonexistent.
    assert client.get("/journeys/globex_ok", headers=h).status_code == 404
    assert client.get("/journeys/flat_ok", headers=h).status_code == 404
    assert client.get("/journeys/globex_ok/events", headers=h).status_code == 404
    assert client.get("/journeys/acme_ok", headers=h).status_code == 200

    counts = client.get("/journeys/counts", headers=h).json()
    assert {c["product_slug"] for c in counts["by_product"]} == {"acme"}
    assert client.get("/reports/overview", headers=h).json()["metrics"][0]["value"] == 3

    # Registries carry no product tag: admin only.
    for route in ("/datasets", "/models", "/runs", "/exports"):
        assert client.get(route, headers=h).status_code == 403, route
        assert client.get(route, headers=_auth(ADMIN)).status_code == 200, route


def test_a_revoked_key_stops_working(corpus):
    settings = _settings(corpus)
    client = _client(settings)
    created = read_keys.create(settings.db_uri, "acme", "bob")
    assert read_keys.revoke(settings.db_uri, created.key.id)
    assert client.get("/journeys", headers=_auth(created.plaintext)).status_code == 401


# --- the conversation --------------------------------------------------------


def test_detail_returns_each_message_once_with_its_trainability(corpus):
    client = _client(_settings(corpus))
    body = client.get("/journeys/acme_ok", headers=_auth(ADMIN)).json()

    roles = [m["role"] for m in body["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "assistant", "assistant"]
    # Steps are ranges over that list, never copies of it.
    last = body["steps"][-1]
    assert last["message_end"] == len(body["messages"])
    assert all(s["message_start"] <= s["message_end"] for s in body["steps"])

    by_content = {m["content"]: m for m in body["messages"]}
    assert by_content["It was cancelled."]["trainable_status"] == "superseded"
    assert by_content["It was cancelled."]["trainable_reason"] == "superseded"
    assert by_content["It shipped yesterday."]["trainable_reason"] == "thumbs_up"
    assert by_content["You are a support agent."]["trainable_reason"] == "context_role"

    call = body["messages"][2]
    assert call["tool_calls"] == [
        {"id": "t1", "name": "lookup_order", "arguments": {"id": 42}}
    ]
    assert call["usage"] == {
        "input_tokens": 100,
        "output_tokens": 10,
        "cache_read_tokens": None,
        "reasoning_tokens": None,
    }
    assert call["model_id"] == "gpt-4o"
    assert body["messages"][3]["tool_result"]["response"] == {"status": "shipped"}

    targets = {s["signal"]: s["target_index"] for s in body["signals"]}
    assert targets == {"regenerated": 4, "thumbs_up": 5}
    assert [v["voice_kind"] for v in body["voice_events"]] == ["barge_in"]

    t = body["trainability"]
    assert t["exportable"] is True
    assert t["dpo_pairs"] == 1
    tokens = body["tokens"]
    assert tokens["input_tokens"] == 350
    assert tokens["output_tokens"] == 22
    # Only the winning answer and the tool call are trainable targets.
    assert tokens["trainable_output_tokens"] == 17
    assert tokens["metered_turns"] == tokens["assistant_turns"] == 3
    assert body["product_slug"] == "acme"
    assert body["date"] == "2026-12-01"


def test_raw_events_and_previews(corpus):
    client = _client(_settings(corpus))
    h = _auth(ADMIN)
    raw = client.get("/journeys/acme_ok/events", headers=h).json()
    assert [e["seq"] for e in raw["events"]] == list(range(len(raw["events"])))
    assert raw["header"]["journey_id"] == "acme_ok"
    assert raw["events"][5]["kind"] == "signal"
    assert raw["events"][5]["payload"]["signal"] == "regenerated"

    dpo = client.get("/journeys/acme_ok/preview?format=dpo", headers=h).json()
    assert dpo["exportable"] is True
    assert len(dpo["rows"]) == 1
    assert dpo["rows"][0]["chosen"]["content"] == "It shipped yesterday."
    assert dpo["rows"][0]["rejected"]["content"] == "It was cancelled."

    sft = client.get("/journeys/acme_ok/preview?format=sft", headers=h).json()
    assert sft["rows"]

    blocked = client.get("/journeys/acme_open/preview?format=sft", headers=h).json()
    assert blocked["exportable"] is False
    assert blocked["rows"] == []
    assert "no terminal event" in blocked["blocked_reason"]
    traj = client.get("/journeys/acme_open/preview?format=trajectory", headers=h).json()
    assert traj["rows"][0]["_odyssey"]["complete"] is False


# --- list filters and sort ---------------------------------------------------


def _ids(client: TestClient, query: str) -> List[str]:
    body = client.get(f"/journeys?{query}", headers=_auth(ADMIN)).json()
    return [j["journey_id"] for j in body["items"]]


def test_list_filters(corpus):
    client = _client(_settings(corpus))
    assert set(_ids(client, "complete=false")) == {"acme_open"}
    assert set(_ids(client, "has_signals=true")) == {
        "acme_ok",
        "acme_open",
        "globex_ok",
        "flat_ok",
    }
    assert "acme_open" not in _ids(client, "trainable=true")
    assert set(_ids(client, "framework=pipecat")) == {"acme_plain"}
    assert set(_ids(client, "provider=openai&product=globex")) == {"globex_ok"}
    assert _ids(client, "provider=open") == []  # a whole member, not a prefix
    assert set(_ids(client, "q=acme_")) == {"acme_ok", "acme_plain", "acme_open"}
    assert _ids(client, "q=%25") == []  # LIKE wildcards are literal
    assert set(_ids(client, "date_from=2026-12-02")) == {"acme_open"}
    assert set(_ids(client, "has_voice=true")) == set(_ids(client, ""))


def test_list_rows_carry_curation_columns_and_sort(corpus):
    client = _client(_settings(corpus))
    item = client.get("/journeys?q=acme_ok", headers=_auth(ADMIN)).json()["items"][0]
    assert item["product_slug"] == "acme"
    assert item["data_source"] == "support"
    assert item["models"] == ["gpt-4o"]
    assert item["dpo_pairs"] == 1
    assert item["num_signals"] == 2
    assert item["has_voice"] is True

    by_tokens = _ids(client, "sort=tokens&order=asc")
    assert by_tokens[0] == "acme_plain"  # the one without a regenerated turn


# --- export ------------------------------------------------------------------


def test_export_csv_honours_filter_and_scope(corpus):
    settings = _settings(corpus)
    client = _client(settings)
    key = read_keys.create(settings.db_uri, "acme", "alice").plaintext
    resp = client.get("/journeys/export?format=csv&complete=true", headers=_auth(key))
    assert resp.status_code == 200
    rows = list(csv.DictReader(io.StringIO(resp.text)))
    assert {r["journey_id"] for r in rows} == {"acme_ok", "acme_plain"}
    manifest = json.loads(resp.headers["x-odyssey-export-manifest"])
    assert manifest["journeys"] == 2
    assert manifest["filter"] == {"product": "acme", "complete": True}
    assert "attachment" in resp.headers["content-disposition"]


def test_export_training_formats(corpus):
    client = _client(_settings(corpus))
    h = _auth(ADMIN)

    def lines(fmt: str, query: str = "") -> List[dict]:
        resp = client.get(f"/journeys/export?format={fmt}&{query}", headers=h)
        assert resp.status_code == 200
        return [json.loads(line) for line in resp.text.splitlines() if line]

    dpo = lines("dpo")
    # Four complete journeys regenerated once each, the incomplete one adds none.
    assert len(dpo) == 3
    assert all(r["chosen"]["content"] == "It shipped yesterday." for r in dpo)
    assert {r["conversation_id"] for r in lines("sft")} == {
        "acme_ok",
        "acme_plain",
        "globex_ok",
        "flat_ok",
    }
    raw = lines("jsonl", "q=acme_ok")
    assert {e["journey_id"] for e in raw} == {"acme_ok"}
    assert len(lines("trajectory")) == 5


# --- reports -----------------------------------------------------------------


def test_overview_never_reports_a_ratio_over_nothing_as_zero(tmp_path):
    client = _client(_settings(tmp_path / "empty"))
    metrics = {
        m["key"]: m
        for m in client.get("/reports/overview", headers=_auth(ADMIN)).json()["metrics"]
    }
    assert metrics["complete_rate"]["value"] is None
    assert metrics["complete_rate"]["state"] == "no_data"
    assert metrics["captured_tokens"]["state"] == "no_data"
    assert metrics["complete_rate"]["label"] == "Complete"


def test_overview_values(corpus):
    client = _client(_settings(corpus))
    m = {
        x["key"]: x
        for x in client.get("/reports/overview", headers=_auth(ADMIN)).json()["metrics"]
    }
    assert m["journeys"]["value"] == 5
    assert m["complete_rate"]["value"] == pytest.approx(0.8)
    assert m["dpo_pairs"]["value"] == 3
    assert m["signal_coverage"]["value"] == pytest.approx(0.8)
    assert m["captured_tokens"]["state"] == "complete"


def test_trainability_report(corpus):
    client = _client(_settings(corpus))
    r = client.get("/reports/trainability", headers=_auth(ADMIN)).json()
    assert r["journeys"] == 5
    assert r["complete_journeys"] == 4
    assert r["incomplete"] == [{"key": "no_terminal", "count": 1}]
    assert r["exportable_steps"] < r["trainable_steps"]
    reasons = {x["key"] for x in r["step_reasons"]}
    assert "thumbs_up" in reasons
    assert {g["key"] for g in r["by_framework"]} == {"livekit", "pipecat"}
    assert [d["date"] for d in r["by_date"]] == ["2026-12-01", "2026-12-02"]


def test_token_report_flags_unmetered_turns_as_partial(tmp_path):
    d = tmp_path / "journeys"
    s = _Seq("bare")
    s.add("message", message=Message(role="user", content="hi"))
    s.add("message", message=Message(role="assistant", content="hello"))
    s.add("terminal", terminal=Terminal(termination_reason="ENV_DONE"))
    (d / "acme" / "2026-12-01").mkdir(parents=True)
    write_events(
        d / "acme" / "2026-12-01" / "bare.jsonl",
        s.events,
        header=JourneyHeader(journey_id="bare"),
    )
    _write(d, "acme_ok")
    client = _client(_settings(d))
    r = client.get("/reports/tokens", headers=_auth(ADMIN)).json()
    assert r["state"] == "partial"
    assert r["metered_turns"] == 3
    assert r["assistant_turns"] == 4
    assert r["by_model"][0]["key"] == "gpt-4o"
    assert r["exportable_output_tokens"] == 17


def test_facets_are_scoped_and_counted(corpus):
    settings = _settings(corpus)
    client = _client(settings)
    admin = client.get("/journeys/facets", headers=_auth(ADMIN)).json()
    assert {f["key"]: f["count"] for f in admin["product"]} == {"acme": 3, "globex": 1}
    assert {f["key"] for f in admin["framework"]} == {"livekit", "pipecat"}
    assert admin["provider"] == [{"key": "openai", "count": 5}]
    assert admin["date"][0]["key"] == "2026-12-02"  # newest first

    key = read_keys.create(settings.db_uri, "globex", "g").plaintext
    scoped = client.get("/journeys/facets", headers=_auth(key)).json()
    assert scoped["product"] == [{"key": "globex", "count": 1}]
