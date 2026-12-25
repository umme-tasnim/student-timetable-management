-- ==========================================================================
-- Student Timetable Management System -- MySQL schema
--
-- The application creates all of this automatically on first run, so this
-- script is only needed if you prefer to build the database by hand in
-- MySQL Workbench, phpMyAdmin, or the mysql command-line client.
--
--   mysql -u root -p < schema.sql
-- ==========================================================================

CREATE DATABASE IF NOT EXISTS student_timetable
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE student_timetable;

-- --------------------------------------------------------------- STUDENT
-- Strong entity: a person enrolled at the institution.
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------------ UNIT
-- Strong entity: a subject that can be taught.
CREATE TABLE IF NOT EXISTS unit (
    unit_id       INT              NOT NULL AUTO_INCREMENT,
    unit_code     VARCHAR(12)      NOT NULL,
    unit_name     VARCHAR(120)     NOT NULL,
    credit_points TINYINT UNSIGNED NOT NULL DEFAULT 6,
    lecturer      VARCHAR(100)         NULL,
    PRIMARY KEY (unit_id),
    CONSTRAINT uq_unit_code UNIQUE (unit_code),
    CONSTRAINT chk_credit_points CHECK (credit_points BETWEEN 1 AND 60)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------- TIMETABLE (LINK ENTITY)
-- Resolves the many-to-many relationship between student and unit, and
-- carries its own attributes (day, times, room, semester).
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
    -- the same student cannot be booked into the same unit twice in one slot
    CONSTRAINT uq_booking UNIQUE (student_id, unit_id, day_of_week,
                                  start_time, semester),
    CONSTRAINT fk_tt_student FOREIGN KEY (student_id)
        REFERENCES student (student_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_tt_unit FOREIGN KEY (unit_id)
        REFERENCES unit (unit_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT chk_times CHECK (end_time > start_time),
    -- student_id is already the leading column of uq_booking, so only unit_id
    -- needs an explicit index for its foreign key and joins
    INDEX idx_tt_unit (unit_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ==========================================================================
-- Optional sample data (the application inserts this automatically if the
-- student table is empty)
-- ==========================================================================
INSERT INTO student (first_name, last_name, email, program, enrol_year) VALUES
    ('Ayesha', 'Rahman', 'ayesha.rahman@example.edu', 'BSc Computer Science',    2024),
    ('Tanvir', 'Ahmed',  'tanvir.ahmed@example.edu',  'BSc Software Engineering', 2023),
    ('Nusrat', 'Jahan',  'nusrat.jahan@example.edu',  'BSc Data Science',         2025);

INSERT INTO unit (unit_code, unit_name, credit_points, lecturer) VALUES
    ('CSE1101', 'Introduction to Programming', 6, 'Dr. Karim'),
    ('CSE2203', 'Database Systems',            6, 'Dr. Sultana'),
    ('CSE3301', 'Software Engineering',        6, 'Prof. Hasan'),
    ('MAT1102', 'Discrete Mathematics',        4, 'Dr. Roy');

INSERT INTO timetable (student_id, unit_id, day_of_week, start_time, end_time,
                       room, semester)
SELECT s.student_id, u.unit_id, d.day_of_week, d.start_time, d.end_time,
       d.room, d.semester
FROM (
    SELECT 'ayesha.rahman@example.edu' AS email, 'CSE1101' AS unit_code,
           'Monday'    AS day_of_week, '09:00:00' AS start_time,
           '11:00:00'  AS end_time,    'Lab-201'  AS room,
           '2026-S2'   AS semester
    UNION ALL SELECT 'ayesha.rahman@example.edu', 'CSE2203', 'Tuesday',
           '13:00:00', '15:00:00', 'Room-104', '2026-S2'
    UNION ALL SELECT 'tanvir.ahmed@example.edu',  'CSE2203', 'Tuesday',
           '13:00:00', '15:00:00', 'Room-104', '2026-S2'
    UNION ALL SELECT 'tanvir.ahmed@example.edu',  'CSE3301', 'Thursday',
           '10:00:00', '12:00:00', 'Room-310', '2026-S2'
    UNION ALL SELECT 'nusrat.jahan@example.edu',  'MAT1102', 'Wednesday',
           '08:00:00', '10:00:00', 'Room-115', '2026-S2'
) AS d
JOIN student s ON s.email     = d.email
JOIN unit    u ON u.unit_code = d.unit_code;

-- ==========================================================================
-- Useful queries
-- ==========================================================================

-- The derived M:N relationship: which student attends which unit, and when.
SELECT CONCAT(s.first_name, ' ', s.last_name) AS student_name,
       u.unit_code, u.unit_name,
       t.day_of_week, t.start_time, t.end_time, t.room, t.semester
FROM       timetable t
INNER JOIN student   s ON s.student_id = t.student_id
INNER JOIN unit      u ON u.unit_id    = t.unit_id
ORDER BY   t.timetable_id;

-- Total credit points each student is enrolled in this semester.
SELECT CONCAT(s.first_name, ' ', s.last_name) AS student_name,
       COUNT(*)                AS units_taken,
       SUM(u.credit_points)    AS total_credits
FROM       student   s
INNER JOIN timetable t ON t.student_id = s.student_id
INNER JOIN unit      u ON u.unit_id    = t.unit_id
WHERE      t.semester = '2026-S2'
GROUP BY   s.student_id
ORDER BY   total_credits DESC;

-- Students with no scheduled classes (LEFT JOIN shows optional participation).
SELECT CONCAT(s.first_name, ' ', s.last_name) AS student_name
FROM      student   s
LEFT JOIN timetable t ON t.student_id = s.student_id
WHERE     t.timetable_id IS NULL;
