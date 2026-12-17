
from datetime import datetime, timezone

from app.db.database import SessionLocal
from app.models.model import Tenant, User, Workspace, WorkspaceMember
from app.core.security import hash_password


TEST_PASSWORD = "Snip@Secure123"

TEST_COMPANIES = [
    {
        "name": "Company A",
        "domain": "company-a.test",
        "users": [
            ("admin@company-a.test", "Admin A", "Admin"),
            ("coordinator@company-a.test", "Coordinator A", "Coordinator"),
            ("member1@company-a.test", "Member A1", "Member"),
            ("member2@company-a.test", "Member A2", "Member"),
            ("viewer@company-a.test", "Viewer A", "Viewer"),
        ],
    },
    {
        "name": "Company B",
        "domain": "company-b.test",
        "users": [
            ("admin@company-b.test", "Admin B", "Admin"),
            ("member@company-b.test", "Member B", "Member"),
        ],
    },
]


def seed_test_data():
    db = SessionLocal()

    try:
        password_hash = hash_password(TEST_PASSWORD)

        for company in TEST_COMPANIES:
            # Find or create tenant
            tenant = (
                db.query(Tenant)
                .filter(Tenant.domain == company["domain"])
                .first()
            )

            if tenant is None:
                tenant = Tenant(
                    workspace_name=company["name"],
                    domain=company["domain"],
                    status="active",
                )
                db.add(tenant)
                db.flush()

            tenant_users = {}

            # Find or create users
            for email, full_name, role in company["users"]:
                user = (
                    db.query(User)
                    .filter(User.email == email)
                    .first()
                )

                if user is None:
                    user = User(
                        tenant_id=tenant.id,
                        full_name=full_name,
                        email=email,
                        password_hash=password_hash,
                        role=role,
                        status="active",
                        email_verified_at=datetime.now(timezone.utc),
                        terms_accepted_at=datetime.now(timezone.utc),
                    )
                    db.add(user)
                    db.flush()

                elif user.tenant_id != tenant.id:
                    raise ValueError(
                        f"{email} already belongs to another tenant."
                    )

                tenant_users[email] = user

            # Use the Coordinator as workspace creator
            coordinator = tenant_users.get(
                f"coordinator@{company['domain']}"
            )

            # Company B has no Coordinator, so its Admin creates the workspace
            if coordinator is None:
                coordinator = tenant_users[
                    f"admin@{company['domain']}"
                ]

            workspace = (
                db.query(Workspace)
                .filter(
                    Workspace.tenant_id == tenant.id,
                    Workspace.name == "Test Workspace",
                )
                .first()
            )

            if workspace is None:
                workspace = Workspace(
                    tenant_id=tenant.id,
                    name="Test Workspace",
                    description="Workspace for AC1-AC8 testing",
                    status="active",
                    created_by=coordinator.id,
                )
                db.add(workspace)
                db.flush()

            # Add users to workspace if not already members
            for user in tenant_users.values():
                membership = (
                    db.query(WorkspaceMember)
                    .filter(
                        WorkspaceMember.workspace_id == workspace.id,
                        WorkspaceMember.user_id == user.id,
                    )
                    .first()
                )

                if membership is None:
                    db.add(
                        WorkspaceMember(
                            tenant_id=tenant.id,
                            workspace_id=workspace.id,
                            user_id=user.id,
                            added_by=coordinator.id,
                        )
                    )

        db.commit()
        print("\nTest data created successfully!\n")

        for company in TEST_COMPANIES:
            for email, _, role in company["users"]:
                print(f"{email:35} {role}")

        print(f"\nShared test password: {TEST_PASSWORD}")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_test_data()
