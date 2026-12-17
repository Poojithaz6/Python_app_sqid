import re
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from app.core.constants import LINK_TRASH_RETENTION_DAYS, OTP_MINUTES
from app.core.security import hash_password
from app.models.model import AuthChallenge, Click, Tenant, User, Workspace, WorkspaceMember
from app.services.auth_service import create_session, now_utc


def _extract_otp(email_body: str) -> str:
    match = re.search(r"OTP is:\s*(\d{6})", email_body)
    assert match, f"OTP not found in email body: {email_body}"
    return match.group(1)


def _extract_invite_token(email_body: str) -> str:
    match = re.search(r"https?://\S+token=([^\s&]+)", email_body)
    assert match, f"Invitation token not found in email body: {email_body}"
    return parse_qs(urlparse(match.group(0)).query)["token"][0]


# ----------------------------------------------------------------------
# AC1: Company registration & personal/duplicate domain rejection
# ----------------------------------------------------------------------

def test_ac1_personal_and_duplicate_domain_rejected(client, seeded_company_a):
    # @gmail.com must be refused
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Personal User",
            "email": "user@gmail.com",
            "workspace_name": "Personal Workspace",
            "password": "Strong@Password123",
            "accept_terms": True,
        },
    )
    assert resp.status_code == 400
    assert "company email" in resp.json()["detail"].lower()

    # Password equal to email must be refused (FR-A8)
    resp_pw = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Company User",
            "email": "Founder1@NewCorp.com",
            "workspace_name": "NewCorp",
            "password": "Founder1@NewCorp.com",
            "accept_terms": True,
        },
    )
    assert resp_pw.status_code == 400

    # Domain already belonging to Company A shows ask-your-admin message
    resp_dup = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Another Acme",
            "email": "other@acme.com",
            "workspace_name": "Acme Two",
            "password": "Strong@Password123",
            "accept_terms": True,
        },
    )
    assert resp_dup.status_code == 409
    assert "ask your company admin" in resp_dup.json()["detail"].lower()

    # Valid new company succeeds
    resp_ok = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Founder Two",
            "email": "founder@beta.com",
            "workspace_name": "Beta Inc",
            "password": "Strong@Password123",
            "accept_terms": True,
        },
    )
    assert resp_ok.status_code == 201


# ----------------------------------------------------------------------
# AC2: OTP expiry (>10 min) and 6th wrong OTP invalidation
# ----------------------------------------------------------------------

def test_ac2_otp_attempt_limit_and_expiry(client, db_session, seeded_company_a, sent_emails):
    admin = seeded_company_a["admin"]

    # Trigger admin OTP
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": "Snip@Secure123"},
    )
    assert resp.status_code == 200
    assert resp.json()["requires_otp"] is True
    real_otp = _extract_otp(sent_emails[-1]["body"])
    wrong_otp = "000000" if real_otp != "000000" else "111111"

    # 5 wrong attempts fail with 400
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/verify-otp",
            json={"email": admin.email, "otp": wrong_otp},
        )
        assert r.status_code == 400

    # 6th attempt is rejected (429) and even the real OTP can no longer be used
    r6 = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": admin.email, "otp": wrong_otp},
    )
    assert r6.status_code == 429

    r_real_after_lock = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": admin.email, "otp": real_otp},
    )
    assert r_real_after_lock.status_code == 429

    # Fresh OTP older than 10 minutes is refused
    r_req = client.post(
        "/api/v1/auth/request-otp",
        json={"email": admin.email},
    )
    assert r_req.status_code == 200
    fresh_otp = _extract_otp(sent_emails[-1]["body"])

    challenge = (
        db_session.query(AuthChallenge)
        .filter(AuthChallenge.user_id == admin.id, AuthChallenge.consumed_at.is_(None))
        .first()
    )
    challenge.expires_at = now_utc() - timedelta(minutes=OTP_MINUTES + 1)
    db_session.commit()

    r_exp = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": admin.email, "otp": fresh_otp},
    )
    assert r_exp.status_code == 400
    assert "expired" in r_exp.json()["detail"].lower()


# ----------------------------------------------------------------------
# AC3: Invitation resend invalidates old link; new link is single-use
# ----------------------------------------------------------------------

def test_ac3_invitation_resend_and_single_use(client, admin_token, sent_emails):
    # Admin invites a new employee
    create_resp = client.post(
        "/api/v1/users",
        json={
            "full_name": "New Hire",
            "email": "newhire@acme.com",
            "role": "Member",
            "invitation_expiry_hours": 24,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert create_resp.status_code == 201
    new_user_id = create_resp.json()["user"]["id"]
    first_token = _extract_invite_token(sent_emails[-1]["body"])

    # Admin resends invitation
    resend_resp = client.post(
        f"/api/v1/users/{new_user_id}/resend-invitation",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resend_resp.status_code == 200
    second_token = _extract_invite_token(sent_emails[-1]["body"])
    assert first_token != second_token

    # Old invite link is rejected as replaced
    old_accept = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": first_token, "password": "Strong@Password123"},
    )
    assert old_accept.status_code == 410
    assert "replaced" in old_accept.json()["detail"].lower()

    # New invite link works once
    new_accept = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": second_token, "password": "Strong@Password123"},
    )
    assert new_accept.status_code == 200

    # Reusing the new invite link fails as already used
    reuse_accept = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": second_token, "password": "Strong@Password123"},
    )
    assert reuse_accept.status_code == 410
    assert "used" in reuse_accept.json()["detail"].lower()


# ----------------------------------------------------------------------
# AC4: Disabled user session returns 401 & cookie auth works
# ----------------------------------------------------------------------

def test_ac4_disabled_user_session_immediately_401(client, seeded_company_a):
    admin_token = seeded_company_a["tokens"]["admin"]
    member1 = seeded_company_a["member1"]
    member1_token = seeded_company_a["tokens"]["member1"]

    # Active session works (both Bearer and cookie)
    ok_resp = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {member1_token}"},
    )
    assert ok_resp.status_code == 200

    # Admin disables member1
    disable_resp = client.patch(
        f"/api/v1/users/{member1.id}/status",
        json={"status": "disabled"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert disable_resp.status_code == 200

    # Next request with existing token gets 401
    next_resp = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {member1_token}"},
    )
    assert next_resp.status_code == 401

    # Disabled user cannot log in
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": member1.email, "password": "Snip@Secure123"},
    )
    assert login_resp.status_code == 401


# ----------------------------------------------------------------------
# AC5: RBAC on link creation/edit/aliases + Admin blocked from links
# ----------------------------------------------------------------------

def test_ac5_rbac_links_and_custom_aliases(client, seeded_company_a):
    ws_id = str(seeded_company_a["workspace"].id)
    tokens = seeded_company_a["tokens"]

    # Admin cannot create or list links (PRD Section 02)
    admin_create = client.post(
        "/api/v1/links",
        json={"destination_url": "https://example.com/a", "workspace_id": ws_id},
        headers={"Authorization": f"Bearer {tokens['admin']}"},
    )
    assert admin_create.status_code == 403

    # Viewer cannot create links
    viewer_create = client.post(
        "/api/v1/links",
        json={"destination_url": "https://example.com/v", "workspace_id": ws_id},
        headers={"Authorization": f"Bearer {tokens['viewer']}"},
    )
    assert viewer_create.status_code == 403

    # Member cannot create <=3-char alias; Coordinator can
    member_short_alias = client.post(
        "/api/v1/links",
        json={
            "destination_url": "https://example.com/s",
            "workspace_id": ws_id,
            "custom_alias": "vip",
        },
        headers={"Authorization": f"Bearer {tokens['member1']}"},
    )
    assert member_short_alias.status_code == 403

    coord_short_alias = client.post(
        "/api/v1/links",
        json={
            "destination_url": "https://example.com/s",
            "workspace_id": ws_id,
            "custom_alias": "vip",
        },
        headers={"Authorization": f"Bearer {tokens['coordinator']}"},
    )
    assert coord_short_alias.status_code == 201

    # Member 1 creates a link
    m1_link = client.post(
        "/api/v1/links",
        json={"destination_url": "https://example.com/m1", "workspace_id": ws_id},
        headers={"Authorization": f"Bearer {tokens['member1']}"},
    )
    assert m1_link.status_code == 201
    m1_link_id = m1_link.json()["id"]

    # Member 2 gets 403 editing Member 1's link
    m2_edit = client.patch(
        f"/api/v1/links/{m1_link_id}",
        json={"destination_url": "https://example.com/hijack"},
        headers={"Authorization": f"Bearer {tokens['member2']}"},
    )
    assert m2_edit.status_code == 403

    # Coordinator can edit any link in workspace
    coord_edit = client.patch(
        f"/api/v1/links/{m1_link_id}",
        json={"destination_url": "https://example.com/coord-updated"},
        headers={"Authorization": f"Bearer {tokens['coordinator']}"},
    )
    assert coord_edit.status_code == 200
    assert coord_edit.json()["destination_url"] == "https://example.com/coord-updated"


# ----------------------------------------------------------------------
# AC6: Multi-tenant isolation across list endpoints
# ----------------------------------------------------------------------

def test_ac6_tenant_isolation_zero_cross_tenant_rows(client, db_session, seeded_company_a):
    ws_a_id = str(seeded_company_a["workspace"].id)
    m1_token = seeded_company_a["tokens"]["member1"]

    # Create a link in Company A
    created = client.post(
        "/api/v1/links",
        json={"destination_url": "https://example.com/secret-a", "workspace_id": ws_a_id},
        headers={"Authorization": f"Bearer {m1_token}"},
    )
    assert created.status_code == 201
    link_a_id = created.json()["id"]

    # Create Company B with Admin and Coordinator
    now = now_utc()
    pw_hash = hash_password("Snip@Secure123")
    tenant_b = Tenant(workspace_name="Beta Corp", domain="beta.com", status="active")
    db_session.add(tenant_b)
    db_session.flush()

    admin_b = User(
        tenant_id=tenant_b.id,
        full_name="Admin B",
        email="admin@beta.com",
        password_hash=pw_hash,
        role="Admin",
        status="active",
        email_verified_at=now,
        terms_accepted_at=now,
    )
    coord_b = User(
        tenant_id=tenant_b.id,
        full_name="Coord B",
        email="coord@beta.com",
        password_hash=pw_hash,
        role="Coordinator",
        status="active",
        email_verified_at=now,
        terms_accepted_at=now,
    )
    db_session.add_all([admin_b, coord_b])
    db_session.flush()

    ws_b = Workspace(
        tenant_id=tenant_b.id,
        name="Beta WS",
        description="Company B workspace",
        status="active",
        created_by=coord_b.id,
    )
    db_session.add(ws_b)
    db_session.flush()
    db_session.add(
        WorkspaceMember(
            tenant_id=tenant_b.id,
            workspace_id=ws_b.id,
            user_id=coord_b.id,
            added_by=coord_b.id,
        )
    )
    db_session.commit()

    admin_b_token = create_session(db_session, admin_b)
    coord_b_token = create_session(db_session, coord_b)

    # Company B Admin sees only Company B users
    users_b = client.get("/api/v1/users", headers={"Authorization": f"Bearer {admin_b_token}"})
    assert users_b.status_code == 200
    assert all(u["email"].endswith("@beta.com") for u in users_b.json())

    # Company B Coordinator sees only Company B workspaces and zero links from Company A
    ws_list_b = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {coord_b_token}"})
    assert ws_list_b.status_code == 200
    assert [w["name"] for w in ws_list_b.json()] == ["Beta WS"]

    links_b = client.get("/api/v1/links", headers={"Authorization": f"Bearer {coord_b_token}"})
    assert links_b.status_code == 200
    assert links_b.json() == []

    # Direct access to Company A link/workspace returns 404
    assert (
        client.get(f"/api/v1/links/{link_a_id}", headers={"Authorization": f"Bearer {coord_b_token}"}).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/workspaces/{ws_a_id}", headers={"Authorization": f"Bearer {coord_b_token}"}).status_code
        == 404
    )


# ----------------------------------------------------------------------
# AC7: Single-link sharing with pending vs active Viewer & expiry -> 404
# ----------------------------------------------------------------------

def test_ac7_viewer_share_lifecycle(client, db_session, seeded_company_a, sent_emails):
    admin_token = seeded_company_a["tokens"]["admin"]
    m1_token = seeded_company_a["tokens"]["member1"]
    ws_id = str(seeded_company_a["workspace"].id)

    link_resp = client.post(
        "/api/v1/links",
        json={"destination_url": "https://example.com/shared-doc", "workspace_id": ws_id},
        headers={"Authorization": f"Bearer {m1_token}"},
    )
    assert link_resp.status_code == 201
    link_id = link_resp.json()["id"]

    # Invite a new Viewer (still pending_confirmation)
    inv_resp = client.post(
        "/api/v1/users",
        json={
            "full_name": "Pending Viewer",
            "email": "pendingviewer@acme.com",
            "role": "Viewer",
            "invitation_expiry_hours": 24,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert inv_resp.status_code == 201
    viewer_id = inv_resp.json()["user"]["id"]
    invite_token = _extract_invite_token(sent_emails[-1]["body"])

    # Sharing with pending Viewer returns 422
    share_pending = client.post(
        f"/api/v1/links/{link_id}/shares",
        json={"user_id": viewer_id},
        headers={"Authorization": f"Bearer {m1_token}"},
    )
    assert share_pending.status_code == 422

    # Viewer accepts invitation
    accept_resp = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invite_token, "password": "Strong@Password123"},
    )
    assert accept_resp.status_code == 200

    # Log in as newly active Viewer
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "pendingviewer@acme.com", "password": "Strong@Password123"},
    )
    assert login_resp.status_code == 200
    viewer_token = login_resp.json()["access_token"]

    # Sharing with active Viewer succeeds with a short expiry
    future_expiry = (now_utc() + timedelta(hours=2)).isoformat()
    share_ok = client.post(
        f"/api/v1/links/{link_id}/shares",
        json={"user_id": viewer_id, "expires_at": future_expiry},
        headers={"Authorization": f"Bearer {m1_token}"},
    )
    assert share_ok.status_code == 201

    # Active share grants read access & appears in shared-with-me
    assert (
        client.get(f"/api/v1/links/{link_id}", headers={"Authorization": f"Bearer {viewer_token}"}).status_code
        == 200
    )
    shared_list = client.get(
        "/api/v1/links/shared-with-me",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert shared_list.status_code == 200
    assert len(shared_list.json()) == 1

    # Simulate expiry passing -> Viewer immediately gets 404
    from uuid import UUID
    from app.models.model import LinkShare

    share_row = db_session.query(LinkShare).filter(LinkShare.user_id == UUID(viewer_id)).first()
    share_row.expires_at = now_utc() - timedelta(minutes=1)
    db_session.commit()

    assert (
        client.get(f"/api/v1/links/{link_id}", headers={"Authorization": f"Bearer {viewer_token}"}).status_code
        == 404
    )


# ----------------------------------------------------------------------
# AC8, AC11, FR-R5/R6/R7: Public 302 redirect, destination edit, Trash/410, clicks
# ----------------------------------------------------------------------

def test_ac8_public_redirect_update_trash_restore_and_clicks(
    client, db_session, seeded_company_a, monkeypatch
):
    ws_id = str(seeded_company_a["workspace"].id)
    coord_token = seeded_company_a["tokens"]["coordinator"]

    created = client.post(
        "/api/v1/links",
        json={
            "destination_url": "https://www.example.com/products/summer-collection",
            "workspace_id": ws_id,
            "custom_alias": "diwali-mix",
        },
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert created.status_code == 201
    link_id = created.json()["id"]

    # Public redirect returns 302 + Cache-Control + Location and records 1 click
    r1 = client.get("/diwali-mix", follow_redirects=False)
    assert r1.status_code == 302
    assert r1.headers["location"] == "https://www.example.com/products/summer-collection"
    assert r1.headers["cache-control"] == "private, max-age=90"
    assert db_session.query(Click).count() == 1

    # Preview bot and HEAD get 302 without counting clicks (FR-R7)
    r_bot = client.get(
        "/diwali-mix",
        headers={"User-Agent": "WhatsApp/2.23.1"},
        follow_redirects=False,
    )
    assert r_bot.status_code == 302
    r_head = client.head("/diwali-mix", follow_redirects=False)
    assert r_head.status_code == 302
    assert db_session.query(Click).count() == 1

    # Edit destination -> next request returns updated Location (AC8)
    upd = client.patch(
        f"/api/v1/links/{link_id}",
        json={"destination_url": "https://www.example.com/products/winter-drop"},
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert upd.status_code == 200

    r2 = client.get("/diwali-mix", follow_redirects=False)
    assert r2.status_code == 302
    assert r2.headers["location"] == "https://www.example.com/products/winter-drop"
    assert db_session.query(Click).count() == 2

    # Soft delete -> 410 Gone (AC11)
    del_resp = client.delete(
        f"/api/v1/links/{link_id}",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert del_resp.status_code == 200

    r_trashed = client.get("/diwali-mix", follow_redirects=False)
    assert r_trashed.status_code == 410
    assert r_trashed.headers["cache-control"] == "no-store"

    # Restore -> redirects again
    rest_resp = client.post(
        f"/api/v1/links/{link_id}/restore",
        headers={"Authorization": f"Bearer {coord_token}"},
    )
    assert rest_resp.status_code == 200

    r_restored = client.get("/diwali-mix", follow_redirects=False)
    assert r_restored.status_code == 302

    # Unknown short code -> 404
    assert client.get("/does-not-exist", follow_redirects=False).status_code == 404

    # Click insert failure still returns 302 (FR-R6)
    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated DB error")

    monkeypatch.setattr("app.routes.redirects.Click", _boom)
    r_resilient = client.get("/diwali-mix", follow_redirects=False)
    assert r_resilient.status_code == 302


def test_ac10_redirect_rate_limit_fails_open_and_enforces_429(
    client, db_session, seeded_company_a, monkeypatch
):
    ws_id = str(seeded_company_a["workspace"].id)
    coord_token = seeded_company_a["tokens"]["coordinator"]

    client.post(
        "/api/v1/links",
        json={
            "destination_url": "https://example.com/rl",
            "workspace_id": ws_id,
            "custom_alias": "rl-link",
        },
        headers={"Authorization": f"Bearer {coord_token}"},
    )

    # Lower redirect IP limit temporarily to verify 429 + Retry-After cleanly
    monkeypatch.setattr("app.services.rate_limit_service.REDIRECT_IP_RATE_LIMIT", 3)
    for _ in range(3):
        assert client.get("/rl-link", follow_redirects=False).status_code == 302

    r_limited = client.get("/rl-link", follow_redirects=False)
    assert r_limited.status_code == 429
    assert "retry-after" in r_limited.headers

    # Limiter DB error fails OPEN on redirects (FR-RL4)
    monkeypatch.setattr(
        "app.services.rate_limit_service.increment_rate_limit",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("DB timeout")),
    )
    assert client.get("/rl-link", follow_redirects=False).status_code == 302


def test_cookie_auth_logout_and_preview_plus_and_auth_rate_limit(
    client, db_session, seeded_company_a, monkeypatch
):
    ws_id = str(seeded_company_a["workspace"].id)
    coord = seeded_company_a["coordinator"]

    # Login sets httpOnly cookie snip_session and works without Bearer header
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": coord.email, "password": "Snip@Secure123"},
    )
    assert login_resp.status_code == 200
    assert "snip_session" in client.cookies

    ws_resp = client.get("/api/v1/workspaces")
    assert ws_resp.status_code == 200

    # Create link and test /{code}+ preview without counting clicks
    created = client.post(
        "/api/v1/links",
        json={
            "destination_url": "https://example.com/preview-target",
            "workspace_id": ws_id,
            "custom_alias": "preview-me",
        },
    )
    assert created.status_code == 201

    preview_resp = client.get("/preview-me+", follow_redirects=False)
    assert preview_resp.status_code == 200
    assert preview_resp.json()["destination_url"] == "https://example.com/preview-target"
    assert preview_resp.json()["company"] == "Acme Corp"
    assert db_session.query(Click).count() == 0

    # Logout revokes session
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/workspaces").status_code == 401

    # Auth rate limiter fails CLOSED on DB error (FR-RL4)
    monkeypatch.setattr(
        "app.services.rate_limit_service.increment_rate_limit",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("DB down")),
    )
    fail_closed = client.post(
        "/api/v1/auth/login",
        json={"email": coord.email, "password": "Snip@Secure123"},
    )
    assert fail_closed.status_code == 503
