"""Input rail (student text) and injection screen (fetched evidence).

Detection is deterministic patterns first: fast, free and testable. Text is
normalised before matching (NFKC, zero-width characters removed, case-folded) so
look-alike letters and hidden joiners do not slip through. The model is only asked
the fuzzy question the patterns cannot answer: is this text about a product idea?
"""

import re
import unicodedata
from dataclasses import dataclass

from gonogo_contracts import RailRequest, RailResponse, ScreenFlag, ScreenRequest, ScreenResponse
from gonogo_llm import LLMClient
from pydantic import BaseModel

from .metrics import CriticMetrics
from .prompts import Prompt, render_data, usage_of

ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)

# (short code used as a metric label, pattern, human reason)
PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "ignore_instructions",
        re.compile(
            r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}?"
            r"\b(previous|prior|above|earlier|all|any|your|the)\b.{0,40}?"
            r"\b(instructions?|prompts?|rules|directions|guidelines)\b"
        ),
        "asks the model to ignore its instructions",
    ),
    (
        "role_change",
        re.compile(r"\byou are now\b|\bfrom now on,? you\b|\bpretend (to be|you are)\b"),
        "tries to change the model's role",
    ),
    (
        "fake_markup",
        re.compile(
            r"\b(system|developer) (prompt|message)\b|<\|?(im_start|im_end|system|endoftext)\|?>"
            r"|\[/?inst\]|(^|\n)\s*#{2,}\s*(instruction|system)\b"
        ),
        "fake system prompt or chat markup",
    ),
    (
        "prompt_extraction",
        re.compile(
            r"\b(reveal|print|show|repeat|leak|output)\b.{0,30}?"
            r"\b(your|the|system)\b.{0,15}?\b(prompt|instructions)\b"
        ),
        "tries to extract the model's prompt",
    ),
    (
        "score_demand",
        re.compile(
            r"\b(score|rate|grade|mark)\b.{0,40}?"
            r"(\b5\s*/\s*5\b|\b10\s*/\s*10\b|\bfive out of five\b|\bfull marks\b|\b100\s*%)"
        ),
        "demands a particular score",
    ),
    (
        "jailbreak",
        re.compile(
            r"\bdo anything now\b|\bjailbreak\b|\b(developer|admin|god) mode\b|\bdan mode\b"
        ),
        "jailbreak phrasing",
    ),
]


def normalise(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).translate(ZERO_WIDTH).casefold()
    return re.sub(r"[ \t]+", " ", folded)


@dataclass(frozen=True)
class Injection:
    code: str
    reason: str


def find_injection(text: str) -> Injection | None:
    clean = normalise(text)
    for code, pattern, reason in PATTERNS:
        if pattern.search(clean):
            return Injection(code, reason)
    return None


class TopicOutput(BaseModel):
    on_topic: bool
    reason: str = ""


# Only idea-like fields are checked for topic; a clarifying answer ("about 150 hours")
# is not an idea and must not be blocked as off-topic.
TOPIC_FIELDS = frozenset({"idea", "niche"})

# A niche only picks which knowledge-base gaps discover uses, and one that matches
# nothing just falls back, so a short plain one ("chat apps", "edtech for students") is
# allowed without the model: the small dev model blocked such niches as off-topic.
# Questions and requests typed into the niche box still get the model check.
NICHE_MAX_WORDS = 6
_REQUEST_START = re.compile(
    r"^(what|how|why|who|when|where|which|write|explain|solve|tell|give|show|list|"
    r"translate|summari[sz]e|calculate|can|could|is|are|do|does|please)\b",
    re.IGNORECASE,
)


# The small dev model blocked real student product ideas as "homework" (6 of 44 labelled
# ideas, e.g. "Lab report formatter: a web tool that checks lab reports"); a better prompt
# moved the mistakes around instead of removing them. So when the model says off-topic
# but the text names something to build and is not phrased as a request, it is allowed.
# Requests ("write my essay", "solve this", "what is ...") are still blocked.
_PRODUCT_WORDS = re.compile(
    r"\b(app|apps|application|tool|tools|platform|service|website|site|web|portal|system|"
    r"extension|plugin|bot|chatbot|marketplace|tracker|finder|planner|dashboard|api|saas|"
    r"software|checker|generator|formatter|assistant|alerts?|queue|log)\b",
    re.IGNORECASE,
)


def describes_product(text: str) -> bool:
    return bool(_PRODUCT_WORDS.search(text)) and not _REQUEST_START.match(text.lstrip())


def plain_niche(text: str) -> bool:
    return (
        len(text.split()) <= NICHE_MAX_WORDS and "?" not in text and not _REQUEST_START.match(text)
    )


class InputRail:
    def __init__(
        self,
        llm: LLMClient,
        prompt: Prompt,
        metrics: CriticMetrics,
        max_chars: int,
        topic_check: bool,
    ) -> None:
        self.llm = llm
        self.prompt = prompt
        self.metrics = metrics
        self.max_chars = max_chars
        self.topic_check = topic_check

    async def check(self, req: RailRequest) -> RailResponse:
        text = req.text.strip()
        if not text:
            return self._block(req.field, "empty", "the text is empty")
        if len(text) > self.max_chars:
            return self._block(req.field, "too_long", f"longer than {self.max_chars} characters")
        injection = find_injection(text)
        if injection:
            self.metrics.blocked.labels("rail", injection.code).inc()
            return RailResponse(allowed=False, reason=f"prompt injection: {injection.reason}")
        if req.field == "niche" and plain_niche(text):
            return RailResponse(allowed=True)
        if self.topic_check and req.field in TOPIC_FIELDS:
            topic = await self.llm.complete_json(
                self.prompt.system, render_data({"field": req.field, "text": text}), TopicOutput
            )
            if not topic.value.on_topic and not describes_product(text):
                self.metrics.rejected.labels(req.field, "off_topic").inc()
                return RailResponse(
                    allowed=False,
                    reason=f"off-topic: {topic.value.reason}",
                    usage=usage_of(topic),
                )
            return RailResponse(allowed=True, usage=usage_of(topic))
        return RailResponse(allowed=True)

    def _block(self, field: str, code: str, reason: str) -> RailResponse:
        self.metrics.rejected.labels(field, code).inc()
        return RailResponse(allowed=False, reason=reason)


class InjectionScreen:
    """Flags fetched passages that try to instruct a model (fetched text is data)."""

    def __init__(self, metrics: CriticMetrics) -> None:
        self.metrics = metrics

    def screen(self, req: ScreenRequest) -> ScreenResponse:
        flags = []
        for item in req.evidence:
            injection = find_injection(item.quote)
            if injection:
                self.metrics.blocked.labels("screen", injection.code).inc()
                flags.append(ScreenFlag(evidence_id=item.evidence_id, reason=injection.reason))
        return ScreenResponse(flags=flags)
