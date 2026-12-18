"""澄明中学学生管理系统：本地网页，数据存在 SQLite。"""

import math
import sqlite3
from datetime import date
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, url_for

BASE = Path(__file__).parent
DB_PATH = BASE / "data" / "school.db"
TERMS = ["2026-2027 第一学期", "2025-2026 第二学期", "2025-2026 第一学期"]
GRADES = ["初一", "初二", "初三", "高一", "高二", "高三"]
PAGE_SIZE = 8

app = Flask(__name__)
app.secret_key = "chengming-local-student-system"

SCHEMA = """
CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    grade TEXT NOT NULL,
    head_teacher TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_no TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    gender TEXT NOT NULL CHECK (gender IN ('男', '女')),
    class_id INTEGER NOT NULL REFERENCES classes(id),
    phone TEXT NOT NULL DEFAULT '',
    enrolled_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    credit REAL NOT NULL CHECK (credit > 0)
);
CREATE TABLE IF NOT EXISTS scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id),
    term TEXT NOT NULL,
    score REAL NOT NULL CHECK (score >= 0 AND score <= 100),
    UNIQUE (student_id, course_id, term)
);
"""


def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def like_pattern(text):
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def seed(conn):
    class_rows = [
        ("高一(1)班", "高一", "王晓兰"),
        ("高一(2)班", "高一", "李承志"),
        ("高二(1)班", "高二", "张敏"),
        ("高二(2)班", "高二", "赵衡"),
    ]
    conn.executemany(
        "INSERT INTO classes (name, grade, head_teacher) VALUES (?, ?, ?)",
        class_rows,
    )
    class_ids = [row["id"] for row in conn.execute("SELECT id FROM classes ORDER BY id")]
    people = [
        ("20250101", "陈予安", "男"),
        ("20250102", "林晓舟", "女"),
        ("20250103", "周晚宁", "女"),
        ("20250104", "苏清和", "男"),
        ("20250105", "许知夏", "女"),
        ("20250106", "韩述", "男"),
        ("20250107", "江澄", "男"),
        ("20250108", "沈听白", "女"),
        ("20240101", "顾南星", "男"),
        ("20240102", "叶晚来", "女"),
        ("20240103", "宋小满", "女"),
        ("20240104", "梁知微", "男"),
        ("20240105", "唐秋迟", "女"),
        ("20240106", "方既明", "男"),
        ("20240107", "程野", "男"),
        ("20240108", "何清越", "女"),
    ]
    for index, (student_no, name, gender) in enumerate(people):
        class_index = index // 4
        enrolled = "2025-09-01" if class_index < 2 else "2024-09-01"
        conn.execute(
            """
            INSERT INTO students (student_no, name, gender, class_id, phone, enrolled_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (student_no, name, gender, class_ids[class_index], f"138{index + 1:08d}", enrolled),
        )
    courses = [("语文", 2), ("数学", 2), ("英语", 2), ("物理", 1.5), ("化学", 1.5)]
    conn.executemany("INSERT INTO courses (name, credit) VALUES (?, ?)", courses)
    student_ids = [row["id"] for row in conn.execute("SELECT id FROM students ORDER BY id")]
    course_ids = [row["id"] for row in conn.execute("SELECT id FROM courses ORDER BY id")]
    bases = [84, 76, 80, 73, 77]
    for student_index, student_id in enumerate(student_ids):
        for course_index, course_id in enumerate(course_ids):
            if (student_index + course_index) % 11 == 0:
                continue
            delta = ((student_index * 3 + course_index * 5) % 17) - 6
            score = max(48, min(98, bases[course_index] + delta))
            if student_index == 5 and course_index == 1:
                score = 54
            term = TERMS[0] if course_index < 4 else TERMS[1]
            conn.execute(
                """
                INSERT INTO scores (student_id, course_id, term, score)
                VALUES (?, ?, ?, ?)
                """,
                (student_id, course_id, term, score),
            )


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    empty = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM classes)
          + (SELECT COUNT(*) FROM students)
          + (SELECT COUNT(*) FROM courses) AS total
        """
    ).fetchone()["total"]
    if empty == 0:
        seed(conn)
    conn.commit()
    conn.close()


def grade_rank(column):
    branches = " ".join(f"WHEN '{grade}' THEN {index}" for index, grade in enumerate(GRADES))
    return f"CASE {column} {branches} ELSE 99 END"


def class_choices():
    return get_db().execute(
        f"SELECT id, name, grade FROM classes ORDER BY {grade_rank('grade')}, name"
    ).fetchall()


def course_choices():
    return get_db().execute("SELECT id, name, credit FROM courses ORDER BY name").fetchall()


@app.context_processor
def inject_globals():
    return {"today": date.today().isoformat(), "terms": TERMS, "grades": GRADES}


@app.get("/")
def dashboard():
    db = get_db()
    stats = {
        "students": db.execute("SELECT COUNT(*) AS c FROM students").fetchone()["c"],
        "classes": db.execute("SELECT COUNT(*) AS c FROM classes").fetchone()["c"],
        "courses": db.execute("SELECT COUNT(*) AS c FROM courses").fetchone()["c"],
        "scores": db.execute("SELECT COUNT(*) AS c FROM scores").fetchone()["c"],
    }
    avg_row = db.execute(
        """
        SELECT SUM(sc.score * co.credit) AS weighted, SUM(co.credit) AS credits
        FROM scores sc JOIN courses co ON co.id = sc.course_id
        WHERE sc.term = ?
        """,
        (TERMS[0],),
    ).fetchone()
    if avg_row["credits"]:
        stats["avg"] = round(avg_row["weighted"] / avg_row["credits"], 1)
    else:
        stats["avg"] = None
    pass_row = db.execute(
        """
        SELECT COUNT(*) AS total, SUM(CASE WHEN score >= 60 THEN 1 ELSE 0 END) AS passed
        FROM scores WHERE term = ?
        """,
        (TERMS[0],),
    ).fetchone()
    if pass_row["total"]:
        stats["pass_rate"] = round(pass_row["passed"] * 100 / pass_row["total"])
    else:
        stats["pass_rate"] = None

    class_avgs = db.execute(
        """
        SELECT c.name,
               ROUND(AVG(sc.score), 1) AS avg_score,
               COUNT(sc.id) AS n
        FROM classes c
        LEFT JOIN students st ON st.class_id = c.id
        LEFT JOIN scores sc ON sc.student_id = st.id AND sc.term = ?
        GROUP BY c.id
        ORDER BY avg_score DESC
        """,
        (TERMS[0],),
    ).fetchall()
    ranking = db.execute(
        """
        SELECT st.name, st.student_no, c.name AS class_name,
               ROUND(SUM(sc.score * co.credit) / SUM(co.credit), 1) AS avg_score
        FROM students st
        JOIN classes c ON c.id = st.class_id
        JOIN scores sc ON sc.student_id = st.id AND sc.term = ?
        JOIN courses co ON co.id = sc.course_id
        GROUP BY st.id
        ORDER BY avg_score DESC
        LIMIT 5
        """,
        (TERMS[0],),
    ).fetchall()
    latest = db.execute(
        """
        SELECT st.student_no, st.name, st.gender, c.name AS class_name, st.enrolled_at
        FROM students st JOIN classes c ON c.id = st.class_id
        ORDER BY st.id DESC LIMIT 5
        """
    ).fetchall()
    return render_template(
        "dashboard.html",
        stats=stats,
        class_avgs=class_avgs,
        ranking=ranking,
        latest=latest,
        term=TERMS[0],
    )


def student_form_from(source, fallback=None):
    data = {
        "student_no": "",
        "name": "",
        "gender": "男",
        "class_id": "",
        "phone": "",
        "enrolled_at": date.today().isoformat(),
    }
    if fallback:
        data.update(
            {
                "student_no": fallback["student_no"],
                "name": fallback["name"],
                "gender": fallback["gender"],
                "class_id": str(fallback["class_id"]),
                "phone": fallback["phone"],
                "enrolled_at": fallback["enrolled_at"],
            }
        )
    if source is not None:
        for key in data:
            if key in source:
                data[key] = source.get(key, "").strip()
    return data


def validate_student(form, student_id=None):
    errors = []
    if not form["student_no"]:
        errors.append("请填写学号")
    elif len(form["student_no"]) > 20:
        errors.append("学号不超过 20 个字符")
    else:
        taken = get_db().execute(
            "SELECT id FROM students WHERE student_no = ?",
            (form["student_no"],),
        ).fetchone()
        if taken is not None and taken["id"] != student_id:
            errors.append("学号已存在")
    if not form["name"]:
        errors.append("请填写姓名")
    elif len(form["name"]) > 20:
        errors.append("姓名不超过 20 个字符")
    if form["gender"] not in ("男", "女"):
        errors.append("请选择性别")
    class_id = as_int(form["class_id"])
    if class_id is None or get_db().execute("SELECT 1 FROM classes WHERE id = ?", (class_id,)).fetchone() is None:
        errors.append("请选择班级")
    phone = form["phone"]
    if phone and (not phone.isdigit() or len(phone) != 11):
        errors.append("电话需为 11 位数字，也可以留空")
    enrolled = form["enrolled_at"]
    try:
        date.fromisoformat(enrolled)
    except ValueError:
        errors.append("请选择有效的入学日期")
    return errors


def save_student(form, student_id=None):
    errors = validate_student(form, student_id)
    if errors:
        return errors
    db = get_db()
    payload = (
        form["student_no"],
        form["name"],
        form["gender"],
        int(form["class_id"]),
        form["phone"],
        form["enrolled_at"],
    )
    try:
        if student_id is None:
            db.execute(
                """
                INSERT INTO students (student_no, name, gender, class_id, phone, enrolled_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                payload,
            )
        else:
            db.execute(
                """
                UPDATE students
                SET student_no = ?, name = ?, gender = ?, class_id = ?, phone = ?, enrolled_at = ?
                WHERE id = ?
                """,
                (*payload, student_id),
            )
        db.commit()
    except sqlite3.IntegrityError:
        return ["学号已存在"]
    return []


@app.get("/students")
def students():
    db = get_db()
    q = request.args.get("q", "").strip()
    class_id = as_int(request.args.get("class_id"))
    page = max(1, as_int(request.args.get("page")) or 1)
    where = ["1 = 1"]
    params = []
    if q:
        where.append("(st.name LIKE ? ESCAPE '\\' OR st.student_no LIKE ? ESCAPE '\\')")
        pattern = like_pattern(q)
        params.extend([pattern, pattern])
    if class_id:
        where.append("st.class_id = ?")
        params.append(class_id)
    clause = " AND ".join(where)
    total = db.execute(
        f"SELECT COUNT(*) AS c FROM students st WHERE {clause}",
        params,
    ).fetchone()["c"]
    pages = max(1, math.ceil(total / PAGE_SIZE))
    page = min(page, pages)
    rows = db.execute(
        f"""
        SELECT st.*, c.name AS class_name
        FROM students st JOIN classes c ON c.id = st.class_id
        WHERE {clause}
        ORDER BY st.student_no
        LIMIT ? OFFSET ?
        """,
        (*params, PAGE_SIZE, (page - 1) * PAGE_SIZE),
    ).fetchall()

    def page_url(number):
        args = request.args.to_dict()
        args["page"] = number
        return url_for("students", **args)

    return render_template(
        "students.html",
        rows=rows,
        classes=class_choices(),
        q=q,
        class_id=class_id or "",
        total=total,
        page=page,
        pages=pages,
        prev_url=page_url(page - 1) if page > 1 else None,
        next_url=page_url(page + 1) if page < pages else None,
    )


@app.route("/students/new", methods=["GET", "POST"])
def student_new():
    if request.method == "POST":
        form = student_form_from(request.form)
        errors = save_student(form)
        if not errors:
            flash(f"已添加学生 {form['name']}", "ok")
            return redirect(url_for("students"))
    else:
        form = student_form_from(None)
        errors = []
    return render_template(
        "student_form.html",
        form=form,
        errors=errors,
        classes=class_choices(),
        editing=False,
    )


@app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
def student_edit(student_id):
    db = get_db()
    student = db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if student is None:
        flash("没有找到这名学生", "err")
        return redirect(url_for("students"))
    if request.method == "POST":
        form = student_form_from(request.form)
        errors = save_student(form, student_id)
        if not errors:
            flash(f"已更新学生 {form['name']}", "ok")
            return redirect(url_for("students"))
    else:
        form = student_form_from(None, student)
        errors = []
    return render_template(
        "student_form.html",
        form=form,
        errors=errors,
        classes=class_choices(),
        editing=True,
        student_id=student_id,
    )


@app.post("/students/<int:student_id>/delete")
def student_delete(student_id):
    db = get_db()
    row = db.execute("SELECT name FROM students WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        flash("没有找到这名学生", "err")
    else:
        db.execute("DELETE FROM students WHERE id = ?", (student_id,))
        db.commit()
        flash(f"已删除学生 {row['name']} 及其成绩", "ok")
    return redirect(url_for("students"))


def class_form_from(source, fallback=None):
    data = {"name": "", "grade": "高一", "head_teacher": ""}
    if fallback:
        data.update({key: fallback[key] for key in data})
    if source is not None:
        for key in data:
            if key in source:
                data[key] = source.get(key, "").strip()
    return data


def save_class(form, class_id=None):
    errors = []
    if not form["name"]:
        errors.append("请填写班级名称")
    if form["grade"] not in GRADES:
        errors.append("请选择年级")
    if not form["head_teacher"]:
        errors.append("请填写班主任")
    if errors:
        return errors
    db = get_db()
    try:
        if class_id is None:
            db.execute(
                "INSERT INTO classes (name, grade, head_teacher) VALUES (?, ?, ?)",
                (form["name"], form["grade"], form["head_teacher"]),
            )
        else:
            db.execute(
                "UPDATE classes SET name = ?, grade = ?, head_teacher = ? WHERE id = ?",
                (form["name"], form["grade"], form["head_teacher"], class_id),
            )
        db.commit()
    except sqlite3.IntegrityError:
        return ["班级名称已存在"]
    return []


@app.route("/classes", methods=["GET", "POST"])
@app.route("/classes/<int:class_id>/edit", methods=["GET", "POST"])
def classes(class_id=None):
    db = get_db()
    current = None
    if class_id is not None:
        current = db.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
        if current is None:
            flash("没有找到这个班级", "err")
            return redirect(url_for("classes"))
    if request.method == "POST":
        form = class_form_from(request.form)
        errors = save_class(form, class_id)
        if not errors:
            flash("班级已保存", "ok")
            return redirect(url_for("classes"))
    else:
        form = class_form_from(None, current)
        errors = []
    rows = db.execute(
        f"""
        SELECT c.*, COUNT(st.id) AS student_count
        FROM classes c
        LEFT JOIN students st ON st.class_id = c.id
        GROUP BY c.id
        ORDER BY {grade_rank("c.grade")}, c.name
        """
    ).fetchall()
    return render_template(
        "classes.html",
        rows=rows,
        form=form,
        errors=errors,
        editing=current,
    )


@app.post("/classes/<int:class_id>/delete")
def class_delete(class_id):
    db = get_db()
    row = db.execute("SELECT name FROM classes WHERE id = ?", (class_id,)).fetchone()
    if row is None:
        flash("没有找到这个班级", "err")
        return redirect(url_for("classes"))
    count = db.execute(
        "SELECT COUNT(*) AS c FROM students WHERE class_id = ?",
        (class_id,),
    ).fetchone()["c"]
    if count:
        flash(f"「{row['name']}」还有 {count} 名学生，请先把他们调整到其他班级", "err")
        return redirect(url_for("classes"))
    db.execute("DELETE FROM classes WHERE id = ?", (class_id,))
    db.commit()
    flash(f"已删除班级 {row['name']}", "ok")
    return redirect(url_for("classes"))


@app.route("/scores", methods=["GET", "POST"])
def scores():
    db = get_db()
    if request.method == "POST" and request.form.get("action") == "course":
        name = request.form.get("course_name", "").strip()
        credit_raw = request.form.get("credit", "").strip()
        errors = []
        try:
            credit = float(credit_raw)
        except ValueError:
            credit = 0
        if not name:
            errors.append("请填写课程名称")
        if credit <= 0 or credit > 10:
            errors.append("学分需在 0 到 10 之间")
        if not errors:
            try:
                db.execute("INSERT INTO courses (name, credit) VALUES (?, ?)", (name, credit))
                db.commit()
                flash(f"已添加课程 {name}", "ok")
                return redirect(url_for("scores"))
            except sqlite3.IntegrityError:
                errors.append("课程名称已存在")
        flash("；".join(errors), "err")
        return redirect(url_for("scores"))

    if request.method == "POST":
        student_id = as_int(request.form.get("student_id"))
        course_id = as_int(request.form.get("course_id"))
        term = request.form.get("term", "").strip()
        try:
            score = round(float(request.form.get("score", "").strip()), 1)
        except ValueError:
            score = None
        errors = []
        if student_id is None:
            errors.append("请选择学生")
        if course_id is None:
            errors.append("请选择课程")
        if not term or len(term) > 30:
            errors.append("请填写学期")
        if score is None or not (0 <= score <= 100):
            errors.append("成绩需在 0 到 100 之间")
        if not errors:
            try:
                db.execute(
                    """
                    INSERT INTO scores (student_id, course_id, term, score)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT (student_id, course_id, term)
                    DO UPDATE SET score = excluded.score
                    """,
                    (student_id, course_id, term, score),
                )
                db.commit()
                flash("成绩已保存", "ok")
                return redirect(url_for("scores"))
            except sqlite3.IntegrityError:
                errors.append("学生或课程不存在")
        flash("；".join(errors), "err")
        return redirect(url_for("scores"))

    q = request.args.get("q", "").strip()
    class_id = as_int(request.args.get("class_id"))
    course_id = as_int(request.args.get("course_id"))
    term = request.args.get("term", "").strip()
    page = max(1, as_int(request.args.get("page")) or 1)
    where = ["1 = 1"]
    params = []
    if q:
        where.append("(st.name LIKE ? ESCAPE '\\' OR st.student_no LIKE ? ESCAPE '\\')")
        pattern = like_pattern(q)
        params.extend([pattern, pattern])
    if class_id:
        where.append("st.class_id = ?")
        params.append(class_id)
    if course_id:
        where.append("sc.course_id = ?")
        params.append(course_id)
    if term:
        where.append("sc.term = ?")
        params.append(term)
    clause = " AND ".join(where)
    total = db.execute(
        f"""
        SELECT COUNT(*) AS c
        FROM scores sc
        JOIN students st ON st.id = sc.student_id
        WHERE {clause}
        """,
        params,
    ).fetchone()["c"]
    pages = max(1, math.ceil(total / PAGE_SIZE))
    page = min(page, pages)
    rows = db.execute(
        f"""
        SELECT sc.id, sc.score, sc.term, st.name AS student_name, st.student_no,
               c.name AS class_name, co.name AS course_name
        FROM scores sc
        JOIN students st ON st.id = sc.student_id
        JOIN classes c ON c.id = st.class_id
        JOIN courses co ON co.id = sc.course_id
        WHERE {clause}
        ORDER BY sc.term DESC, st.student_no, co.name
        LIMIT ? OFFSET ?
        """,
        (*params, PAGE_SIZE, (page - 1) * PAGE_SIZE),
    ).fetchall()

    def page_url(number):
        args = request.args.to_dict()
        args["page"] = number
        return url_for("scores", **args)

    students_all = db.execute(
        """
        SELECT st.id, st.name, st.student_no, c.name AS class_name
        FROM students st JOIN classes c ON c.id = st.class_id
        ORDER BY c.name, st.student_no
        """
    ).fetchall()
    return render_template(
        "scores.html",
        rows=rows,
        students=students_all,
        classes=class_choices(),
        courses=course_choices(),
        q=q,
        class_id=class_id or "",
        course_id=course_id or "",
        term=term,
        total=total,
        page=page,
        pages=pages,
        prev_url=page_url(page - 1) if page > 1 else None,
        next_url=page_url(page + 1) if page < pages else None,
        current_term=TERMS[0],
    )


@app.post("/scores/<int:score_id>/delete")
def score_delete(score_id):
    db = get_db()
    db.execute("DELETE FROM scores WHERE id = ?", (score_id,))
    db.commit()
    flash("已删除这条成绩", "ok")
    return redirect(url_for("scores"))


@app.post("/courses/<int:course_id>/delete")
def course_delete(course_id):
    db = get_db()
    row = db.execute("SELECT name FROM courses WHERE id = ?", (course_id,)).fetchone()
    if row is None:
        flash("没有找到这门课程", "err")
        return redirect(url_for("scores"))
    count = db.execute(
        "SELECT COUNT(*) AS c FROM scores WHERE course_id = ?",
        (course_id,),
    ).fetchone()["c"]
    if count:
        flash(f"「{row['name']}」已有 {count} 条成绩，请先删除相关成绩", "err")
        return redirect(url_for("scores"))
    db.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    db.commit()
    flash(f"已删除课程 {row['name']}", "ok")
    return redirect(url_for("scores"))


init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
