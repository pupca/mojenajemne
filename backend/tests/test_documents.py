"""Lease documents: private upload and download, checked formats, organization isolation."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from leasing.models import Amendment, Lease, LeaseDocument, Property, Tenant

PDF = b"%PDF-1.7\n% synthetic test document\n%%EOF\n"


@pytest.fixture
def outsider_lease(outsider):
    prop = Property.objects.create(organization=outsider["org"], name="Byt 1A")
    return Lease.objects.create(
        organization=outsider["org"],
        property=prop,
        tenant=Tenant.objects.create(organization=outsider["org"], name="Ota Cizí"),
        start_date="2026-01-01",
    )


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/{suffix}"


def upload(p, name="01 - Nájemní smlouva.pdf", content=PDF, **data):
    return p["client"].post(
        url(p), {"file": SimpleUploadedFile(name, content), **data}, format="multipart"
    )


def test_upload_list_download_and_delete(pilot, tmp_path, django_capture_on_commit_callbacks):
    p = pilot
    response = upload(p, kind="contract")
    assert response.status_code == 201, response.data
    doc = response.data
    assert (doc["title"], doc["kind_label"], doc["published"]) == (
        "01 - Nájemní smlouva",
        "Nájemní smlouva",
        True,  # Visible to the tenant by default (#72).
    )
    stored = LeaseDocument.objects.get()
    # A random path: the original name is not on disk.
    assert stored.file.name.endswith(".pdf") and "smlouva" not in stored.file.name.lower()

    assert [d["id"] for d in p["client"].get(url(p)).data] == [doc["id"]]
    download = p["client"].get(doc["url"])
    assert download.status_code == 200
    assert b"".join(download.streaming_content) == PDF
    assert download["Content-Type"] == "application/pdf"
    assert "attachment" in download["Content-Disposition"]
    assert download["Cache-Control"] == "private, no-store"

    patched = p["client"].patch(
        url(p, f"{doc['id']}/"), {"title": "Smlouva podepsaná", "published": False}, format="json"
    )
    assert (patched.data["title"], patched.data["published"]) == ("Smlouva podepsaná", False)

    path = tmp_path / stored.file.name
    assert path.exists()
    with django_capture_on_commit_callbacks(execute=True):
        assert p["client"].delete(url(p, f"{doc['id']}/")).status_code == 204
    assert not LeaseDocument.objects.exists() and not path.exists()


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("smlouva.exe", b"MZ...", "Nahrajte PDF, DOCX, JPG nebo PNG."),
        ("smlouva.pdf", b"<html><script>alert(1)</script>", "Obsah souboru neodpovídá"),
        ("smlouva.pdf", b"", "Soubor je prázdný."),
    ],
)
def test_untrusted_files_are_refused(pilot, name, content, message):
    response = upload(pilot, name=name, content=content)
    assert response.status_code == 400
    assert message in response.data["file"]
    assert not LeaseDocument.objects.exists()


def test_size_limit(pilot, settings, monkeypatch):
    from leasing import documents

    monkeypatch.setattr(documents, "MAX_SIZE", 10)
    response = upload(pilot)
    assert response.status_code == 400 and "20 MB" in response.data["file"]


def test_attached_to_amendment_of_the_same_lease(pilot, outsider, outsider_lease):
    p = pilot
    amendment = Amendment.objects.create(
        organization=p["org"], lease=p["lease"], label="Dodatek č. 1", effective_from="2027-01-01"
    )
    response = upload(p, kind="amendment", amendment=amendment.pk)
    assert response.status_code == 201
    assert response.data["amendment_label"] == "Dodatek č. 1"

    other = Amendment.objects.create(
        organization=outsider["org"],
        lease=outsider_lease,
        label="Cizí",
        effective_from="2027-01-01",
    )
    response = upload(p, kind="amendment", amendment=other.pk)
    assert response.status_code == 400 and "amendment" in response.data


def test_other_organization_cannot_list_or_download(pilot, outsider, outsider_lease):
    p = pilot
    doc = upload(p).data
    client = outsider["client"]
    assert client.get(url(p)).status_code == 404
    assert client.get(doc["url"]).status_code == 404
    assert client.delete(url(p, f"{doc['id']}/")).status_code == 404
    # Nor through its own lease with this document's id.
    own = f"/api/orgs/{outsider['org'].pk}/leases/{outsider_lease.pk}/documents/{doc['id']}/"
    assert client.get(f"{own}file/").status_code == 404
    assert p["client"].get(doc["url"]).status_code == 200
