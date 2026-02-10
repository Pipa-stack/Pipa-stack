from __future__ import annotations

import time
from dataclasses import dataclass

import httpx


@dataclass
class LwaToken:
    access_token: str
    expires_at: float


class LwaAuth:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self._token: LwaToken | None = None

    def get_access_token(self) -> str:
        now = time.time()
        if self._token and self._token.expires_at - 60 > now:
            return self._token.access_token
        with httpx.Client(timeout=30.0) as client:
            response = client.post(
                "https://api.amazon.com/auth/o2/token",
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": self.refresh_token,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                },
            )
            response.raise_for_status()
            data = response.json()
            self._token = LwaToken(
                access_token=data["access_token"],
                expires_at=now + int(data.get("expires_in", 3600)),
            )
            return self._token.access_token
