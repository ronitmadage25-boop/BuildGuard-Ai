"""Deterministic multilingual Indian currency, range, and property specification normalizer."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_SCALE_CRORE = Decimal("10000000")
_SCALE_LAKH = Decimal("100000")
_SCALE_THOUSAND = Decimal("1000")
_SCALE_HUNDRED = Decimal("100")

_NUMBER_WORDS: dict[str, Decimal] = {
    # English
    "zero": Decimal("0"),
    "one": Decimal("1"),
    "two": Decimal("2"),
    "three": Decimal("3"),
    "four": Decimal("4"),
    "five": Decimal("5"),
    "six": Decimal("6"),
    "seven": Decimal("7"),
    "eight": Decimal("8"),
    "nine": Decimal("9"),
    "ten": Decimal("10"),
    "eleven": Decimal("11"),
    "twelve": Decimal("12"),
    "thirteen": Decimal("13"),
    "fourteen": Decimal("14"),
    "fifteen": Decimal("15"),
    "sixteen": Decimal("16"),
    "seventeen": Decimal("17"),
    "eighteen": Decimal("18"),
    "nineteen": Decimal("19"),
    "twenty": Decimal("20"),
    "thirty": Decimal("30"),
    "forty": Decimal("40"),
    "fifty": Decimal("50"),
    "sixty": Decimal("60"),
    "seventy": Decimal("70"),
    "eighty": Decimal("80"),
    "ninety": Decimal("90"),
    # Hindi & Marathi Devanagari + Romanized
    "एक": Decimal("1"),
    "ek": Decimal("1"),
    "दो": Decimal("2"),
    "दोन": Decimal("2"),
    "do": Decimal("2"),
    "don": Decimal("2"),
    "तीन": Decimal("3"),
    "teen": Decimal("3"),
    "चार": Decimal("4"),
    "char": Decimal("4"),
    "पांच": Decimal("5"),
    "पाँच": Decimal("5"),
    "पाच": Decimal("5"),
    "paanch": Decimal("5"),
    "pach": Decimal("5"),
    "छह": Decimal("6"),
    "सहा": Decimal("6"),
    "chhah": Decimal("6"),
    "saha": Decimal("6"),
    "सात": Decimal("7"),
    "saat": Decimal("7"),
    "आठ": Decimal("8"),
    "aath": Decimal("8"),
    "नौ": Decimal("9"),
    "नऊ": Decimal("9"),
    "nau": Decimal("9"),
    "दस": Decimal("10"),
    "दहा": Decimal("10"),
    "das": Decimal("10"),
    "daha": Decimal("10"),
    "ग्यारह": Decimal("11"),
    "अकरा": Decimal("11"),
    "बारह": Decimal("12"),
    "बारा": Decimal("12"),
    "पंद्रह": Decimal("15"),
    "पंधरा": Decimal("15"),
    "बीस": Decimal("20"),
    "वीस": Decimal("20"),
    "bees": Decimal("20"),
    "पच्चीस": Decimal("25"),
    "पंचवीस": Decimal("25"),
    "pachis": Decimal("25"),
    "तीस": Decimal("30"),
    "tees": Decimal("30"),
    "पैंतीस": Decimal("35"),
    "पस्तीस": Decimal("35"),
    "चालीस": Decimal("40"),
    "चाळीस": Decimal("40"),
    "chalis": Decimal("40"),
    "पैंतालीस": Decimal("45"),
    "पंचेचाळीस": Decimal("45"),
    "paitalis": Decimal("45"),
    "पचास": Decimal("50"),
    "पन्नास": Decimal("50"),
    "pachas": Decimal("50"),
    "pannaas": Decimal("50"),
    "बावन": Decimal("52"),
    "बावन्न": Decimal("52"),
    "bawan": Decimal("52"),
    "पचपन": Decimal("55"),
    "पंचावन्न": Decimal("55"),
    "साठ": Decimal("60"),
    "saath": Decimal("60"),
    "पैंसठ": Decimal("65"),
    "पासष्ट": Decimal("65"),
    "अड़सठ": Decimal("68"),
    "अडुसष्ट": Decimal("68"),
    "सत्तर": Decimal("70"),
    "sattar": Decimal("70"),
    "पचहत्तर": Decimal("75"),
    "पंच्याहत्तर": Decimal("75"),
    "अस्सी": Decimal("80"),
    "ऐंशी": Decimal("80"),
    "assi": Decimal("80"),
    "नब्बे": Decimal("90"),
    "नव्वद": Decimal("90"),
    "nabbe": Decimal("90"),
}

_STANDALONE_FRACTIONS: dict[str, Decimal] = {
    "सवा": Decimal("1.25"),
    "sawa": Decimal("1.25"),
    "डेढ़": Decimal("1.5"),
    "डेढ": Decimal("1.5"),
    "दीड": Decimal("1.5"),
    "dedh": Decimal("1.5"),
    "deed": Decimal("1.5"),
    "ढाई": Decimal("2.5"),
    "अढ़ाई": Decimal("2.5"),
    "अडीच": Decimal("2.5"),
    "dhai": Decimal("2.5"),
    "adich": Decimal("2.5"),
    "पौने": Decimal("0.75"),
    "पावणे": Decimal("0.75"),
    "paune": Decimal("0.75"),
    "आधा": Decimal("0.5"),
    "अर्धा": Decimal("0.5"),
    "aadha": Decimal("0.5"),
    "ardha": Decimal("0.5"),
    "half": Decimal("0.5"),
}

_PREFIX_FRACTION_DELTAS: dict[str, Decimal] = {
    "सवा": Decimal("0.25"),
    "sawa": Decimal("0.25"),
    "साढ़े": Decimal("0.5"),
    "साडे": Decimal("0.5"),
    "sadhe": Decimal("0.5"),
    "sade": Decimal("0.5"),
    "पौने": Decimal("-0.25"),
    "पावणे": Decimal("-0.25"),
    "paune": Decimal("-0.25"),
}

_RANGE_SPLIT_RE = re.compile(
    r"\s+(?:to|से|ते|and|or)\s+|\s*[-–—]\s*",
    re.IGNORECASE,
)

_SCALE_PATTERNS: list[tuple[re.Pattern[str], Decimal, str]] = [
    (
        re.compile(r"\b(?:cr|crore|crores|karod)\b|करोड़|करोड|कोटी|कोटि", re.IGNORECASE),
        _SCALE_CRORE,
        "CRORE",
    ),
    (
        re.compile(
            r"\b(?:lac|lacs|lakh|lakhs)\b|(?<=\d)\s*l\b|लाखो|लाख|लक्ष",
            re.IGNORECASE,
        ),
        _SCALE_LAKH,
        "LAKH",
    ),
    (
        re.compile(r"\b(?:thousand|k)\b|(?<=\d)\s*k\b|हज़ार|हजार|hazar|hajar", re.IGNORECASE),
        _SCALE_THOUSAND,
        "THOUSAND",
    ),
    (
        re.compile(r"\bhundred\b|सौ|शंभर", re.IGNORECASE),
        _SCALE_HUNDRED,
        "HUNDRED",
    ),
]

_FOREIGN_CURRENCY_RE = re.compile(r"(\$|usd\b|us\$|eur\b|€|gbp\b|£|aed\b|dirham)", re.IGNORECASE)
_NUMERIC_TOKEN_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)")
_RUPEE_PREFIX_RE = re.compile(r"(?:₹|rs\.?|inr)", re.IGNORECASE)


@dataclass(frozen=True)
class NormalizedMonetaryValue:
    raw_text: str
    currency: str
    normalized_amount_inr: Decimal | None
    is_range: bool
    range_min_inr: Decimal | None
    range_max_inr: Decimal | None
    parsed_unit_scale: str | None
    is_uncertain: bool
    uncertainty_reason: str | None = None


def _detect_scale(text: str) -> tuple[Decimal | None, str | None]:
    for pat, mult, label in _SCALE_PATTERNS:
        if pat.search(text):
            return mult, label
    return None, None


def _extract_word_or_digit_quantity(chunk: str) -> Decimal | None:
    """Parse Arabic/Devanagari digits or Hindi/Marathi/English number words."""
    clean = chunk.translate(_DEVANAGARI_DIGITS).strip()
    m = _NUMERIC_TOKEN_RE.search(clean)
    if m:
        num_str = m.group(1).replace(",", "")
        try:
            return Decimal(num_str)
        except InvalidOperation:
            return None

    # Tokenize words (including Devanagari & Roman)
    tokens = re.findall(r"[\w\u0900-\u097F]+", clean.lower())
    if not tokens:
        return None

    # Check compound prefix fraction + integer (e.g. "साडे पन्नास", "सवा दो", "पावणे दोन")
    prefix_delta: Decimal | None = None
    filtered_tokens: list[str] = []
    for tok in tokens:
        if prefix_delta is None and tok in _PREFIX_FRACTION_DELTAS:
            # Look ahead to see if there is another number word after this modifier
            idx = tokens.index(tok)
            has_following_num = any(t in _NUMBER_WORDS for t in tokens[idx + 1 :])
            if has_following_num:
                prefix_delta = _PREFIX_FRACTION_DELTAS[tok]
                continue
        filtered_tokens.append(tok)

    total = Decimal("0")
    found_any = False
    for tok in filtered_tokens:
        if tok in _NUMBER_WORDS:
            total += _NUMBER_WORDS[tok]
            found_any = True
        elif tok in _STANDALONE_FRACTIONS and not found_any:
            total += _STANDALONE_FRACTIONS[tok]
            found_any = True

    if not found_any:
        return None

    if prefix_delta is not None:
        total += prefix_delta

    return total


def normalize_indian_currency_text(raw_text: str) -> NormalizedMonetaryValue:
    """Normalize English/Hindi/Marathi/Hinglish currency wording cleanly without guessing missing units."""
    raw = (raw_text or "").strip()
    if not raw:
        return NormalizedMonetaryValue(
            raw_text="",
            currency="INR",
            normalized_amount_inr=None,
            is_range=False,
            range_min_inr=None,
            range_max_inr=None,
            parsed_unit_scale=None,
            is_uncertain=True,
            uncertainty_reason="EMPTY_TEXT",
        )

    if _FOREIGN_CURRENCY_RE.search(raw):
        return NormalizedMonetaryValue(
            raw_text=raw,
            currency="FOREIGN_OR_NON_INR",
            normalized_amount_inr=None,
            is_range=False,
            range_min_inr=None,
            range_max_inr=None,
            parsed_unit_scale=None,
            is_uncertain=True,
            uncertainty_reason="NON_INR_CURRENCY_REQUIRES_ADMIN_CONVERSION",
        )

    normalized_text = raw.translate(_DEVANAGARI_DIGITS)

    # Check for range expression like "50 to 60 lakh" or "₹50L - ₹60L"
    parts = [p.strip() for p in _RANGE_SPLIT_RE.split(normalized_text) if p.strip()]
    if len(parts) == 2:
        overall_scale, overall_scale_label = _detect_scale(normalized_text)
        left_res = normalize_indian_currency_text(parts[0])
        right_res = normalize_indian_currency_text(parts[1])

        min_val = left_res.normalized_amount_inr
        max_val = right_res.normalized_amount_inr

        # Propagate trailing shared scale (e.g. "50 to 60 lakh" -> parts[0]="50", parts[1]="60 lakh")
        if min_val is None and overall_scale is not None:
            q_left = _extract_word_or_digit_quantity(parts[0])
            if q_left is not None and q_left < Decimal("1000"):
                min_val = (q_left * overall_scale).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
        if max_val is None and overall_scale is not None:
            q_right = _extract_word_or_digit_quantity(parts[1])
            if q_right is not None and q_right < Decimal("1000"):
                max_val = (q_right * overall_scale).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

        if min_val is not None and max_val is not None:
            lo, hi = (min_val, max_val) if min_val <= max_val else (max_val, min_val)
            return NormalizedMonetaryValue(
                raw_text=raw,
                currency="INR",
                normalized_amount_inr=None,
                is_range=True,
                range_min_inr=lo,
                range_max_inr=hi,
                parsed_unit_scale=overall_scale_label or right_res.parsed_unit_scale,
                is_uncertain=True,
                uncertainty_reason="MONETARY_RANGE_WITHOUT_SINGLE_POINT",
            )

    scale_mult, scale_label = _detect_scale(normalized_text)
    qty = _extract_word_or_digit_quantity(normalized_text)

    if qty is None:
        return NormalizedMonetaryValue(
            raw_text=raw,
            currency="INR",
            normalized_amount_inr=None,
            is_range=False,
            range_min_inr=None,
            range_max_inr=None,
            parsed_unit_scale=scale_label,
            is_uncertain=True,
            uncertainty_reason="UNPARSEABLE_MONETARY_AMOUNT",
        )

    if scale_mult is not None:
        # Handle compound e.g. "1 crore 25 lakh" when both crore and lakh appear together
        if scale_label == "CRORE":
            crore_pat = _SCALE_PATTERNS[0][0]
            m_cr = crore_pat.search(normalized_text)
            if m_cr:
                before_cr = normalized_text[: m_cr.start()]
                after_cr = normalized_text[m_cr.end() :]
                q_cr = _extract_word_or_digit_quantity(before_cr)
                lakh_scale, lakh_lbl = _detect_scale(after_cr)
                if q_cr is not None and lakh_lbl == "LAKH" and lakh_scale is not None:
                    q_lk = _extract_word_or_digit_quantity(after_cr)
                    if q_lk is not None:
                        val = (q_cr * _SCALE_CRORE + q_lk * _SCALE_LAKH).quantize(
                            Decimal("0.01"), rounding=ROUND_HALF_UP
                        )
                        return NormalizedMonetaryValue(
                            raw_text=raw,
                            currency="INR",
                            normalized_amount_inr=val,
                            is_range=False,
                            range_min_inr=None,
                            range_max_inr=None,
                            parsed_unit_scale="CRORE_LAKH",
                            is_uncertain=False,
                        )

        val = (qty * scale_mult).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return NormalizedMonetaryValue(
            raw_text=raw,
            currency="INR",
            normalized_amount_inr=val,
            is_range=False,
            range_min_inr=None,
            range_max_inr=None,
            parsed_unit_scale=scale_label,
            is_uncertain=False,
        )

    # Explicit full integer currency values (>= 1000), e.g., ₹50,00,000 or 200000
    if qty >= Decimal("1000"):
        val = qty.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return NormalizedMonetaryValue(
            raw_text=raw,
            currency="INR",
            normalized_amount_inr=val,
            is_range=False,
            range_min_inr=None,
            range_max_inr=None,
            parsed_unit_scale="EXACT_RUPEES",
            is_uncertain=False,
        )

    # Guard against bare truncated numbers like "₹68" or "68" missing lakh/crore/thousand units!
    has_currency_hint = bool(_RUPEE_PREFIX_RE.search(normalized_text))
    return NormalizedMonetaryValue(
        raw_text=raw,
        currency="INR",
        normalized_amount_inr=None,
        is_range=False,
        range_min_inr=None,
        range_max_inr=None,
        parsed_unit_scale=None,
        is_uncertain=True,
        uncertainty_reason=(
            "MISSING_UNIT_ON_CURRENCY_FIGURE"
            if has_currency_hint
            else "MISSING_UNIT_OR_SCALE"
        ),
    )


def format_inr_indian_grouping(value: Decimal | int | float | None) -> str:
    """Format Decimal rupees using Indian comma grouping (e.g. ₹50,00,000)."""
    if value is None:
        return "—"
    d = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    neg = d < 0
    d = abs(d)
    whole_int = int(d)
    frac = d - Decimal(whole_int)
    s = str(whole_int)
    if len(s) <= 3:
        grouped = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        chunks: list[str] = []
        while len(rest) > 2:
            chunks.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.append(rest)
        chunks.reverse()
        grouped = ",".join(chunks) + "," + last3

    frac_str = ""
    if frac != Decimal("0.00"):
        frac_str = f"{frac:.2f}"[1:]
    return f"{'-' if neg else ''}₹{grouped}{frac_str}"


_BHK_NORM_RE = re.compile(r"(\d+)\s*[-_]?\s*bhk", re.IGNORECASE)
_RK_NORM_RE = re.compile(r"(\d+)\s*[-_]?\s*rk", re.IGNORECASE)


def normalize_property_config(raw: str | None) -> str | None:
    """Normalize variants like '2bhk', '2 BHK', '2_BHK' -> '2 BHK'."""
    if not raw or not raw.strip():
        return None
    clean = " ".join(raw.replace("_", " ").replace("-", " ").split()).strip()
    m_bhk = _BHK_NORM_RE.search(clean)
    if m_bhk:
        return f"{m_bhk.group(1)} BHK"
    m_rk = _RK_NORM_RE.search(clean)
    if m_rk:
        return f"{m_rk.group(1)} RK"
    return clean.upper()
