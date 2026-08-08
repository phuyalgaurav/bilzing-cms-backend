import html

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils.html import strip_tags


class BrevoConfigurationError(RuntimeError):
    pass


def _send(to, subject, html_body):
    if settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend" and (
        not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD
    ):
        raise BrevoConfigurationError(
            "BREVO_SMTP_USER and BREVO_SMTP_KEY must be configured"
        )

    message = EmailMultiAlternatives(
        subject=subject,
        body=strip_tags(html_body),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to],
    )
    message.attach_alternative(html_body, "text/html")
    return message.send(fail_silently=False)


def send_admin_invitation(to, tenant_name, invitation_url):
    return _send(
        to,
        f"You are invited to manage {tenant_name}",
        f"<h1>Welcome to {html.escape(tenant_name)}</h1>"
        f'<p>Your CMS is ready. <a href="{html.escape(invitation_url)}">'
        "Accept your invitation</a>.</p>",
    )


def send_login_link(to, tenant_name, login_url):
    return _send(
        to,
        f"Log in to {tenant_name}",
        f"<h1>Log in to {html.escape(tenant_name)}</h1>"
        f'<p><a href="{html.escape(login_url)}">Click here to log in</a>. '
        "This link will expire soon.</p>",
    )


def send_password_reset(to, reset_url):
    return _send(
        to,
        "Reset your CMS password",
        f'<p><a href="{html.escape(reset_url)}">Reset your password</a>. '
        "This link expires soon.</p>",
    )


def send_tenant_status_alert(to, tenant_name, status, detail):
    return _send(
        to,
        f"{tenant_name}: {status}",
        f"<h1>{html.escape(status)}</h1><p>{html.escape(detail)}</p>",
    )
