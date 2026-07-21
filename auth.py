#Module to keep the password secure
import re
import bcrypt
from datetime import datetime, timedelta, timezone
# Connects to mongo db user connection
from db import users_collection, registration_attempts_collection

# ── Login rate-limiting ───────────────────────────────────────────────────
# After MAX_FAILED_ATTEMPTS consecutive wrong passwords for one account,
# lock it out for LOCKOUT_MINUTES instead of allowing unlimited guesses.
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES      = 5

# ── Registration rate-limiting ────────────────────────────────────────────
# Caps how many accounts one client can create per hour so the register
# form/API can't be used to mass-create accounts. Callers (Streamlit UI,
# FastAPI) are responsible for supplying an identifier — usually the
# client IP — since auth.py itself has no notion of "request".
MAX_REGISTRATIONS_PER_HOUR = 5


def check_registration_rate_limit(identifier):
    """Return (allowed, error_message_or_None). Fails open (allows) when no
    identifier is available, rather than blocking every user behind an
    unknown/misconfigured proxy."""
    if not identifier:
        return True, None
    recent = registration_attempts_collection.count_documents({"identifier": identifier})
    if recent >= MAX_REGISTRATIONS_PER_HOUR:
        return False, "Too many accounts created from this network recently. Try again in an hour."
    return True, None


def record_registration_attempt(identifier):
    if identifier:
        registration_attempts_collection.insert_one({
            "identifier": identifier,
            "at": datetime.now(timezone.utc),
        })

# ── Password policy ────────────────────────────────────────────────────────
# One place so register/change-password/API all enforce the same rule
# instead of three copies of "len(pw) < 6" drifting apart.
MIN_PASSWORD_LENGTH = 8


def validate_password_strength(password):
    """Return (ok, error_message_or_None)."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not re.search(r"[A-Za-z]", password):
        return False, "Password must include at least one letter."
    if not re.search(r"[0-9]", password):
        return False, "Password must include at least one number."
    return True, None

# ── Roles (RBAC) ─────────────────────────────────────────────────────────
# Two roles: "admin" (full access incl. monitoring/cache/config management)
# and "user" (scraping only). The very first account ever created becomes
# admin so there's always at least one — everyone after that defaults to
# "user".

ROLE_ADMIN = "admin"
ROLE_USER  = "user"
ROLES      = (ROLE_ADMIN, ROLE_USER)


def _default_role():
    return ROLE_ADMIN if users_collection.count_documents({}) == 0 else ROLE_USER


def get_user_role(username):
    """Return a user's role, defaulting to 'user' for legacy accounts with none."""
    user = users_collection.find_one({"username": username})
    if not user:
        return ROLE_USER
    return user.get("role", ROLE_USER)


def is_admin(username):
    return get_user_role(username) == ROLE_ADMIN


def set_user_role(acting_username, target_username, new_role):
    """Admin-only: change another user's role."""
    if new_role not in ROLES:
        return False, f"Invalid role. Must be one of: {', '.join(ROLES)}"
    if not is_admin(acting_username):
        return False, "Only admins can change user roles."
    if not users_collection.find_one({"username": target_username}):
        return False, "Target user not found."
    users_collection.update_one(
        {"username": target_username},
        {"$set": {"role": new_role, "updated_at": datetime.now(timezone.utc)}}
    )
    return True, f"{target_username} is now '{new_role}'."


#Function used to create a user account takes username and password as inputs
def register_user(username, password):
    if users_collection.find_one({"username": username}):
        return False, "Username already exists!"
    ok, err = validate_password_strength(password)
    if not ok:
        return False, err
    #changes the password to a secrete code
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    users_collection.insert_one({
        "username":   username,
        "password":   hashed,
        "role":       _default_role(),
        "created_at": datetime.now(timezone.utc),
    })
    return True, "Account created!"

#Cheks if the user is loged in take the username,the password first encriptes the password and checks
def login_user(username, password):
    user = users_collection.find_one({"username": username})
    if not user:
        return False, "User not found. Please create an account."

    locked_until = user.get("locked_until")
    if locked_until:
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > datetime.now(timezone.utc):
            remaining = int((locked_until - datetime.now(timezone.utc)).total_seconds() // 60) + 1
            return False, f"Too many failed attempts. Try again in {remaining} minute(s)."

    if bcrypt.checkpw(password.encode(), user["password"]):
        if user.get("failed_attempts") or user.get("locked_until"):
            users_collection.update_one(
                {"username": username},
                {"$unset": {"failed_attempts": "", "locked_until": ""}},
            )
        return True, "Verified!"

    attempts = user.get("failed_attempts", 0) + 1
    if attempts >= MAX_FAILED_ATTEMPTS:
        users_collection.update_one(
            {"username": username},
            {"$set": {
                "failed_attempts": 0,
                "locked_until": datetime.now(timezone.utc) + timedelta(minutes=LOCKOUT_MINUTES),
            }},
        )
        return False, f"Too many failed attempts. Account locked for {LOCKOUT_MINUTES} minutes."

    users_collection.update_one({"username": username}, {"$set": {"failed_attempts": attempts}})
    remaining_attempts = MAX_FAILED_ATTEMPTS - attempts
    return False, f"Wrong password. {remaining_attempts} attempt(s) before lockout."

# Changes a password — requires the CURRENT password to verify ownership.
# There is no email/SMS recovery flow in this app, so an anonymous "forgot
# password" reset would let anyone take over an account just by knowing its
# username. Requiring the current password closes that hole; a true
# forgot-password flow would need real email verification wired up first.
def reset_password(username, old_password, new_password):
    user = users_collection.find_one({"username": username})
    if not user:
        return False, "Username not found."
    if not bcrypt.checkpw(old_password.encode(), user["password"]):
        return False, "Current password is incorrect."
    ok, err = validate_password_strength(new_password)
    if not ok:
        return False, err
    hashed = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt())
    users_collection.update_one(
        {"username": username},
        {"$set": {"password": hashed}, "$unset": {"failed_attempts": "", "locked_until": ""}},
    )
    return True, "Password changed successfully!"
