"""Pydantic schemas for structured model output, shared by the Strands adapters.

The schemas shape what the model returns. agents.engine still validates every
field, because a schema is only a request to the model.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore")


# ---------- observe: per-frame visual notes and speech/frame alignment ----------

class FrameNote(_Strict):
    frame_id: str = Field(description="Frame id exactly as labelled, for example F3")
    quality: Literal["clear", "limited", "unusable"] = Field(
        description="unusable when steam, blur, darkness or framing hides the food")
    visible: str = Field(description="Objective description of what is visible, at most 300 characters")
    free_liquid: Literal["none", "little", "pooling", "unclear"]
    colour: str = Field(description="Visible colour of the food, or 'unclear'")
    texture: str = Field(description="Visible texture, or 'unclear'")
    action: str = Field(description="What the cook is visibly doing, or empty")
    gesture: str = Field(description="Hand or spoon gesture that indicates an amount, or empty")


class Alignment(_Strict):
    segment_id: str = Field(description="Transcript segment id, for example S2")
    frame_ids: list[str] = Field(description="Frame ids that show the moment described")
    relation: Literal["supports", "contradicts", "unrelated", "unclear"]
    note: str = Field(description="Short reason, at most 200 characters")


class ObserveOutput(_Strict):
    """Visual observations for each frame and how speech lines up with frames."""
    dish: str = Field(description="Dish that appears to be cooked, or 'unclear'")
    frames: list[FrameNote]
    alignments: list[Alignment]


# ---------- compose: draft recipe steps with evidence references ----------

class SpeechRef(_Strict):
    segment_id: str = Field(description="Transcript segment id, for example S2")
    quote: str = Field(description="Exact substring copied from that segment's text")


class DraftStep(_Strict):
    instruction: str = Field(description="One action for the cook, at most 300 characters")
    cue: str = Field(description="Observable sign that tells the cook this step is complete")
    speech: list[SpeechRef] = Field(description="Speech evidence for this step")
    visual: list[str] = Field(description="Frame ids that show this step")
    question: str = Field(description="One clarifying question for the cook, or empty")


class ComposeOutput(_Strict):
    """Draft recipe in chronological order, each step linked to evidence ids."""
    title: str = Field(description="Dish name, at most 120 characters")
    steps: list[DraftStep]


# ---------- verify: evidence check for each draft step ----------

class StepCheck(_Strict):
    step: int = Field(description="1-based index of the draft step")
    verdict: Literal["supported", "unsupported"]
    unsupported_claims: str = Field(description="Claims not backed by the evidence, or empty")
    conflict: str = Field(description="Where speech and video disagree, or empty")
    question: str = Field(description="Most important missing information as a question, or empty")


class VerifyOutput(_Strict):
    """Verdict for every draft step."""
    steps: list[StepCheck]


# ---------- assess: pan photo versus the step cue ----------

class AssessOutput(_Strict):
    """Comparison between a pan photo and the expected visual state."""
    shows_food_in_pan: bool
    matches_step_dish: Literal["yes", "no", "unclear"]
    image_quality: Literal["clear", "limited", "unusable"]
    quality_issues: list[Literal["steam", "blur", "dark", "glare", "too_far", "obstructed", "other"]]
    free_liquid: Literal["none", "little", "pooling", "unclear"]
    colour: str
    texture: str
    moisture: Literal["dry", "moist", "wet", "unclear"]
    consistency: str
    cue_met: Literal["yes", "no", "unclear"]
    problem: Literal["none", "sticking_or_scorching", "too_dry", "too_wet", "other"]
    decision: Literal["continue", "proceed", "correct", "uncertain"]
    reason: str = Field(description="Observable reason, one sentence")
    action: str = Field(description="One short next action")


SCHEMAS: dict[str, type[BaseModel]] = {
    "observe": ObserveOutput,
    "compose": ComposeOutput,
    "verify": VerifyOutput,
    "assess": AssessOutput,
}


class BriefFrame(_Strict):
    frame_id: str
    quality: Literal["clear", "limited", "unusable"]
    visible: str


class BriefObservation(_Strict):
    frames: list[BriefFrame]
    alignments: list[Alignment] = Field(default_factory=list)
