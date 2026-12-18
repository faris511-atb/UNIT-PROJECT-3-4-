"""The AI summary of a movie's reviews, in English and Arabic: written again every time a review is posted, edited or
deleted, and saved on the movie (opening the page never calls the AI)."""

import json

from main import ai
from movies.models import Movie, Review

MIN_REVIEWS = 3          # fewer reviews than this: no summary
MAX_REVIEWS = 40         # the newest reviews sent to the AI

INSTRUCTIONS = (
    "You summarize movie reviews for a cinema website. Write 2 short sentences about what most viewers liked and "
    "what some didn't like. No spoilers, no names of reviewers, no star numbers, no lists. "
    'Answer with JSON only, exactly: {"en": "the summary in English", "ar": "the same summary in Arabic"}'
)


def read_summary(answer: str) -> tuple[str, str]:
    """The AI's JSON -> (english, arabic). A plain text answer is used as the English summary."""
    answer = answer.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        data = json.loads(answer)
        return str(data.get("en", "")).strip()[:1000], str(data.get("ar", "")).strip()[:1000]
    except (ValueError, AttributeError):
        return answer[:1000], ""


def refresh_review_summary(movie: Movie) -> None:
    total = Review.objects.filter(movie=movie).count()
    if total < MIN_REVIEWS:
        Movie.objects.filter(id=movie.id).update(ai_summary="", ai_summary_ar="", ai_summary_count=0)
        return
    reviews = Review.objects.filter(movie=movie).order_by("-created_at")[:MAX_REVIEWS]
    lines = "\n".join(f"- {review.score}/5: {review.text[:500]}" for review in reviews)
    english, arabic = read_summary(ai.ask_ai(INSTRUCTIONS, f"Movie: {movie.title}\nReviews:\n{lines}"))
    if english:           # if the AI didn't answer, the old summary stays
        Movie.objects.filter(id=movie.id).update(ai_summary=english, ai_summary_ar=arabic, ai_summary_count=total)
