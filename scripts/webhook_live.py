"""Local synthetic fixture only."""

import hmac
import json
from uuid import uuid4

import httpx

from factory.integrations.events import PATH
from factory.integrations.github import REPO, config


def main() -> None:
    secret = config()[1].get_secret_value().encode()
    delivery = str(uuid4())
    body = {
        "factory_synthetic": True,
        "action": "opened",
        "sender": {"id": 1},
        "repository": {"id": 1501431853, "full_name": REPO},
        "issue": {
            "id": 1,
            "number": 1,
            "updated_at": "2026-12-25T00:00:00Z",
            "title": "Synthetic acceptance",
        },
    }
    raw = json.dumps(body).encode()
    with httpx.Client(base_url="http://127.0.0.1:18222", trust_env=False) as c:
        for data, d, key, code in [
            (raw, delivery, b"wrong", 401),
            (raw, delivery, secret, 200),
            (raw, delivery, secret, 200),
            (raw + b" ", delivery, secret, 409),
            (raw, str(uuid4()), secret, 200),
        ]:
            r = c.post(
                PATH,
                content=data,
                headers={
                    "content-type": "application/json",
                    "X-GitHub-Event": "issues",
                    "X-GitHub-Delivery": d,
                    "X-Hub-Signature-256": "sha256=" + hmac.digest(key, data, "sha256").hex(),
                },
            )
            print(d, r.status_code, r.json().get("event"), r.json().get("status"))
            if r.status_code != code:
                raise RuntimeError


if __name__ == "__main__":
    main()
