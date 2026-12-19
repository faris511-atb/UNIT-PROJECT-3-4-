"""The AI of the site (OpenAI): the review summaries, "What to watch tonight?" and the sales report.

The key is in .env (OPENAI_API_KEY) and is only used here, on the server: it never reaches the pages.
When there is no key, or OpenAI doesn't answer, ask_ai() returns "" and the site keeps working without the AI.
"""

import logging

from django.conf import settings
from django.utils import translation

logger = logging.getLogger(__name__)


def answer_language() -> str:
    """The instruction that makes the AI answer in the visitor's language (Arabic or English)."""
    return "Write in Arabic (Modern Standard, simple words)." if translation.get_language() == "ar" else "Write in English."


def ask_ai(instructions: str, text: str) -> str:
    """Send the instructions and the text to the model, and return its answer ("" if there is none)."""
    if not settings.OPENAI_API_KEY:
        return ""
    try:
        from openai import OpenAI     # imported here: the site still starts if the package is missing

        client = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=20, max_retries=1)
        response = client.responses.create(model=settings.OPENAI_MODEL, instructions=instructions, input=text)
        return (response.output_text or "").strip()
    except Exception:
        logger.exception("The AI didn't answer")
        return ""
