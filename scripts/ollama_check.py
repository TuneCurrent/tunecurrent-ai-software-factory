"""Check native Ollama without following redirects or using environment proxies."""

import json
import re
from http.client import HTTPConnection, HTTPException

MODEL = "qwen4:latest"


def fetch(path: str) -> dict[str, object]:
    connection = HTTPConnection("127.0.0.1", 11434, timeout=5)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status != 200:
            raise HTTPException
        data = json.loads(response.read(1_048_577))
        if not isinstance(data, dict):
            raise ValueError
        return data
    finally:
        connection.close()


def main() -> int:
    try:
        version = fetch("/api/version").get("version")
        if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
            raise ValueError
        print(f"Ollama {version} available")
        models = fetch("/api/tags").get("models")
        if not isinstance(models, list):
            raise ValueError
        for model in models:
            if not isinstance(model, dict) or not isinstance(model.get("name"), str):
                raise ValueError
            if model["name"] == MODEL:
                print(f"{MODEL} installed")
                return 0
        print(f"{MODEL} missing")
    except TimeoutError:
        print("Ollama request timed out")
    except (OSError, HTTPException):
        print("Ollama endpoint unavailable")
    except (ValueError, RecursionError):
        print("Malformed Ollama response")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
