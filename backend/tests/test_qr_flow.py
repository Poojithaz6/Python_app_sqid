import itertools
import xml.etree.ElementTree as ET
from io import BytesIO
from urllib.parse import urlparse

import qrcode.util
from PIL import Image

from app.models.model import Link
from app.services.qr_service import generate_qr_png_bytes, generate_qr_svg_bytes


def decode_qr_png_bytes(png_bytes: bytes) -> str:
    """
    Decode a Byte-mode QR code directly from PNG pixel data using Pillow.
    Raises AssertionError/ValueError if the PNG is not a valid scannable QR code.
    """
    img = Image.open(BytesIO(png_bytes)).convert("L")
    width, height = img.size
    assert width == height and width > 0
    pixels = img.load()

    # Locate top-left finder pattern to determine quiet-zone border & module size
    first_x = first_y = None
    for y in range(height):
        for x in range(width):
            if pixels[x, y] < 128:
                first_x, first_y = x, y
                break
        if first_x is not None:
            break

    assert first_x is not None and first_y is not None, "No dark modules found in QR PNG"

    run_len = 0
    x = first_x
    while x < width and pixels[x, first_y] < 128:
        run_len += 1
        x += 1

    assert run_len >= 7 and run_len % 7 == 0, f"Invalid finder width: {run_len}"
    box_size = run_len // 7
    assert first_x % box_size == 0
    border = first_x // box_size
    n = (width - 2 * first_x) // box_size
    assert (n - 17) % 4 == 0, f"Invalid QR dimension: {n}"
    version = (n - 17) // 4

    matrix = [
        [
            1 if pixels[(border + c) * box_size + box_size // 2, (border + r) * box_size + box_size // 2] < 128 else 0
            for c in range(n)
        ]
        for r in range(n)
    ]

    # Extract 15-bit format info around top-left finder
    fmt_coords = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    fmt_raw = 0
    for r, c in fmt_coords:
        fmt_raw = (fmt_raw << 1) | matrix[r][c]
    fmt_unmasked = fmt_raw ^ 0x5412
    mask_id = (fmt_unmasked >> 10) & 0b111

    mask_fns = {
        0: lambda r, c: (r + c) % 2 == 0,
        1: lambda r, c: r % 2 == 0,
        2: lambda r, c: c % 3 == 0,
        3: lambda r, c: (r + c) % 3 == 0,
        4: lambda r, c: (r // 2 + c // 3) % 2 == 0,
        5: lambda r, c: ((r * c) % 2 + (r * c) % 3) == 0,
        6: lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
        7: lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
    }
    mask_fn = mask_fns[mask_id]

    is_func = [[False] * n for _ in range(n)]
    for r in range(n):
        for c in range(n):
            if (r < 9 and c < 9) or (r < 9 and c >= n - 8) or (r >= n - 8 and c < 9):
                is_func[r][c] = True
            elif r == 6 or c == 6:
                is_func[r][c] = True
            elif version >= 7 and ((r < 6 and c >= n - 11) or (c < 6 and r >= n - 11)):
                is_func[r][c] = True

    if version >= 2:
        positions = qrcode.util.PATTERN_POSITION_TABLE[version - 1]
        for ar, ac in itertools.product(positions, positions):
            if (ar == 6 and ac == 6) or (ar == 6 and ac == n - 7) or (ar == n - 7 and ac == 6):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    is_func[ar + dr][ac + dc] = True

    bits: list[int] = []
    col = n - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        row_range = range(n - 1, -1, -1) if upward else range(n)
        for r in row_range:
            for c in (col, col - 1):
                if not is_func[r][c]:
                    val = matrix[r][c] ^ (1 if mask_fn(r, c) else 0)
                    bits.append(val)
        col -= 2
        upward = not upward

    bit_str = "".join(str(b) for b in bits)
    mode = bit_str[:4]
    assert mode == "0100", f"Expected Byte mode (0100), got {mode}"
    count_len = 8 if version <= 9 else 16
    length = int(bit_str[4 : 4 + count_len], 2)
    payload_start = 4 + count_len
    raw_bytes = bytes(
        int(bit_str[payload_start + i * 8 : payload_start + (i + 1) * 8], 2)
        for i in range(length)
    )
    return raw_bytes.decode("utf-8")


def test_qr_png_and_svg_generation_helpers():
    target = "https://snip.to/diwali-mix"
    png_bytes = generate_qr_png_bytes(target)
    assert decode_qr_png_bytes(png_bytes) == target

    svg_bytes = generate_qr_svg_bytes(target)
    root = ET.fromstring(svg_bytes)
    assert root.tag.endswith("svg")


def test_complete_qr_lifecycle_with_destination_update_and_minio(
    client, db_session, seeded_company_a, fake_minio
):
    ws_id = str(seeded_company_a["workspace"].id)
    coord_token = seeded_company_a["tokens"]["coordinator"]

    original_dest = "https://www.example.com/products/summer-collection"
    updated_dest = "https://www.example.com/products/autumn-collection"

    # 1. Create short link
    create_resp = client.post(
        "/api/v1/links",
        json={
            "destination_url": original_dest,
            "workspace_id": ws_id,
            "custom_alias": "diwali-mix",
        },
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    link_id = body["id"]
    expected_short_url = "https://snip.to/diwali-mix"
    assert body["short_url"] == expected_short_url
    assert body["qr_object_key"] == "qr-codes/diwali-mix.png"
    assert body["qr_svg_object_key"] == "qr-codes/diwali-mix.svg"
    assert "minioadmin" not in str(body)

    # Verify PostgreSQL stores object keys & metadata (not binary image data)
    db_link = db_session.query(Link).filter(Link.short_code == "diwali-mix").first()
    assert db_link.qr_object_key == "qr-codes/diwali-mix.png"
    assert db_link.qr_svg_object_key == "qr-codes/diwali-mix.svg"
    assert db_link.qr_generated_at is not None

    # Verify MinIO received both PNG and SVG objects
    assert ("snip-uploads", "qr-codes/diwali-mix.png") in fake_minio.objects
    assert ("snip-uploads", "qr-codes/diwali-mix.svg") in fake_minio.objects

    # 2. Retrieve PNG via API and decode actual image pixels
    png_resp = client.get(
        f"/api/v1/links/{link_id}/qr.png",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert png_resp.status_code == 200
    assert png_resp.headers["content-type"] == "image/png"
    decoded_url = decode_qr_png_bytes(png_resp.content)

    # 3 & 4. Decoded QR must equal SNIP short URL, NOT destination URL
    assert decoded_url == expected_short_url
    assert decoded_url != original_dest

    # Verify SVG retrieval
    svg_resp = client.get(
        f"/api/v1/links/{link_id}/qr.svg",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert svg_resp.status_code == 200
    assert svg_resp.headers["content-type"].startswith("image/svg+xml")
    assert ET.fromstring(svg_resp.content).tag.endswith("svg")

    # Calling JSON /qr is idempotent and does not duplicate DB rows
    qr_json_1 = client.get(
        f"/api/v1/links/{link_id}/qr",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    qr_json_2 = client.get(
        f"/api/v1/links/{link_id}/qr",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert qr_json_1.status_code == 200 and qr_json_2.status_code == 200
    assert qr_json_1.json() == qr_json_2.json()
    assert db_session.query(Link).filter(Link.short_code == "diwali-mix").count() == 1

    # 5, 6, 7. Scan path extracted from QR reaches public redirect -> 302 -> original destination
    scanned_path = urlparse(decoded_url).path
    redirect_1 = client.get(scanned_path, follow_redirects=False)
    assert redirect_1.status_code == 302
    assert redirect_1.headers["location"] == original_dest

    # 8. Update destination URL (QR does NOT change)
    upd_resp = client.patch(
        f"/api/v1/links/{link_id}",
        json={"destination_url": updated_dest},
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert upd_resp.status_code == 200

    # 9 & 10. Reuse the SAME QR decoded URL -> redirects to UPDATED destination
    redirect_2 = client.get(scanned_path, follow_redirects=False)
    assert redirect_2.status_code == 302
    assert redirect_2.headers["location"] == updated_dest


def test_qr_behavior_when_minio_unavailable(client, seeded_company_a, monkeypatch):
    ws_id = str(seeded_company_a["workspace"].id)
    coord_token = seeded_company_a["tokens"]["coordinator"]

    def _minio_down():
        raise ConnectionError("Connection refused: minio:9000 secret=should_never_leak")

    monkeypatch.setattr("app.services.qr_service.get_minio_client", _minio_down)

    # Link creation still succeeds cleanly with qr_code_url=None (resilient)
    create_resp = client.post(
        "/api/v1/links",
        json={
            "destination_url": "https://example.com/no-minio",
            "workspace_id": ws_id,
            "custom_alias": "no-minio",
        },
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert create_resp.status_code == 201
    link_id = create_resp.json()["id"]
    assert create_resp.json()["qr_code_url"] is None

    # Redirect still works
    assert client.get("/no-minio", follow_redirects=False).status_code == 302

    # QR endpoints return 503 safely without leaking internal details or credentials
    qr_meta = client.get(
        f"/api/v1/links/{link_id}/qr",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert qr_meta.status_code == 503
    assert "should_never_leak" not in qr_meta.text

    qr_png = client.get(
        f"/api/v1/links/{link_id}/qr.png",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert qr_png.status_code == 503
    assert "should_never_leak" not in qr_png.text


def test_qr_uses_configured_public_base_url(client, seeded_company_a, monkeypatch):
    monkeypatch.setenv("SNIP_PUBLIC_BASE_URL", "https://snip.example.com")
    ws_id = str(seeded_company_a["workspace"].id)
    coord_token = seeded_company_a["tokens"]["coordinator"]

    create_resp = client.post(
        "/api/v1/links",
        json={
            "destination_url": "https://www.example.com/products/summer-collection",
            "workspace_id": ws_id,
            "custom_alias": "summer-drop",
        },
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["short_url"] == "https://snip.example.com/summer-drop"

    png_resp = client.get(
        f"/api/v1/links/{create_resp.json()['id']}/qr.png",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert png_resp.status_code == 200
    assert decode_qr_png_bytes(png_resp.content) == "https://snip.example.com/summer-drop"
