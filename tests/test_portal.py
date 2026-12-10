from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app import connect_database, create_system_app


class PortalTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "demo.sqlite3"
        self.app = create_system_app(self.database, demo=True)
        self.app.config.update(TESTING=True, QUESTION_AI_URL="", QUESTION_AI_MODEL="")
        with closing(connect_database(self.database)) as db:
            banks = db.execute("SELECT id, kind, course_id, owner_user_id FROM question_banks ORDER BY id").fetchall()
            self.personal, self.other_personal = [row["id"] for row in banks if row["kind"] == "personal"]
            self.course_bank, self.other_course_bank = [row["id"] for row in banks if row["kind"] == "course"]
            self.course = next(row["course_id"] for row in banks if row["id"] == self.course_bank)
            self.course_question = db.execute(
                "SELECT id FROM questions WHERE bank_id = ?", (self.course_bank,),
            ).fetchone()["id"]

    def login(self, username):
        client = self.app.test_client()
        self.assertEqual(client.get("/").status_code, 302)
        self.assertEqual(
            self.form(client, "/login", username=username, password="course-demo").status_code, 303,
        )
        self.assertEqual(client.get("/").status_code, 200)
        return client

    def form(self, client, url, **values):
        client.get("/login" if url == "/login" else "/")
        with client.session_transaction() as session:
            values["csrf_token"] = session["csrf_token"]
        return client.post(url, data=values)

    def json(self, client, url, **values):
        with client.session_transaction() as session:
            token = session["csrf_token"]
        return client.post(url, json=values, headers={"X-CSRF-Token": token})

    def test_student_reads_only_selected_courses_and_owns_personal_bank(self):
        student = self.login("Student1 ")
        course = f"/banks/{self.course_bank}/questions"
        explain = f"{course}/{self.course_question}/explain"
        enrollment = f"/courses/{self.course}/enrollment"
        page = student.get(course)
        self.assertIn("课程题库 · 只读", page.get_data(as_text=True))
        self.assertNotIn('id="question-form"', page.get_data(as_text=True))
        self.assertEqual(self.form(student, course, stem="越权").status_code, 403)
        self.assertEqual(self.json(student, f"{course}/candidate", sample=True).status_code, 403)
        self.assertEqual(self.json(student, f"{course}/batch", operation="delete").status_code, 403)
        self.assertEqual(self.form(student, f"{course}/{self.course_question}/delete").status_code, 403)
        self.assertEqual(student.get(f"/banks/{self.other_course_bank}/questions").status_code, 403)
        self.assertEqual(student.get(f"/banks/{self.other_personal}/questions").status_code, 403)
        self.assertEqual(
            self.form(student, f"/banks/{self.personal}/questions", stem="复习", question_type="fill_blank",
                      answer="参考", difficulty="进阶").status_code, 303,
        )
        self.assertIn("题库参考答案", self.json(student, explain, mode="solution").json["text"])
        self.assertEqual(student.post(enrollment, data={"action": "leave"}).status_code, 400)
        self.assertEqual(self.form(student, enrollment, action="leave").status_code, 303)
        self.assertEqual(student.get(course).status_code, 403)
        self.assertEqual(self.json(student, explain, mode="hint").status_code, 403)
        self.assertEqual(self.form(student, enrollment, action="join").status_code, 303)
        self.assertEqual(self.form(student, enrollment, action="join").status_code, 303)
        self.assertEqual(student.get(course).status_code, 200)
        with closing(connect_database(self.database)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM enrollments").fetchone()[0], 1)
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_teacher_scope_and_logout(self):
        teacher = self.login("teacher1")
        course = f"/banks/{self.course_bank}/questions"
        self.assertIn('id="question-form"', teacher.get(course).get_data(as_text=True))
        self.assertEqual(teacher.get(f"/banks/{self.other_course_bank}/questions").status_code, 403)
        self.assertEqual(teacher.get(f"/banks/{self.personal}/questions").status_code, 403)
        self.assertEqual(self.form(teacher, f"/courses/{self.course}/enrollment", action="join").status_code, 403)
        self.assertEqual(self.json(teacher, f"{course}/candidate", sample=True).status_code, 200)
        self.assertEqual(self.form(teacher, "/logout").status_code, 303)
        self.assertEqual(teacher.get(course).status_code, 302)

    def test_explanation_context_is_read_from_current_bank(self):
        student = self.login("student1")
        route = f"/banks/{self.course_bank}/questions/{self.course_question}/explain"
        self.app.config.update(QUESTION_AI_URL="https://example.invalid", QUESTION_AI_MODEL="test-model")
        with patch("app.request_text", return_value="这是讲解") as provider:
            response = self.json(student, route, mode="hint", followup="为什么？", stem="另一道题")
        self.assertEqual(response.json, {"text": "这是讲解", "local": False})
        context = provider.call_args.args[-1]
        self.assertEqual(context["追问"], "为什么？")
        self.assertEqual(context["参考答案"], ["主键"])
        self.assertNotEqual(context["题干"], "另一道题")
        self.assertEqual(
            self.json(student, f"/banks/{self.personal}/questions/{self.course_question}/explain", mode="hint")
            .status_code, 404,
        )

    def test_real_database_setup_does_not_add_demo_accounts(self):
        real = create_system_app(self.database.with_name("real.sqlite3"))
        cli = real.test_cli_runner()
        self.assertEqual(cli.invoke(args=[
            "add-user", "mentor", "teacher", "--name", "课程老师", "--password", "test-password",
        ]).exit_code, 0)
        self.assertEqual(cli.invoke(args=["add-course", "DB201", "高级数据库", "mentor"]).exit_code, 0)
        with closing(connect_database(self.database.with_name("real.sqlite3"))) as db:
            self.assertEqual([row["username"] for row in db.execute("SELECT username FROM users")], ["mentor"])
            self.assertEqual(db.execute("SELECT kind FROM question_banks").fetchone()["kind"], "course")
