import hashlib
import hmac


def constant_time_compare(left: str, right: str) -> bool:
    return hmac.compare_digest(left, right)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
