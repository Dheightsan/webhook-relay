import socket

import pytest

from webhook_relay.netguard import TargetNotAllowed, check_target


def fake_resolver(*addresses):
    def getaddrinfo(host, port, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (a, port))
            for a in addresses
        ]

    return getaddrinfo


def forbid_resolver(*args, **kwargs):
    raise AssertionError("must not resolve")


@pytest.mark.parametrize("url", ["ftp://example.com/x", "file:///etc/passwd", "example.com"])
def test_rejects_scheme_that_is_not_http_or_https(url):
    with pytest.raises(TargetNotAllowed):
        check_target(url, allow_private=True)


def test_rejects_url_without_host():
    with pytest.raises(TargetNotAllowed):
        check_target("http:///path", allow_private=False)


def test_accepts_private_target_without_resolving_when_allowed(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", forbid_resolver)
    check_target("http://10.0.0.5/hook", allow_private=True)


def test_rejects_host_that_does_not_resolve(monkeypatch):
    def failing(*args, **kwargs):
        raise socket.gaierror("no such host")

    monkeypatch.setattr(socket, "getaddrinfo", failing)
    with pytest.raises(TargetNotAllowed):
        check_target("https://nope.invalid/hook", allow_private=False)


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"])
def test_rejects_host_resolving_to_non_public_address(monkeypatch, address):
    monkeypatch.setattr(socket, "getaddrinfo", fake_resolver(address))
    with pytest.raises(TargetNotAllowed):
        check_target("https://internal.example/hook", allow_private=False)


def test_accepts_host_resolving_to_public_address(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", fake_resolver("1.1.1.1"))
    check_target("https://example.com/hook", allow_private=False)


def test_rejects_host_resolving_to_public_and_private_addresses(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", fake_resolver("1.1.1.1", "10.0.0.5"))
    with pytest.raises(TargetNotAllowed):
        check_target("https://mixed.example/hook", allow_private=False)


@pytest.mark.parametrize(
    "url", ["http://example.com:99999", "http://example.com:abc", "http://[::1/hook"]
)
@pytest.mark.parametrize("allow_private", [True, False])
def test_rejects_malformed_url(monkeypatch, url, allow_private):
    monkeypatch.setattr(socket, "getaddrinfo", forbid_resolver)
    with pytest.raises(TargetNotAllowed):
        check_target(url, allow_private=allow_private)


@pytest.mark.parametrize(
    "url, port", [("http://example.com/x", 80), ("https://example.com/x", 443)]
)
def test_uses_default_port_for_scheme(monkeypatch, url, port):
    seen = []

    def getaddrinfo(host, p, *args, **kwargs):
        seen.append(p)
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("1.1.1.1", p))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    check_target(url, allow_private=False)
    assert seen == [port]
