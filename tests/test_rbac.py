"""
RBAC guard matrix.

The critical design choice: for ADMIN hitting a destructive endpoint on a
nonexistent resource, we assert 404 (guard PASSED, lookup failed). For
non-admin roles, we assert 403. This covers both regression directions:

  - Break require_role so it rejects everyone  → admin tests fail (get 403)
  - Break require_role so it allows everyone   → non-admin tests fail (get 404)
"""
import pytest


GUARD_MATRIX = [
    # ---- /users: admin only ----
    ("GET",    "/api/v1/users",                   "admin",          200),
    ("GET",    "/api/v1/users",                   "receptionist",   403),
    ("GET",    "/api/v1/users",                   "lab_technician", 403),

    ("POST",   "/api/v1/users",                   "receptionist",   403),
    ("POST",   "/api/v1/users",                   "lab_technician", 403),

    ("PUT",    "/api/v1/users/nonexistent",       "receptionist",   403),
    ("DELETE", "/api/v1/users/nonexistent",       "receptionist",   403),
    ("DELETE", "/api/v1/users/nonexistent",       "lab_technician", 403),
    ("DELETE", "/api/v1/users/nonexistent",       "admin",          404),

    # ---- /tests: delete admin only ----
    ("DELETE", "/api/v1/tests/nonexistent",       "receptionist",   403),
    ("DELETE", "/api/v1/tests/nonexistent",       "lab_technician", 403),
    ("DELETE", "/api/v1/tests/nonexistent",       "admin",          404),

    # ---- /patients: delete admin only ----
    ("DELETE", "/api/v1/patients/nonexistent",    "receptionist",   403),
    ("DELETE", "/api/v1/patients/nonexistent",    "lab_technician", 403),
    ("DELETE", "/api/v1/patients/nonexistent",    "admin",          404),

    # ---- /appointments: delete admin only ----
    ("DELETE", "/api/v1/appointments/nonexistent","receptionist",   403),
    ("DELETE", "/api/v1/appointments/nonexistent","admin",          404),

    # ---- /invoices: cancel admin only ----
    ("DELETE", "/api/v1/invoices/nonexistent",    "receptionist",   403),
    ("DELETE", "/api/v1/invoices/nonexistent",    "lab_technician", 403),
    ("DELETE", "/api/v1/invoices/nonexistent",    "admin",          404),

    # ---- /receipt: admin + receptionist only ----
    ("GET",    "/api/v1/invoices/nonexistent/receipt", "lab_technician", 403),
    ("GET",    "/api/v1/invoices/nonexistent/receipt", "receptionist",   404),
    ("GET",    "/api/v1/invoices/nonexistent/receipt", "admin",          404),

    # ---- /settings: admin only ----
    ("GET",    "/api/v1/settings",                "receptionist",   403),
    ("GET",    "/api/v1/settings",                "lab_technician", 403),
    ("GET",    "/api/v1/settings",                "admin",          200),

    # ---- /lab-report: admin + receptionist + lab_technician (all allowed) ----
    ("GET", "/api/v1/invoices/nonexistent/lab-report", "receptionist",   404),
    ("GET", "/api/v1/invoices/nonexistent/lab-report", "lab_technician", 404),
    ("GET", "/api/v1/invoices/nonexistent/lab-report", "admin",          404),

    # ---- unauthenticated must 401/403 ----
    ("GET",    "/api/v1/users",                   None,             403),
    ("DELETE", "/api/v1/tests/nonexistent",       None,             403),
]


@pytest.mark.parametrize("method,path,role,expected", GUARD_MATRIX)
def test_guard_matrix(client, tokens, method, path, role, expected):
    if role is None:
        headers = {}
    else:
        headers = {"Authorization": f"Bearer {tokens[role]}"}

    r = client.request(method, path, headers=headers)
    assert r.status_code == expected, (
        f"\n{method} {path} as {role or 'ANON'}\n"
        f"  expected {expected}, got {r.status_code}\n"
        f"  body: {r.text[:300]}"
    )
