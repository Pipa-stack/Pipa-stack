from __future__ import annotations

import datetime as dt
import hashlib
import hmac
from urllib.parse import quote


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


class SigV4Signer:
    def __init__(self, access_key: str, secret_key: str, region: str, service: str = "execute-api") -> None:
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region
        self.service = service

    def sign(
        self,
        method: str,
        host: str,
        path: str,
        query: str,
        payload: str,
        amz_date: str,
        date_stamp: str,
        headers: dict[str, str],
    ) -> str:
        canonical_uri = quote(path or "/", safe="/-_.~")
        canonical_query = query
        sorted_headers = {k.lower(): v.strip() for k, v in sorted(headers.items(), key=lambda kv: kv[0].lower())}
        canonical_headers = "".join(f"{k}:{v}\n" for k, v in sorted_headers.items())
        signed_headers = ";".join(sorted_headers.keys())
        payload_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        canonical_request = "\n".join(
            [method.upper(), canonical_uri, canonical_query, canonical_headers, signed_headers, payload_hash]
        )

        credential_scope = f"{date_stamp}/{self.region}/{self.service}/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        k_date = _sign(("AWS4" + self.secret_key).encode("utf-8"), date_stamp)
        k_region = _sign(k_date, self.region)
        k_service = _sign(k_region, self.service)
        signing_key = _sign(k_service, "aws4_request")
        signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        return (
            f"AWS4-HMAC-SHA256 Credential={self.access_key}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )


def amz_dates() -> tuple[str, str]:
    now = dt.datetime.utcnow()
    return now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
