"""The visitor's IP for the signature audit: behind Caddy it is in X-Forwarded-For."""

from django.test import RequestFactory

from signing.api import client_ip


def request(**meta):
    return RequestFactory().post("/", REMOTE_ADDR="172.18.0.6", **meta)


def test_behind_proxy_the_last_forwarded_address_counts(settings):
    settings.BEHIND_PROXY = True
    assert client_ip(request(HTTP_X_FORWARDED_FOR="203.0.113.7")) == "203.0.113.7"
    # Entries before the last one come from the client and can be forged.
    forged = request(HTTP_X_FORWARDED_FOR="198.51.100.1, 203.0.113.7")
    assert client_ip(forged) == "203.0.113.7"
    assert client_ip(request()) == "172.18.0.6"


def test_without_proxy_the_header_is_ignored(settings):
    settings.BEHIND_PROXY = False
    assert client_ip(request(HTTP_X_FORWARDED_FOR="198.51.100.1")) == "172.18.0.6"
