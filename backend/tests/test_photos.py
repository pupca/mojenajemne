"""Property photos (private, re-encoded), listing text and photo ZIP for a vacant property."""

import datetime as dt
import io
import zipfile
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from leasing import photos
from leasing.listing import listing_text
from leasing.models import Property, PropertyPhoto

KC = 100


def prop_url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/properties/{p['parking'].pk}/{suffix}"


def jpeg(width=400, height=300, color=(200, 120, 80), exif=None) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    image = Image.new("RGB", (width, height), color)
    kwargs = {"exif": exif} if exif is not None else {}
    image.save(buffer, "JPEG", **kwargs)
    return SimpleUploadedFile("foto.jpg", buffer.getvalue(), content_type="image/jpeg")


def upload(p, file):
    return p["client"].post(prop_url(p, "photos/"), {"image": file}, format="multipart")


def test_upload_strips_metadata_rotates_and_resizes(pilot):
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90° clockwise to display.
    exif[0x010F] = "Synthetic camera"  # Make
    exif.get_ifd(0x8825)[2] = (50.0, 5.0, 0.0)  # GPSLatitude
    response = upload(pilot, jpeg(4000, 3000, exif=exif))
    assert response.status_code == 201, response.data
    # Rotated to portrait and scaled down to at most 2560 px.
    assert (response.data["width"], response.data["height"]) == (1920, 2560)

    stored = PropertyPhoto.objects.get(pk=response.data["id"])
    with stored.image.open("rb") as f, Image.open(f) as image:
        assert image.format == "JPEG"
        assert not image.getexif()  # No GPS, camera or orientation left.
    assert f"/{pilot['org'].pk}/" in stored.image.name and stored.image.name.endswith(".jpg")

    served = pilot["client"].get(response.data["url"])
    assert served.status_code == 200 and served["Content-Type"] == "image/jpeg"
    assert "private" in served["Cache-Control"]


@pytest.mark.parametrize(
    "file,message",
    [
        (SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg"), "čitelná"),
        (SimpleUploadedFile("x.gif", b"GIF89a" + b"\0" * 20, content_type="image/gif"), ""),
    ],
)
def test_rejects_files_that_are_not_photos(pilot, file, message):
    response = upload(pilot, file)
    assert response.status_code == 400
    assert message in response.data["image"]
    assert not PropertyPhoto.objects.exists()


def test_rejects_too_many_and_missing_file(pilot, monkeypatch):
    monkeypatch.setattr(photos, "MAX_PHOTOS", 2)
    assert upload(pilot, jpeg()).status_code == 201
    assert upload(pilot, jpeg()).status_code == 201
    assert upload(pilot, jpeg()).status_code == 400
    assert (
        pilot["client"].post(prop_url(pilot, "photos/"), {}, format="multipart").status_code == 400
    )


def test_reorder_sets_cover_and_delete_removes_file(pilot):
    ids = [upload(pilot, jpeg(color=(i * 60, 0, 0))).data["id"] for i in range(3)]
    prop = pilot["client"].get(prop_url(pilot)).data
    assert [ph["id"] for ph in prop["photos"]] == ids and prop["photo_count"] == 3
    assert prop["cover_photo"].endswith(f"/photos/{ids[0]}/file/")

    bad = pilot["client"].post(
        prop_url(pilot, "photos/reorder/"), {"order": ids[:2]}, format="json"
    )
    assert bad.status_code == 400
    order = [ids[2], ids[0], ids[1]]
    response = pilot["client"].post(
        prop_url(pilot, "photos/reorder/"), {"order": order}, format="json"
    )
    assert [ph["id"] for ph in response.data] == order
    assert (
        pilot["client"].get(prop_url(pilot)).data["cover_photo"].endswith(f"/photos/{ids[2]}/file/")
    )

    photo = PropertyPhoto.objects.get(pk=ids[2])
    storage, name = photo.image.storage, photo.image.name
    assert storage.exists(name)
    with pytest.MonkeyPatch.context() as mp:
        # on_commit runs immediately in this test; the test DB transaction never commits.
        mp.setattr("django.db.transaction.on_commit", lambda fn, *a, **k: fn())
        assert pilot["client"].delete(prop_url(pilot, f"photos/{ids[2]}/")).status_code == 204
    assert not storage.exists(name)


def test_photos_are_private_to_the_organization(pilot, outsider):
    photo = upload(pilot, jpeg()).data
    c = outsider["client"]
    assert c.get(photo["url"]).status_code == 404
    assert c.get(prop_url(pilot, "photos-zip/")).status_code == 404
    # Own organization in the URL, pilot's property and photo IDs.
    own = (
        f"/api/orgs/{outsider['org'].pk}/properties/{pilot['parking'].pk}"
        f"/photos/{photo['id']}/file/"
    )
    assert c.get(own).status_code == 404
    assert c.post(own.replace(f"{photo['id']}/file/", ""), {"image": jpeg()}).status_code == 404
    from rest_framework.test import APIClient

    assert APIClient().get(photo["url"]).status_code == 403


def test_listing_text_and_zip(pilot):
    p = pilot
    response = p["client"].patch(
        prop_url(p),
        {
            "layout": "",
            "area": "12.5",
            "floor": -1,
            "asking_rent": 1_500 * KC,
            "available_from": "2099-03-01",
            "description": "Kryté stání v podzemní garáži, vjezd na čip.",
        },
        format="json",
    )
    assert response.status_code == 200, response.data
    Property.objects.filter(pk=p["parking"].pk).update(address="Pod Dvorem 12, Praha")
    for _ in range(2):
        upload(p, jpeg())

    data = p["client"].get(prop_url(p, "listing/")).data
    assert data["title"] == "Pronájem parkovacího stání 12,5 m² – Pod Dvorem 12, Praha"
    assert "Nájemné: 1 500 Kč měsíčně" in data["text"]
    assert "Volné od: 1. 3. 2099" in data["text"]
    assert "Podlaží: -1." in data["text"]
    assert "vjezd na čip" in data["text"]
    assert data["photo_count"] == 2

    response = p["client"].get(prop_url(p, "photos-zip/"))
    assert response.status_code == 200 and response["Content-Type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
    assert archive.namelist() == ["stani-g12-01.jpg", "stani-g12-02.jpg"]


def test_listing_for_flat_with_services_and_immediate_availability(pilot):
    flat = pilot["lease"].property
    flat.layout, flat.area, flat.floor = "2+kk", Decimal("54"), 0
    flat.asking_rent, flat.asking_services = 18_500 * KC, 3_500 * KC
    flat.available_from = dt.date(2020, 1, 1)
    text = listing_text(flat, today=dt.date(2026, 12, 5))
    assert text.startswith("Pronájem bytu 2+kk, 54 m² – Pod Dvorem 12")
    assert "18 500 Kč měsíčně + zálohy na služby 3 500 Kč" in text
    assert "Volné: ihned" in text and "Podlaží: přízemí" in text


def test_property_parameters_are_validated(pilot):
    response = pilot["client"].patch(
        prop_url(pilot), {"area": "0", "asking_rent": -1, "floor": 500}, format="json"
    )
    assert response.status_code == 400
    assert {"area", "asking_rent", "floor"} <= set(response.data)
