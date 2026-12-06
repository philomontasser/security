-- 02_flashcards.sql
-- Module 6.2 — flashcard decks, cards and SM-2 scheduling state.

SET search_path = lms, public;

-- ---------------------------------------------------------------------------
-- decks
-- ---------------------------------------------------------------------------
CREATE TABLE decks (
    deck_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id   UUID NOT NULL REFERENCES courses (course_id) ON DELETE RESTRICT,
    creator_id  UUID NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    name        VARCHAR(120) NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at  TIMESTAMPTZ,

    CONSTRAINT decks_name_chk CHECK (length(btrim(name)) > 0)
);

CREATE INDEX decks_course_id_idx  ON decks (course_id);
CREATE INDEX decks_creator_id_idx ON decks (creator_id);

COMMENT ON TABLE decks IS 'Course-scoped flashcard decks.';

-- ---------------------------------------------------------------------------
-- flashcards
-- ---------------------------------------------------------------------------
CREATE TABLE flashcards (
    flashcard_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    deck_id      UUID NOT NULL REFERENCES decks (deck_id) ON DELETE RESTRICT,
    prompt       TEXT NOT NULL,
    answer       TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at   TIMESTAMPTZ,

    CONSTRAINT flashcards_prompt_chk CHECK (length(btrim(prompt)) > 0),
    CONSTRAINT flashcards_answer_chk CHECK (length(btrim(answer)) > 0)
);

CREATE INDEX flashcards_deck_id_idx ON flashcards (deck_id);

COMMENT ON TABLE flashcards IS 'Question/answer pairs belonging to a deck.';

-- ---------------------------------------------------------------------------
-- card_progress
-- ---------------------------------------------------------------------------
CREATE TABLE card_progress (
    progress_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          UUID NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    flashcard_id     UUID NOT NULL REFERENCES flashcards (flashcard_id) ON DELETE RESTRICT,
    repetition_count INTEGER NOT NULL DEFAULT 0,
    interval_days    INTEGER NOT NULL DEFAULT 0,
    ease_factor      NUMERIC(4,2) NOT NULL DEFAULT 2.50,
    due_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_reviewed_at TIMESTAMPTZ,

    CONSTRAINT card_progress_user_flashcard_key UNIQUE (user_id, flashcard_id),
    CONSTRAINT card_progress_repetition_chk CHECK (repetition_count >= 0),
    CONSTRAINT card_progress_interval_chk   CHECK (interval_days >= 0),
    CONSTRAINT card_progress_ease_chk       CHECK (ease_factor >= 1.30)
);

-- Serves the "what is due for this user" queue.
CREATE INDEX card_progress_due_idx          ON card_progress (user_id, due_at);
CREATE INDEX card_progress_flashcard_id_idx ON card_progress (flashcard_id);

COMMENT ON TABLE card_progress IS 'Current SM-2 scheduling state per user and card.';

-- ---------------------------------------------------------------------------
-- review_history
-- ---------------------------------------------------------------------------
CREATE TABLE review_history (
    review_id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                UUID NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    flashcard_id           UUID NOT NULL REFERENCES flashcards (flashcard_id) ON DELETE RESTRICT,
    rating                 SMALLINT NOT NULL,
    reviewed_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    scheduled_interval_days INTEGER,

    CONSTRAINT review_history_rating_chk
        CHECK (rating BETWEEN 0 AND 5),
    CONSTRAINT review_history_interval_chk
        CHECK (scheduled_interval_days >= 0)
);

CREATE INDEX review_history_card_idx ON review_history (flashcard_id, reviewed_at DESC);
CREATE INDEX review_history_user_idx ON review_history (user_id, reviewed_at DESC);

COMMENT ON TABLE review_history IS 'Append-only log of every card review; never updated.';
