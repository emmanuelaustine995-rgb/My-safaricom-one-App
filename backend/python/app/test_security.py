import pytest
from app.security import normalize_phone, hash_password, verify_password

def test_normalize_kenyan_phone():
    assert normalize_phone("0712345678") == "+254712345678"
    assert normalize_phone("+254 712 345 678") == "+254712345678"

def test_reject_invalid_phone():
    with pytest.raises(ValueError):
        normalize_phone("123")

def test_password_hash_is_not_plaintext():
    encoded = hash_password("a-long-demo-password")
    assert encoded != "a-long-demo-password"
    assert verify_password("a-long-demo-password", encoded)
    assert not verify_password("wrong-password", encoded)
