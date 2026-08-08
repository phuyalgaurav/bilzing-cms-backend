import fcntl
import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings


class LocalAdminConfigurationError(RuntimeError):
    pass


@contextmanager
def _deployment_lock(deployments_root):
    """Serialize workspace replacement and port allocation across workers."""
    deployments_root.mkdir(parents=True, exist_ok=True)
    lock_path = deployments_root / ".deployment.lock"
    with lock_path.open("a+", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _deployment_destination(tenant_key):
    deployments_root = Path(settings.ADMIN_PANEL_DEPLOYMENTS_DIR).resolve()
    destination = (deployments_root / tenant_key).resolve()
    if destination.parent != deployments_root:
        raise LocalAdminConfigurationError("Tenant deployment path escaped its root")
    return deployments_root, destination


def _process_is_running(process_id):
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _stop_admin_process(destination):
    pid_path = destination / ".admin-dev.pid"
    if not pid_path.is_file():
        return False
    try:
        process_id = int(pid_path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError) as exc:
        raise LocalAdminConfigurationError(
            f"Invalid local admin PID file at {pid_path}"
        ) from exc

    process_cwd = Path(f"/proc/{process_id}/cwd")
    if process_cwd.exists():
        try:
            if process_cwd.resolve() != destination:
                # The container was recreated and this stale PID now belongs to
                # another process. Never signal it; discard only our stale file.
                pid_path.unlink(missing_ok=True)
                return False
        except FileNotFoundError:
            pass

    if _process_is_running(process_id):
        try:
            os.killpg(process_id, signal.SIGTERM)
        except ProcessLookupError:
            pass
        deadline = time.monotonic() + 5
        while _process_is_running(process_id) and time.monotonic() < deadline:
            time.sleep(0.1)
        if _process_is_running(process_id):
            try:
                os.killpg(process_id, signal.SIGKILL)
            except ProcessLookupError:
                pass
    pid_path.unlink(missing_ok=True)
    return True


def _available_port():
    start = settings.ADMIN_PANEL_LOCAL_PORT_START
    stop = start + settings.ADMIN_PANEL_LOCAL_PORT_COUNT
    for port in range(start, stop):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
            try:
                candidate.bind(("0.0.0.0", port))
            except OSError:
                continue
        return port
    raise LocalAdminConfigurationError(
        f"No free admin frontend port is available between {start} and {stop - 1}"
    )


def _copy_canonical_repository(source, destination):
    if not source.is_dir() or not (source / "package.json").is_file():
        raise LocalAdminConfigurationError(
            "ADMIN_PANEL_TEMPLATE_DIR must contain the canonical admin frontend "
            "repository and its package.json"
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns(".git", ".next", "node_modules", ".env.local"),
    )


def _install_dependencies(destination):
    command = (
        ["npm", "ci"]
        if (destination / "package-lock.json").is_file()
        else ["npm", "install"]
    )
    subprocess.run(
        command,
        cwd=destination,
        check=True,
        timeout=600,
    )


def _start_admin_process(destination, port, frontend_environment=None):
    command = shlex.split(settings.ADMIN_PANEL_LOCAL_DEV_COMMAND.format(port=port))
    process_environment = os.environ.copy()
    process_environment.update(frontend_environment or {})
    with (destination / ".admin-dev.log").open("ab") as log_file:
        process = subprocess.Popen(
            command,
            cwd=destination,
            env=process_environment,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    time.sleep(1)
    if process.poll() is not None:
        raise RuntimeError(
            f"Local admin frontend exited with status {process.returncode}; "
            f"see {destination / '.admin-dev.log'}"
        )
    (destination / ".admin-dev.pid").write_text(f"{process.pid}\n", encoding="utf-8")
    return process.pid


def restore_tenant_admin_locally(tenant_key, admin_frontend_url):
    """Restart one previously provisioned admin after the worker restarts."""
    _, destination = _deployment_destination(tenant_key)
    if (
        not (destination / "package.json").is_file()
        or not (destination / ".env.local").is_file()
    ):
        raise LocalAdminConfigurationError(
            f"Saved local admin deployment for {tenant_key} is incomplete"
        )

    parsed_url = urlparse(admin_frontend_url)
    if parsed_url.port is None:
        raise LocalAdminConfigurationError(
            f"Saved local admin URL for {tenant_key} does not contain a port"
        )
    port = parsed_url.port
    start = settings.ADMIN_PANEL_LOCAL_PORT_START
    stop = start + settings.ADMIN_PANEL_LOCAL_PORT_COUNT
    if port not in range(start, stop):
        raise LocalAdminConfigurationError(
            f"Saved local admin port {port} is outside {start}-{stop - 1}"
        )

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
        if candidate.connect_ex(("127.0.0.1", port)) == 0:
            return {"url": admin_frontend_url, "started": False}

    _start_admin_process(destination, port)
    return {"url": admin_frontend_url, "started": True}


def deploy_tenant_admin_locally(
    tenant_key,
    api_url,
    internal_api_url,
    theme,
    module_preset,
    enabled_modules,
):
    """Create and run a disposable tenant workspace from the one source repo."""
    source = Path(settings.ADMIN_PANEL_TEMPLATE_DIR).resolve()
    deployments_root, destination = _deployment_destination(tenant_key)

    if source == deployments_root or deployments_root in source.parents:
        raise LocalAdminConfigurationError(
            "The admin template and deployment directories must be separate"
        )

    with _deployment_lock(deployments_root):
        _stop_admin_process(destination)
        _copy_canonical_repository(source, destination)
        port = _available_port()
        compact_theme = json.dumps(theme or {}, separators=(",", ":"), sort_keys=True)
        frontend_environment = {
            "NEXT_PUBLIC_TENANT_KEY": tenant_key,
            "NEXT_PUBLIC_API_URL": api_url,
            "NEXT_PUBLIC_ADMIN_THEME": compact_theme,
            "NEXT_PUBLIC_MODULE_PRESET": module_preset,
            "NEXT_PUBLIC_ENABLED_MODULES": json.dumps(
                enabled_modules, separators=(",", ":")
            ),
        }
        if internal_api_url:
            frontend_environment["CMS_API_INTERNAL_URL"] = internal_api_url.rstrip("/")
        (destination / ".env.local").write_text(
            "".join(f"{key}={value}\n" for key, value in frontend_environment.items()),
            encoding="utf-8",
        )
        (destination / "tenant-admin-config.json").write_text(
            json.dumps(
                {
                    "tenant_key": tenant_key,
                    "api_url": api_url,
                    "internal_api_url": internal_api_url,
                    "theme": theme or {},
                    "module_preset": module_preset,
                    "enabled_modules": enabled_modules,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )

        _install_dependencies(destination)
        process_id = _start_admin_process(destination, port, frontend_environment)

    return {
        "url": f"http://{settings.ADMIN_PANEL_LOCAL_HOST}:{port}",
        "id": f"local:{process_id}",
        "workspace": str(destination),
    }


def delete_tenant_admin_locally(tenant_key):
    """Stop and remove one generated local admin workspace."""
    deployments_root, destination = _deployment_destination(tenant_key)
    with _deployment_lock(deployments_root):
        stopped = _stop_admin_process(destination)
        if destination.exists():
            shutil.rmtree(destination)
            return {"status": "deleted", "stopped": stopped}
    return {"status": "absent", "stopped": stopped}
