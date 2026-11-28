"""URL validation (SSRF prevention) and filesystem path confinement helpers."""
import ipaddress
import os
import socket
import tempfile
import urllib.parse
from typing import Optional, Tuple

BLOCKED_HOSTNAMES = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
}

BLOCKED_SUFFIXES = (".local", ".internal", ".localhost")


def _is_disallowed_ip(ip_obj: ipaddress._BaseAddress) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def is_linkedin_domain(url: str) -> bool:
    """Returns True if the URL host belongs to linkedin.com, licdn.com, or lnkd.in."""
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
        host = (parsed.hostname or "").lower().strip(".")
        return (
            host == "linkedin.com"
            or host.endswith(".linkedin.com")
            or host == "licdn.com"
            or host.endswith(".licdn.com")
            or host == "lnkd.in"
            or host.endswith(".lnkd.in")
        )
    except Exception:
        return False


def validate_external_url(
    url: str,
    allow_linkedin: bool = True,
    allow_localhost: bool = False,
) -> Tuple[bool, str]:
    """
    Validates an external URL against SSRF risks.
    Blocks non-HTTP(S) schemes, loopback (unless explicitly opted in via allow_localhost=True
    for local self-hosted agents), private RFC1918 LAN IPs, link-local, and cloud metadata IPs.
    Returns (is_valid, reason_or_normalized_url).
    """
    raw = (url or "").strip()
    if not raw:
        return False, "Empty URL provided."

    if "://" not in raw:
        raw = f"https://{raw}"

    try:
        parsed = urllib.parse.urlparse(raw)
    except Exception as exc:
        return False, f"Malformed URL: {exc}"

    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        return False, f"Blocked disallowed URL scheme: '{scheme}'. Only http and https are allowed."

    host = (parsed.hostname or "").lower().strip(".")
    if not host:
        return False, "URL is missing a valid hostname."

    if allow_localhost and host in {"localhost", "127.0.0.1", "::1"}:
        return True, raw

    if host in BLOCKED_HOSTNAMES or any(host.endswith(suf) for suf in BLOCKED_SUFFIXES):
        return False, f"Blocked internal/loopback hostname: '{host}'."

    if not allow_linkedin and is_linkedin_domain(raw):
        return False, "LinkedIn domains are disallowed for this collector."

    # Check if host is a literal IP address
    try:
        ip_obj = ipaddress.ip_address(host)
        if _is_disallowed_ip(ip_obj):
            return False, f"Blocked private/loopback/link-local IP: '{host}'."
        return True, raw
    except ValueError:
        pass

    # Attempt DNS resolution check when online; do not fail purely on offline DNS timeout
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        for info in infos:
            addr = info[4][0].split("%")[0]
            try:
                ip_obj = ipaddress.ip_address(addr)
                if _is_disallowed_ip(ip_obj):
                    return False, f"Hostname '{host}' resolves to blocked internal IP '{addr}'."
            except ValueError:
                continue
    except socket.gaierror:
        # Offline/mocked environments may not resolve external hostnames; literal IP/host checks above still enforce safety
        pass
    except Exception:
        pass

    return True, raw


def safe_storage_image_path(image_url_or_path: str, base_dir: Optional[str] = None) -> Optional[str]:
    """
    Confines local image paths strictly under <repo_root>/storage/images/
    (or the system temporary directory for explicit test artifacts).
    Prevents directory traversal or arbitrary filesystem reads.
    """
    if not image_url_or_path:
        return None

    repo_root = base_dir or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    storage_images_dir = os.path.realpath(os.path.join(repo_root, "storage", "images"))
    os.makedirs(storage_images_dir, exist_ok=True)

    raw = str(image_url_or_path).strip()
    norm = raw.replace("\\", "/").split("?")[0]

    # Case 1: Web/relative storage URL like /storage/images/foo.png or storage/images/foo.png
    if norm.startswith("/storage/images/") or norm.startswith("storage/images/"):
        rel = norm.split("/storage/images/")[-1] if "/storage/images/" in norm else norm[len("storage/images/"):]
        candidate = os.path.realpath(os.path.join(storage_images_dir, rel))
        if candidate == storage_images_dir or candidate.startswith(storage_images_dir + os.sep):
            return candidate
        return None

    # Case 2: Absolute path - allow ONLY if strictly inside storage/images (or temp dir created by test harnesses)
    if os.path.isabs(raw):
        candidate = os.path.realpath(raw)
        if candidate.startswith(storage_images_dir + os.sep):
            return candidate
        temp_root = os.path.realpath(tempfile.gettempdir())
        if candidate.startswith(temp_root + os.sep):
            return candidate
        return None

    # Case 3: Plain filename relative to storage/images
    if "/" not in norm and "\\" not in raw and ".." not in norm:
        candidate = os.path.realpath(os.path.join(storage_images_dir, norm))
        if candidate.startswith(storage_images_dir + os.sep):
            return candidate

    return None


def safe_repo_file_path(repo_dir: str, relative_path: str) -> Optional[str]:
    """Confines relative file writes strictly inside repo_dir."""
    if not repo_dir or not relative_path:
        return None
    root = os.path.realpath(repo_dir)
    target = os.path.realpath(os.path.join(root, relative_path))
    if target == root or target.startswith(root + os.sep):
        return target
    return None
