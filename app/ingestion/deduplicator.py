import re
from typing import Iterable
from simhash import Simhash
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode


def clean_url(url: str) -> str:
    """Strip tracking query parameters from URLs."""
    parsed = urlparse(url)
    tracking_params = {
        "utm_source", "utm_medium", "utm_campaign", "utm_term",
        "utm_content", "fbclid", "gclid", "ref_src", "feature",
    }
    filtered_queries = [
        (k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in tracking_params
    ]
    new_query = urlencode(filtered_queries)
    return urlunparse(parsed._replace(query=new_query, fragment=""))


def tokenize_shingles(text: str, n: int = 3) -> list[str]:
    """Generate n-gram word shingles for SimHash computation."""
    tokens = re.findall(r"\w+", text.lower(), re.UNICODE)
    if len(tokens) < n:
        return tokens
    return [" ".join(tokens[i : i + n]) for i in range(len(tokens) - n + 1)]


def compute_simhash(text: str) -> int:
    """Compute 64-bit signed SimHash integer from input text (compatible with SQLite/Postgres BIGINT)."""
    shingles = tokenize_shingles(text, n=3)
    if not shingles:
        return 0
    val = Simhash(shingles).value
    # Convert unsigned 64-bit int to signed 64-bit int for database compatibility
    if val >= (1 << 63):
        val -= (1 << 64)
    return val


def hamming_distance(hash1: int, hash2: int) -> int:
    """Calculate the Hamming distance (number of differing bits) between two 64-bit integers."""
    x = (hash1 ^ hash2) & 0xFFFFFFFFFFFFFFFF
    return bin(x).count("1")


def is_near_duplicate(hash1: int, hash2: int, threshold: int = 3) -> bool:
    """Return True if two hashes have Hamming distance <= threshold."""
    return hamming_distance(hash1, hash2) <= threshold
