import struct
from pathlib import Path

from app.main import STATIC_DIR  # noqa: F401  (confirma que o diretório estático é o do app)

ICONS = Path(STATIC_DIR) / "icons"
SIZES = {"icon-192.png": 192, "icon-512.png": 512, "icon-maskable-512.png": 512, "apple-touch-icon.png": 180}


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_manifest_is_served_with_its_media_type(make_client, fake):
    r = make_client(fake, user=None).get("/manifest.webmanifest")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/manifest+json")
    m = r.json()
    assert (m["name"], m["start_url"], m["display"], m["lang"]) == ("OndeParei", "/", "standalone", "pt-BR")
    assert m["background_color"] == m["theme_color"] == "#0e1430"


def test_manifest_icons_exist_and_cover_any_and_maskable(make_client, fake):
    icons = make_client(fake, user=None).get("/manifest.webmanifest").json()["icons"]
    assert {(i["sizes"], i["purpose"]) for i in icons} == {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")}
    for icon in icons:
        assert icon["type"] == "image/png" and (Path(STATIC_DIR) / icon["src"].removeprefix("/static/")).is_file()


def test_icon_files_have_the_right_dimensions():
    for name, size in SIZES.items():
        assert png_size(ICONS / name) == (size, size), name


def test_pages_link_the_manifest_and_the_apple_icon(make_client, fake):
    html = make_client(fake, user=None).get("/").text
    assert '<link rel="manifest" href="/manifest.webmanifest">' in html
    assert 'rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png"' in html
    assert 'name="apple-mobile-web-app-title" content="OndeParei"' in html


def test_manifest_does_not_hit_the_auth_service(make_client, fake):
    c = make_client(fake)
    c.cookies.set("op_renovacao", "ref-qualquer")
    c.get("/manifest.webmanifest")
    assert c.app.state.auth.calls == []
