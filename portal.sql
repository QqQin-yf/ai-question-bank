CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE CHECK (length(username) BETWEEN 1 AND 20),
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL CHECK (length(trim(display_name)) BETWEEN 1 AND 50),
    role TEXT NOT NULL CHECK (role IN ('teacher', 'student'))
);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE CHECK (length(code) BETWEEN 1 AND 20),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 50),
    teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS courses_teacher_idx ON courses(teacher_id);

CREATE TABLE IF NOT EXISTS enrollments (
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    PRIMARY KEY (student_id, course_id)
);

CREATE INDEX IF NOT EXISTS enrollments_course_idx ON enrollments(course_id);

CREATE TABLE IF NOT EXISTS question_banks (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('course', 'personal')),
    course_id INTEGER UNIQUE REFERENCES courses(id) ON DELETE RESTRICT,
    owner_user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE RESTRICT,
    CHECK ((kind = 'course' AND course_id IS NOT NULL AND owner_user_id IS NULL)
        OR (kind = 'personal' AND owner_user_id IS NOT NULL AND course_id IS NULL))
);

-- 题库名称由归属派生，不单独存储：课程改名或学生改显示名后，名称随之变化，不会出现两处不一致。
CREATE VIEW IF NOT EXISTS question_bank_names AS
SELECT b.id, b.kind, b.course_id, b.owner_user_id, c.teacher_id,
       CASE b.kind WHEN 'course' THEN c.name || '课程题库'
                   ELSE u.display_name || '的个人题库' END AS bank_name
FROM question_banks AS b
LEFT JOIN courses AS c ON c.id = b.course_id
LEFT JOIN users AS u ON u.id = b.owner_user_id;
