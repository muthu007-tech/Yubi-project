import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Tuple


def _luhn_valid(digits: str) -> bool:
    if len(digits) < 13 or len(digits) > 16:
        return False
    total = 0
    reverse_digits = digits[::-1]
    for i, ch in enumerate(reverse_digits):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


PII_PATTERNS: List[Tuple[str, re.Pattern[str], str]] = [
    ("PAN", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"), "[REDACTED_PAN]"),
    ("OTP_PIN", re.compile(r"(?i)\b(?:otp|pin|cvv|mpin|passcode)\s*(?:is|:|=)?\s*\d{3,6}\b"), "[REDACTED_OTP_PIN]"),
    ("AADHAAR", re.compile(r"(?<!\d[\s-])\b[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}\b(?![\s-]?\d)|(?<!\d[\s-])\b[2-9]\d{11}\b(?![\d-])"), "[REDACTED_AADHAAR]"),
    ("BANK_ACCOUNT", re.compile(r"(?i)\b(?:account\s*(?:number|no|#)?\s*(?:is|:)?\s*)\d{9,18}\b"), "[REDACTED_ACCOUNT]"),
    ("EMAIL", re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("PHONE", re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b"), "[REDACTED_PHONE]"),
]

CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[ -]*?){13,16}\b")

SPEAKER_PREFIX_RE = re.compile(
    r"^\s*(?:\[\d{1,2}:\d{2}(?::\d{2})?\]\s*)?(agent|assistant|bot|ai|voice_agent|customer|user|caller|client|system)\s*:\s*(.+)$",
    re.IGNORECASE,
)

SPEAKER_MAP = {
    "agent": "AGENT",
    "assistant": "AGENT",
    "bot": "AGENT",
    "ai": "AGENT",
    "voice_agent": "AGENT",
    "customer": "CUSTOMER",
    "user": "CUSTOMER",
    "caller": "CUSTOMER",
    "client": "CUSTOMER",
    "system": "SYSTEM",
}


@dataclass
class ProcessedSegment:
    segment_index: int
    speaker: str
    raw_text: str
    normalized_text: str
    redacted_text: str
    pii_entities: List[Dict[str, str]]
    start_offset: int
    end_offset: int


@dataclass
class ProcessedTranscript:
    normalized_transcript: str
    redacted_transcript: str
    segments: List[ProcessedSegment]
    pii_detected_count: int
    pii_types: List[str]


def normalize_text(text: str) -> str:
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", cleaned)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line)


def detect_and_redact_pii(text: str) -> Tuple[str, List[Dict[str, str]]]:
    redacted = text
    entities: List[Dict[str, str]] = []

    # Credit cards checked with Luhn validation before other digit patterns
    def _replace_card(match: re.Match[str]) -> str:
        raw_val = match.group(0)
        digits = re.sub(r"\D", "", raw_val)
        if _luhn_valid(digits):
            entities.append({"type": "CREDIT_CARD", "masked": "[REDACTED_CARD]"})
            return "[REDACTED_CARD]"
        return raw_val

    redacted = CARD_CANDIDATE_RE.sub(_replace_card, redacted)

    for pii_type, pattern, placeholder in PII_PATTERNS:
        matches = pattern.findall(redacted)
        if matches:
            for _ in matches:
                entities.append({"type": pii_type, "masked": placeholder})
            redacted = pattern.sub(placeholder, redacted)

    return redacted, entities


def process_transcript(raw_transcript: str) -> ProcessedTranscript:
    normalized = normalize_text(raw_transcript)
    raw_lines = [line.strip() for line in normalized.splitlines() if line.strip()]

    segments: List[ProcessedSegment] = []
    all_pii_types: List[str] = []
    total_pii = 0
    cursor = 0

    for idx, line in enumerate(raw_lines):
        match = SPEAKER_PREFIX_RE.match(line)
        if match:
            raw_speaker = match.group(1).lower()
            speaker = SPEAKER_MAP.get(raw_speaker, "UNKNOWN")
            utterance = match.group(2).strip()
        else:
            speaker = "AGENT" if idx % 2 == 1 and len(raw_lines) > 1 else "UNKNOWN"
            utterance = line

        norm_utterance = re.sub(r"\s+", " ", utterance).strip()
        redacted_utterance, entities = detect_and_redact_pii(norm_utterance)
        total_pii += len(entities)
        for ent in entities:
            if ent["type"] not in all_pii_types:
                all_pii_types.append(ent["type"])

        start_offset = cursor
        end_offset = start_offset + len(norm_utterance)
        cursor = end_offset + 1

        segments.append(
            ProcessedSegment(
                segment_index=idx,
                speaker=speaker,
                raw_text=line,
                normalized_text=norm_utterance,
                redacted_text=redacted_utterance,
                pii_entities=entities,
                start_offset=start_offset,
                end_offset=end_offset,
            )
        )

    redacted_full = "\n".join(f"{seg.speaker}: {seg.redacted_text}" for seg in segments)
    normalized_full = "\n".join(f"{seg.speaker}: {seg.normalized_text}" for seg in segments)

    return ProcessedTranscript(
        normalized_transcript=normalized_full,
        redacted_transcript=redacted_full,
        segments=segments,
        pii_detected_count=total_pii,
        pii_types=all_pii_types,
    )
