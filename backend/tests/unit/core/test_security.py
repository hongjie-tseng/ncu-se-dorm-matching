"""core/：JWT 簽發與解析、密碼只存在模擬 Portal、時區顯示。"""
from datetime import datetime, timezone

import jwt
import pytest

from app.adapters import mock_directory
from app.core import security
from app.services.common import local_time


def test_token_roundtrip():
    user = security.CurrentUser("115000001", "學生", "王小明")
    assert security.decode_token(security.issue_token(user)) == user


def test_tampered_token_rejected():
    token = security.issue_token(security.CurrentUser("115000001", "學生"))
    head, body, sig = token.split(".")
    forged = ".".join([head, body, ("A" if sig[0] != "A" else "B") + sig[1:]])
    with pytest.raises(jwt.PyJWTError):
        security.decode_token(forged)


def test_local_time_is_utc_plus_8():
    assert local_time(datetime(2026, 12, 31, 16, 30, tzinfo=timezone.utc), "%Y/%m/%d %H:%M") == "2027/01/01 00:30"


@pytest.mark.parametrize("sid,gender,status", [("115000001", "男", "在學"), ("115000002", "女", "在學"),
                                               ("G15000001", "男", "畢業"), ("X15000002", "女", "休學")])
def test_mock_registrar_rules(sid, gender, status):
    p = mock_directory.student_profile(sid, 115)
    assert p["gender"] == gender and p["enrollment_status"] == status
    assert p == mock_directory.student_profile(sid, 115)


def test_check_password_rejects_wrong_password():
    assert mock_directory.check_password("115000001", "bad") is None
    assert mock_directory.check_password("admin", "bad") is None
