"""Optional Gemini calls. Without GEMINI_API_KEY everything falls back to rules, and the app says so."""
import json, os, urllib.request
from http.client import HTTPException

MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")

def available():
    return bool(os.environ.get("GEMINI_API_KEY"))

def ask_json(prompt, timeout=4):
    """Return the model's JSON answer, or None if there is no key or the call fails.

    The timeout is short: a slow or failing model must not hold up a plan, the rules answer instead."""
    if not available():
        return None
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                                 json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(json.load(r)["candidates"][0]["content"]["parts"][0]["text"])
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, HTTPException) as e:
        print(f"LLM call failed: {type(e).__name__}")
        return None
