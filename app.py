import os
from functools import wraps
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database import (
    cancel_booking, create_booking, create_location, create_user, get_booking,
    get_dashboard_stats, get_location, get_locations, get_user_by_email,
    get_user_by_id, get_user_bookings, get_all_bookings, init_db
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-production")
init_db()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in as an administrator.", "warning")
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("Administrator access is required.", "danger")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_user():
    user = get_user_by_id(session["user_id"]) if session.get("user_id") else None
    return {"current_user": user}


@app.route("/")
def home():
    return render_template("home.html", locations=get_locations())


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Enter your name, a valid email and a password of at least 6 characters.", "danger")
            return render_template("auth.html", mode="register")
        if get_user_by_email(email):
            flash("An account with this email already exists.", "warning")
            return render_template("auth.html", mode="register")
        create_user(name, email, generate_password_hash(password))
        flash("Account created. Please log in.", "success")
        return redirect(url_for("login"))
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_user_by_email(email)
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Incorrect email or password.", "danger")
            return render_template("auth.html", mode="login")
        session.clear()
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        flash(f"Welcome back, {user['name']}!", "success")
        return redirect(url_for("admin") if user["role"] == "admin" else url_for("dashboard"))
    return render_template("auth.html", mode="login")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard():
    if session.get("role") == "admin":
        return redirect(url_for("admin"))
    bookings = get_user_bookings(session["user_id"])
    return render_template("dashboard.html", bookings=bookings, locations=get_locations())


@app.route("/find-parking")
@login_required
def find_parking():
    return render_template("find_parking.html", locations=get_locations())


@app.route("/location/<int:location_id>")
@login_required
def location_detail(location_id):
    location = get_location(location_id)
    if not location:
        flash("Parking location not found.", "danger")
        return redirect(url_for("find_parking"))
    return render_template("location.html", location=location)


@app.route("/book/<int:slot_id>", methods=["POST"])
@login_required
def book_slot(slot_id):
    if session.get("role") == "admin":
        flash("Admin accounts cannot make customer bookings.", "warning")
        return redirect(url_for("admin"))
    try:
        hours = int(request.form.get("hours", "1"))
        if hours < 1 or hours > 24:
            raise ValueError
        booking_id = create_booking(session["user_id"], slot_id, hours)
        if not booking_id:
            flash("That slot is no longer available. Please choose another.", "warning")
        else:
            flash(f"Slot booked successfully. Booking #{booking_id}.", "success")
    except ValueError:
        flash("Choose a duration between 1 and 24 hours.", "danger")
    return redirect(request.referrer or url_for("find_parking"))


@app.route("/bookings")
@login_required
def bookings():
    return render_template("bookings.html", bookings=get_user_bookings(session["user_id"]))


@app.route("/cancel/<int:booking_id>", methods=["POST"])
@login_required
def cancel(booking_id):
    success = cancel_booking(booking_id, session["user_id"])
    flash("Booking cancelled." if success else "This booking could not be cancelled.", "success" if success else "warning")
    return redirect(url_for("bookings"))


@app.route("/admin")
@admin_required
def admin():
    return render_template("admin.html", stats=get_dashboard_stats(), bookings=get_all_bookings(), locations=get_locations())


@app.route("/admin/location", methods=["POST"])
@admin_required
def add_location():
    name = request.form.get("name", "").strip()
    address = request.form.get("address", "").strip()
    total_slots = request.form.get("total_slots", "0")
    try:
        count = int(total_slots)
        if not name or not address or count < 1 or count > 500:
            raise ValueError
        create_location(name, address, count)
        flash("Parking location and slots added.", "success")
    except ValueError:
        flash("Enter valid location details and a slot count from 1 to 500.", "danger")
    return redirect(url_for("admin"))


@app.route("/health")
def health():
    return {"status": "ok", "app": "PARKPULSE"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=os.environ.get("FLASK_DEBUG") == "1")
