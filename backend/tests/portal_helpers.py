"""Shared helpers for tests of the tenant portal and of signing in it."""

import re

from django.core import mail
from django.test import Client
from fpdf import FPDF


def synthetic_pdf(text="Synthetic contract") -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    pdf.cell(text=text)
    return bytes(pdf.output())


def password_link_from_mail(message=None) -> tuple[str, str]:
    body = (message or mail.outbox[-1]).body
    uid, token = re.search(r"/heslo/([\w-]+)/([\w-]+)", body).groups()
    return uid, token


def tenant_client(password="Pevne-heslo-2026") -> Client:
    """Accepts the last invitation e-mail: sets the password and returns the logged-in client."""
    uid, token = password_link_from_mail()
    client = Client()
    response = client.post(
        "/api/auth/password/set/",
        {"uid": uid, "token": token, "password": password},
        content_type="application/json",
    )
    assert response.status_code == 200, response.json()
    return client
