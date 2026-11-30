import re

SENSITIVITY_PATTERNS = {
    "LEGAL_SUB_JUDICE": [
        r"\b(sub-judice|pending trial|bail hearing|interim injunction|contempt of court)\b",
        r"\b(under trial|police custody|remand)\b",
    ],
    "DEFAMATION_RISK": [
        r"\b(scam|corrupt|bribery|embezzlement|fraudster|conspiracy)\b",
        r"\b(allegedly looted|money laundering|extortion)\b",
    ],
    "UNCONFIRMED_CASUALTY": [
        r"\b(unconfirmed deaths|death toll disputed|feared dead|conflicting casualty)\b",
        r"\b(unverified toll|bodies recovered)\b",
    ],
    "COMMUNAL_SENSITIVITY": [
        r"\b(communal clash|mob lynching|blasphemy|religious riot|sectarian violence)\b",
    ],
}


def evaluate_claim_sensitivities(claim_statement: str, quote: str = "") -> list[str]:
    """Scan claim and quote for high-risk journalistic sensitivity flags."""
    combined_text = f"{claim_statement} {quote}".lower()
    flags = []

    for flag, patterns in SENSITIVITY_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, combined_text, re.IGNORECASE):
                flags.append(flag)
                break

    return flags
