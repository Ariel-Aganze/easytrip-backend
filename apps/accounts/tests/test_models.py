import pytest
from django.contrib.auth import get_user_model

User = get_user_model()

pytestmark = pytest.mark.django_db


def test_create_user_defaults_to_customer():
    user = User.objects.create_user(phone_number="+243991234567", password="pass1234")
    assert user.phone_number == "+243991234567"
    assert user.role == User.Role.CUSTOMER
    assert user.is_staff is False
    assert user.check_password("pass1234")


def test_create_superuser_is_admin():
    admin = User.objects.create_superuser(
        phone_number="+243990000000", password="pass1234", full_name="Root Admin"
    )
    assert admin.is_staff is True
    assert admin.is_superuser is True
    assert admin.role == User.Role.ADMIN
