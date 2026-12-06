"""Single place where we talk to the LLM.

Every other module calls ask_json(). To switch provider or model, only the
.env file changes, not the code.
"""
import json
import os

from dotenv import load_dotenv

load_dotenv()


def ask_json(system: str, user: str, mock: dict | None = None) -> dict:
    """Send a prompt, get back a parsed JSON object.

    If MOCK_LLM=1 and a `mock` answer is supplied, return it without calling
    any API. This lets you test the whole flow before you have an API key.

    Any provider problem is turned into a RuntimeError with a plain-English
    message, which the API passes on to the website.
    """
    if os.getenv("MOCK_LLM") == "1" and mock is not None:
        return mock

    import openai

    key = os.getenv("LLM_API_KEY")
    model = os.getenv("LLM_MODEL")
    base_url = os.getenv("LLM_BASE_URL") or None
    if not key or not model:
        raise RuntimeError(
            "Set LLM_API_KEY and LLM_MODEL (and LLM_BASE_URL) in backend/.env, "
            "or set MOCK_LLM=1 to test without a key."
        )

    client = openai.OpenAI(api_key=key, base_url=base_url)
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
    except openai.AuthenticationError:
        raise RuntimeError("The API key was rejected. Check LLM_API_KEY in backend/.env.")
    except openai.NotFoundError:
        raise RuntimeError(
            f"The model '{model}' was not found for your key. "
            "Change LLM_MODEL in backend/.env to a model your account can use."
        )
    except openai.RateLimitError:
        raise RuntimeError("Rate limit reached. Wait a minute and try again.")
    except openai.APIConnectionError:
        raise RuntimeError(
            "Could not reach the LLM provider. Check LLM_BASE_URL and your internet connection."
        )
    except openai.APIStatusError as e:
        raise RuntimeError(f"The LLM provider returned an error ({e.status_code}): {e.message}")

    content = resp.choices[0].message.content or ""
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        raise RuntimeError(
            "The model did not return valid JSON. Try a different LLM_MODEL in backend/.env."
        )
