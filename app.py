"""
app.py -- Student Timetable Management System (Python GUI, Tkinter + MySQL)

Run with:   python app.py

Three tabs, one per entity, each with full Create / Read / Update / Delete:
    * Students
    * Units
    * Timetable   <-- the link entity joining Student and Unit

All database access goes through db.py. Connection settings live in config.py.
"""

import re
import tkinter as tk
from tkinter import ttk, messagebox

import config
import db

APP_TITLE = "Student Timetable Management System"
PAD = 8
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


# ---------------------------------------------------------------------------
# Small validation helpers
# ---------------------------------------------------------------------------
def require(value, field):
    if not str(value).strip():
        raise ValueError(f"'{field}' must be provided.")
    return str(value).strip()


def require_email(value):
    value = require(value, "Email")
    if not EMAIL_RE.match(value):
        raise ValueError("Please enter a valid email address, e.g. name@example.edu")
    return value


def require_time(value, field):
    value = require(value, field)
    if not TIME_RE.match(value):
        raise ValueError(f"'{field}' must be in 24-hour HH:MM format, e.g. 09:30")
    return value


def optional_int(value, field, low=None, high=None):
    value = str(value).strip()
    if not value:
        return None
    if not value.isdigit():
        raise ValueError(f"'{field}' must be a whole number.")
    number = int(value)
    if low is not None and number < low:
        raise ValueError(f"'{field}' must be {low} or greater.")
    if high is not None and number > high:
        raise ValueError(f"'{field}' must be {high} or less.")
    return number


def require_int(value, field, low=None, high=None):
    number = optional_int(value, field, low, high)
    if number is None:
        raise ValueError(f"'{field}' cannot be empty.")
    return number


# ---------------------------------------------------------------------------
# Base tab: shared layout (form area + toolbar + table + status line)
# ---------------------------------------------------------------------------
class BaseTab(ttk.Frame):
    columns = ()          # (key, heading, width) tuples -- set by subclasses
    id_field = "id"

    def __init__(self, master, app):
        super().__init__(master, padding=PAD)
        self.app = app
        self.selected_id = None
        self.fields = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)

        self.form = ttk.LabelFrame(self, text="Details", padding=PAD)
        self.form.grid(row=0, column=0, sticky="ew")

        self.build_form()
        self.build_toolbar()
        self.build_search()
        self.build_table()

        self.status = ttk.Label(self, text="Ready", foreground="#555")
        self.status.grid(row=4, column=0, sticky="w", pady=(PAD, 0))

        self.refresh()

    # -- widgets ------------------------------------------------------------
    def add_entry(self, key, label, row, col, width=26):
        ttk.Label(self.form, text=label).grid(
            row=row, column=col * 2, sticky="w", padx=(0, 6), pady=4
        )
        var = tk.StringVar()
        entry = ttk.Entry(self.form, textvariable=var, width=width)
        entry.grid(row=row, column=col * 2 + 1, sticky="ew", padx=(0, 18), pady=4)
        self.form.columnconfigure(col * 2 + 1, weight=1)
        self.fields[key] = var
        return entry

    def add_combo(self, key, label, values, row, col, width=24):
        ttk.Label(self.form, text=label).grid(
            row=row, column=col * 2, sticky="w", padx=(0, 6), pady=4
        )
        var = tk.StringVar()
        combo = ttk.Combobox(
            self.form, textvariable=var, values=values, width=width, state="readonly"
        )
        combo.grid(row=row, column=col * 2 + 1, sticky="ew", padx=(0, 18), pady=4)
        self.form.columnconfigure(col * 2 + 1, weight=1)
        self.fields[key] = var
        return combo

    def build_toolbar(self):
        bar = ttk.Frame(self)
        bar.grid(row=1, column=0, sticky="ew", pady=(PAD, 0))
        ttk.Button(bar, text="Add (Create)", command=self.safe(self.on_create)).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(bar, text="Update", command=self.safe(self.on_update)).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(bar, text="Delete", command=self.safe(self.on_delete)).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(bar, text="Clear Form", command=self.clear_form).pack(side="left")

    def build_search(self):
        bar = ttk.Frame(self)
        bar.grid(row=2, column=0, sticky="ew", pady=(PAD, 4))
        ttk.Label(bar, text="Search:").pack(side="left", padx=(0, 6))
        self.search_var = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.search_var, width=32)
        entry.pack(side="left")
        entry.bind("<KeyRelease>",
                   self.safe(lambda: self.refresh(keep_form=True)))
        ttk.Button(
            bar,
            text="Reset",
            command=self.safe(
                lambda: (self.search_var.set(""), self.refresh(keep_form=True))
            ),
        ).pack(side="left", padx=6)

    def build_table(self):
        wrap = ttk.Frame(self)
        wrap.grid(row=3, column=0, sticky="nsew")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        keys = [c[0] for c in self.columns]
        self.tree = ttk.Treeview(wrap, columns=keys, show="headings", selectmode="browse")
        for key, heading, width in self.columns:
            self.tree.heading(key, text=heading)
            self.tree.column(key, width=width, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")

        yscroll = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        yscroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=yscroll.set)
        self.tree.bind("<<TreeviewSelect>>", self.safe(self.on_select))

    # -- helpers ------------------------------------------------------------
    def safe(self, func):
        """
        Wrap a callback so that a database problem (server stopped, connection
        dropped, unexpected constraint) becomes a readable dialog instead of a
        traceback. Errors the handlers deal with themselves, such as duplicate
        keys, never reach this point.
        """
        def run(*_args):
            try:
                func()
            except db.DatabaseError as exc:
                messagebox.showerror("Database error", db.describe_error(exc))
                self.set_status("Database error -- see the dialog.", ok=False)
        return run

    def set_status(self, text, ok=True):
        self.status.configure(text=text, foreground="#1b7f3b" if ok else "#b00020")

    def clear_form(self):
        for var in self.fields.values():
            var.set("")
        self.selected_id = None
        self.tree.selection_remove(self.tree.selection())
        self.set_defaults()
        self.set_status("Form cleared. Ready to add a new record.")

    def set_defaults(self):
        pass

    def refresh(self, keep_form=False):
        self.tree.delete(*self.tree.get_children())
        for row in self.fetch_rows(self.search_var.get().strip()):
            values = [row[key] if row[key] is not None else "" for key, _, _ in self.columns]
            self.tree.insert("", "end", iid=str(row[self.id_field]), values=values)
        if not keep_form:
            self.clear_form()

    def on_select(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            return
        self.selected_id = int(selection[0])
        self.load_record(self.selected_id)
        self.set_status(f"Loaded record #{self.selected_id}. Edit fields, then Update.")

    def require_selection(self):
        if self.selected_id is None:
            messagebox.showinfo(
                "No row selected", "Please click a row in the table first."
            )
            return False
        return True

    # -- to be implemented by subclasses -----------------------------------
    def build_form(self):
        raise NotImplementedError

    def fetch_rows(self, search):
        raise NotImplementedError

    def load_record(self, record_id):
        raise NotImplementedError

    def on_create(self):
        raise NotImplementedError

    def on_update(self):
        raise NotImplementedError

    def on_delete(self):
        raise NotImplementedError


# ---------------------------------------------------------------------------
# STUDENT tab
# ---------------------------------------------------------------------------
class StudentTab(BaseTab):
    id_field = "student_id"
    columns = (
        ("student_id", "ID", 50),
        ("first_name", "First Name", 130),
        ("last_name", "Last Name", 130),
        ("email", "Email", 230),
        ("program", "Program", 200),
        ("enrol_year", "Enrol Year", 90),
    )

    def build_form(self):
        self.add_entry("first_name", "First Name *", 0, 0)
        self.add_entry("last_name", "Last Name *", 0, 1)
        self.add_entry("email", "Email *", 1, 0)
        self.add_entry("program", "Program", 1, 1)
        self.add_entry("enrol_year", "Enrolment Year", 2, 0)

    def fetch_rows(self, search):
        return db.read_students(search)

    def load_record(self, record_id):
        row = db.read_student(record_id)
        if not row:
            return
        for key in ("first_name", "last_name", "email", "program", "enrol_year"):
            self.fields[key].set("" if row[key] is None else row[key])

    def collect(self):
        return (
            require(self.fields["first_name"].get(), "First Name"),
            require(self.fields["last_name"].get(), "Last Name"),
            require_email(self.fields["email"].get()),
            require(self.fields["program"].get(), "Program"),
            optional_int(self.fields["enrol_year"].get(), "Enrolment Year", 1950, 2100),
        )

    def on_create(self):
        try:
            new_id = db.create_student(*self.collect())
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc))
        except db.IntegrityError:
            messagebox.showerror(
                "Duplicate email", "Another student already uses that email address."
            )
        else:
            self.refresh()
            self.app.notify_reference_data_changed()
            self.set_status(f"Student #{new_id} added successfully.")

    def on_update(self):
        if not self.require_selection():
            return
        try:
            db.update_student(self.selected_id, *self.collect())
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc))
        except db.IntegrityError:
            messagebox.showerror(
                "Duplicate email", "Another student already uses that email address."
            )
        else:
            updated = self.selected_id
            self.refresh()
            self.app.notify_reference_data_changed()
            self.set_status(f"Student #{updated} updated successfully.")

    def on_delete(self):
        if not self.require_selection():
            return
        bookings = db.count_student_bookings(self.selected_id)
        extra = (
            f"\n\nThis will also remove {bookings} timetable booking(s) for this student."
            if bookings
            else ""
        )
        if not messagebox.askyesno(
            "Confirm delete", f"Delete student #{self.selected_id}?{extra}"
        ):
            return
        removed = self.selected_id
        db.delete_student(removed)
        self.refresh()
        self.app.notify_reference_data_changed()
        self.set_status(f"Student #{removed} deleted.")


# ---------------------------------------------------------------------------
# UNIT tab
# ---------------------------------------------------------------------------
class UnitTab(BaseTab):
    id_field = "unit_id"
    columns = (
        ("unit_id", "ID", 50),
        ("unit_code", "Unit Code", 110),
        ("unit_name", "Unit Name", 260),
        ("credit_points", "Credits", 80),
        ("lecturer", "Lecturer", 180),
    )

    def build_form(self):
        self.add_entry("unit_code", "Unit Code *", 0, 0)
        self.add_entry("unit_name", "Unit Name *", 0, 1)
        self.add_entry("credit_points", "Credit Points *", 1, 0)
        self.add_entry("lecturer", "Lecturer", 1, 1)

    def set_defaults(self):
        pass

    def fetch_rows(self, search):
        return db.read_units(search)

    def load_record(self, record_id):
        row = db.read_unit(record_id)
        if not row:
            return
        for key in ("unit_code", "unit_name", "credit_points", "lecturer"):
            self.fields[key].set("" if row[key] is None else row[key])

    def collect(self):
        return (
            require(self.fields["unit_code"].get(), "Unit Code").upper(),
            require(self.fields["unit_name"].get(), "Unit Name"),
            require_int(self.fields["credit_points"].get(), "Credit Points", 1, 60),
            self.fields["lecturer"].get().strip() or None,
        )

    def on_create(self):
        try:
            new_id = db.create_unit(*self.collect())
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc))
        except db.IntegrityError:
            messagebox.showerror(
                "Duplicate unit code", "A unit with that code already exists."
            )
        else:
            self.refresh()
            self.app.notify_reference_data_changed()
            self.set_status(f"Unit #{new_id} added successfully.")

    def on_update(self):
        if not self.require_selection():
            return
        try:
            db.update_unit(self.selected_id, *self.collect())
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc))
        except db.IntegrityError:
            messagebox.showerror(
                "Duplicate unit code", "A unit with that code already exists."
            )
        else:
            updated = self.selected_id
            self.refresh()
            self.app.notify_reference_data_changed()
            self.set_status(f"Unit #{updated} updated successfully.")

    def on_delete(self):
        if not self.require_selection():
            return
        bookings = db.count_unit_bookings(self.selected_id)
        extra = (
            f"\n\nThis will also remove {bookings} timetable booking(s) that use this unit."
            if bookings
            else ""
        )
        if not messagebox.askyesno(
            "Confirm delete", f"Delete unit #{self.selected_id}?{extra}"
        ):
            return
        removed = self.selected_id
        db.delete_unit(removed)
        self.refresh()
        self.app.notify_reference_data_changed()
        self.set_status(f"Unit #{removed} deleted.")


# ---------------------------------------------------------------------------
# TIMETABLE tab  (the LINK ENTITY)
# ---------------------------------------------------------------------------
class TimetableTab(BaseTab):
    id_field = "timetable_id"
    columns = (
        ("timetable_id", "ID", 50),
        ("student_name", "Student", 150),
        ("unit_code", "Unit", 90),
        ("unit_name", "Unit Name", 200),
        ("day_of_week", "Day", 100),
        ("start_time", "Start", 65),
        ("end_time", "End", 65),
        ("room", "Room", 90),
        ("semester", "Semester", 90),
    )

    def build_form(self):
        self.student_combo = self.add_combo("student", "Student *", [], 0, 0, width=28)
        self.unit_combo = self.add_combo("unit", "Unit *", [], 0, 1, width=28)
        self.add_combo("day_of_week", "Day *", db.DAYS, 1, 0, width=18)
        self.add_entry("semester", "Semester *", 1, 1)
        self.add_entry("start_time", "Start Time * (HH:MM)", 2, 0)
        self.add_entry("end_time", "End Time * (HH:MM)", 2, 1)
        self.add_entry("room", "Room", 3, 0)

        self.student_map = {}   # "label" -> student_id
        self.unit_map = {}      # "label" -> unit_id
        self.reload_dropdowns()

    def reload_dropdowns(self):
        students = db.dropdown_students()
        units = db.dropdown_units()
        self.student_map = {f"{r['name']} (#{r['student_id']})": r["student_id"] for r in students}
        self.unit_map = {f"{r['unit_code']} - {r['unit_name']}": r["unit_id"] for r in units}
        self.student_combo.configure(values=list(self.student_map))
        self.unit_combo.configure(values=list(self.unit_map))

    def set_defaults(self):
        self.fields["day_of_week"].set("")
        self.fields["semester"].set("")

    def fetch_rows(self, search):
        return db.read_timetables(search)

    def load_record(self, record_id):
        row = db.read_timetable(record_id)
        if not row:
            return
        for label, sid in self.student_map.items():
            if sid == row["student_id"]:
                self.fields["student"].set(label)
                break
        for label, uid in self.unit_map.items():
            if uid == row["unit_id"]:
                self.fields["unit"].set(label)
                break
        for key in ("day_of_week", "start_time", "end_time", "room", "semester"):
            self.fields[key].set("" if row[key] is None else row[key])

    def collect(self):
        student_label = require(self.fields["student"].get(), "Student")
        unit_label = require(self.fields["unit"].get(), "Unit")
        if student_label not in self.student_map:
            raise ValueError("Please pick a student from the dropdown list.")
        if unit_label not in self.unit_map:
            raise ValueError("Please pick a unit from the dropdown list.")

        start = require_time(self.fields["start_time"].get(), "Start Time")
        end = require_time(self.fields["end_time"].get(), "End Time")
        if start >= end:
            raise ValueError("End Time must be later than Start Time.")

        return (
            self.student_map[student_label],
            self.unit_map[unit_label],
            require(self.fields["day_of_week"].get(), "Day"),
            start,
            end,
            self.fields["room"].get().strip() or None,
            require(self.fields["semester"].get(), "Semester"),
        )

    def check_clash(self, data, ignore_id=None):
        student_id, _unit, day, start, end, _room, semester = data
        clash = db.find_clash(student_id, day, start, end, semester, ignore_id)
        if clash:
            messagebox.showerror(
                "Timetable clash",
                f"{clash['student_name']} is already booked for "
                f"{clash['unit_code']} on {clash['day_of_week']} "
                f"{clash['start_time']}-{clash['end_time']} ({clash['semester']}).\n\n"
                "Please choose a different time slot.",
            )
            return True
        return False

    def on_create(self):
        try:
            data = self.collect()
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc))
            return
        if self.check_clash(data):
            return
        try:
            new_id = db.create_timetable(*data)
        except db.IntegrityError:
            messagebox.showerror(
                "Duplicate booking",
                "That exact student/unit/day/time booking already exists.",
            )
        else:
            self.refresh()
            self.set_status(f"Timetable entry #{new_id} added successfully.")

    def on_update(self):
        if not self.require_selection():
            return
        try:
            data = self.collect()
        except ValueError as exc:
            messagebox.showerror("Invalid input", str(exc))
            return
        if self.check_clash(data, ignore_id=self.selected_id):
            return
        try:
            db.update_timetable(self.selected_id, *data)
        except db.IntegrityError:
            messagebox.showerror(
                "Duplicate booking",
                "That exact student/unit/day/time booking already exists.",
            )
        else:
            updated = self.selected_id
            self.refresh()
            self.set_status(f"Timetable entry #{updated} updated successfully.")

    def on_delete(self):
        if not self.require_selection():
            return
        if not messagebox.askyesno(
            "Confirm delete", f"Delete timetable entry #{self.selected_id}?"
        ):
            return
        removed = self.selected_id
        db.delete_timetable(removed)
        self.refresh()
        self.set_status(f"Timetable entry #{removed} deleted.")


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1040x680")
        self.minsize(900, 600)

        try:
            ttk.Style().theme_use("clam")
        except tk.TclError:
            pass

        header = ttk.Frame(self, padding=(PAD * 2, PAD, PAD * 2, 0))
        header.pack(fill="x")
        ttk.Label(header, text=APP_TITLE, font=("Segoe UI", 15, "bold")).pack(anchor="w")
        cfg = config.DB_CONFIG
        ttk.Label(
            header,
            text="Student  --  Timetable (link entity)  --  Unit    |    "
                 f"MySQL: {cfg['user']}@{cfg['host']}:{cfg['port']}/"
                 f"{cfg['database']}  ({db.DRIVER_NAME})",
            foreground="#555",
        ).pack(anchor="w")

        notebook = ttk.Notebook(self, padding=PAD)
        notebook.pack(fill="both", expand=True)

        self.student_tab = StudentTab(notebook, self)
        self.unit_tab = UnitTab(notebook, self)
        self.timetable_tab = TimetableTab(notebook, self)

        notebook.add(self.student_tab, text="  Students  ")
        notebook.add(self.unit_tab, text="  Units  ")
        notebook.add(self.timetable_tab, text="  Timetable (Link)  ")

    def notify_reference_data_changed(self):
        """Called after a student/unit change so the link tab stays in sync."""
        self.timetable_tab.reload_dropdowns()
        self.timetable_tab.refresh(keep_form=True)


def _fatal(title, message):
    """Show an error dialog without a main window, then give up."""
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(title, message)
    root.destroy()
    print(f"{title}\n\n{message}")


def main():
    # Verify the server is reachable BEFORE building any widgets, so that a
    # wrong password or a stopped MySQL service produces a readable dialog
    # instead of a traceback.
    ok, info = db.test_connection()
    if not ok:
        _fatal("Cannot connect to MySQL", info)
        return
    print(f"Connected to MySQL {info} using {db.DRIVER_NAME}")

    try:
        db.init_db()
        db.seed_sample_data()
    except db.DatabaseError as exc:
        _fatal("Database setup failed", db.describe_error(exc))
        return

    App().mainloop()


if __name__ == "__main__":
    main()
