from contextlib import contextmanager
from datetime import timedelta, time as _time

import config

# ---------------------------------------------------------------------------
# Driver adapter: use mysql-connector-python if present, else PyMySQL
# ---------------------------------------------------------------------------
try:
    import mysql.connector as _driver

    DRIVER_NAME = "mysql-connector-python"
    IntegrityError = _driver.IntegrityError
    DatabaseError = _driver.Error

    def _raw_connect(**kwargs):
        return _driver.connect(**kwargs)

    def _dict_cursor(conn):
        return conn.cursor(dictionary=True)

except ImportError:  # pragma: no cover - depends on what is installed
    try:
        import pymysql as _driver
        from pymysql.cursors import DictCursor as _DictCursor

        DRIVER_NAME = "PyMySQL"
        IntegrityError = _driver.err.IntegrityError
        DatabaseError = _driver.err.MySQLError

        def _raw_connect(**kwargs):
            return _driver.connect(**kwargs)

        def _dict_cursor(conn):
            return conn.cursor(_DictCursor)

    except ImportError:
        raise SystemExit(
            "No MySQL driver found.\n\n"
            "Install one of the following and try again:\n"
            "    pip install mysql-connector-python\n"
            "    pip install pymysql"
        )


DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
        "Saturday", "Sunday"]

# ---------------------------------------------------------------------------
# Schema -- executed statement by statement (MySQL DDL is auto-committing)
# ---------------------------------------------------------------------------
SCHEMA_STATEMENTS = [
    # ------------------------------------------------------------- STUDENT
    """
    CREATE TABLE IF NOT EXISTS student (
        student_id  INT          NOT NULL AUTO_INCREMENT,
        first_name  VARCHAR(50)  NOT NULL,
        last_name   VARCHAR(50)  NOT NULL,
        email       VARCHAR(120) NOT NULL,
        program     VARCHAR(100)     NULL,
        enrol_year  SMALLINT         NULL,
        PRIMARY KEY (student_id),
        CONSTRAINT uq_student_email UNIQUE (email),
        CONSTRAINT chk_enrol_year CHECK (enrol_year IS NULL
                                         OR enrol_year BETWEEN 1950 AND 2100)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    # ---------------------------------------------------------------- UNIT
    """
    CREATE TABLE IF NOT EXISTS unit (
        unit_id       INT              NOT NULL AUTO_INCREMENT,
        unit_code     VARCHAR(12)      NOT NULL,
        unit_name     VARCHAR(120)     NOT NULL,
        credit_points TINYINT UNSIGNED NOT NULL DEFAULT 6,
        lecturer      VARCHAR(100)         NULL,
        PRIMARY KEY (unit_id),
        CONSTRAINT uq_unit_code UNIQUE (unit_code),
        CONSTRAINT chk_credit_points CHECK (credit_points BETWEEN 1 AND 60)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    # ----------------------------------------------- TIMETABLE (LINK ENTITY)
    """
    CREATE TABLE IF NOT EXISTS timetable (
        timetable_id INT         NOT NULL AUTO_INCREMENT,
        student_id   INT         NOT NULL,
        unit_id      INT         NOT NULL,
        day_of_week  ENUM('Monday','Tuesday','Wednesday','Thursday',
                          'Friday','Saturday','Sunday') NOT NULL,
        start_time   TIME        NOT NULL,
        end_time     TIME        NOT NULL,
        room         VARCHAR(30)     NULL,
        semester     VARCHAR(20) NOT NULL,
        PRIMARY KEY (timetable_id),
        CONSTRAINT uq_booking UNIQUE (student_id, unit_id, day_of_week,
                                      start_time, semester),
        CONSTRAINT fk_tt_student FOREIGN KEY (student_id)
            REFERENCES student (student_id)
            ON DELETE CASCADE ON UPDATE CASCADE,
        CONSTRAINT fk_tt_unit FOREIGN KEY (unit_id)
            REFERENCES unit (unit_id)
            ON DELETE CASCADE ON UPDATE CASCADE,
        CONSTRAINT chk_times CHECK (end_time > start_time),
        INDEX idx_tt_unit (unit_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
]


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------
def get_connection(with_database=True):
    """
    Open a new connection. Pass with_database=False to connect to the server
    without selecting a schema (needed to run CREATE DATABASE).
    """
    settings = dict(config.DB_CONFIG)
    if not with_database:
        settings.pop("database", None)
    settings.setdefault("autocommit", False)
    return _raw_connect(**settings)


@contextmanager
def _cursor(commit=False, with_database=True):
    """Context manager yielding a dictionary cursor, then cleaning up."""
    conn = get_connection(with_database)
    cur = _dict_cursor(conn)
    try:
        yield cur
        if commit:
            conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            cur.close()
        finally:
            conn.close()


def test_connection():
    """
    Check the server is reachable and the credentials work.
    Returns (True, version_string) or (False, human_readable_error).
    """
    try:
        conn = get_connection(with_database=False)
        cur = conn.cursor()
        cur.execute("SELECT VERSION()")
        version = cur.fetchone()[0]
        cur.close()
        conn.close()
        return True, str(version)
    except Exception as exc:  # noqa: BLE001 - report anything to the user
        return False, describe_error(exc)


def describe_error(exc):
    """Turn a driver exception into advice a user can act on."""
    text = str(exc)
    code = getattr(exc, "errno", None)
    cfg = config.DB_CONFIG
    if code in (2003, 2002) or "Can't connect" in text:
        return (
            f"Cannot reach a MySQL server at {cfg['host']}:{cfg['port']}.\n\n"
            "Check that the MySQL service is running (start MySQL in XAMPP, or "
            "run 'net start mysql' on Windows / 'sudo systemctl start mysql' on "
            "Linux), then try again.\n\n"
            f"Details: {text}"
        )
    if code == 1045 or "Access denied" in text:
        return (
            f"MySQL refused the login for user '{cfg['user']}'.\n\n"
            "Open config.py and correct the 'user' and 'password' values.\n\n"
            f"Details: {text}"
        )
    if code == 1049:
        return (
            f"The database '{cfg.get('database')}' does not exist and could not "
            "be created. Check that your MySQL user has CREATE privileges.\n\n"
            f"Details: {text}"
        )
    if "caching_sha2_password" in text or "cryptography" in text.lower():
        return (
            "The driver could not use MySQL 8's default authentication plugin.\n\n"
            "Fix it by running this in MySQL:\n"
            f"  ALTER USER '{cfg['user']}'@'localhost'\n"
            "    IDENTIFIED WITH mysql_native_password BY 'your_password';\n"
            "  FLUSH PRIVILEGES;\n\n"
            f"Details: {text}"
        )
    return text


# ---------------------------------------------------------------------------
# Schema creation and sample data
# ---------------------------------------------------------------------------
def init_db():
    """Create the database (if needed) and then the three tables."""
    name = config.DB_CONFIG["database"]

    # Step 1: create the schema itself, connecting without selecting one.
    conn = get_connection(with_database=False)
    try:
        cur = conn.cursor()
        cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{name}` "
            f"CHARACTER SET {config.CHARSET} COLLATE {config.COLLATION}"
        )
        conn.commit()
        cur.close()
    finally:
        conn.close()

    # Step 2: create the tables inside it.
    with _cursor(commit=True) as cur:
        for statement in SCHEMA_STATEMENTS:
            cur.execute(statement)


def seed_sample_data():
    """Insert demo rows -- only if the student table is empty."""
    with _cursor(commit=True) as cur:
        cur.execute("SELECT COUNT(*) AS n FROM student")
        if cur.fetchone()["n"] > 0:
            return False

        cur.executemany(
            "INSERT INTO student (first_name, last_name, email, program,"
            " enrol_year) VALUES (%s, %s, %s, %s, %s)",
            [
                ("Ayesha", "Rahman", "ayesha.rahman@example.edu",
                 "BSc Computer Science", 2024),
                ("Tanvir", "Ahmed", "tanvir.ahmed@example.edu",
                 "BSc Software Engineering", 2023),
                ("Nusrat", "Jahan", "nusrat.jahan@example.edu",
                 "BSc Data Science", 2025),
            ],
        )
        cur.executemany(
            "INSERT INTO unit (unit_code, unit_name, credit_points, lecturer)"
            " VALUES (%s, %s, %s, %s)",
            [
                ("CSE1101", "Introduction to Programming", 6, "Dr. Karim"),
                ("CSE2203", "Database Systems", 6, "Dr. Sultana"),
                ("CSE3301", "Software Engineering", 6, "Prof. Hasan"),
                ("MAT1102", "Discrete Mathematics", 4, "Dr. Roy"),
            ],
        )

        # Look the generated keys up by their natural keys rather than
        # assuming AUTO_INCREMENT started at 1.
        cur.execute("SELECT student_id, email FROM student")
        students = {r["email"]: r["student_id"] for r in cur.fetchall()}
        cur.execute("SELECT unit_id, unit_code FROM unit")
        units = {r["unit_code"]: r["unit_id"] for r in cur.fetchall()}

        cur.executemany(
            "INSERT INTO timetable (student_id, unit_id, day_of_week,"
            " start_time, end_time, room, semester)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [
                (students["ayesha.rahman@example.edu"], units["CSE1101"],
                 "Monday", "09:00:00", "11:00:00", "Lab-201", "2026-S2"),
                (students["ayesha.rahman@example.edu"], units["CSE2203"],
                 "Tuesday", "13:00:00", "15:00:00", "Room-104", "2026-S2"),
                (students["tanvir.ahmed@example.edu"], units["CSE2203"],
                 "Tuesday", "13:00:00", "15:00:00", "Room-104", "2026-S2"),
                (students["tanvir.ahmed@example.edu"], units["CSE3301"],
                 "Thursday", "10:00:00", "12:00:00", "Room-310", "2026-S2"),
                (students["nusrat.jahan@example.edu"], units["MAT1102"],
                 "Wednesday", "08:00:00", "10:00:00", "Room-115", "2026-S2"),
            ],
        )
    return True


  

# ---------------------------------------------------------------------------
# TIME helpers
#
# MySQL TIME columns come back from both drivers as datetime.timedelta, so the
# data layer converts them to plain 'HH:MM' strings for the GUI, and converts
# the GUI's 'HH:MM' back to 'HH:MM:00' on the way in.
# ---------------------------------------------------------------------------
def _to_hhmm(value):
    if value is None:
        return ""
    if isinstance(value, timedelta):
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{(total % 3600) // 60:02d}"
    if isinstance(value, _time):
        return value.strftime("%H:%M")
    return str(value)[:5]


def _to_sql_time(hhmm):
    """'09:30' -> '09:30:00' (already-full values pass through unchanged)."""
    text = str(hhmm).strip()
    parts = text.split(":")
    if len(parts) == 2:
        return f"{text}:00"
    return text


def _clean(row):
    """Normalise TIME columns in a single row."""
    if row is None:
        return None
    for key in ("start_time", "end_time"):
        if key in row:
            row[key] = _to_hhmm(row[key])
    return row


def _clean_all(rows):
    return [_clean(r) for r in rows]


# ---------------------------------------------------------------------------
# STUDENT -- CRUD
# ---------------------------------------------------------------------------
def create_student(first_name, last_name, email, program, enrol_year):
    with _cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO student (first_name, last_name, email, program,"
            " enrol_year) VALUES (%s, %s, %s, %s, %s)",
            (first_name, last_name, email, program, enrol_year),
        )
        return cur.lastrowid


def read_students(search=""):
    like = f"%{search}%"
    with _cursor() as cur:
        cur.execute(
            """SELECT * FROM student
               WHERE first_name LIKE %s OR last_name LIKE %s
                  OR email LIKE %s OR IFNULL(program, '') LIKE %s
               ORDER BY student_id""",
            (like, like, like, like),
        )
        return cur.fetchall()


def read_student(student_id):
    with _cursor() as cur:
        cur.execute("SELECT * FROM student WHERE student_id = %s", (student_id,))
        return cur.fetchone()


def update_student(student_id, first_name, last_name, email, program, enrol_year):
    with _cursor(commit=True) as cur:
        cur.execute(
            "UPDATE student SET first_name = %s, last_name = %s, email = %s,"
            " program = %s, enrol_year = %s WHERE student_id = %s",
            (first_name, last_name, email, program, enrol_year, student_id),
        )
        return cur.rowcount


def delete_student(student_id):
    """InnoDB cascades the delete to this student's timetable rows."""
    with _cursor(commit=True) as cur:
        cur.execute("DELETE FROM student WHERE student_id = %s", (student_id,))
        return cur.rowcount


def count_student_bookings(student_id):
    with _cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM timetable WHERE student_id = %s",
            (student_id,),
        )
        return cur.fetchone()["n"]


# ---------------------------------------------------------------------------
# UNIT -- CRUD
# ---------------------------------------------------------------------------
def create_unit(unit_code, unit_name, credit_points, lecturer):
    with _cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO unit (unit_code, unit_name, credit_points, lecturer)"
            " VALUES (%s, %s, %s, %s)",
            (unit_code, unit_name, credit_points, lecturer),
        )
        return cur.lastrowid


def read_units(search=""):
    like = f"%{search}%"
    with _cursor() as cur:
        cur.execute(
            """SELECT * FROM unit
               WHERE unit_code LIKE %s OR unit_name LIKE %s
                  OR IFNULL(lecturer, '') LIKE %s
               ORDER BY unit_id""",
            (like, like, like),
        )
        return cur.fetchall()


def read_unit(unit_id):
    with _cursor() as cur:
        cur.execute("SELECT * FROM unit WHERE unit_id = %s", (unit_id,))
        return cur.fetchone()


def update_unit(unit_id, unit_code, unit_name, credit_points, lecturer):
    with _cursor(commit=True) as cur:
        cur.execute(
            "UPDATE unit SET unit_code = %s, unit_name = %s,"
            " credit_points = %s, lecturer = %s WHERE unit_id = %s",
            (unit_code, unit_name, credit_points, lecturer, unit_id),
        )
        return cur.rowcount


def delete_unit(unit_id):
    with _cursor(commit=True) as cur:
        cur.execute("DELETE FROM unit WHERE unit_id = %s", (unit_id,))
        return cur.rowcount


def count_unit_bookings(unit_id):
    with _cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM timetable WHERE unit_id = %s", (unit_id,)
        )
        return cur.fetchone()["n"]


# ---------------------------------------------------------------------------
# TIMETABLE (LINK ENTITY) -- CRUD
# ---------------------------------------------------------------------------
TIMETABLE_SELECT = """
SELECT  t.timetable_id,
        t.student_id,
        t.unit_id,
        CONCAT(s.first_name, ' ', s.last_name) AS student_name,
        u.unit_code,
        u.unit_name,
        t.day_of_week,
        t.start_time,
        t.end_time,
        t.room,
        t.semester
FROM        timetable t
INNER JOIN  student   s ON s.student_id = t.student_id
INNER JOIN  unit      u ON u.unit_id    = t.unit_id
"""


def create_timetable(student_id, unit_id, day_of_week, start_time, end_time,
                     room, semester):
    with _cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO timetable (student_id, unit_id, day_of_week,"
            " start_time, end_time, room, semester)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (student_id, unit_id, day_of_week, _to_sql_time(start_time),
             _to_sql_time(end_time), room, semester),
        )
        return cur.lastrowid


def read_timetables(search=""):
    like = f"%{search}%"
    sql = TIMETABLE_SELECT + """
        WHERE s.first_name LIKE %s OR s.last_name LIKE %s
           OR u.unit_code LIKE %s OR u.unit_name LIKE %s
           OR t.day_of_week LIKE %s OR t.semester LIKE %s
           OR IFNULL(t.room, '') LIKE %s
        ORDER BY t.timetable_id"""
    with _cursor() as cur:
        cur.execute(sql, (like,) * 7)
        return _clean_all(cur.fetchall())


def read_timetable(timetable_id):
    with _cursor() as cur:
        cur.execute(
            TIMETABLE_SELECT + " WHERE t.timetable_id = %s", (timetable_id,)
        )
        return _clean(cur.fetchone())


def update_timetable(timetable_id, student_id, unit_id, day_of_week, start_time,
                     end_time, room, semester):
    with _cursor(commit=True) as cur:
        cur.execute(
            "UPDATE timetable SET student_id = %s, unit_id = %s,"
            " day_of_week = %s, start_time = %s, end_time = %s, room = %s,"
            " semester = %s WHERE timetable_id = %s",
            (student_id, unit_id, day_of_week, _to_sql_time(start_time),
             _to_sql_time(end_time), room, semester, timetable_id),
        )
        return cur.rowcount


def delete_timetable(timetable_id):
    with _cursor(commit=True) as cur:
        cur.execute(
            "DELETE FROM timetable WHERE timetable_id = %s", (timetable_id,)
        )
        return cur.rowcount


def find_clash(student_id, day_of_week, start_time, end_time, semester,
               ignore_id=None):
    """
    Business rule for the link entity: one student cannot be in two places at
    once. Returns the clashing row, or None if the slot is free.

    Two periods overlap when new_start < existing_end AND existing_start < new_end.
    The comparison is done by MySQL on native TIME values.
    """
    sql = TIMETABLE_SELECT + """
        WHERE t.student_id  = %s
          AND t.day_of_week = %s
          AND t.semester    = %s
          AND %s < t.end_time
          AND t.start_time < %s"""
    params = [student_id, day_of_week, semester,
              _to_sql_time(start_time), _to_sql_time(end_time)]
    if ignore_id is not None:
        sql += " AND t.timetable_id <> %s"
        params.append(ignore_id)
    sql += " LIMIT 1"
    with _cursor() as cur:
        cur.execute(sql, params)
        return _clean(cur.fetchone())


def dropdown_students():
    with _cursor() as cur:
        cur.execute(
            "SELECT student_id, CONCAT(first_name, ' ', last_name) AS name"
            " FROM student ORDER BY first_name, last_name"
        )
        return cur.fetchall()


def dropdown_units():
    with _cursor() as cur:
        cur.execute(
            "SELECT unit_id, unit_code, unit_name FROM unit ORDER BY unit_code"
        )
        return cur.fetchall()


# ---------------------------------------------------------------------------
# Command-line check:  python db.py
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print(f"Driver in use : {DRIVER_NAME}")
    print(f"Server        : {config.DB_CONFIG['host']}:{config.DB_CONFIG['port']}")
    print(f"User          : {config.DB_CONFIG['user']}")
    print(f"Database      : {config.DB_CONFIG['database']}")

    ok, info = test_connection()
    if not ok:
        print("\nConnection FAILED\n")
        print(info)
        raise SystemExit(1)

    print(f"MySQL version : {info}")
    init_db()
    print("Schema        : ready")
    print("Sample data   : inserted" if seed_sample_data() else
          "Sample data   : already present")
    print(f"Students={len(read_students())} Units={len(read_units())} "
          f"Timetable={len(read_timetables())}")