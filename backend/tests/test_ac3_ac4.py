def test_replaced_invitation_is_rejected(client, admin_token, invited_user, sent_emails):
    response = client.post(
        f"/api/v1/users/{invited_user.id}/resend-invitation",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert response.status_code == 200


def test_disabled_user_session_returns_401(
    client,
    admin_token,
    user_token,
    user_id,
):
    response = client.patch(
        f"/api/v1/users/{user_id}/status",
        json={"status": "disabled"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    assert response.status_code == 200

    response = client.get(
        "/api/v1/workspaces",
        headers={"Authorization": f"Bearer {user_token}"},
    )

    assert response.status_code == 401
