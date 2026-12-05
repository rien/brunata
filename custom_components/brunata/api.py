"""Client for the Brunata Online web API."""

from __future__ import annotations

import asyncio
import base64
from datetime import UTC, date, datetime
import hashlib
import html
import logging
import re
import secrets
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import aiohttp

from .const import (
    API_URL,
    AUTH_URL,
    CLIENT_ID,
    OAUTH_SCOPE,
    REDIRECT_URI,
    USER_AGENT,
)

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=30)
LOGIN_FORM = re.compile(r'<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"')
LOGIN_ERROR = re.compile(r'id="input-error[^"]*"[^>]*>(.*?)</span>', re.S)


class BrunataError(Exception):
    """Brunata cannot be reached or sent an unexpected response."""


class BrunataAuthError(BrunataError):
    """Brunata refused the credentials or the token."""


class BrunataClient:
    """Log in to Brunata Online and read meter data."""

    def __init__(
        self, session: aiohttp.ClientSession, username: str, password: str
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._username = username
        self._password = password
        self._access_token: str | None = None
        self._refresh_token: str | None = None
        self._expires_at = 0.0
        self._token_lock = asyncio.Lock()

    async def login(self) -> None:
        """Log in with the Keycloak form and get a new token pair."""
        verifier = secrets.token_urlsafe(48)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        params = {
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "scope": OAUTH_SCOPE,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        try:
            async with aiohttp.ClientSession(
                cookie_jar=aiohttp.CookieJar(),
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT,
            ) as login_session:
                async with login_session.get(
                    f"{AUTH_URL}/authorize", params=params
                ) as resp:
                    page = await resp.text()
                form = LOGIN_FORM.search(page)
                if form is None:
                    raise BrunataError(f"No login form (HTTP {resp.status})")

                async with login_session.post(
                    html.unescape(form.group(1)),
                    data={
                        "username": self._username,
                        "password": self._password,
                        "credentialId": "",
                    },
                    allow_redirects=False,
                ) as resp:
                    location = resp.headers.get("Location", "")
                    page = await resp.text()
                if not location.startswith(REDIRECT_URI):
                    if LOGIN_FORM.search(page):
                        raise BrunataAuthError(_login_error(page))
                    raise BrunataError(
                        f"Unexpected login response (HTTP {resp.status})"
                    )

                code = parse_qs(urlparse(location).query).get("code", [None])[0]
                if code is None:
                    raise BrunataAuthError(f"No authorization code in {location}")

                await self._token_request(
                    login_session,
                    {
                        "grant_type": "authorization_code",
                        "client_id": CLIENT_ID,
                        "redirect_uri": REDIRECT_URI,
                        "scope": OAUTH_SCOPE,
                        "code": code,
                        "code_verifier": verifier,
                    },
                )
        except (aiohttp.ClientError, TimeoutError) as err:
            raise BrunataError(f"Login failed: {err}") from err
        _LOGGER.debug("Logged in to Brunata")

    async def _refresh(self) -> bool:
        try:
            await self._token_request(
                self._session,
                {
                    "grant_type": "refresh_token",
                    "client_id": CLIENT_ID,
                    "refresh_token": self._refresh_token,
                },
            )
        except BrunataAuthError as err:
            _LOGGER.debug("Token refresh refused: %s", err)
            return False
        return True

    async def _token_request(
        self, session: aiohttp.ClientSession, data: dict[str, Any]
    ) -> None:
        async with session.post(
            f"{AUTH_URL}/oauth/token",
            data=data,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        ) as resp:
            if resp.status in (400, 401):
                raise BrunataAuthError(f"Token request refused: {await resp.text()}")
            if resp.status != 200:
                raise BrunataError(f"Token request failed (HTTP {resp.status})")
            tokens = await resp.json()
        self._access_token = tokens["access_token"]
        self._refresh_token = tokens.get("refresh_token")
        self._expires_at = time.monotonic() + tokens.get("expires_in", 300) - 60

    async def _ensure_token(self) -> None:
        async with self._token_lock:
            if self._access_token and time.monotonic() < self._expires_at:
                return
            if self._refresh_token and await self._refresh():
                return
            await self.login()

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        try:
            for attempt in range(2):
                await self._ensure_token()
                async with self._session.get(
                    f"{API_URL}{path}",
                    params=params,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "application/json",
                        "Authorization": f"Bearer {self._access_token}",
                    },
                    timeout=TIMEOUT,
                ) as resp:
                    if resp.status == 401 and attempt == 0:
                        self._access_token = None
                        continue
                    if resp.status == 401:
                        raise BrunataAuthError(f"{path} refused the token")
                    resp.raise_for_status()
                    return await resp.json()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise BrunataError(f"Request to {path} failed: {err}") from err
        raise BrunataError(f"Request to {path} failed")

    async def get_user(self) -> dict[str, Any]:
        """Return the account of the logged in user."""
        return await self._get("/user")

    async def get_meters(self, day: date) -> list[dict[str, Any]]:
        """Return every meter with its latest reading."""
        return await self._get(
            "/consumer/meters", {"startdate": f"{day.isoformat()}T00:00:00.000Z"}
        )

    async def get_meter_values(
        self, meter_id: int, start: datetime, end: datetime
    ) -> tuple[list[dict[str, Any]], bool]:
        """Return the readings of one meter and if Brunata left readings out."""
        body = await self._get(
            f"/consumer/meters/{meter_id}/metervalues",
            {"startdate": _utc_iso(start), "enddate": _utc_iso(end)},
        )
        return body["meterValues"], bool(body.get("limited"))

    async def get_meter_overview(self) -> list[dict[str, Any]]:
        """Return the consumption of the last 30 days per meter."""
        return await self._get("/consumer/meteroverview")


def _utc_iso(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _login_error(page: str) -> str:
    match = LOGIN_ERROR.search(page)
    if match is None:
        return "Login refused"
    return html.unescape(re.sub(r"<[^>]+>|\s+", " ", match.group(1))).strip()
