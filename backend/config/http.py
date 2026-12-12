"""HTTP helpers shared by views, rate limiting and django-axes."""
import ipaddress


# Networks our own reverse proxy (nginx in the Docker network) can connect
# from. Listed explicitly: ``ipaddress.is_private`` also covers documentation
# and other special-purpose ranges that are routable for us in practice.
TRUSTED_PROXY_NETWORKS = tuple(
    ipaddress.ip_network(net)
    for net in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
    )
)


def _is_trusted_proxy(ip):
    if ip is None:
        return False
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return any(ip in net for net in TRUSTED_PROXY_NETWORKS)


def _parse_ip(value):
    try:
        return ipaddress.ip_address(value.strip())
    except (ValueError, AttributeError):
        return None


def get_client_ip(request):
    """Return the real client IP address.

    Chain in production: visitor -> Cloudflare -> nginx -> gunicorn.
    nginx restores the visitor address from ``CF-Connecting-IP`` (only for
    connections that really come from Cloudflare, see ``set_real_ip_from``)
    and passes it in ``X-Real-IP``, overwriting anything the client sent.

    ``X-Real-IP`` is trusted only when the direct peer is a private/loopback
    address, i.e. our own nginx inside the Docker network. ``X-Forwarded-For``
    is never used, because its first element is controlled by the client.
    """
    remote = _parse_ip(request.META.get("REMOTE_ADDR", ""))
    if _is_trusted_proxy(remote):
        real = _parse_ip(request.META.get("HTTP_X_REAL_IP", ""))
        if real is not None:
            return str(real)
    return str(remote) if remote is not None else ""
