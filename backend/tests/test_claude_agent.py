"""Checks the request the Claude agent sends, using a fake HTTP transport (no network)."""

import json

import anthropic
import httpx2 as httpx

from app.ai.claude import AIGenerationError, ClaudeAgent

BRIEFING_JSON = {"summary": "Overview", "guidelines": [], "news": [], "datasets": [], "literature": [
    {"title": "T", "summary": "S", "date": "2026 Nov 3", "appraisal": "A", "source_ids": ["PMID:1"]}]}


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


def test_briefing_request_and_parse():
    captured = []
    agent = make_agent(message(json.dumps(BRIEFING_JSON)), captured)
    out = agent.briefing("Cardiology", "2026-11", [{"source_id": "PMID:1", "source": "pubmed", "title": "x"}],
                         feedback="Include guidelines")
    assert out.literature[0].source_ids == ["PMID:1"]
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
        agent.briefing("Cardiology", "2026-11", [])
    except AIGenerationError as e:
        assert "declined" in str(e)
    else:
        raise AssertionError("expected AIGenerationError")


def test_web_research_resumes_a_paused_turn_and_keeps_only_searched_urls():
    """Web search runs on Anthropic's side; a long search pauses and must be sent back unchanged to resume."""
    search = {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "ESC guideline 2026"}}
    result = {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": [
        {"type": "web_search_result", "url": "https://esc.example/guideline", "title": "ESC guideline",
         "encrypted_content": "x", "page_age": None}]}
    items = {"items": [
        {"category": "guideline", "title": "ESC guideline", "summary": "Updated.", "url": "https://esc.example/guideline", "date": ""},
        {"category": "news", "title": "Made up", "summary": "Not from a search.", "url": "https://invented.example/x", "date": ""}]}
    replies = [message("", "pause_turn") | {"content": [search]},
               message("Guidelines: ESC updated its guideline.") | {"content": [result, {"type": "text", "text": "Guidelines: ESC updated its guideline."}]},
               message(json.dumps(items))]
    captured = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=replies[len(captured) - 1])

    agent = ClaudeAgent(client=anthropic.Anthropic(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler))))
    out = agent.web_research("Cardiology", "2026-11", "ESC", "NHANES")

    assert captured[0]["tools"] == [{"type": "web_search_20260318", "name": "web_search", "max_uses": 10}]
    assert "ESC" in captured[0]["messages"][0]["content"] and "NHANES" in captured[0]["messages"][0]["content"]
    # The paused turn goes back as the assistant message, with no extra user message.
    assert [m["role"] for m in captured[1]["messages"]] == ["user", "assistant"]
    assert captured[1]["messages"][1]["content"][0]["type"] == "server_tool_use"
    assert "tools" not in captured[2] and "https://esc.example/guideline" in captured[2]["messages"][0]["content"]
    assert out.notes.startswith("Guidelines") and [i.url for i in out.items] == ["https://esc.example/guideline"]
