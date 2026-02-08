import io
import sqlite3
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, make_response, redirect, render_template, request, session, url_for
from fpdf import FPDF

from database import (
    add_developer,
    add_task,
    delete_developer,
    get_all_developers,
    get_developer,
    get_pending_tasks,
    get_report_data,
    get_tasks_by_developer,
    init_db,
    validate_task,
)

app = Flask(__name__)
app.secret_key = "change-this-secret-key"

ADMIN_PASSWORD = "admin"


@app.before_request
def ensure_db():
    init_db()


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated


@app.route("/")
def index():
    developers = get_all_developers()
    return render_template("index.html", developers=developers)


@app.route("/developer/<int:developer_id>")
def developer_page(developer_id):
    developer = get_developer(developer_id)
    if not developer:
        return "Developer not found", 404
    tasks = get_tasks_by_developer(developer_id)
    return render_template("developer.html", developer=developer, tasks=tasks)


@app.route("/developer/<int:developer_id>/task", methods=["POST"])
def log_task(developer_id):
    developer = get_developer(developer_id)
    if not developer:
        return "Developer not found", 404
    start_time = request.form["start_time"]
    end_time = request.form["end_time"]
    details = request.form["details"]
    if start_time and end_time and details:
        add_task(developer_id, start_time, end_time, details)
    return redirect(url_for("developer_page", developer_id=developer_id))


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        if request.form["password"] == ADMIN_PASSWORD:
            session["is_admin"] = True
            return redirect(url_for("admin_panel"))
        error = "Invalid password"
    return render_template("admin_login.html", error=error)


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("index"))


@app.route("/admin")
@admin_required
def admin_panel():
    developers = get_all_developers()
    pending_tasks = get_pending_tasks()
    return render_template("admin.html", developers=developers, pending_tasks=pending_tasks)


@app.route("/admin/developers/add", methods=["POST"])
@admin_required
def admin_add_developer():
    name = request.form["name"].strip()
    if name:
        try:
            add_developer(name)
        except sqlite3.IntegrityError:
            pass  # duplicate name, silently ignore
    return redirect(url_for("admin_panel"))


@app.route("/admin/developers/<int:developer_id>/delete", methods=["POST"])
@admin_required
def admin_delete_developer(developer_id):
    delete_developer(developer_id)
    return redirect(url_for("admin_panel"))


@app.route("/admin/tasks/<int:task_id>/validate", methods=["POST"])
@admin_required
def admin_validate_task(task_id):
    validated_by = request.form["validated_by"].strip()
    if validated_by:
        validate_task(task_id, validated_by)
    return redirect(url_for("admin_panel"))


@app.route("/admin/report", methods=["POST"])
@admin_required
def admin_report():
    start_date = request.form["start_date"]
    end_date = request.form["end_date"]

    # end_date is inclusive, so add one day for the query
    end_date_exclusive = (datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    report = get_report_data(start_date, end_date_exclusive)

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    # Title
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Developer Output Report", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, f"Period: {start_date}  to  {end_date}", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(6)

    for entry in report:
        dev_name = entry["developer"]["name"]
        tasks = entry["tasks"]

        # Developer header
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_fill_color(44, 62, 80)
        pdf.set_text_color(255, 255, 255)
        pdf.cell(0, 9, f"  {dev_name}", new_x="LMARGIN", new_y="NEXT", fill=True)
        pdf.set_text_color(0, 0, 0)

        if not tasks:
            pdf.set_font("Helvetica", "I", 10)
            pdf.cell(0, 7, "  No tasks in this period.", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)
            continue

        # Table header
        col_widths = [35, 35, 22, 60, 38]
        headers = ["Start", "End", "Hours", "Details", "Validated"]
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(230, 230, 230)
        for i, h in enumerate(headers):
            pdf.cell(col_widths[i], 7, h, border=1, fill=True)
        pdf.ln()

        # Task rows
        pdf.set_font("Helvetica", "", 8)
        total_minutes = 0

        for task in tasks:
            try:
                fmt = "%Y-%m-%dT%H:%M"
                t_start = datetime.strptime(task["start_time"], fmt)
                t_end = datetime.strptime(task["end_time"], fmt)
                diff = t_end - t_start
                minutes = max(diff.total_seconds() / 60, 0)
                total_minutes += minutes
                hours = minutes / 60
                hours_str = f"{hours:.1f}h"
            except (ValueError, TypeError):
                hours_str = "N/A"

            start_display = task["start_time"].replace("T", " ")
            end_display = task["end_time"].replace("T", " ")

            if task["validated"]:
                val_str = f"Yes - {task['validated_by']}"
            else:
                val_str = "Pending"

            # Truncate details to fit cell
            details = task["details"]
            if len(details) > 45:
                details = details[:42] + "..."

            pdf.cell(col_widths[0], 6, start_display, border=1)
            pdf.cell(col_widths[1], 6, end_display, border=1)
            pdf.cell(col_widths[2], 6, hours_str, border=1, align="C")
            pdf.cell(col_widths[3], 6, details, border=1)
            pdf.cell(col_widths[4], 6, val_str, border=1)
            pdf.ln()

        # Total row
        total_hours = total_minutes / 60
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(col_widths[0] + col_widths[1], 7, "Total:", border=1, align="R")
        pdf.cell(col_widths[2], 7, f"{total_hours:.1f}h", border=1, align="C")
        pdf.cell(col_widths[3] + col_widths[4], 7, "", border=1)
        pdf.ln(10)

    # Build response
    pdf_bytes = bytes(pdf.output())
    response = make_response(pdf_bytes)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"attachment; filename=report_{start_date}_to_{end_date}.pdf"
    return response


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
