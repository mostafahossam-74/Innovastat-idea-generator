"""Claude-backed research agent. Each pipeline step is one structured-output call."""

from typing import TypeVar

import anthropic
from pydantic import BaseModel

from ..config import get_settings
from . import prompts
from .schemas import DigestOutput, GapsOutput, IdeasOutput, ProposalOutput

T = TypeVar("T", bound=BaseModel)


class AIGenerationError(RuntimeError):
    pass


class ClaudeAgent:
    def __init__(self, client: anthropic.Anthropic | None = None):
        self.settings = get_settings()
        # Credentials resolve from ANTHROPIC_API_KEY (or an `ant auth login` profile).
        self.client = client or anthropic.Anthropic()

    def _call(self, user_prompt: str, output_model: type[T], feedback: str = "") -> T:
        if feedback:
            user_prompt += (
                "\n\n<reviewer_feedback>\nA previous version was sent back by the Innovastat review team "
                f"with this feedback. Address it in this version:\n{feedback}\n</reviewer_feedback>"
            )
        try:
            response = self.client.beta.messages.parse(
                model=self.settings.ai_model,
                max_tokens=16000,
                system=prompts.SYSTEM,
                messages=[{"role": "user", "content": user_prompt}],
                output_format=output_model,
                output_config={"effort": self.settings.ai_effort},
                # If the model declines on safety grounds, the API retries on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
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
        if response.parsed_output is None:
            raise AIGenerationError("The model returned no structured output.")
        return response.parsed_output

    def digest(self, specialty: str, period: str, records: list[dict], feedback: str = "") -> DigestOutput:
        return self._call(prompts.digest_prompt(specialty, period, records), DigestOutput, feedback)

    def gaps(self, specialty: str, digest_summary: str, key_updates: list[dict], records: list[dict], feedback: str = "") -> GapsOutput:
        return self._call(prompts.gaps_prompt(specialty, digest_summary, key_updates, records), GapsOutput, feedback)

    def ideas(self, specialty: str, gap: dict, records: list[dict], doctor_profiles: list[str], feedback: str = "") -> IdeasOutput:
        return self._call(prompts.ideas_prompt(specialty, gap, records, doctor_profiles), IdeasOutput, feedback)

    def proposal(self, specialty: str, idea: dict, gap: dict, doctor: str, records: list[dict], existing: list[dict], feedback: str = "") -> ProposalOutput:
        return self._call(prompts.proposal_prompt(specialty, idea, gap, doctor, records, existing), ProposalOutput, feedback)
