CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    bank_id INTEGER NOT NULL REFERENCES question_banks(id),
    stem TEXT NOT NULL CHECK (length(trim(stem)) > 0),
    question_type TEXT NOT NULL CHECK (
        question_type IN ('single_choice', 'multiple_choice', 'true_false', 'fill_blank')
    )
);

CREATE INDEX IF NOT EXISTS questions_bank_id_idx ON questions(bank_id);

CREATE TABLE IF NOT EXISTS question_options (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position >= 0),
    content TEXT NOT NULL CHECK (length(trim(content)) > 0),
    is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    UNIQUE (question_id, position)
);
