"""
Tests for auth.py — account creation, login, and the role-based access
control added on top of it (first-user-becomes-admin, role checks, and
admin-gated role changes).
"""
import auth


def test_register_and_login_roundtrip(fake_users):
    ok, msg = auth.register_user("alice", "hunter22")
    assert ok, msg

    ok, msg = auth.login_user("alice", "hunter22")
    assert ok, msg

    ok, msg = auth.login_user("alice", "wrong-password")
    assert not ok
    assert "wrong" in msg.lower()


def test_register_duplicate_username_rejected(fake_users):
    ok, _ = auth.register_user("bob", "password1")
    assert ok

    ok, msg = auth.register_user("bob", "password2")
    assert not ok
    assert "already exists" in msg.lower()


def test_login_unknown_user(fake_users):
    ok, msg = auth.login_user("nobody", "whatever")
    assert not ok
    assert "not found" in msg.lower()


# ── Roles ────────────────────────────────────────────────────────────────

def test_first_user_becomes_admin(fake_users):
    """The very first account ever created should be bootstrapped as admin
    so there's always at least one — everyone after defaults to 'user'."""
    auth.register_user("first_user", "password1")
    auth.register_user("second_user", "password2")

    assert auth.get_user_role("first_user") == auth.ROLE_ADMIN
    assert auth.get_user_role("second_user") == auth.ROLE_USER
    assert auth.is_admin("first_user")
    assert not auth.is_admin("second_user")


def test_get_user_role_defaults_to_user_for_legacy_accounts(fake_users):
    """Accounts created before the role field existed have no 'role' key —
    get_user_role must fall back to 'user' rather than KeyError/None."""
    fake_users.insert_one({"username": "legacy_account", "password": b"x"})
    assert auth.get_user_role("legacy_account") == auth.ROLE_USER
    assert not auth.is_admin("legacy_account")


def test_get_user_role_unknown_user_defaults_to_user(fake_users):
    assert auth.get_user_role("ghost") == auth.ROLE_USER
    assert not auth.is_admin("ghost")


def test_set_user_role_requires_admin(fake_users):
    auth.register_user("admin_one", "password1")   # becomes admin (first user)
    auth.register_user("regular_joe", "password2")  # becomes user

    # A non-admin cannot promote anyone, including themselves
    ok, msg = auth.set_user_role("regular_joe", "regular_joe", auth.ROLE_ADMIN)
    assert not ok
    assert "admin" in msg.lower()
    assert auth.get_user_role("regular_joe") == auth.ROLE_USER


def test_set_user_role_admin_can_promote_and_demote(fake_users):
    auth.register_user("admin_one", "password1")
    auth.register_user("regular_joe", "password2")

    ok, msg = auth.set_user_role("admin_one", "regular_joe", auth.ROLE_ADMIN)
    assert ok, msg
    assert auth.get_user_role("regular_joe") == auth.ROLE_ADMIN

    ok, msg = auth.set_user_role("admin_one", "regular_joe", auth.ROLE_USER)
    assert ok, msg
    assert auth.get_user_role("regular_joe") == auth.ROLE_USER


def test_set_user_role_rejects_invalid_role(fake_users):
    auth.register_user("admin_one", "password1")
    auth.register_user("regular_joe", "password2")

    ok, msg = auth.set_user_role("admin_one", "regular_joe", "superuser")
    assert not ok
    assert "invalid role" in msg.lower()


def test_set_user_role_rejects_unknown_target(fake_users):
    auth.register_user("admin_one", "password1")

    ok, msg = auth.set_user_role("admin_one", "nobody", auth.ROLE_ADMIN)
    assert not ok
    assert "not found" in msg.lower()
