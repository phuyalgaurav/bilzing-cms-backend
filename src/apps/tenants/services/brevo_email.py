import html
from urllib.parse import urlsplit

from django.conf import settings
from django.core.mail import EmailMultiAlternatives


class BrevoConfigurationError(RuntimeError):
    pass


def _safe_url(url):
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Email action URLs must use HTTP or HTTPS.")
    return html.escape(url, quote=True)


def _render_email(*, preheader, heading, intro, action_label, action_url, note):
    escaped_url = _safe_url(action_url)
    plain_body = "\n\n".join(
        (
            heading,
            intro,
            f"{action_label}: {action_url}",
            note,
            "If the button does not work, copy and paste the link into your browser.",
            "Bilzing CMS",
        )
    )
    html_body = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{html.escape(heading)}</title>
  </head>
  <body style="margin:0;background:#f5f5f4;color:#1c1917;font-family:Arial,Helvetica,sans-serif;">
    <div style="display:none;max-height:0;overflow:hidden;opacity:0;">{html.escape(preheader)}</div>
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f5f5f4;padding:32px 16px;">
      <tr>
        <td align="center">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#ffffff;border:1px solid #e7e5e4;border-radius:12px;overflow:hidden;">
            <tr>
              <td style="background:#111827;padding:22px 32px;color:#ffffff;font-size:18px;font-weight:700;">Bilzing CMS</td>
            </tr>
            <tr>
              <td style="padding:36px 32px;">
                <h1 style="margin:0 0 16px;font-size:26px;line-height:1.25;color:#111827;">{html.escape(heading)}</h1>
                <p style="margin:0 0 24px;font-size:16px;line-height:1.65;color:#4b5563;">{html.escape(intro)}</p>
                <table role="presentation" cellspacing="0" cellpadding="0">
                  <tr>
                    <td style="border-radius:8px;background:#111827;">
                      <a href="{escaped_url}" style="display:inline-block;padding:13px 20px;color:#ffffff;text-decoration:none;font-size:15px;font-weight:700;">{html.escape(action_label)}</a>
                    </td>
                  </tr>
                </table>
                <p style="margin:24px 0 0;font-size:14px;line-height:1.6;color:#6b7280;">{html.escape(note)}</p>
                <p style="margin:18px 0 6px;font-size:12px;line-height:1.5;color:#9ca3af;">If the button does not work, copy and paste this link:</p>
                <p style="margin:0;word-break:break-all;font-size:12px;line-height:1.5;"><a href="{escaped_url}" style="color:#4f46e5;">{escaped_url}</a></p>
              </td>
            </tr>
          </table>
          <p style="margin:16px 0 0;font-size:12px;color:#9ca3af;">This is an automated account email from Bilzing CMS.</p>
        </td>
      </tr>
    </table>
  </body>
</html>"""
    return plain_body, html_body


def _send(to, subject, *, preheader, heading, intro, action_label, action_url, note):
    if settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend" and (
        not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD
    ):
        raise BrevoConfigurationError(
            "BREVO_SMTP_USER and BREVO_SMTP_KEY must be configured"
        )

    plain_body, html_body = _render_email(
        preheader=preheader,
        heading=heading,
        intro=intro,
        action_label=action_label,
        action_url=action_url,
        note=note,
    )
    message = EmailMultiAlternatives(
        subject=subject,
        body=plain_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to],
    )
    message.attach_alternative(html_body, "text/html")
    return message.send(fail_silently=False)


def send_employee_invitation(to, tenant_name, invitation_url):
    tenant_name = str(tenant_name)
    return _send(
        to,
        f"You are invited to manage {tenant_name}",
        preheader=f"Accept your invitation to {tenant_name}.",
        heading=f"Join {tenant_name}",
        intro=f"You have been invited to manage {tenant_name} in Bilzing CMS.",
        action_label="Accept invitation",
        action_url=invitation_url,
        note="This invitation expires in 7 days. If you were not expecting it, you can safely ignore this email.",
    )


def send_employee_access(to, tenant_name, login_url):
    tenant_name = str(tenant_name)
    return _send(
        to,
        f"You now have access to {tenant_name}",
        preheader=f"Your existing CMS account can now access {tenant_name}.",
        heading=f"Access granted to {tenant_name}",
        intro="Your existing Bilzing CMS account has been added to this workspace. Use your current email and password to sign in.",
        action_label="Sign in",
        action_url=login_url,
        note="If you do not recognize this workspace, contact its administrator before signing in.",
    )


def send_password_reset(to, tenant_name, reset_url):
    tenant_name = str(tenant_name)
    return _send(
        to,
        f"Reset your password for {tenant_name}",
        preheader="Use this secure link to reset your Bilzing CMS password.",
        heading="Reset your password",
        intro=f"We received a password reset request for your {tenant_name} workspace account.",
        action_label="Reset password",
        action_url=reset_url,
        note="This link expires in 1 hour and can only be used for this workspace. If you did not request a reset, you can safely ignore this email.",
    )
