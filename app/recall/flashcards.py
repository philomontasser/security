"""Flashcard decks, cards and SM-2 reviews."""
from __future__ import annotations

from datetime import datetime, timezone

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from .db import get_session
from .models import Deck, Flashcard
from .security import access_kind, audit, deny, require_course_access
from .utils import as_uuid, field

bp = Blueprint("flashcards", __name__)


def _deck_or_404(deck_id) -> Deck:
    uid = as_uuid(deck_id)
    deck = get_session().get(Deck, uid) if uid else None
    if deck is None or deck.deleted_at is not None:
        abort(404)
    return deck


@bp.post("/courses/<course_id>/decks")
@login_required
def create_deck(course_id):
    require_course_access(course_id, staff=True)
    name = field("name", max_length=120)
    description = field("description", max_length=5000, required=False)
    if not name:
        flash("A deck name is required.", "error")
        return redirect(url_for("courses.detail", course_id=course_id))

    deck = Deck(
        course_id=g.course.course_id,
        creator_id=current_user.user_id,
        name=name,
        description=description,
    )
    session = get_session()
    session.add(deck)
    session.flush()
    audit(
        "deck.created",
        "success",
        target_type="decks",
        target_id=deck.deck_id,
        details={"course_id": g.course.course_id, "name": name},
    )
    session.commit()
    flash("Deck created.", "success")
    return redirect(url_for("flashcards.deck", deck_id=deck.deck_id))


@bp.get("/decks/<deck_id>")
@login_required
def deck(deck_id):
    deck = _deck_or_404(deck_id)
    kind = access_kind(current_user, deck.course_id)
    if kind is None:
        deny("You do not have access to that deck.")

    cards = (
        get_session()
        .query(Flashcard)
        .filter(Flashcard.deck_id == deck.deck_id, Flashcard.deleted_at.is_(None))
        .order_by(Flashcard.created_at)
        .all()
    )
    due = get_session().execute(
        text(
            "SELECT count(*) FROM lms.flashcards f "
            "LEFT JOIN lms.card_progress cp "
            "  ON cp.flashcard_id = f.flashcard_id AND cp.user_id = :uid "
            "WHERE f.deck_id = :did AND f.deleted_at IS NULL "
            "  AND (cp.due_at IS NULL OR cp.due_at <= now())"
        ),
        {"uid": current_user.user_id, "did": deck.deck_id},
    ).scalar_one()

    return render_template("deck.html", deck=deck, kind=kind, cards=cards, due=due)


@bp.post("/decks/<deck_id>/cards")
@login_required
def add_card(deck_id):
    deck = _deck_or_404(deck_id)
    require_course_access(deck.course_id, staff=True)
    prompt = field("prompt", max_length=5000)
    answer = field("answer", max_length=5000)
    if not prompt or not answer:
        flash("Both the prompt and the answer are required.", "error")
        return redirect(url_for("flashcards.deck", deck_id=deck.deck_id))

    card = Flashcard(deck_id=deck.deck_id, prompt=prompt, answer=answer)
    session = get_session()
    session.add(card)
    session.flush()
    audit(
        "flashcard.created",
        "success",
        target_type="flashcards",
        target_id=card.flashcard_id,
        details={"deck_id": deck.deck_id},
    )
    session.commit()
    flash("Card added.", "success")
    return redirect(url_for("flashcards.deck", deck_id=deck.deck_id))


@bp.post("/cards/<card_id>/delete")
@login_required
def delete_card(card_id):
    card = get_session().get(Flashcard, as_uuid(card_id))
    if card is None or card.deleted_at is not None:
        abort(404)
    deck = get_session().get(Deck, card.deck_id)
    if deck is None:
        abort(404)
    require_course_access(deck.course_id, staff=True)

    card.deleted_at = datetime.now(timezone.utc)
    audit(
        "flashcard.deleted",
        "success",
        target_type="flashcards",
        target_id=card.flashcard_id,
        details={"deck_id": deck.deck_id},
    )
    get_session().commit()
    flash("Card removed.", "success")
    return redirect(url_for("flashcards.deck", deck_id=deck.deck_id))


@bp.post("/decks/<deck_id>/delete")
@login_required
def delete_deck(deck_id):
    deck = _deck_or_404(deck_id)
    require_course_access(deck.course_id, staff=True)

    deck.deleted_at = datetime.now(timezone.utc)
    audit(
        "deck.deleted",
        "success",
        target_type="decks",
        target_id=deck.deck_id,
        details={"course_id": deck.course_id, "name": deck.name},
    )
    get_session().commit()
    flash("Deck removed.", "success")
    return redirect(url_for("courses.detail", course_id=deck.course_id))


@bp.route("/decks/<deck_id>/review", methods=["GET", "POST"])
@login_required
def review(deck_id):
    deck = _deck_or_404(deck_id)
    kind = access_kind(current_user, deck.course_id)
    if kind is None:
        deny("You do not have access to that deck.")

    session = get_session()

    if request.method == "POST":
        card = get_session().get(Flashcard, as_uuid(request.form.get("flashcard_id")))
        if card is None or card.deck_id != deck.deck_id or card.deleted_at is not None:
            abort(404)
        try:
            rating = int(request.form.get("rating", ""))
        except ValueError:
            rating = -1
        if rating < 0 or rating > 5:
            flash("Choose a rating from 0 to 5.", "error")
            return redirect(url_for("flashcards.review", deck_id=deck.deck_id))

        try:
            session.execute(
                text("SELECT lms.record_review(:uid, :cid, :rating)"),
                {
                    "uid": current_user.user_id,
                    "cid": card.flashcard_id,
                    "rating": rating,
                },
            )
            session.commit()
        except DBAPIError as exc:
            session.rollback()
            flash("The review could not be recorded.", "error")
            return redirect(url_for("flashcards.review", deck_id=deck.deck_id))

        return redirect(url_for("flashcards.review", deck_id=deck.deck_id))

    due = session.execute(
        text(
            "SELECT f.flashcard_id, f.prompt, f.answer, cp.due_at, cp.interval_days "
            "FROM lms.flashcards f "
            "LEFT JOIN lms.card_progress cp "
            "  ON cp.flashcard_id = f.flashcard_id AND cp.user_id = :uid "
            "WHERE f.deck_id = :did AND f.deleted_at IS NULL "
            "  AND (cp.due_at IS NULL OR cp.due_at <= now()) "
            "ORDER BY cp.due_at NULLS FIRST, f.created_at "
            "LIMIT 50"
        ),
        {"uid": current_user.user_id, "did": deck.deck_id},
    ).mappings()

    total = (
        session.query(Flashcard)
        .filter(Flashcard.deck_id == deck.deck_id, Flashcard.deleted_at.is_(None))
        .count()
    )
    return render_template(
        "review.html",
        deck=deck,
        kind=kind,
        cards=list(due),
        total=total,
    )
