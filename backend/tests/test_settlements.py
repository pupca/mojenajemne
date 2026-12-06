"""Vyúčtování (#130): a file and its result; a nedoplatek is a separate payment with QR."""

import datetime as dt

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile

from leasing.models import Lease, LeaseDocument
from ledger.models import Charge, Settlement
from ledger.services import lease_balance

PDF = b"%PDF-1.7\n% synthetic settlement\n%%EOF\n"


def url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/settlements/{suffix}"


def post(p, **data):
    payload = {"file": SimpleUploadedFile("vyuctovani-2026.pdf", PDF, "application/pdf"), **data}
    return p["client"].post(url(p), payload, format="multipart")


def plain(text: str) -> str:
    return text.replace("\xa0", " ")  # Amounts use non-breaking spaces.


def outstanding(p):
    return lease_balance(p["lease"])["outstanding"]


def test_debt_is_a_separate_charge_with_qr_e_mail(pilot, django_capture_on_commit_callbacks):
    rules = list(pilot["lease"].charge_rules.values_list("amount", flat=True))
    before = outstanding(pilot)
    with django_capture_on_commit_callbacks(execute=True):
        response = post(pilot, period="2026", result="debt", amount="120000", due_date="2027-01-31")
    assert response.status_code == 201, response.data
    item = Settlement.objects.get()
    assert response.data["charge"]["label"] == "Nedoplatek z vyúčtování 2026"
    charge = item.charge
    assert (charge.kind, charge.amount, charge.due_date) == (
        Charge.Kind.ONE_OFF,
        120000,
        dt.date(2027, 1, 31),
    )
    # The regular charges stay; the balance grows by the nedoplatek alone.
    assert list(pilot["lease"].charge_rules.values_list("amount", flat=True)) == rules
    assert outstanding(pilot) == before + 120000
    doc = item.document
    assert (doc.kind, doc.title, doc.published) == ("settlement", "Vyúčtování 2026", True)

    [message] = mail.outbox  # One e-mail, not a second one for the charge.
    assert message.to == ["jana@example.test"]
    assert plain(message.subject) == "Vyúčtování 2026 · Byt 2B: nedoplatek 1 200 Kč"
    html = plain(message.alternatives[0][0])
    assert 'src="cid:qr-platba"' in html and "2026002" in html and "31. 1. 2027" in html
    [image] = [a for a in message.attachments if a.get_content_type() == "image/png"]
    assert image["Content-ID"] == "<qr-platba>" and image.get_payload(decode=True)[:4] == b"\x89PNG"


def test_refund_and_even_leave_the_balance(pilot, django_capture_on_commit_callbacks):
    pilot["tenant"].payment_account = "2000145399/0800"
    pilot["tenant"].save()
    before = outstanding(pilot)
    with django_capture_on_commit_callbacks(execute=True):
        assert post(pilot, period="2025", result="refund", amount="300000").status_code == 201
        assert post(pilot, period="2024", result="even", amount="5").status_code == 201
    assert outstanding(pilot) == before
    assert not Charge.objects.exists()
    refund, even = mail.outbox
    assert "přeplatek 3 000 Kč" in plain(refund.subject)
    assert "pošleme zvlášť na váš účet 2000145399/0800" in plain(refund.body)
    assert not [a for a in refund.attachments if a.get_content_type() == "image/png"]
    assert Settlement.objects.get(period="2024").amount == 0
    assert "nic nedoplácíte" in plain(even.body)

    item = Settlement.objects.get(period="2025")
    done = pilot["client"].patch(url(pilot, f"{item.pk}/"), {"refunded_on": "2026-03-02"})
    assert done.status_code == 200 and done.data["refunded_on"] == "2026-03-02"
    even = Settlement.objects.get(period="2024")
    bad = pilot["client"].patch(url(pilot, f"{even.pk}/"), {"refunded_on": "2026-03-02"})
    assert bad.status_code == 400 and "refunded_on" in bad.data


def test_validation_and_one_per_period(pilot):
    assert post(pilot, period="2026", result="debt", amount="1000").status_code == 400  # Due.
    assert post(pilot, period="2026", result="refund", amount="0").status_code == 400
    assert post(pilot, period=" ", result="even").status_code == 400
    no_file = pilot["client"].post(url(pilot), {"period": "2026", "result": "even"})
    assert no_file.status_code == 400 and "file" in no_file.data
    assert post(pilot, period="2026", result="even").status_code == 201
    again = post(pilot, period="2026", result="debt", amount="1000", due_date="2027-01-31")
    assert again.status_code == 409  # A double click cannot add a second charge.
    assert Settlement.objects.count() == 1 and not Charge.objects.exists()
    assert LeaseDocument.objects.count() == 1
    Lease.objects.filter(pk=pilot["lease"].pk).update(status=Lease.Status.DRAFT)
    assert post(pilot, period="2027", result="even").status_code == 409


def test_delete_takes_the_charge_and_the_document(pilot, outsider):
    post(pilot, period="2026", result="debt", amount="120000", due_date="2027-01-31")
    item = Settlement.objects.get()
    base = f"/api/orgs/{pilot['org'].pk}/leases/{pilot['lease'].pk}/"
    # The document goes only with its settlement.
    blocked = pilot["client"].delete(f"{base}documents/{item.document_id}/")
    assert blocked.status_code == 409
    foreign = outsider["client"].delete(url(pilot, f"{item.pk}/"))
    assert foreign.status_code in (403, 404)
    assert pilot["client"].get(url(pilot)).data[0]["document"]["title"] == "Vyúčtování 2026"
    assert pilot["client"].delete(url(pilot, f"{item.pk}/")).status_code == 204
    assert not Settlement.objects.exists() and not Charge.objects.exists()
    assert not LeaseDocument.objects.exists()
