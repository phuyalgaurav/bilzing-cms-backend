from contextlib import contextmanager
from contextvars import ContextVar

_tenant_key = ContextVar("tenant_key", default=None)


def get_current_tenant_key():
    return _tenant_key.get()


def set_current_tenant_key(tenant_key):
    return _tenant_key.set(tenant_key)


def reset_current_tenant_key(token):
    _tenant_key.reset(token)


@contextmanager
def tenant_context(tenant_key):
    token = set_current_tenant_key(tenant_key)
    try:
        yield
    finally:
        reset_current_tenant_key(token)
