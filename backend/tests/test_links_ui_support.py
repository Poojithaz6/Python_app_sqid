from app.models.model import Click


def test_share_recipients_and_link_shares_listing(client, seeded_company_a):
    ws_id = str(seeded_company_a["workspace"].id)
    tokens = seeded_company_a["tokens"]
    viewer = seeded_company_a["viewer"]

    # Admin and Viewer cannot list share recipients
    assert (
        client.get(
            "/api/v1/links/share-recipients",
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/links/share-recipients",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        ).status_code
        == 403
    )

    # Member and Coordinator can list active Viewers in their tenant
    rec_resp = client.get(
        "/api/v1/links/share-recipients",
        headers={"Authorization": f"Bearer {tokens['member1']}"},
    )
    assert rec_resp.status_code == 200
    recipients = rec_resp.json()
    assert len(recipients) == 1
    assert recipients[0]["id"] == str(viewer.id)
    assert recipients[0]["email"] == viewer.email

    # Member 1 creates a link
    create_resp = client.post(
        "/api/v1/links",
        json={
            "destination_url": "https://example.com/report",
            "workspace_id": ws_id,
            "custom_alias": "q4-report",
        },
        headers={"Authorization": f"Bearer {tokens['member1']}"},
    )
    assert create_resp.status_code == 201
    link_id = create_resp.json()["id"]

    # Share link with Viewer
    share_resp = client.post(
        f"/api/v1/links/{link_id}/shares",
        json={"user_id": str(viewer.id)},
        headers={"Authorization": f"Bearer {tokens['member1']}"},
    )
    assert share_resp.status_code == 201

    # Member 1 and Coordinator can list shares; Member 2 gets 403
    m2_shares = client.get(
        f"/api/v1/links/{link_id}/shares",
        headers={"Authorization": f"Bearer {tokens['member2']}"},
    )
    assert m2_shares.status_code == 403

    m1_shares = client.get(
        f"/api/v1/links/{link_id}/shares",
        headers={"Authorization": f"Bearer {tokens['member1']}"},
    )
    assert m1_shares.status_code == 200
    shares = m1_shares.json()
    assert len(shares) == 1
    assert shares[0]["user_id"] == str(viewer.id)
    assert shares[0]["is_expired"] is False

    # Trigger a redirect click and verify enriched list + stats
    redir = client.get(
        "/q4-report",
        headers={"Referer": "https://intranet.acme.com/home"},
        follow_redirects=False,
    )
    assert redir.status_code == 302

    list_resp = client.get(
        "/api/v1/links",
        headers={"Authorization": f"Bearer {tokens['member1']}"},
    )
    assert list_resp.status_code == 200
    item = list_resp.json()[0]
    assert item["owner_name"] == "Member One"
    assert item["workspace_name"] == "Marketing"
    assert item["click_count"] == 1

    stats_resp = client.get(
        f"/api/v1/links/{link_id}/stats",
        headers={"Authorization": f"Bearer {tokens['member1']}"},
    )
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["total_clicks"] == 1
    assert len(stats["recent_clicks"]) == 1
    assert stats["recent_clicks"][0]["referrer"] == "https://intranet.acme.com/home"


def test_google_callback_supports_both_v1_and_legacy_paths(
    client, seeded_company_a, monkeypatch
):
    member = seeded_company_a["member1"]

    async def fake_verify(code: str, state: str, db):
        return {
            "google_subject": "google-sub-123",
            "email": member.email,
            "email_verified": True,
        }

    monkeypatch.setattr("app.routes.google_auth.verify_google_callback", fake_verify)

    for path in ("/api/v1/auth/google/callback", "/auth/google/callback"):
        resp = client.get(
            f"{path}?code=dummy&state=dummy",
            follow_redirects=False,
        )
        assert resp.status_code == 302
        location = resp.headers["location"]
        assert "/verify-otp?" in location
        assert "method=google" in location
