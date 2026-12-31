"""Hunter v2 business contact lookups. See https://hunter.io/api-documentation/v2."""

import json
from datetime import date
from typing import Protocol
from urllib.parse import urlencode

import urllib3


class ContactProvider(Protocol):
    def find_people(self, domain: str, roles: list[str], offset: int, limit: int): ...
    def find_email(self, domain: str, name: str): ...
    def verify(self, email: str): ...


class Hunter:
    def __init__(self, request):
        self.request = request

    def find_people(self, domain, roles, offset, limit):
        return self.request(
            "domain-search",
            {
                "domain": domain,
                "type": "personal",
                "required_field": "full_name,position",
                "job_titles": ",".join(roles),
                "offset": offset,
                "limit": limit,
            },
        )

    def find_email(self, domain, name):
        return self.request("email-finder", {"domain": domain, "full_name": name})

    def verify(self, email):
        return self.request("email-verifier", {"email": email})


def send(key, endpoint, params):
    # Never follow a redirect with credentials or retry a billable request.
    pool = urllib3.HTTPSConnectionPool(
        "api.hunter.io", timeout=urllib3.Timeout(connect=5, read=27), retries=False
    )
    try:
        response = pool.request(
            "GET",
            "/v2/" + endpoint + "?" + urlencode(params),
            headers={"X-API-KEY": key, "Accept": "application/json"},
            redirect=False,
            preload_content=False,
        )
        try:
            data = None
            if response.status == 200:
                try:
                    body = response.read(2000001)
                    if len(body) <= 2000000:
                        data = json.loads(body).get("data")
                except (ValueError, AttributeError, urllib3.exceptions.HTTPError):
                    pass
            return response.status, response.headers, data
        finally:
            response.close()
    finally:
        pool.close()


def verification(item, direct=False):
    check = item.get("verification") or {}
    if not isinstance(check, dict):
        return None
    status = item.get("status") if direct else check.get("status")
    if status in ("invalid", "disposable"):
        verdict = "Invalid"
    elif status == "valid" and not item.get("accept_all"):
        verdict = "Valid"
    elif status in ("accept_all", "webmail", "valid", "risky"):
        verdict = "Risky"
    else:
        return None
    try:
        verified = date.fromisoformat(str(check.get("date"))[:10])
    except ValueError:
        # Do not mark an undated address valid. Disposable addresses may lack a date.
        if verdict != "Invalid":
            return None
        verified = date.today()
    if verified > date.today():
        return None
    return verdict, verified
