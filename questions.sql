CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    bank_id INTEGER NOT NULL REFERENCES question_banks(id),
    stem TEXT NOT NULL CHECK (length(trim(stem)) > 0),
    question_type TEXT NOT NULL CHECK (
        question_type IN ('single_choice', 'multiple_choice', 'true_false', 'fill_blank')
    ),
    difficulty TEXT CHECK (difficulty IN ('基础', '进阶', '高阶'))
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

CREATE TABLE IF NOT EXISTS knowledge_points (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK (name = trim(name) AND length(name) BETWEEN 1 AND 50)
);

CREATE TABLE IF NOT EXISTS question_knowledge_points (
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    knowledge_point_id INTEGER NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
    PRIMARY KEY (question_id, knowledge_point_id)
);

CREATE INDEX IF NOT EXISTS question_knowledge_points_point_idx
    ON question_knowledge_points(knowledge_point_id, question_id);

-- 题目一经入库不能换题库：权限按题库判断，若允许改 bank_id，课程题可被挪进无人审核的题库。
CREATE TRIGGER IF NOT EXISTS questions_bank_fixed
BEFORE UPDATE OF bank_id ON questions
WHEN NEW.bank_id IS NOT OLD.bank_id
BEGIN
    SELECT RAISE(ABORT, '题目不能移动到其他题库');
END;
