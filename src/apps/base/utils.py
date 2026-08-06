from django.core.signing import TimestampSigner, SignatureExpired, BadSignature


def encode_pk_to_base64(pk: str) -> str:
    """Convert primary key to base64"""
    signer = TimestampSigner()
    return signer.sign(pk)


def decode_pk_with_expiry(signed_pk, max_age_seconds=86400):
    signer = TimestampSigner()
    try:
        return signer.unsign(signed_pk, max_age=max_age_seconds)
    except (BadSignature, SignatureExpired):
        return None
