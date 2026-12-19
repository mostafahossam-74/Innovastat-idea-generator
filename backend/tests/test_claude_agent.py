"""Checks the request the Claude agent sends, using a fake HTTP transport (no network)."""

import json

import anthropic
import httpx2 as httpx

from app.ai.claude import AIGenerationError, ClaudeAgent

DIGEST_JSON = {"summary": "Overview", "key_updates": [
    {"title": "T", "finding": "F", "clinical_significance": "C", "source_ids": ["PMID:1"]}]}


def make_agent(response_body: dict, captured: list) -> ClaudeAgent:
    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=response_body)

    client = anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    return ClaudeAgent(client=client)


def message(text: str, stop_reason: str = "end_turn") -> dict:
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "content": [{"type": "text", "text": text}], "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 10}}


def test_digest_request_and_parse():
    captured = []
    agent = make_agent(message(json.dumps(DIGEST_JSON)), captured)
    out = agent.digest("Cardiology", "2026-11", [{"source_id": "PMID:1", "source": "pubmed", "title": "x"}],
                       feedback="Include guidelines")
    assert out.key_updates[0].source_ids == ["PMID:1"]
    body = json.loads(captured[0].content)
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"]["effort"] == "high"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in captured[0].headers["anthropic-beta"]
    assert "Include guidelines" in body["messages"][0]["content"]


def test_refusal_raises():
    agent = make_agent(message("", stop_reason="refusal") | {"content": []}, [])
    try:
        agent.digest("Cardiology", "2026-11", [])
    except AIGenerationError as e:
        assert "declined" in str(e)
    else:
        raise AssertionError("expected AIGenerationError")
