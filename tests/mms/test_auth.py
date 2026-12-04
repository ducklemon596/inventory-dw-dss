"""Password hashing, signed sessions, the users file and role permissions."""
import json

import pytest

from fixtures import row
from inventory_dw_dss.mms.auth import (SESSION_SECONDS, SessionSigner, User, UserStore, add_user, allowed,
                                       hash_password, verify_password)
from inventory_dw_dss.mms.schemas import MMSError


def test_password_hash_round_trip():
    encoded = hash_password("secret-1")
    assert encoded.startswith("pbkdf2_sha256$") and "secret-1" not in encoded
    assert verify_password("secret-1", encoded)
    assert not verify_password("secret-2", encoded)
    assert not verify_password("secret-1", "garbage")
    with pytest.raises(MMSError):
        hash_password("short")


def test_signed_session_rejects_tampering_and_expiry():
    signer = SessionSigner("k" * 32)
    token = signer.issue(User("lan", "Lan", "purchaser"), now=1000)
    assert signer.verify(token, now=1001)["u"] == "lan"
    assert signer.verify(token, now=1000 + SESSION_SECONDS + 1) is None
    body, sig = token.split(".")
    forged = SessionSigner("other-key").issue(User("lan", "Lan", "owner"), now=1000)
    assert signer.verify(f"{forged.split('.')[0]}.{sig}", now=1001) is None
    assert signer.verify("not-a-token") is None


def test_users_file_and_permissions(tmp_path):
    path = tmp_path / "users.json"
    add_user(path, "lan", "secret-1", "purchaser", "Lan")
    add_user(path, "lan", "secret-2", "owner", "Lan")  # replaces the first entry
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data["users"]) == 1 and "secret" not in path.read_text(encoding="utf-8")
    store = UserStore(path)
    assert store.authenticate("lan", "secret-1") is None
    assert store.authenticate("lan", "secret-2").role == "owner"
    assert store.authenticate("nobody", "secret-2") is None
    with pytest.raises(MMSError):
        add_user(path, "x y", "secret-1", "owner")
    with pytest.raises(MMSError):
        add_user(path, "max", "secret-1", "admin")
    assert allowed("counter", "transfers") and not allowed("counter", "plan")
    assert allowed("owner", "policy_write") and not allowed("purchaser", "policy_write")


def test_risk_explanation_comes_from_the_model():
    """Occlusion: the feature that drives a real HistGB model shows up first."""
    import pandas as pd
    from sklearn.ensemble import HistGradientBoostingClassifier
    from inventory_dw_dss.mms.models.risk import FEATURES, RiskModel, feature_matrix

    rows = [row(f"S{i:03d}", available=i % 20, sales_90d=90.) for i in range(200)]
    frame = pd.DataFrame(feature_matrix(rows), columns=list(FEATURES)).fillna(0.)
    labels = [1 if r.available_stock < 5 else 0 for r in rows]
    model = HistGradientBoostingClassifier(max_iter=30).fit(frame, labels)
    risk = RiskModel(model, {"artifact_version": "t", "risk_target": "pharmacy_shortfall",
                             "features": list(FEATURES)})
    empty = rows[0]
    ex = risk.explain(empty, rows)
    assert ex["score"] > 0.5 and ex["reference_size"] == 200
    assert ex["effects"][0]["feature"] in ("available_stock", "dos") and ex["effects"][0]["effect"] > 0
    assert abs(ex["score"] - risk.score([empty])[0]) < 1e-9
