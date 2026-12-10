from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from app import connect_database, create_system_app
from portal import add_course, add_user


class SchemaTest(unittest.TestCase):
    """视图、触发器和字段长度约束，对应课程设计报告第 4、5 章。"""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "schema.sqlite3"
        create_system_app(self.database, demo=True)

    def connect(self):
        return closing(connect_database(self.database))

    def test_bank_names_are_derived_from_course_and_owner(self):
        with self.connect() as db:
            names = {row["kind"]: row["bank_name"] for row in db.execute(
                "SELECT kind, bank_name FROM question_bank_names WHERE bank_name IN (?, ?)",
                ("数据库原理课程题库", "小王的个人题库"),
            )}
            self.assertEqual(names, {"course": "数据库原理课程题库", "personal": "小王的个人题库"})
            with db:
                db.execute("UPDATE courses SET name = '数据库系统' WHERE code = 'DB101'")
            renamed = db.execute(
                """SELECT v.bank_name FROM question_bank_names AS v
                   JOIN courses AS c ON c.id = v.course_id WHERE c.code = 'DB101'""",
            ).fetchone()["bank_name"]
            self.assertEqual(renamed, "数据库系统课程题库")

    def test_question_cannot_move_to_another_bank(self):
        with self.connect() as db:
            question = db.execute("SELECT id, bank_id FROM questions LIMIT 1").fetchone()
            other = db.execute(
                "SELECT id FROM question_banks WHERE id <> ? LIMIT 1", (question["bank_id"],),
            ).fetchone()["id"]
            with self.assertRaisesRegex(sqlite3.IntegrityError, "题目不能移动到其他题库"):
                with db:
                    db.execute("UPDATE questions SET bank_id = ? WHERE id = ?", (other, question["id"]))
            with db:
                db.execute("UPDATE questions SET stem = stem || '（修订）', bank_id = bank_id WHERE id = ?",
                           (question["id"],))
            self.assertEqual(
                db.execute("SELECT bank_id FROM questions WHERE id = ?", (question["id"],)).fetchone()[0],
                question["bank_id"],
            )

    def test_length_limits_match_design(self):
        with self.connect() as db:
            with self.assertRaises(ValueError):
                add_user(db, "u" * 21, "password-ok", "名字", "student")
            add_user(db, "u" * 20, "password-ok", "名字", "teacher")
            with self.assertRaises(ValueError):
                add_course(db, "LONG01", "课" * 51, "u" * 20)
            add_course(db, "LONG02", "课" * 50, "u" * 20)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO users (username, password_hash, display_name, role) "
                           "VALUES (?, 'x', '名字', 'student')", ("x" * 21,))
            db.rollback()


if __name__ == "__main__":
    unittest.main()
