from email.utils import parseaddr

from django.conf import settings
from django.core.mail import get_connection
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Authenticate to the configured Brevo SMTP relay and verify that it "
        "accepts the envelope sender without delivering an email."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--allow-timeout",
            action="store_true",
            help=(
                "Warn instead of failing when the SMTP relay cannot be reached "
                "before the network timeout. Configuration and SMTP rejection "
                "errors remain fatal."
            ),
        )

    def handle(self, *args, **options):
        if settings.EMAIL_BACKEND != "django.core.mail.backends.smtp.EmailBackend":
            raise CommandError("The deployed backend is not configured to use SMTP.")
        if not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD:
            raise CommandError("BREVO_SMTP_USER and BREVO_SMTP_KEY must be configured.")
        if not settings.EMAIL_USE_TLS:
            raise CommandError("Brevo SMTP must use TLS.")

        sender = parseaddr(settings.DEFAULT_FROM_EMAIL)[1]
        if not sender or sender.endswith("@example.com"):
            raise CommandError("BREVO_FROM_EMAIL must be a verified sender address.")

        connection = get_connection(fail_silently=False)
        try:
            connection.open()
            if connection.connection is None:
                raise CommandError("The Brevo SMTP connection did not open.")
            status, response = connection.connection.mail(sender)
            if not 200 <= status < 300:
                detail = response.decode(errors="replace") if response else ""
                raise CommandError(
                    f"Brevo rejected the configured sender ({status}): {detail}"
                )
            connection.connection.rset()
        except CommandError:
            raise
        except TimeoutError as exc:
            if not options["allow_timeout"]:
                raise CommandError(
                    f"Brevo SMTP readiness check failed: {exc}"
                ) from exc
            self.stderr.write(
                self.style.WARNING(
                    "Brevo SMTP readiness check timed out; continuing because "
                    "--allow-timeout was provided."
                )
            )
            return
        except Exception as exc:
            raise CommandError(f"Brevo SMTP readiness check failed: {exc}") from exc
        finally:
            connection.close()

        self.stdout.write(
            self.style.SUCCESS(
                "Brevo SMTP authentication and sender verification succeeded."
            )
        )
