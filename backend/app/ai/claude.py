"""Claude-backed research agent. Each step is one structured-output call; web research also uses web search."""

from typing import TypeVar

import anthropic
from pydantic import BaseModel

from ..config import get_settings
from . import prompts
from .schemas import (
    BriefingOutput, ConcernOutput, GapAssessment, GapsOutput, IdeaItem, IdeasOutput, ProposalOutput, ValidityOutput,
    WebItem, WebResearch,
)

T = TypeVar("T", bound=BaseModel)

# If the model declines on safety grounds, the API retries on a fallback model.
FALLBACK = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
MAX_RESUMES = 5


class AIGenerationError(RuntimeError):
    pass


class _Extracted(BaseModel):
    items: list[WebItem]


class ClaudeAgent:
    def __init__(self, client: anthropic.Anthropic | None = None):
        self.settings = get_settings()
        # Credentials resolve from ANTHROPIC_API_KEY (or an `ant auth login` profile).
        self.client = client or anthropic.Anthropic()

    def _request(self, method, **kwargs):
        try:
            response = method(
                model=self.settings.ai_model,
                max_tokens=20000,
                system=prompts.SYSTEM,
                output_config={"effort": self.settings.ai_effort},
                **FALLBACK,
                **kwargs,
            )
        except anthropic.APIStatusError as e:
            raise AIGenerationError(f"Claude API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise AIGenerationError(f"Could not reach the Claude API: {e}") from e
        if response.stop_reason == "refusal":
            detail = response.stop_details.explanation if response.stop_details else ""
            raise AIGenerationError(f"The model declined this request. {detail}".strip())
        if response.stop_reason == "max_tokens":
            raise AIGenerationError("The response was cut off at the token limit.")
        return response

    def _call(self, user_prompt: str, output_model: type[T], feedback: str = "") -> T:
        if feedback:
            user_prompt += (
                "\n\n<reviewer_feedback>\nA previous version was sent back with this feedback from the "
                f"Innovastat review team or the client. Address it in this version:\n{feedback}\n</reviewer_feedback>"
            )
        response = self._request(
            self.client.beta.messages.parse,
            messages=[{"role": "user", "content": user_prompt}],
            output_format=output_model,
        )
        if response.parsed_output is None:
            raise AIGenerationError("The model returned no structured output.")
        return response.parsed_output

    # ------------------------------------------------------------------ web research

    def web_research(self, specialty: str, period: str, guideline_sources: str, datasets: str) -> WebResearch:
        """Search the web for guidelines, news and dataset updates. Only URLs the search returned are kept."""
        tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": self.settings.web_search_max_uses}]
        messages = [{"role": "user", "content": prompts.web_research_prompt(specialty, period, guideline_sources, datasets)}]
        notes, urls, container = [], {}, None
        for _ in range(MAX_RESUMES + 1):
            extra = {"container": container} if container else {}
            response = self._request(self.client.beta.messages.create, messages=messages, tools=tools, **extra)
            if getattr(response, "container", None):
                container = response.container.id
            for block in response.content:
                if block.type == "text":
                    notes.append(block.text)
                    for c in block.citations or []:
                        if getattr(c, "url", None):
                            urls.setdefault(c.url, c.title or "")
                elif block.type == "web_search_tool_result" and isinstance(block.content, list):
                    for r in block.content:
                        urls.setdefault(r.url, r.title or "")
            if response.stop_reason != "pause_turn":
                break
            # The server-side search loop paused: send the turn back unchanged and it resumes.
            messages.append({"role": "assistant", "content": response.content})
        else:
            raise AIGenerationError("Web research did not finish after several resumes.")

        text = "".join(notes).strip()
        if not text or not urls:
            return WebResearch(notes=text, items=[])
        extracted = self._call(prompts.web_extract_prompt(text, list(urls)), _Extracted)
        return WebResearch(notes=text, items=[i for i in extracted.items if i.url in urls])

    # ------------------------------------------------------------------ structured steps

    def briefing(self, specialty: str, period: str, records: list[dict], feedback: str = "") -> BriefingOutput:
        return self._call(prompts.briefing_prompt(specialty, period, records), BriefingOutput, feedback)

    def gaps(self, specialty: str, period: str, records: list[dict]) -> GapsOutput:
        return self._call(prompts.gaps_prompt(specialty, period, records), GapsOutput)

    def assess_gap(self, specialty: str, period: str, gap: dict, new_records: list[dict], literature: list[dict],
                   query: str) -> GapAssessment:
        return self._call(prompts.gap_assessment_prompt(specialty, period, gap, new_records, literature, query), GapAssessment)

    def ideas(self, specialty: str, gaps: list[dict], records: list[dict]) -> IdeasOutput:
        return self._call(prompts.ideas_prompt(specialty, gaps, records), IdeasOutput)

    def proposal(self, specialty: str, idea: dict, gap: dict | None, client: str, records: list[dict],
                 existing: list[dict], feedback: str = "") -> ProposalOutput:
        return self._call(prompts.proposal_prompt(specialty, idea, gap, client, records, existing), ProposalOutput, feedback)

    def draft_idea(self, specialty: str, text: str) -> IdeaItem:
        return self._call(prompts.draft_idea_prompt(specialty, text), IdeaItem)

    def validity_check(self, specialty: str, idea: dict, existing: list[dict]) -> ValidityOutput:
        return self._call(prompts.validity_prompt(specialty, idea, existing), ValidityOutput)

    def concern(self, proposal: dict, question: str, records: list[dict]) -> ConcernOutput:
        return self._call(prompts.concern_prompt(proposal, question, records), ConcernOutput)
