"""The shared e-mail layout: an HTML version with a plain-text alternative, user text escaped."""

from django.core import mail

import mailing
from mailing import Action, Email, b


def html_of(message):
    ((html, mimetype),) = message.alternatives
    assert mimetype == "text/html"
    return html


def test_both_versions_carry_text_button_and_footer(settings, db):
    settings.SITE_BASE_URL = "https://site.test"
    email = Email(
        subject="Pozvánka do portálu",
        paragraphs=[f"{b('Pilot')} vás zve do portálu."],
        action=Action("Otevřít portál", "https://app.test/portal/"),
        notes=["Odkaz platí 3 dny."],
        organization="Pilot",
    )
    mailing.send(email, ["jana@example.test"])
    message = mail.outbox[-1]
    assert message.subject == "Pozvánka do portálu" and message.to == ["jana@example.test"]
    assert "Pilot vás zve do portálu." in message.body
    assert "Otevřít portál:\nhttps://app.test/portal/" in message.body
    assert "Odkaz platí 3 dny." in message.body
    assert "S dotazy se obraťte přímo na organizaci Pilot." in message.body
    html = html_of(message)
    assert "<strong>Pilot</strong> vás zve do portálu." in html
    assert 'href="https://app.test/portal/"' in html and ">Otevřít portál</a>" in html
    assert 'href="https://site.test/ochrana-osobnich-udaju"' in html
    assert "\x02" not in message.body + html


def test_user_text_cannot_add_markup():
    title = '<script>alert(1)</script> "smlouva"'
    email = Email(
        subject=f"Podpis: {title}",
        paragraphs=[f"Dokument {b(title)} čeká."],
        organization="<b>Org</b>",
    )
    text, html = mailing.render(email)
    assert "<script>" not in html and "<b>Org</b>" not in html
    assert "<strong>&lt;script&gt;alert(1)&lt;/script&gt; &quot;smlouva&quot;</strong>" in html
    assert f"Dokument {title} čeká." in text  # plain text stays readable, nothing escaped
    # A value cannot close the bold marker early.
    assert b("a\x03b") == "\x02ab\x03"
