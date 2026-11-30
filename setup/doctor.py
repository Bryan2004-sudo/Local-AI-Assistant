"""Check an installed, local Ollama model with a fixed, optional inference test."""

import argparse
import http.client
import json
import re
import sys
from collections.abc import Sequence


# Published short model IDs detect upstream tag changes. They are not signatures.
MODEL_IDS = {
    "qwen3:0.6b": "7df6b6e09427",
    "qwen3:1.7b": "8f68893c685c",
    "qwen3:4b": "359d7dd4bcda",
    "qwen3:8b": "500a1f067a9f",
}

MAX_BODY = 512 * 1024
PORT = 11434
ROUTES = {
    ("GET", "/api/version"), ("GET", "/api/tags"),
    ("POST", "/api/show"), ("POST", "/api/generate"),
}


class SetupError(Exception):
    """A setup issue whose message is safe to show on the console."""


def request_json(method: str, route: str, payload: dict | None = None) -> dict:
    if (method, route) not in ROUTES:
        raise SetupError("Unsupported setup operation.")
    timeout = 120 if route == "/api/generate" else 5
    # HTTPConnection uses a direct socket. It never follows redirects or looks
    # at HTTP_PROXY, DNS names from input, or an OLLAMA_HOST supplied by a caller.
    connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    try:
        connection.request(method, route, body=body, headers={
            "Accept": "application/json", "Content-Type": "application/json",
            "Connection": "close",
        })
        with connection.getresponse() as response:
            if response.status == 429:
                raise SetupError("Ollama is busy. Wait a moment before retrying.")
            if 300 <= response.status < 400:
                raise SetupError("Ollama returned a redirect. Check the local listener.")
            if response.status != 200:
                raise SetupError("Ollama could not complete the check. Check its version and model.")
            media_type = response.getheader("Content-Type", "").partition(";")[0]
            if media_type.strip().lower() != "application/json":
                raise SetupError("The local service returned an unexpected content type.")
            length = response.getheader("Content-Length")
            if length is not None and (not re.fullmatch(r"[0-9]{1,9}", length)
                                       or int(length) > MAX_BODY):
                raise SetupError("Ollama returned an invalid or oversized response.")
            data = response.read(MAX_BODY + 1)
            if len(data) > MAX_BODY or (length is not None and len(data) != int(length)):
                raise SetupError("Ollama returned an oversized or incomplete response.")
        result = json.loads(data.decode("utf-8"))
        if not isinstance(result, dict):
            raise SetupError("Ollama returned an unexpected response.")
        return result
    except TimeoutError:
        raise SetupError("Ollama timed out. Try a smaller model or close other heavy apps.") from None
    except (OSError, http.client.HTTPException):
        raise SetupError("Cannot reach local Ollama. Check its server window and port 11434.") from None
    except (ValueError, RecursionError):
        raise SetupError("The local response was unreadable. Check that port 11434 runs Ollama.") from None
    finally:
        connection.close()


def check_model(model: str, smoke: bool) -> None:
    if model not in MODEL_IDS:
        raise SetupError("Choose one of the listed local models.")
    version = request_json("GET", "/api/version").get("version")
    version_pattern = r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?"
    if (not isinstance(version, str) or len(version) > 48
            or not re.fullmatch(version_pattern, version)):
        raise SetupError("Unexpected Ollama version response.")
    print(f"OK  Ollama {version} answered on 127.0.0.1.")
    entries = request_json("GET", "/api/tags").get("models")
    if not isinstance(entries, list):
        raise SetupError("Ollama returned an unreadable model list.")
    match = next((item for item in entries if isinstance(item, dict) and item.get("name") == model), None)
    if match is None:
        raise SetupError(f"{model} is missing. Use the manual pull step in README.md while online.")
    digest = match.get("digest")
    digest = digest.removeprefix("sha256:") if isinstance(digest, str) else ""
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or not digest.startswith(MODEL_IDS[model]):
        raise SetupError("Model ID differs from the published baseline. Review the tag before using it.")
    details = request_json("POST", "/api/show", {"model": model})
    metadata = details.get("details")
    if (details.get("remote_host") or details.get("remote_model")
            or not isinstance(metadata, dict) or metadata.get("format") != "gguf"):
        raise SetupError("The selected model could not be verified as a local GGUF model.")
    print(f"OK  Local model {model} matches the expected model ID {MODEL_IDS[model]}.")
    if smoke:
        answer = request_json("POST", "/api/generate", {
            "model": model, "prompt": "Reply with the single word READY.",
            "stream": False, "think": False, "keep_alive": 0,
            "options": {"num_ctx": 2048, "num_predict": 32, "num_gpu": 0, "temperature": 0},
        })
        text = answer.get("response")
        if (answer.get("done") is not True or answer.get("model") != model
                or answer.get("remote_host") or answer.get("remote_model")
                or not isinstance(text, str) or not text.strip()):
            raise SetupError("The smoke test did not return a completed local text response.")
        # Model output is untrusted. A nonempty reply proves inference. Keep its contents out of the console.
        print("OK  Fixed prompt received a completed local reply.")


class SetupParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(2, "Select a listed model. Use --help for the available options.\n")


def main(argv: Sequence[str] | None = None) -> int:
    parser = SetupParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--model", choices=MODEL_IDS, required=True, help="Local model tag to verify")
    parser.add_argument("--smoke", action="store_true", help="Generate once using a fixed, public test sentence")
    args = parser.parse_args(argv)
    if sys.version_info < (3, 11):
        print("CHECK  Use Python 3.11 or newer.", file=sys.stderr)
        return 1
    if sys.prefix == sys.base_prefix:
        print("CHECK  Run this file with the project virtual environment's Python.", file=sys.stderr)
        return 1
    try:
        check_model(args.model, args.smoke)
    except SetupError as exc:
        print(f"CHECK  {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Check cancelled.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
