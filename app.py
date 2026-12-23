from datetime import date

import mysql.connector
from flask import Flask, flash, redirect, render_template, render_template_string, request, url_for
from mysql.connector import Error

app = Flask(__name__)
app.secret_key = "smart-college-local-key"

DB_NAME = "smart_college_db"
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "2005",
}
LOW_ATTENDANCE = 75


def get_connection(database=None):
    config = DB_CONFIG.copy()
    if database:
        config["database"] = database
    return mysql.connector.connect(**config)


def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
    cursor.close()
    conn.close()

    conn = get_connection(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS courses (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            code VARCHAR(20) NOT NULL UNIQUE
        ) ENGINE=InnoDB
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS teachers (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(120) NOT NULL UNIQUE,
            department VARCHAR(100) NOT NULL,
            course_id INT NOT NULL,
            CONSTRAINT fk_teachers_course
                FOREIGN KEY (course_id) REFERENCES courses(id)
        ) ENGINE=InnoDB
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS students (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            roll_number VARCHAR(30) NOT NULL UNIQUE,
            email VARCHAR(120) NOT NULL,
            course_id INT NOT NULL,
            CONSTRAINT fk_students_course
                FOREIGN KEY (course_id) REFERENCES courses(id)
        ) ENGINE=InnoDB
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS attendance (
            id INT AUTO_INCREMENT PRIMARY KEY,
            student_id INT NOT NULL,
            course_id INT NOT NULL,
            attendance_date DATE NOT NULL,
            status ENUM('Present', 'Absent') NOT NULL,
            CONSTRAINT fk_attendance_student
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
            CONSTRAINT fk_attendance_course
                FOREIGN KEY (course_id) REFERENCES courses(id),
            CONSTRAINT uq_attendance_day UNIQUE (student_id, course_id, attendance_date)
        ) ENGINE=InnoDB
        """
    )
    cursor.execute("SELECT COUNT(*) FROM courses")
    if cursor.fetchone()[0] == 0:
        cursor.executemany(
            "INSERT INTO courses (name, code) VALUES (%s, %s)",
            [
                ("Computer Science", "CS101"),
                ("Mathematics", "MA101"),
                ("Business Administration", "BA101"),
            ],
        )
    conn.commit()
    cursor.close()
    conn.close()


def query_all(sql, params=()):
    conn = get_connection(DB_NAME)
    cursor = conn.cursor(dictionary=True)
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    return rows


def query_one(sql, params=()):
    conn = get_connection(DB_NAME)
    cursor = conn.cursor(dictionary=True)
    cursor.execute(sql, params)
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    return row


def execute(sql, params=()):
    conn = get_connection(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(sql, params)
    conn.commit()
    cursor.close()
    conn.close()


def execute_many(sql, rows):
    conn = get_connection(DB_NAME)
    cursor = conn.cursor()
    cursor.executemany(sql, rows)
    conn.commit()
    cursor.close()
    conn.close()


def courses():
    return query_all("SELECT id, name, code FROM courses ORDER BY name")


def low_attendance_students():
    return query_all(
        """
        SELECT s.id, s.name, s.roll_number, c.name AS course_name,
               SUM(a.status = 'Present') AS present_days,
               COUNT(a.id) AS total_days,
               ROUND(SUM(a.status = 'Present') * 100 / COUNT(a.id), 1) AS percentage
        FROM students s
        JOIN courses c ON c.id = s.course_id
        JOIN attendance a ON a.student_id = s.id
        GROUP BY s.id, s.name, s.roll_number, c.name
        HAVING percentage < %s
        ORDER BY percentage ASC, s.name
        """,
        (LOW_ATTENDANCE,),
    )


@app.route("/")
def dashboard():
    totals = query_one(
        """
        SELECT
            (SELECT COUNT(*) FROM students) AS students,
            (SELECT COUNT(*) FROM courses) AS courses,
            (SELECT COUNT(*) FROM attendance WHERE attendance_date = CURDATE()) AS marked_today
        """
    )
    alerts = low_attendance_students()
    return render_template(
        "dashboard.html",
        totals=totals,
        alerts=alerts,
        threshold=LOW_ATTENDANCE,
        course_list=courses(),
    )


@app.route("/teachers", methods=["GET", "POST"])
def teachers_page():
    course_list = courses()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        department = request.form.get("department", "").strip()
        course_id = request.form.get("course_id", "").strip()

        if not name or not email or not department or not course_id:
            flash("All teacher fields are required.", "danger")
        elif "@" not in email:
            flash("Enter a valid email address.", "danger")
        else:
            try:
                execute(
                    """
                    INSERT INTO teachers (name, email, department, course_id)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (name, email, department, course_id),
                )
            except Error as err:
                if err.errno == 1062:
                    flash("This teacher email is already registered.", "danger")
                else:
                    flash("Could not save teacher. Try again.", "danger")
            else:
                flash(f"Teacher {name} added successfully!", "success")
                return redirect(url_for("teachers_page"))

    teacher_list = query_all(
        """
        SELECT t.id, t.name, t.email, t.department, c.name AS course_name, c.code
        FROM teachers t
        JOIN courses c ON c.id = t.course_id
        ORDER BY t.name
        """
    )
    html = """
    <!doctype html>
    <html lang="en">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Teachers - Smart College</title>
      <link href="https://jsdelivr.net" rel="stylesheet">
    </head>
    <body class="bg-light">
      <nav class="navbar navbar-expand-lg navbar-dark bg-dark mb-4">
        <div class="container">
          <a class="navbar-brand fw-bold" href="/">🎓 Smart College</a>
          <div class="navbar-nav ms-auto">
            <a class="nav-link" href="/">Dashboard</a>
            <a class="nav-link" href="/students/add">Add Student</a>
            <a class="nav-link" href="/students">View Students</a>
            <a class="nav-link active" href="/teachers">Teachers</a>
            <a class="nav-link" href="/attendance">Mark Attendance</a>
          </div>
        </div>
      </nav>
      <div class="container">
        {% with messages = get_flashed_messages(with_categories=true) %}
          {% for category, msg in messages %}
            <div class="alert alert-{{ category }}">{{ msg }}</div>
          {% endfor %}
        {% endwith %}
        <div class="row g-4">
          <div class="col-md-5">
            <div class="card shadow-sm">
              <div class="card-header bg-primary text-white fw-semibold">Add New Teacher</div>
              <div class="card-body">
                <form method="post">
                  <div class="mb-3">
                    <label class="form-label">Teacher Name</label>
                    <input type="text" name="name" class="form-control" placeholder="Dr. Ananya Das" required>
                  </div>
                  <div class="mb-3">
                    <label class="form-label">Email</label>
                    <input type="email" name="email" class="form-control" placeholder="ananya@college.edu" required>
                  </div>
                  <div class="mb-3">
                    <label class="form-label">Department</label>
                    <input type="text" name="department" class="form-control" placeholder="Computer Science" required>
                  </div>
                  <div class="mb-3">
                    <label class="form-label">Assigned Course</label>
                    <select name="course_id" class="form-select" required>
                      {% for c in courses %}
                        <option value="{{ c.id }}">{{ c.name }} ({{ c.code }})</option>
                      {% endfor %}
                    </select>
                  </div>
                  <button type="submit" class="btn btn-primary w-100">Save Teacher</button>
                </form>
              </div>
            </div>
          </div>
          <div class="col-md-7">
            <div class="card shadow-sm">
              <div class="card-header bg-dark text-white fw-semibold">Faculty / Teachers List</div>
              <div class="card-body p-0">
                <table class="table table-striped mb-0">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Department</th>
                      <th>Course</th>
                      <th>Email</th>
                    </tr>
                  </thead>
                  <tbody>
                    {% for t in teachers %}
                    <tr>
                    <td>{{ t.name }}</td>
                      <td>{{ t.department }}</td>
                      <td>{{ t.course_name }} ({{ t.code }})</td>
                      <td>{{ t.email }}</td>
                    </tr>
                    {% else %}
                    <tr><td colspan="4" class="text-center text-muted py-3">No teachers added yet.</td></tr>
                    {% endfor %}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      </div>
    </body>
    </html>
    """
    return render_template_string(html, courses=course_list, teachers=teacher_list)


@app.route("/students/add", methods=["GET", "POST"])
def add_student():
    course_list = courses()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        roll_number = request.form.get("roll_number", "").strip()
        email = request.form.get("email", "").strip()
        course_id = request.form.get("course_id", "").strip()

        if not name or not roll_number or not email or not course_id:
            flash("Name, roll number, email, and course are required.", "danger")
        elif "@" not in email:
            flash("Enter a valid email address.", "danger")
        else:
            try:
                execute(
                    """
                    INSERT INTO students (name, roll_number, email, course_id)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (name, roll_number, email, course_id),
                )
            except Error as err:
                if err.errno == 1062:
                    flash("That roll number is already registered.", "danger")
                else:
                    flash("Could not save the student. Check the course and try again.", "danger")
            else:
                flash(f"{name} was added.", "success")
                return redirect(url_for("view_students"))

    return render_template("add_student.html", courses=course_list)


@app.route("/students")
def view_students():
    students = query_all(
        """
        SELECT s.id, s.name, s.roll_number, s.email, c.name AS course_name, c.code,
               SUM(a.status = 'Present') AS present_days,
               COUNT(a.id) AS total_days
        FROM students s
        JOIN courses c ON c.id = s.course_id
        LEFT JOIN attendance a ON a.student_id = s.id
        GROUP BY s.id, s.name, s.roll_number, s.email, c.name, c.code
        ORDER BY s.name
        """
    )
    for student in students:
        total = student["total_days"] or 0
        present = student["present_days"] or 0
        student["percentage"] = round(present * 100 / total, 1) if total else None
    return render_template("view_students.html", students=students, threshold=LOW_ATTENDANCE)


@app.route("/attendance", methods=["GET", "POST"])
def mark_attendance():
    course_list = courses()
    course_id = request.values.get("course_id", "").strip()
    attendance_date = request.values.get("attendance_date", "").strip()
    if request.method == "GET" and not attendance_date:
        attendance_date = date.today().isoformat()

    if request.method == "POST":
        if not course_id or not attendance_date:
            flash("Choose a course and a date.", "danger")
        else:
            marks = []
            for key, status in request.form.items():
                if not key.startswith("status_"):
                    continue
                student_id = key.split("_", 1)[1]
                if status not in ("Present", "Absent"):
                    continue
                marks.append((student_id, course_id, attendance_date, status))
            if not marks:
                flash("No students to mark for this course.", "danger")
            else:
                execute_many(
                    """
                    INSERT INTO attendance (student_id, course_id, attendance_date, status)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE status = VALUES(status)
                    """,
                    marks,
                )
                flash("Attendance saved.", "success")
                return redirect(
                    url_for("mark_attendance", course_id=course_id, attendance_date=attendance_date)
                )

    students = []
    saved = {}
    if course_id and attendance_date:
        students = query_all(
            """
            SELECT id, name, roll_number
            FROM students
            WHERE course_id = %s
            ORDER BY name
            """,
            (course_id,),
        )
        existing = query_all(
            """
            SELECT student_id, status
            FROM attendance
            WHERE course_id = %s AND attendance_date = %s
            """,
            (course_id, attendance_date),
        )
        saved = {row["student_id"]: row["status"] for row in existing}

    return render_template(
        "mark_attendance.html",
        courses=course_list,
        students=students,
        saved=saved,
        course_id=course_id,
        attendance_date=attendance_date,
    )

@app.route("/students/delete/<int:student_id>", methods=["POST"])
def delete_student(student_id):
    execute("DELETE FROM students WHERE id = %s", (student_id,))
    flash("Student removed successfully.", "success")
    return redirect(url_for("view_students"))


if __name__ == "__main__":
    try:
        init_db()
    except Error as err:
        raise SystemExit(f"MySQL setup failed: {err}") from err
    app.run(host="127.0.0.1", port=5000, debug=False)