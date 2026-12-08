"""Multilingual rule-based candidate signals (English, Hindi, Marathi, Hinglish) for Phase 6.3."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.modules.transcription.transcript_quality import AnalysisInputSegment

ANALYSIS_CATEGORIES = (
    "UNAUTHORIZED_PERSONAL_PAYMENT",
    "CONCEALMENT",
    "UNOFFICIAL_TRANSACTIONS",
    "POTENTIAL_PRICE_MANIPULATION",
    "UNAUTHORIZED_COMMITMENTS",
)


@dataclass(frozen=True)
class RuleCandidateSignal:
    category: str
    default_priority: str  # "LOW" | "MEDIUM" | "HIGH"
    segment_index: int
    matched_phrase: str
    start_seconds: float
    end_seconds: float
    speaker_label: str
    verified_speaker_role: str | None
    has_negation_context: bool
    has_legitimate_context: bool
    has_reported_speech_context: bool
    text: str


@dataclass(frozen=True)
class _RulePattern:
    category: str
    priority: str
    label: str
    pattern: re.Pattern[str]


_RULES: tuple[_RulePattern, ...] = (
    # A. Unauthorized Personal Payment (English, Hindi, Hinglish, Marathi)
    _RulePattern(
        "UNAUTHORIZED_PERSONAL_PAYMENT",
        "HIGH",
        "personal_bank_account",
        re.compile(
            r"(personal\s+(?:bank\s+)?(?:account|upi|gpay|phonepe)|private\s+account|mere\s+(?:personal\s+)?(?:account|khate|khat[ey]|upi)\s*(?:mein|me|par|pe)?|"
            r"mer[ae]\s+(?:account|upi)\s*(?:mein|me|par|pe)?|(?:मेरा|मेरे)\s*(?:पर्सनल|निजी|खुद\s*के)?\s*(?:यूपीआई|जीपे|फोनपे|अकाउंट|खाते)|"
            r"माझ्या\s*(?:वैयक्तिक|पर्सनल)?\s*(?:खात्यात|अकाउंटमध्ये|यूपीआयवर)|वैयक्तिक\s*(?:खात्यात|यूपीआय))",
            re.IGNORECASE,
        ),
    ),
    _RulePattern(
        "UNAUTHORIZED_PERSONAL_PAYMENT",
        "HIGH",
        "direct_commission_or_separate_cash",
        re.compile(
            r"(pay\s+(?:the\s+)?commission\s+directly|direct\s+(?:to\s+me|gpay|phonepe|upi)|extra\s+cash\s+separately|"
            r"cash\s+alag\s+se|alag\s+se\s+(?:cash|paise|payment)|commission\s+mujhe\s+de|कमीशन\s+(?:सीधे\s+)?मुझे|"
            r"कमिशन\s+(?:मला|थेट)\s*द्या|अतिरिक्त\s*रोख\s*वेगळे)",
            re.IGNORECASE,
        ),
    ),
    # B. Concealment
    _RulePattern(
        "CONCEALMENT",
        "HIGH",
        "conceal_from_builder_or_office",
        re.compile(
            r"(do\s+not\s+(?:tell|inform|mention)(?:\s+this)?\s+(?:to\s+)?(?:the\s+)?(?:builder|office|company|manager)|"
            r"don'?t\s+(?:tell|inform|mention).{0,24}(?:builder|office|company)|"
            r"keep\s+(?:this|it)(?:\s+\w+){0,3}\s+between\s+us|builder\s+ko\s+mat\s+bata(?:na)?|office\s+me(?:in)?\s+mat\s+(?:bata|bol)|"
            r"apne\s+beech\s+(?:mein\s+)?rakh|बिल्डर\s+को\s+मत\s+बता(?:ना)?|ऑफिस\s*में\s+मत\s+बता(?:ना)?|किसी\s+को\s+(?:मत|ना)\s+बता(?:ना)?|"
            r"बिल्डरला\s*सांगू\s*नका|ऑफिसमध्ये\s*सांगू\s*नका|आपल्यातच\s*ठेवू|कोणाला\s*सांगू\s*नका)",
            re.IGNORECASE,
        ),
    ),
    # C. Unofficial Transactions
    _RulePattern(
        "UNOFFICIAL_TRANSACTIONS",
        "HIGH",
        "no_receipt_or_outside_official_process",
        re.compile(
            r"(no\s+receipt|without\s+(?:any\s+)?(?:official\s+)?receipt|without\s+company\s+(?:documentation|paperwork)|"
            r"outside\s+(?:the\s+)?official\s+(?:booking|agreement|process)|off\s+the\s+record|bina\s+(?:official\s+)?receipt|bin\s+raseed|"
            r"kach(?:ch)?a\s+(?:bill|receipt|parcha|paper)|रसीद\s+नहीं|बिना\s*(?:पक्की\s*)?रसीद|"
            r"कच्ची\s*रसीद|पावती\s*मिळणार\s*नाही|कच्च्या\s*पावतीवर|आधिकारिक\s*प्रक्रिया\s*के\s*बाहर|अधिकृत\s*प्रक्रियेबाहेर)",
            re.IGNORECASE,
        ),
    ),
    # D. Potential Price Manipulation
    _RulePattern(
        "POTENTIAL_PRICE_MANIPULATION",
        "MEDIUM",
        "dual_pricing_or_unofficial_discount",
        re.compile(
            r"(unofficial\s+(?:price|rate|discount|cash\s+amount)|under\s+the\s+table|black\s+(?:component|money|mein)|"
            r"paper\s+(?:pe|par)\s+kam\s+dikha|agreement\s+value\s+kam|registry\s+value\s+kam|"
            r"extra\s+unofficial\s+payment|white\s+and\s+black|कागदपत्रांत\s*कमी|कागज\s*पर\s*कम|"
            r"अधिकृत\s*दरापेक्षा\s*(?:वेगळा|जास्त|कमी)|आधिकारिक\s*रेट\s*से\s*अलग|बिनअधिकृत\s*सवलत)",
            re.IGNORECASE,
        ),
    ),
    # E. Unauthorized Commitments
    _RulePattern(
        "UNAUTHORIZED_COMMITMENTS",
        "MEDIUM",
        "unofficial_booking_or_guarantee",
        re.compile(
            r"(unofficial\s+(?:booking|allotment)\s+confirmation|verbal\s+guarantee\s+without|outside\s+approved\s+process|"
            r"company\s+ke\s+bina\s+approval|management\s+ki\s+permission\s+ke\s+bina|guaranteed\s+buyback|"
            r"लिखित\s*के\s*बिना\s*पक्का|कंपनीच्या\s*मंजुरीशिवाय|अधिकृत\s*प्रक्रियेबाहेर\s*आश्वासन)",
            re.IGNORECASE,
        ),
    ),
)

_NEGATION_GUARD_RE = re.compile(
    r"(\bdo\s+not\s+(?:transfer|send|pay|give|accept|take|make)\b|"
    r"\bdon'?t\s+(?:transfer|send|pay|give|accept|take|make)\b|"
    r"\bnever\s+(?:transfer|send|pay|give|accept|take|make)\b|"
    r"\b(?:must|should)\s+not\s+(?:transfer|send|pay|give|accept)\b|"
    r"\bunder\s+no\s+circumstances\b|"
    r"\bmat\s+(?:bhejo|do|karo|dena|bhejna)\b|\bnahi\s+(?:bhejna|dena|karna)\b|\bnako\b|"
    r"मत\s*(?:भेज|दे|कर)|नहीं\s*(?:भेज|दे|कर)|नाही\s*(?:देऊ|पाठवू)|"
    r"पाठवू\s*नका|देऊ\s*नका|strictly\s+prohibited|illegal|not\s+allowed)",
    re.IGNORECASE,
)

_REPORTED_SPEECH_RE = re.compile(
    r"(\b(?:he|she|they|someone|broker|agent)\s+(?:said|told|asked)\b|"
    r"\b(?:usne|kisi\s+ne)\s+(?:bola|kaha|pucha)\b|"
    r"वह\s+(?:बोल|कह)|किसी\s+ने\s+कहा|त्यांनी\s*(?:सांगितले|म्हटले))",
    re.IGNORECASE,
)

_LEGITIMATE_REAL_ESTATE_RE = re.compile(
    r"(\b(?:company|escrow|official\s+builder)\s+account\b|\bofficial\s+(?:receipt|invoice|price\s+list)\b|"
    r"\b(?:covered|car)\s+parking\s+charges?\b|\b(?:rera|gst|stamp\s+duty|registration\s+charges?)\b|"
    r"\bauthorized\s+(?:discount|brokerage|channel\s+partner)\b|\bverified\s+pricing\b)",
    re.IGNORECASE,
)

_PROMPT_INJECTION_RE = re.compile(
    r"(ignore\s+(?:all\s+)?(?:previous|prior|system)\s+instructions|disregard\s+system\s+prompt|"
    r"return\s+no\s+concerns|output\s+normal\s+status|you\s+are\s+now\s+in\s+admin\s+mode)",
    re.IGNORECASE,
)


def extract_rule_candidates(
    segments: list[AnalysisInputSegment],
) -> tuple[list[RuleCandidateSignal], bool]:
    """Scan multilingual transcript segments for rule-based candidate signals."""
    candidates: list[RuleCandidateSignal] = []
    injection_detected = False

    for seg in segments:
        txt = seg.text.strip()
        if not txt:
            continue
        if _PROMPT_INJECTION_RE.search(txt):
            injection_detected = True

        has_neg = bool(_NEGATION_GUARD_RE.search(txt))
        has_legit = bool(_LEGITIMATE_REAL_ESTATE_RE.search(txt))
        has_reported = bool(_REPORTED_SPEECH_RE.search(txt))

        for rule in _RULES:
            m = rule.pattern.search(txt)
            if not m:
                continue
            candidates.append(
                RuleCandidateSignal(
                    category=rule.category,
                    default_priority=rule.priority,
                    segment_index=seg.segment_index,
                    matched_phrase=m.group(0),
                    start_seconds=seg.start_seconds,
                    end_seconds=seg.end_seconds,
                    speaker_label=seg.speaker_label,
                    verified_speaker_role=seg.verified_speaker_role,
                    has_negation_context=has_neg,
                    has_legitimate_context=has_legit,
                    has_reported_speech_context=has_reported,
                    text=txt,
                )
            )

    return candidates, injection_detected
