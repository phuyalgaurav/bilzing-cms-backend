"""Repair objects written below a duplicated R2 bucket-name prefix."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from storages.backends.s3 import S3Storage


class Command(BaseCommand):
    help = (
        "Copy legacy <bucket>/tenants/... R2 objects to tenants/... so URLs "
        "generated for the public R2 domain resolve correctly. Legacy copies "
        "are retained."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--execute",
            action="store_true",
            help="Perform copies. Without this flag the command is a dry run.",
        )

    def handle(self, *args, **options):
        bucket_name = settings.AWS_STORAGE_BUCKET_NAME
        if not bucket_name:
            raise CommandError("R2_BUCKET_NAME is required.")

        storage = S3Storage()
        client = storage.connection.meta.client
        legacy_prefix = f"{bucket_name}/tenants/"
        paginator = client.get_paginator("list_objects_v2")
        discovered = copied = already_present = 0

        for page in paginator.paginate(Bucket=bucket_name, Prefix=legacy_prefix):
            for item in page.get("Contents", []):
                legacy_key = item["Key"]
                target_key = legacy_key[len(bucket_name) + 1 :]
                discovered += 1
                try:
                    client.head_object(Bucket=bucket_name, Key=target_key)
                except client.exceptions.ClientError as exc:
                    code = str(exc.response.get("Error", {}).get("Code", ""))
                    if code not in {"404", "NoSuchKey", "NotFound"}:
                        raise
                else:
                    already_present += 1
                    self.stdout.write(f"exists: {target_key}")
                    continue

                if options["execute"]:
                    client.copy_object(
                        Bucket=bucket_name,
                        Key=target_key,
                        CopySource={"Bucket": bucket_name, "Key": legacy_key},
                        MetadataDirective="COPY",
                    )
                    copied += 1
                    self.stdout.write(self.style.SUCCESS(f"copied: {target_key}"))
                else:
                    self.stdout.write(f"would copy: {legacy_key} -> {target_key}")

        action = "Copied" if options["execute"] else "Would copy"
        pending = discovered - already_present
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} {copied if options['execute'] else pending} object(s); "
                f"{already_present} already repaired; {discovered} legacy object(s) found."
            )
        )
