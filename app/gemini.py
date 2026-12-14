from google import genai
from google.genai import types

from .config import GEMINI_API_KEY, GEMINI_MODEL

SYSTEM_PROMPT = "You are NovaAI, a friendly, concise and accurate assistant."
_client = None


def generate_reply(history: list[tuple[str, str]]) -> str:
    """history is a list of (role, text), oldest first, ending with the new user message."""
    global _client
    if _client is None:
        _client = genai.Client(api_key=GEMINI_API_KEY, http_options=types.HttpOptions(timeout=60_000))
    response = _client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[types.Content(role=r, parts=[types.Part(text=t)]) for r, t in history],
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
    )
    if not response.text:
        raise ValueError("Empty response from Gemini")
    return response.text
