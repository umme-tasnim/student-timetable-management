"""
config.py -- MySQL connection settings.

EDIT THE VALUES BELOW to match your own MySQL server, or leave them alone and
set environment variables instead (handy if you do not want to save a password
in a file).

Typical setups
--------------
XAMPP / MAMP / WAMP default : user "root", password ""      (empty)
MySQL installed manually    : user "root", password <what you chose at install>
Recommended for this project: the dedicated user created in README section 3
                              -> user "timetable_user", password "timetable_pass"

The database itself does NOT need to exist beforehand -- the application runs
CREATE DATABASE IF NOT EXISTS on startup.
"""

import os

DB_CONFIG = {
    "host": os.environ.get("MYSQL_HOST", "localhost"),
    "port": int(os.environ.get("MYSQL_PORT", "3306")),
    "user": os.environ.get("MYSQL_USER", "root"),
    "password": os.environ.get("MYSQL_PASSWORD", ""),
    "database": os.environ.get("MYSQL_DATABASE", "student_timetable"),
}

# Character set used when the database is created.
CHARSET = "utf8mb4"
COLLATION = "utf8mb4_unicode_ci"
