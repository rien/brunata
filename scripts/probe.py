# /// script
# requires-python = ">=3.12"
# dependencies = ["requests"]
# ///
"""Log in to Brunata Online and save the raw API responses to scripts/out/."""

import base64
from datetime import datetime, timedelta
import getpass
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
import urllib.parse

import requests

BASE = "https://online.brunata.com"
AUTH = f"{BASE}/online-auth-webservice/v1/rest"
API = f"{BASE}/online-webservice/v2/rest"
CLIENT_ID = "82770188-c92e-4d16-927d-a15c472eda55"
REDIRECT = f"{BASE}/auth-redirect"
SCOPE = "openid profile email"
OUT = Path(__file__).parent / "out"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def login(username: str, password: str) -> dict:
    s = requests.Session()
    s.headers["User-Agent"] = UA
    verifier = re.sub(
        "[^a-zA-Z0-9]", "", base64.urlsafe_b64encode(os.urandom(40)).decode()
    )
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    r = s.get(
        f"{AUTH}/authorize",
        params={
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT,
            "scope": SCOPE,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        timeout=30,
    )
    m = re.search(r'<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"', r.text)
    if not m:
        sys.exit(f"Login form not found (HTTP {r.status_code})")
    r = s.post(
        html.unescape(m.group(1)),
        data={"username": username, "password": password, "credentialId": ""},
        allow_redirects=False,
        timeout=30,
    )
    location = r.headers.get("Location", "")
    if not location.startswith(REDIRECT):
        failed = OUT / "login_failed.html"
        failed.write_text(r.text)
        sys.exit(f"Login rejected (HTTP {r.status_code}). Page saved to {failed}")
    code = urllib.parse.parse_qs(urllib.parse.urlparse(location).query)["code"][0]
    r = s.post(
        f"{AUTH}/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT,
            "scope": SCOPE,
            "code": code,
            "code_verifier": verifier,
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def token_shape(tokens: dict) -> dict:
    return {
        k: (v if "token" not in k else f"<{len(v)} chars>") for k, v in tokens.items()
    }


def main() -> None:
    OUT.mkdir(exist_ok=True)
    username = input("Brunata username: ")
    password = getpass.getpass("Brunata password: ")
    tokens = login(username, password)
    print("Logged in.")

    r = requests.post(
        f"{AUTH}/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": CLIENT_ID,
        },
        headers={"User-Agent": UA},
        timeout=30,
    )
    refreshed = r.json() if r.ok else {}
    (OUT / "tokens.json").write_text(
        json.dumps(
            {
                "login": token_shape(tokens),
                "refresh_status": r.status_code,
                "refresh": token_shape(refreshed),
            },
            indent=2,
        )
    )
    if refreshed.get("access_token"):
        tokens = refreshed

    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": UA,
            "Authorization": f"Bearer {tokens['access_token']}",
            "Accept": "application/json",
        }
    )

    def get(name: str, path: str, params: dict | None = None):
        r = s.get(f"{API}{path}", params=params, timeout=30)
        body = r.json() if "json" in r.headers.get("Content-Type", "") else r.text
        (OUT / f"{name}.json").write_text(
            json.dumps(
                {"status": r.status_code, "params": params, "body": body}, indent=2
            )
        )
        print(f"{r.status_code} {path} -> {name}.json")
        return body if r.ok else None

    now = datetime.now()
    today = now.strftime("%Y-%m-%dT00:00:00.000Z")
    get("user", "/user")
    get("consumer", "/consumer")
    get("locales_en", "/locales/en/common")
    units = get("superallocationunits", "/consumer/superallocationunits") or []
    meters = get("meters", "/consumer/meters", {"startdate": today}) or []
    get("meteroverview", "/consumer/meteroverview")

    month_start = now.replace(day=1).strftime("%Y-%m-%dT00:00:00.000Z")
    year_start = now.replace(month=1, day=1).strftime("%Y-%m-%dT00:00:00.000Z")
    end = now.strftime("%Y-%m-%dT23:59:59.999Z")
    for group in units:
        for unit in group.get("allocationUnits", []):
            get(
                f"consumption_D_{unit}",
                "/consumer/consumption",
                {
                    "startdate": month_start,
                    "enddate": end,
                    "interval": "D",
                    "allocationunit": unit,
                },
            )
            get(
                f"consumption_M_{unit}",
                "/consumer/consumption",
                {
                    "startdate": year_start,
                    "enddate": end,
                    "interval": "M",
                    "allocationunit": unit,
                },
            )

    start = (now - timedelta(days=30)).strftime("%Y-%m-%dT00:00:00.000Z")
    for item in meters:
        meter_id = (item.get("meter") or {}).get("meterId")
        if meter_id is not None:
            get(
                f"metervalues_{meter_id}",
                f"/consumer/meters/{meter_id}/metervalues",
                {"startdate": start, "enddate": end},
            )

    print(f"Done. Responses are in {OUT}")


if __name__ == "__main__":
    main()
