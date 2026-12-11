"""Sign-in and role checks for the web UI.

Users live in a JSON file (MMS_USERS_PATH) with PBKDF2 password hashes; create entries with
`inventory-mms add-user`. A signed, HttpOnly cookie carries the username, role and expiry, so
the stdlib server stays stateless. Each role gets its own page and a fixed set of API routes.

The HTML UI sends a random 32-character hex tabId when signing in. Its credential is
stored as mms_session_<tabId>, still HttpOnly. Pages select it with ?tab=<tabId>,
and API calls select it with X-MMS-Tab. Explicit selectors never fall back to the
legacy cookie. API clients that omit tabId continue using mms_session.
"""
import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import time

from .schemas import MMSError

ROLES = {
    "purchaser": "Người đặt hàng",
    "counter": "Nhân viên quầy",
    "owner": "Chủ nhà thuốc",
}
HOME = {"purchaser": "/purchaser", "counter": "/counter", "owner": "/owner"}
COOKIE = "mms_session"
SESSION_SECONDS = 8 * 3600
_ITERATIONS = 200_000


def hash_password(password, salt=None, iterations=_ITERATIONS):
    if not password or len(password) < 6:
        raise MMSError("Password must have at least 6 characters")
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_password(password, encoded):
    try:
        scheme, iterations, salt, expected = encoded.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", (password or "").encode("utf-8"), bytes.fromhex(salt),
                                     int(iterations))
    except (AttributeError, ValueError):
        return False
    return hmac.compare_digest(digest.hex(), expected)


@dataclass(frozen=True)
class User:
    username: str
    display_name: str
    role: str

    @property
    def role_label(self):
        return ROLES[self.role]

    def public(self):
        return {"username": self.username, "displayName": self.display_name, "role": self.role,
                "roleLabel": self.role_label, "home": HOME[self.role]}


class UserStore:
    def __init__(self, path):
        self.path = Path(path)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise MMSError(f"Cannot read users file {self.path}: {exc}") from exc
        self._users = {}
        for entry in raw.get("users", []):
            if entry.get("role") not in ROLES:
                raise MMSError(f"Unknown role for user {entry.get('username')!r}")
            self._users[entry["username"]] = entry

    def authenticate(self, username, password):
        entry = self._users.get((username or "").strip())
        # Hash anyway for unknown users so timing does not reveal valid usernames.
        encoded = entry["password_hash"] if entry else hash_password("unknown-user", salt="00" * 16)
        if not verify_password(password, encoded) or entry is None:
            return None
        return User(entry["username"], entry.get("display_name") or entry["username"], entry["role"])

    def get(self, username):
        entry = self._users.get(username)
        return User(entry["username"], entry.get("display_name") or entry["username"], entry["role"]) if entry else None


def add_user(path, username, password, role, display_name=None):
    """Create or replace one user in the JSON file."""
    if role not in ROLES:
        raise MMSError(f"role must be one of {tuple(ROLES)}")
    if not username or not username.replace("_", "").replace(".", "").isalnum():
        raise MMSError("username may contain letters, digits, '.' and '_' only")
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"users": []}
    users = [u for u in data.get("users", []) if u.get("username") != username]
    users.append({"username": username, "display_name": display_name or username, "role": role,
                  "password_hash": hash_password(password)})
    data["users"] = users
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"username": username, "role": role, "users_file": str(path)}


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class SessionSigner:
    """HMAC-signed session tokens: base64(payload).base64(signature)."""

    def __init__(self, secret=None):
        self.secret = (secret or secrets.token_hex(32)).encode("utf-8")

    def _sign(self, body):
        return _b64(hmac.new(self.secret, body.encode("ascii"), hashlib.sha256).digest())

    def issue(self, user, now=None):
        payload = {"u": user.username, "r": user.role, "exp": int((now or time.time()) + SESSION_SECONDS)}
        body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        return f"{body}.{self._sign(body)}"

    def verify(self, token, now=None):
        try:
            body, signature = token.split(".")
            if not hmac.compare_digest(signature, self._sign(body)):
                return None
            payload = json.loads(_unb64(body))
        except (AttributeError, ValueError):
            return None
        if payload.get("exp", 0) < (now or time.time()) or payload.get("r") not in ROLES:
            return None
        return payload


# API routes each role may call. Pages are checked separately through HOME.
PERMISSIONS = {
    "meta": {"purchaser", "counter", "owner"},
    "context": {"purchaser", "counter", "owner"},
    "history": {"purchaser", "counter", "owner"},
    "explain": {"purchaser", "counter", "owner"},
    "policy_read": {"purchaser", "counter", "owner"},
    "plan": {"purchaser", "owner"},
    "compare": {"purchaser", "owner"},
    "sessions": {"purchaser", "owner"},
    "decisions": {"purchaser"},
    "counter": {"counter", "owner"},
    "transfers": {"counter"},
    "owner": {"owner"},
    "policy_write": {"owner"},
}


def allowed(role, permission):
    return role in PERMISSIONS.get(permission, ())
