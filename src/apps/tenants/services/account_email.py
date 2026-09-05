from django.contrib.auth import get_user_model
from django.core import signing
from django.utils.crypto import salted_hmac

from .brevo_email import (
    send_employee_access,
    send_employee_invitation,
    send_password_reset,
)

User = get_user_model()


def password_reset_version(user):
    """Return an opaque version that changes whenever the password changes."""
    return salted_hmac("tenant-password-reset-version", user.password).hexdigest()


def send_member_invitation(tenant, email):
    if not tenant.admin_url:
        raise ValueError("The tenant admin hostname has not been provisioned yet.")
    if User.objects.using("default").filter(email__iexact=email).exists():
        return send_employee_access(
            email,
            tenant.name,
            f"{tenant.admin_url}/login",
        )
    token = signing.dumps(
        {"tenant": tenant.tenant_key, "email": email.lower()},
        salt="tenant-admin-invite",
    )
    invitation_url = f"{tenant.admin_url}/invite?token={token}"
    return send_employee_invitation(email, tenant.name, invitation_url)


def send_member_password_reset(tenant, email):
    if not tenant.admin_url:
        raise ValueError("The tenant admin hostname has not been provisioned yet.")
    user = User.objects.using("default").get(email__iexact=email, is_active=True)
    token = signing.dumps(
        {
            "tenant": tenant.tenant_key,
            "email": email.lower(),
            "credential_version": password_reset_version(user),
        },
        salt="tenant-password-reset",
    )
    reset_url = f"{tenant.admin_url}/reset-password?token={token}"
    return send_password_reset(email, tenant.name, reset_url)
