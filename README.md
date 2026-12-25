# Student Timetable Management System (Python GUI + MySQL)

A Tkinter desktop application with full **CRUD** operations over three entities
stored in a **MySQL** database:

| Entity | Type | Purpose |
|---|---|---|
| **Student** | strong entity | People enrolled at the institution |
| **Unit** | strong entity | Subjects that can be taught |
| **Timetable** | **link entity** | Resolves the many-to-many relationship between Student and Unit, and carries its own attributes (day, start/end time, room, semester) |

---

## Quick start (if MySQL is already installed and running)

```bash
pip install mysql-connector-python
# edit config.py with your MySQL username and password
python app.py
```

The database and all three tables are created automatically on first run. Skip
to section 6 if that already worked.

---

## 1. Requirements

- **Python 3.10 or newer**
- **Tkinter** — bundled with Python on Windows and macOS
  (Linux: `sudo apt install python3-tk`)
- **A running MySQL server 5.7+** (MySQL 8.0 recommended; MariaDB 10.4+ also works)
- **A Python MySQL driver** — `mysql-connector-python`, or `pymysql` as a fallback

---

## 2. Install MySQL

Pick whichever matches your machine. If you already have XAMPP, WAMP, MAMP or
Laragon installed, you already have MySQL — just start it and go to section 3.

### Windows

**Option A — XAMPP (easiest)**
1. Install XAMPP from `https://www.apachefriends.org`
2. Open the XAMPP Control Panel and press **Start** next to *MySQL*
3. Default credentials are user `root` with an **empty** password

**Option B — official MySQL installer**
1. Install MySQL Community Server from `https://dev.mysql.com/downloads/installer/`
2. Choose *Developer Default*, and **write down the root password** you set
3. Keep the default port `3306`
4. Confirm the service is running: `net start MySQL80`

### macOS

```bash
brew install mysql
brew services start mysql
mysql_secure_installation      # optional, sets a root password
```

### Linux (Debian / Ubuntu)

```bash
sudo apt update
sudo apt install mysql-server python3-tk
sudo systemctl start mysql
sudo systemctl enable mysql
```

### Verify MySQL is reachable

```bash
mysql -u root -p -e "SELECT VERSION();"
```

If that prints a version number, MySQL is running correctly.

---

## 3. Create a database user (recommended)

You *can* just use `root`, but a dedicated user is better practice. Open the
MySQL client (`mysql -u root -p`, or phpMyAdmin's SQL tab) and run:

```sql
CREATE USER 'timetable_user'@'localhost' IDENTIFIED BY 'timetable_pass';

-- rights on the project database (it does not have to exist yet)
GRANT ALL PRIVILEGES ON student_timetable.* TO 'timetable_user'@'localhost';

-- needed so the app can run CREATE DATABASE on first launch
GRANT CREATE ON *.* TO 'timetable_user'@'localhost';

FLUSH PRIVILEGES;
```

> **MySQL 8 note.** If the app later reports an authentication-plugin error, run:
> ```sql
> ALTER USER 'timetable_user'@'localhost'
>   IDENTIFIED WITH mysql_native_password BY 'timetable_pass';
> FLUSH PRIVILEGES;
> ```

You do **not** need to create the database or the tables by hand — the app does
it. (If you would rather build it manually, run `mysql -u root -p < schema.sql`.)

---

## 4. Install the Python driver

```bash
pip install mysql-connector-python
```

If that fails on your system, the app also works with PyMySQL:

```bash
pip install pymysql
```

`db.py` detects whichever is installed, so no code changes are needed.

---

## 5. Configure the connection

Open **`config.py`** and set the four values to match your server:

```python
DB_CONFIG = {
    "host":     "localhost",
    "port":     3306,
    "user":     "timetable_user",      # or "root"
    "password":  "timetable_pass",     # XAMPP default is "" (empty)
    "database": "student_timetable",   # created automatically
}
```

Every value can also be supplied as an environment variable instead
(`MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`),
which is useful if you do not want a password saved in a file.

### Test the connection before launching the GUI

```bash
python db.py
```

Expected output:

```
Driver in use : mysql-connector-python
Server        : localhost:3306
User          : timetable_user
Database      : student_timetable
MySQL version : 8.0.36
Schema        : ready
Sample data   : inserted
Students=3 Units=4 Timetable=5
```

If something is wrong, this prints the specific problem and how to fix it.

---

## 6. Run the application

```bash
python app.py        # Windows
python3 app.py       # macOS / Linux
```

On the **first launch** the app automatically:

1. runs `CREATE DATABASE IF NOT EXISTS student_timetable`,
2. creates the three InnoDB tables, and
3. seeds 3 students, 4 units and 5 timetable entries so every screen has data.

Seeding is skipped if the `student` table already has rows, so your data is
never overwritten.

### Running from an IDE

Open the folder in VS Code, PyCharm or IDLE and run `app.py`. Make sure the
**working directory is the project folder** so `config.py` and `db.py` are found.

---

## 7. Files

```
student_timetable/
├── app.py                      GUI layer — tabs, forms, validation
├── db.py                       data layer — schema + CRUD functions
├── config.py                   MySQL host, port, user, password, database
├── schema.sql                  the same schema as a standalone SQL script
├── generate_documentation.py   rebuilds the PDF documentation
├── Project_Documentation.pdf   title page, description, ERD, schema
└── README.md                   this file
```

---

## 8. How to use it

The window has one tab per entity. All three tabs work the same way:

| Action | How |
|---|---|
| **Create** | Fill the form at the top, press **Add (Create)** |
| **Read** | The grid lists every record and refreshes after each change |
| **Search** | Type in the **Search** box — the list filters as you type |
| **Update** | Click a row (it loads into the form), edit it, press **Update** |
| **Delete** | Click a row, press **Delete**, confirm the dialog |
| **Reset form** | Press **Clear Form** to go back to "new record" mode |

The status line under the grid confirms what happened, and the window header
shows which MySQL server and driver you are connected to.

### Timetable tab (the link entity)

- **Student** and **Unit** are read-only dropdowns filled from the database, so
  you can never reference a record that does not exist.
- Add students and units **first**, then schedule them here.
- The dropdowns refresh automatically when you add, edit or delete a student or
  a unit.
- Times use the 24-hour **`HH:MM`** format, e.g. `09:30`, `14:00`. They are
  stored in a real MySQL `TIME` column.

---

## 9. Validation and integrity

| Rule | Enforced by | Message you get |
|---|---|---|
| Required fields empty | Application | Names the exact missing field |
| Invalid email format | Application | Asks for something like `name@example.edu` |
| Duplicate email | MySQL `UNIQUE` (1062) | "Another student already uses that email address." |
| Duplicate unit code | MySQL `UNIQUE` (1062) | "A unit with that code already exists." |
| Credit points not 1–60 | Application + `CHECK` | "Credit Points must be a whole number." |
| Time not in `HH:MM` | Application | Shows `09:30` as an example |
| End time before start | Application + `CHECK` | "End Time must be later than Start Time." |
| Invalid weekday | MySQL `ENUM` | Impossible — the dropdown is read-only |
| Same booking twice | `UNIQUE uq_booking` | Blocked with an explanation |
| Student double-booked | Application clash query | Names the clashing unit, day and time range |
| Missing student/unit | InnoDB `FOREIGN KEY` (1452) | Prevented at source by the dropdowns |

Deleting a student or unit **cascades** to their timetable entries via
`ON DELETE CASCADE`. The confirmation dialog tells you how many bookings will
go with it before you commit.

---

## 10. Troubleshooting

| Error | Meaning and fix |
|---|---|
| `2003: Can't connect to MySQL server` | MySQL is not running. Start it in XAMPP, or `net start MySQL80` (Windows) / `sudo systemctl start mysql` (Linux) / `brew services start mysql` (macOS) |
| `1045: Access denied for user` | Wrong username or password — correct them in `config.py` |
| `1049: Unknown database` | The user lacks `CREATE` rights. Run the `GRANT CREATE ON *.*` line from section 3, or create the database manually |
| `Authentication plugin 'caching_sha2_password'...` | MySQL 8 default auth. Run the `ALTER USER ... mysql_native_password` statement in section 3 |
| `ModuleNotFoundError: No module named 'mysql'` | `pip install mysql-connector-python` |
| `ModuleNotFoundError: No module named 'tkinter'` | Linux only: `sudo apt install python3-tk` |
| `1698: Access denied for user 'root'` | Common on MariaDB/Linux, where root uses socket auth. Use the dedicated `timetable_user` from section 3 instead of root |
| Timetable dropdowns are empty | Add at least one student and one unit first |
| Want a clean slate | `DROP DATABASE student_timetable;` then relaunch the app |
| `python` not recognised (Windows) | Use `py app.py`, or reinstall Python with "Add to PATH" ticked |

---

## 11. Database schema summary

```sql
student   (student_id PK, first_name, last_name, email UNIQUE, program, enrol_year)
unit      (unit_id PK, unit_code UNIQUE, unit_name, credit_points, lecturer)
timetable (timetable_id PK, student_id FK, unit_id FK, day_of_week ENUM,
           start_time TIME, end_time TIME, room, semester,
           UNIQUE uq_booking (student_id, unit_id, day_of_week, start_time, semester))
```

All tables use **InnoDB**, so foreign keys are genuinely enforced (MyISAM would
parse and silently ignore them). Both foreign keys use
`ON DELETE CASCADE ON UPDATE CASCADE`.

---

## 12. Documentation PDF

`Project_Documentation.pdf` contains the project title, description, the ERD and
the MySQL database schema.

**To add your name and student ID**, either write them on the printed page, or
edit the constants near the top of `generate_documentation.py`:

```python
STUDENT_NAME = "Your Name Here"
STUDENT_ID   = "Your Student ID"
COURSE_NAME  = "Your Course / Unit Code"
```

Then rebuild it:

```bash
pip install reportlab
python generate_documentation.py
```
