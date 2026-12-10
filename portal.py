from contextlib import closing
from secrets import compare_digest, token_urlsafe
import sqlite3

import click
from flask import abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


def add_user(db, username, password, name, role):
    username, name = username.strip().lower(), name.strip()
    if (not 1 <= len(username) <= 50 or not 1 <= len(name) <= 50
            or not 8 <= len(password) <= 128 or role not in ("teacher", "student")):
        raise ValueError("请填写有效账号、姓名和角色，密码长度为 8 至 128 字符。")
    user = db.execute(
        "INSERT INTO users (username, password_hash, display_name, role) VALUES (?, ?, ?, ?)",
        (username, generate_password_hash(password), name, role),
    ).lastrowid
    if role == "student":
        db.execute("INSERT INTO question_banks (kind, owner_user_id) VALUES ('personal', ?)", (user,))
    return user


def add_course(db, code, name, teacher):
    teacher = db.execute("SELECT id FROM users WHERE username = ? AND role = 'teacher'",
                         (teacher.strip().lower(),)).fetchone()
    if teacher is None:
        raise ValueError("请指定现有教师账号。")
    code, name = code.strip(), name.strip()
    if not 1 <= len(code) <= 20 or not 1 <= len(name) <= 100:
        raise ValueError("请填写课程编号和课程名称。")
    course = db.execute(
        "INSERT INTO courses (code, name, teacher_id) VALUES (?, ?, ?)", (code, name, teacher["id"]),
    ).lastrowid
    db.execute("INSERT INTO question_banks (kind, course_id) VALUES ('course', ?)", (course,))
    return course


def can_access_bank(bank_id, action):
    if g.user is None or not 0 < bank_id <= 2**63 - 1 or action not in ("read", "write"):
        return False
    bank = g.db.execute(
        """SELECT b.*, c.teacher_id, c.name AS course_name,
                  EXISTS (SELECT 1 FROM enrollments AS e
                          WHERE e.course_id = b.course_id AND e.student_id = ?) AS enrolled
           FROM question_banks AS b LEFT JOIN courses AS c ON c.id = b.course_id
           WHERE b.id = ?""",
        (g.user["id"], bank_id),
    ).fetchone()
    if bank is None:
        return False
    g.bank = bank
    if g.user["role"] == "teacher":
        return bank["kind"] == "course" and bank["teacher_id"] == g.user["id"]
    if bank["kind"] == "personal":
        return bank["owner_user_id"] == g.user["id"]
    return action == "read" and bool(bank["enrolled"])


def install_portal(app, connect, *, demo):
    # Hash once so failed logins perform the same password check for unknown accounts.
    unknown_password = generate_password_hash(token_urlsafe(32))

    @app.before_request
    def load_user_and_check_request():
        if request.endpoint is None or request.endpoint in ("static", "favicon"):
            return
        g.db = connect()
        user_id = session.get("user_id")
        g.user = g.db.execute(
            "SELECT id, username, display_name, role FROM users WHERE id = ?", (user_id,),
        ).fetchone()
        if g.user is None and request.endpoint != "login":
            if request.method == "GET":
                return redirect(url_for("login"))
            abort(403)
        if request.method == "POST":
            token = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
            expected = session.get("csrf_token")
            if not expected or not token.isascii() or not compare_digest(token, expected):
                abort(400, "请求已失效，请刷新页面后重试。")

    @app.after_request
    def disable_private_page_caching(response):
        if request.endpoint not in ("static", "favicon"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.teardown_request
    def close_database(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.context_processor
    def portal_context():
        if "csrf_token" not in session:
            session["csrf_token"] = token_urlsafe(32)
        return {"csrf_token": session["csrf_token"], "portal_enabled": True}

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if g.user is not None:
            return redirect(url_for("home"))
        error = None
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            user = g.db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            if len(password) <= 128 and check_password_hash(
                user["password_hash"] if user else unknown_password, password,
            ) and user:
                session.clear()
                session["user_id"] = user["id"]
                return redirect(url_for("home"), code=303)
            error = "账号或密码不正确。"
        return render_template("login.html", error=error, demo=demo), 401 if error else 200

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"), code=303)

    @app.get("/")
    def home():
        courses = g.db.execute(
            """SELECT c.id, c.code, c.name, t.display_name AS teacher, b.id AS bank_id,
                      e.student_id IS NOT NULL AS enrolled
               FROM courses AS c JOIN users AS t ON t.id = c.teacher_id
               LEFT JOIN question_banks AS b ON b.course_id = c.id
               LEFT JOIN enrollments AS e ON e.course_id = c.id AND e.student_id = ?
               WHERE ? = 'student' OR c.teacher_id = ?
               ORDER BY c.code""",
            (g.user["id"], g.user["role"], g.user["id"]),
        ).fetchall()
        personal = g.db.execute("SELECT id FROM question_banks WHERE owner_user_id = ?", (g.user["id"],)).fetchone()
        return render_template("portal.html", courses=courses, personal=personal)

    @app.post("/courses/<int:course_id>/enrollment")
    def change_enrollment(course_id):
        if g.user["role"] != "student":
            abort(403)
        action = request.form.get("action")
        if action not in ("join", "leave"):
            abort(400)
        if not 0 < course_id <= 2**63 - 1:
            abort(404)
        with g.db:
            g.db.execute("BEGIN IMMEDIATE")
            if g.db.execute("SELECT 1 FROM courses WHERE id = ?", (course_id,)).fetchone() is None:
                abort(404)
            key = (g.user["id"], course_id)
            if action == "join":
                g.db.execute("INSERT INTO enrollments VALUES (?, ?) ON CONFLICT DO NOTHING", key)
            else:
                g.db.execute("DELETE FROM enrollments WHERE student_id = ? AND course_id = ?", key)
        flash("已选课。" if action == "join" else "已退选。")
        return redirect(url_for("home"), code=303)

    @app.cli.command("add-user")
    @click.argument("username")
    @click.argument("role", type=click.Choice(("teacher", "student")))
    @click.option("--name", prompt="显示姓名")
    @click.password_option()
    def create_user(username, role, name, password):
        try:
            with closing(connect()) as db, db:
                add_user(db, username, password, name, role)
        except (sqlite3.IntegrityError, ValueError) as exc:
            raise click.ClickException(str(exc)) from exc

    @app.cli.command("add-course")
    @click.argument("code")
    @click.argument("name")
    @click.argument("teacher")
    def create_course(code, name, teacher):
        try:
            with closing(connect()) as db, db:
                add_course(db, code, name, teacher)
        except (sqlite3.IntegrityError, ValueError) as exc:
            raise click.ClickException(str(exc)) from exc
