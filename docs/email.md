# Transactional email

Bilzing CMS sends transactional account email through Django’s SMTP backend and
Brevo. Local development prints email to the console when SMTP credentials are
not configured.

## Email types

| Message | Recipient | Trigger | Expiry |
| --- | --- | --- | --- |
| Employee invitation | New global user | Super Admin adds a new employee | 7 days |
| Workspace access | Existing global user | Super Admin adds an existing account | Uses existing password |
| Password reset | Existing active member | Forgot-password request | 1 hour |

The first tenant owner is not emailed during provisioning; the operator creates
their initial credentials in Django admin.

Messages include responsive HTML, a plain-text alternative, a clear action,
expiry/security guidance, and a copyable fallback URL. Action URLs must be valid
HTTP(S) tenant-admin URLs.

## Brevo configuration

```dotenv
BREVO_SMTP_HOST=smtp-relay.brevo.com
BREVO_SMTP_PORT=587
BREVO_SMTP_USER=<smtp-login>
BREVO_SMTP_KEY=<smtp-key>
BREVO_SMTP_USE_TLS=True
BREVO_SMTP_TIMEOUT=30
BREVO_FROM_EMAIL=Bilzing CMS <cms@example.com>
```

Use the SMTP login and SMTP key shown in Brevo’s SMTP settings. An API key,
account password, or arbitrary email address will fail.

## Sender authentication

Brevo validates the sender domain after `@`. If Brevo authenticates
`mail.example.com`, use `something@mail.example.com` unless `example.com` or the
exact sender address is separately verified. “All domains authenticated” does
not help when the configured From address uses a different domain.

Configure SPF, DKIM, and DMARC for the actual sending domain. Domain branding
and a branded tracking subdomain improve presentation but are separate from
sender acceptance.

## Production verification

The deployment script runs this before replacing the healthy stack:

```bash
docker compose -f prod.yml run --rm --no-deps --entrypoint python web \
  src/manage.py check_brevo_delivery
```

This verifies SMTP authentication and sender acceptance from the deployed
backend environment. A Django API `200` from password reset means the request
was intentionally non-enumerating; it does not prove the provider delivered
the message. Check Celery logs and Brevo message history.

## Troubleshooting

- Missing `BREVO_SMTP_USER`/`BREVO_SMTP_KEY`: production sending raises a clear
  configuration error.
- Sender rejected: authenticate the exact From domain or verify the sender.
- Accepted but not received: inspect Brevo delivery status, spam/quarantine,
  recipient suppression, and DMARC alignment.
- Link uses localhost/wrong host: deploy the tenant admin and verify
  verified admin `TenantDomain` before inviting/resetting.
- Console output locally: expected when local settings intentionally use the
  console email backend.
- Celery sees old values: recreate/restart worker containers after changing
  `.env`.
