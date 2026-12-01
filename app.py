import sqlite3
from contextlib import closing
from pathlib import Path

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for

QUESTION_TYPES = {
    "single_choice": "单选题",
    "multiple_choice": "多选题",
    "true_false": "判断题",
    "fill_blank": "填空题",
}


def connect_database(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def save_question(db, bank_id, question_type, stem, options, correct_position):
    with db:
        return write_question(db, bank_id, question_type, stem, options, correct_position)


def write_question(db, bank_id, question_type, stem, options, correct_position, question_id=None):
    if question_type not in QUESTION_TYPES:
        raise ValueError("请选择有效的题型。")
    stem = stem.strip()
    options = [option.strip() for option in options]
    if not stem:
        raise ValueError("请填写题干。")
    if question_type == "true_false":
        options = ["正确", "错误"]
    if question_type == "fill_blank":
        if len(options) != 1 or not options[0]:
            raise ValueError("请填写参考答案。")
        correct_position = 0
    elif len(options) < 2 or any(not option for option in options):
        raise ValueError("请填写每个选项，至少需要两个选项。")
    if len(set(options)) != len(options):
        raise ValueError("选项内容不能重复。")
    if question_type == "multiple_choice":
        if not isinstance(correct_position, (list, tuple)) or any(type(p) is not int for p in correct_position):
            raise ValueError("多选题至少需要选择两个正确答案。")
        positions = set(correct_position)
        if len(positions) < 2:
            raise ValueError("多选题至少需要选择两个正确答案。")
    elif type(correct_position) is int:
        positions = {correct_position}
    else:
        raise ValueError("请选择一个正确答案。")
    if any(type(position) is not int or not 0 <= position < len(options) for position in positions):
        raise ValueError("正确答案必须对应有效选项。")

    if question_id is None:
        cursor = db.execute(
            "INSERT INTO questions (bank_id, stem, question_type) VALUES (?, ?, ?)",
            (bank_id, stem, question_type),
        )
        question_id = cursor.lastrowid
    else:
        updated = db.execute(
            "UPDATE questions SET stem = ? WHERE id = ? AND bank_id = ? AND question_type = ?",
            (stem, question_id, bank_id, question_type),
        )
        if updated.rowcount != 1:
            raise ValueError(f"找不到当前题库和题型下的题目 #{question_id}。")
        db.execute("DELETE FROM question_options WHERE question_id = ?", (question_id,))
    db.executemany(
        """INSERT INTO question_options (question_id, position, content, is_correct)
           VALUES (?, ?, ?, ?)""",
        [(question_id, position, option, position in positions) for position, option in enumerate(options)],
    )
    return question_id


def list_questions(db, bank_id, types=(), ids=()):
    conditions = ["q.bank_id = ?"]
    params = [bank_id]
    if types:
        conditions.append(f"q.question_type IN ({','.join('?' for _ in types)})")
        params.extend(types)
    if ids:
        conditions.append(f"q.id IN ({','.join('?' for _ in ids)})")
        params.extend(ids)
    where = " AND ".join(conditions)
    rows = db.execute(
        f"""SELECT q.id, q.stem, q.question_type, o.content, o.is_correct
           FROM questions AS q JOIN question_options AS o ON o.question_id = q.id
           WHERE {where}
           ORDER BY q.id DESC, o.position""",
        params,
    )
    questions = {}
    for row in rows:
        question = questions.setdefault(row["id"], {
            "id": row["id"], "stem": row["stem"], "type": row["question_type"], "options": []
        })
        question["options"].append(dict(row))
    return list(questions.values())


def create_app(database, can_access_bank):
    app = Flask(__name__)

    @app.get("/favicon.ico")
    def favicon():
        return app.send_static_file("favicon.ico")

    @app.route("/banks/<int:bank_id>/questions", methods=["GET", "POST"])
    def questions(bank_id):
        action = "write" if request.method == "POST" else "read"
        if not can_access_bank(bank_id, action):
            abort(403)

        stem = ""
        options = [""] * 4
        question_type = request.args.get("question_type", "single_choice")
        answer = ""
        correct_positions = []
        correct_position = None
        error = None
        query_types = request.args.getlist("type")
        query_ids = request.args.get("ids", "").strip()
        ids = query_ids.replace("，", ",").replace(",", " ").split()
        invalid_query = (len(query_types) > len(QUESTION_TYPES) or any(t not in QUESTION_TYPES for t in query_types)
                or len(ids) > 100 or any(not i.isascii() or not i.isdecimal() or len(i) > 19
                                         or not 0 < int(i) <= 2**63 - 1 for i in ids))
        with closing(connect_database(database)) as db:
            if db.execute("SELECT 1 FROM question_banks WHERE id = ?", (bank_id,)).fetchone() is None:
                abort(404)
            if request.method == "POST":
                stem = request.form.get("stem", "")
                question_type = request.form.get("question_type", "")
                options = [request.form.get(f"option_{position}", "") for position in range(4)]
                answer = request.form.get("answer", "")
                position_field = "judgment_position" if question_type == "true_false" else "correct_position"
                correct_position = request.form.get(position_field, type=int)
                correct_positions = request.form.getlist("correct_positions")
                try:
                    selected = correct_position
                    if question_type == "multiple_choice":
                        try:
                            selected = [int(position) for position in correct_positions]
                        except ValueError:
                            raise ValueError("正确答案必须对应有效选项。") from None
                    save_question(
                        db, bank_id, question_type, stem,
                        [answer] if question_type == "fill_blank" else options,
                        selected,
                    )
                except ValueError as exc:
                    error = str(exc)
                else:
                    return redirect(
                        url_for("questions", bank_id=bank_id, question_type=question_type, saved=1,
                                type=query_types, ids=query_ids or None),
                        code=303,
                    )
            return render_template(
                "questions.html",
                bank_id=bank_id,
                questions=[] if invalid_query else list_questions(db, bank_id, query_types, [int(i) for i in ids]),
                query_types=query_types,
                query_ids=query_ids,
                invalid_query=invalid_query,
                can_write=can_access_bank(bank_id, "write"),
                stem=stem,
                options=options,
                question_types=QUESTION_TYPES,
                question_type=question_type if question_type in QUESTION_TYPES else "single_choice",
                answer=answer,
                correct_positions=correct_positions,
                correct_position=correct_position,
                saved=request.method == "GET" and request.args.get("saved") == "1",
                deleted=request.method == "GET" and request.args.get("deleted") == "1",
                error=error,
            ), 400 if error or invalid_query else 200

    @app.post("/banks/<int:bank_id>/questions/batch")
    def batch_questions(bank_id):
        if not can_access_bank(bank_id, "write"):
            return jsonify(error="你没有修改这个题库的权限。"), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="批量操作的数据格式无效。"), 400
        operation, kind, items = (data.get(key) for key in ("operation", "type", "items"))
        if (operation not in ("add", "edit", "delete") or not isinstance(kind, str)
                or kind not in QUESTION_TYPES or not isinstance(items, list) or not 1 <= len(items) <= 100):
            return jsonify(error="请选择题型，每批提交 1 至 100 道题。"), 400
        try:
            with closing(connect_database(database)) as db, db:
                if db.execute("SELECT 1 FROM question_banks WHERE id = ?", (bank_id,)).fetchone() is None:
                    return jsonify(error="题库不存在。"), 404
                seen = set()
                for number, item in enumerate(items, 1):
                    try:
                        if not isinstance(item, dict):
                            raise ValueError("题目格式无效。")
                        question_id = item.get("id")
                        if operation != "add":
                            if (isinstance(question_id, str) and len(question_id) <= 19
                                    and question_id.isascii() and question_id.isdecimal()):
                                question_id = int(question_id)
                            if type(question_id) is not int or not 0 < question_id <= 2**63 - 1 or question_id in seen:
                                raise ValueError("题目 ID 无效或重复。")
                            seen.add(question_id)
                        if operation == "delete":
                            deleted = db.execute(
                                "DELETE FROM questions WHERE id = ? AND bank_id = ? AND question_type = ?",
                                (question_id, bank_id, kind),
                            )
                            if deleted.rowcount != 1:
                                raise ValueError(f"找不到当前题库和题型下的题目 #{question_id}。")
                            continue
                        stem, options = item.get("stem"), item.get("options")
                        if not isinstance(stem, str) or not isinstance(options, list) or any(
                            not isinstance(option, str) for option in options
                        ):
                            raise ValueError("题干或答案格式无效。")
                        write_question(
                            db, bank_id, kind, stem, options, item.get("correct_position"),
                            question_id if operation == "edit" else None,
                        )
                    except ValueError as exc:
                        raise ValueError(f"第 {number} 题：{exc}") from exc
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except sqlite3.Error:
            app.logger.exception("Batch question operation failed")
            return jsonify(error="数据库操作失败，整批改动已撤销。"), 500
        return jsonify(count=len(items))

    @app.post("/banks/<int:bank_id>/questions/<int:question_id>/delete")
    def delete_question(bank_id, question_id):
        if not can_access_bank(bank_id, "write"):
            abort(403)
        with closing(connect_database(database)) as db, db:
            deleted = db.execute(
                "DELETE FROM questions WHERE id = ? AND bank_id = ?", (question_id, bank_id)
            )
            if deleted.rowcount == 0:
                abort(404)
        question_type = request.form.get("question_type")
        return redirect(
            url_for(
                "questions", bank_id=bank_id, deleted=1,
                question_type=question_type if question_type in QUESTION_TYPES else None,
            ),
            code=303,
        )

    return app


def create_demo_app():
    root = Path(__file__).resolve().parent
    database = root / "instance" / "questions-demo.sqlite3"
    database.parent.mkdir(exist_ok=True)
    schema = (root / "questions.sql").read_text(encoding="utf-8")
    with closing(connect_database(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS question_banks (id INTEGER PRIMARY KEY)")
        legacy = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = 'question_options_one_correct_idx'"
        ).fetchone()
        if legacy:
            db.execute("ALTER TABLE question_options RENAME TO question_options_legacy")
            db.execute("ALTER TABLE questions RENAME TO questions_legacy")
            db.execute("DROP INDEX questions_bank_id_idx")
        for statement in schema.split(";"):
            if statement.strip():
                db.execute(statement)
        if legacy:
            db.execute("INSERT INTO questions SELECT * FROM questions_legacy")
            db.execute("INSERT INTO question_options SELECT * FROM question_options_legacy")
            db.execute("DROP TABLE question_options_legacy")
            db.execute("DROP TABLE questions_legacy")
        db.execute("INSERT OR IGNORE INTO question_banks (id) VALUES (1)")
    app = create_app(database, lambda bank_id, action: bank_id == 1)

    @app.get("/")
    def demo_home():
        return redirect(url_for("questions", bank_id=1))

    return app
