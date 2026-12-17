
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c81d0f6a4b21"
down_revision = "a7414b90d821"
branch_labels = None
depends_on = None


def upgrade():
    # --------------------------------------------------
    # 1. Add soft-delete support to links
    # --------------------------------------------------
    op.add_column(
        "links",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --------------------------------------------------
    # 2. Create link shares
    # --------------------------------------------------
    op.create_table(
        "link_shares",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id"),
            nullable=False,
        ),
        sa.Column("link_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "shared_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "link_id"],
            ["links.tenant_id", "links.id"],
            ondelete="CASCADE",
            name="fk_link_shares_link_tenant",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["users.tenant_id", "users.id"],
            ondelete="CASCADE",
            name="fk_link_shares_user_tenant",
        ),
        sa.UniqueConstraint(
            "link_id",
            "user_id",
            name="uq_link_share",
        ),
    )

    op.create_index(
        "ix_link_shares_user_expiry",
        "link_shares",
        ["user_id", "expires_at"],
    )

    # --------------------------------------------------
    # 3. Create click records
    # --------------------------------------------------
    op.create_table(
        "clicks",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
        ),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("link_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "clicked_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("referrer", sa.Text(), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("ip_hash", sa.String(64), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id", "link_id"],
            ["links.tenant_id", "links.id"],
            ondelete="CASCADE",
            name="fk_clicks_link_tenant",
        ),
    )

    op.create_index(
        "ix_clicks_link_clicked_at",
        "clicks",
        ["link_id", "clicked_at"],
    )

    # --------------------------------------------------
    # 4. Enable RLS
    # --------------------------------------------------
    # FORCE ensures table owners are also subject to RLS.
    for table in (
        "workspaces",
        "workspace_members",
        "links",
        "link_shares",
        "invitations",
        "clicks",
    ):
        op.execute(
            f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'
        )
        op.execute(
            f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'
        )

    # --------------------------------------------------
    # 5. Workspace policies
    # Only Coordinators can manage workspaces.
    # --------------------------------------------------
    op.execute("""
        CREATE POLICY workspaces_select_tenant
        ON workspaces
        FOR SELECT
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY workspaces_insert_coordinator
        ON workspaces
        FOR INSERT
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND current_setting('snip.role', true) = 'Coordinator'
        )
    """)

    op.execute("""
        CREATE POLICY workspaces_update_coordinator
        ON workspaces
        FOR UPDATE
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND current_setting('snip.role', true) = 'Coordinator'
        )
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY workspaces_delete_coordinator
        ON workspaces
        FOR DELETE
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND current_setting('snip.role', true) = 'Coordinator'
        )
    """)

    # --------------------------------------------------
    # 6. Workspace member policies
    # --------------------------------------------------
    op.execute("""
        CREATE POLICY workspace_members_select_tenant
        ON workspace_members
        FOR SELECT
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY workspace_members_insert_coordinator
        ON workspace_members
        FOR INSERT
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND current_setting('snip.role', true) = 'Coordinator'
        )
    """)

    op.execute("""
        CREATE POLICY workspace_members_delete_coordinator
        ON workspace_members
        FOR DELETE
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND current_setting('snip.role', true) = 'Coordinator'
        )
    """)

    # --------------------------------------------------
    # 7. Link policies
    # Members can update/delete only their own links.
    # Coordinators can manage links within their tenant.
    # --------------------------------------------------
    op.execute("""
        CREATE POLICY links_select_tenant
        ON links
        FOR SELECT
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY links_insert_tenant
        ON links
        FOR INSERT
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND created_by::text =
            current_setting('snip.user_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY links_update_owner_or_coordinator
        ON links
        FOR UPDATE
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND (
                current_setting('snip.role', true) = 'Coordinator'
                OR created_by::text =
                   current_setting('snip.user_id', true)
            )
        )
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY links_delete_owner_or_coordinator
        ON links
        FOR DELETE
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND (
                current_setting('snip.role', true) = 'Coordinator'
                OR created_by::text =
                   current_setting('snip.user_id', true)
            )
        )
    """)

    # --------------------------------------------------
    # 8. Link share policies
    # --------------------------------------------------
    op.execute("""
        CREATE POLICY link_shares_select_tenant
        ON link_shares
        FOR SELECT
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY link_shares_insert_owner_or_coordinator
        ON link_shares
        FOR INSERT
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND (
                current_setting('snip.role', true) = 'Coordinator'
                OR EXISTS (
                    SELECT 1
                    FROM links l
                    WHERE l.id = link_shares.link_id
                    AND l.tenant_id = link_shares.tenant_id
                    AND l.created_by::text =
                        current_setting('snip.user_id', true)
                )
            )
        )
    """)

    op.execute("""
        CREATE POLICY link_shares_update_owner_or_coordinator
        ON link_shares
        FOR UPDATE
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND (
                current_setting('snip.role', true) = 'Coordinator'
                OR EXISTS (
                    SELECT 1
                    FROM links l
                    WHERE l.id = link_shares.link_id
                    AND l.tenant_id = link_shares.tenant_id
                    AND l.created_by::text =
                        current_setting('snip.user_id', true)
                )
            )
        )
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY link_shares_delete_owner_or_coordinator
        ON link_shares
        FOR DELETE
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
            AND (
                current_setting('snip.role', true) = 'Coordinator'
                OR EXISTS (
                    SELECT 1
                    FROM links l
                    WHERE l.id = link_shares.link_id
                    AND l.tenant_id = link_shares.tenant_id
                    AND l.created_by::text =
                        current_setting('snip.user_id', true)
                )
            )
        )
    """)

    # --------------------------------------------------
    # 9. Invitation policies
    # --------------------------------------------------
    op.execute("""
        CREATE POLICY invitations_select_tenant
        ON invitations
        FOR SELECT
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY invitations_insert_tenant
        ON invitations
        FOR INSERT
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY invitations_update_tenant
        ON invitations
        FOR UPDATE
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    # --------------------------------------------------
    # 10. Click policies
    # Click reads are tenant-scoped.
    # Public redirect requests do not receive a tenant
    # session context, so click insertion is not exposed
    # through a permissive public INSERT policy here.
    # --------------------------------------------------
    op.execute("""
        CREATE POLICY clicks_select_tenant
        ON clicks
        FOR SELECT
        USING (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    op.execute("""
        CREATE POLICY clicks_insert_tenant
        ON clicks
        FOR INSERT
        WITH CHECK (
            tenant_id::text =
            current_setting('snip.tenant_id', true)
        )
    """)

    # --------------------------------------------------
    # 11. Public short-link lookup
    # This function allows lookup without a tenant session.
    # It returns deleted_at so the endpoint can reject
    # soft-deleted links.
    # --------------------------------------------------
    op.execute("""
        CREATE OR REPLACE FUNCTION snip_public_link_lookup(p_code text)
        RETURNS TABLE(
            id uuid,
            tenant_id uuid,
            destination_url text,
            deleted_at timestamptz
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
            SELECT
                l.id,
                l.tenant_id,
                l.destination_url,
                l.deleted_at
            FROM public.links l
            WHERE l.short_code = p_code
            LIMIT 1
        $$
    """)

    op.execute("""
        REVOKE ALL ON FUNCTION snip_public_link_lookup(text)
        FROM PUBLIC
    """)

    op.execute("""
        GRANT EXECUTE ON FUNCTION snip_public_link_lookup(text)
        TO PUBLIC
    """)

    # --------------------------------------------------
    # 12. Invitation lookup
    # Allows token lookup without exposing the invitations
    # table directly to unauthenticated requests.
    # --------------------------------------------------
    op.execute("""
        CREATE OR REPLACE FUNCTION snip_invitation_lookup(p_token_hash text)
        RETURNS TABLE(id uuid, tenant_id uuid)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
            SELECT i.id, i.tenant_id
            FROM public.invitations i
            WHERE i.token_hash = p_token_hash
            LIMIT 1
        $$
    """)

    op.execute("""
        REVOKE ALL ON FUNCTION snip_invitation_lookup(text)
        FROM PUBLIC
    """)

    op.execute("""
        GRANT EXECUTE ON FUNCTION snip_invitation_lookup(text)
        TO PUBLIC
    """)


def downgrade():
    # Remove lookup functions.
    op.execute(
        "DROP FUNCTION IF EXISTS snip_invitation_lookup(text)"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS snip_public_link_lookup(text)"
    )

    # Remove RLS policies.
    policy_names = [
        "workspaces_select_tenant",
        "workspaces_insert_coordinator",
        "workspaces_update_coordinator",
        "workspaces_delete_coordinator",
        "workspace_members_select_tenant",
        "workspace_members_insert_coordinator",
        "workspace_members_delete_coordinator",
        "links_select_tenant",
        "links_insert_tenant",
        "links_update_owner_or_coordinator",
        "links_delete_owner_or_coordinator",
        "link_shares_select_tenant",
        "link_shares_insert_owner_or_coordinator",
        "link_shares_update_owner_or_coordinator",
        "link_shares_delete_owner_or_coordinator",
        "invitations_select_tenant",
        "invitations_insert_tenant",
        "invitations_update_tenant",
        "clicks_select_tenant",
        "clicks_insert_tenant",
    ]

    tables = (
        "workspaces",
        "workspace_members",
        "links",
        "link_shares",
        "invitations",
        "clicks",
    )

    for table in tables:
        for policy in policy_names:
            op.execute(
                f'DROP POLICY IF EXISTS "{policy}" ON "{table}"'
            )

        op.execute(
            f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY'
        )
        op.execute(
            f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY'
        )

    # Drop dependent tables and indexes.
    op.drop_index(
        "ix_clicks_link_clicked_at",
        table_name="clicks",
    )
    op.drop_table("clicks")

    op.drop_index(
        "ix_link_shares_user_expiry",
        table_name="link_shares",
    )
    op.drop_table("link_shares")

    # Remove the composite unique constraint after dependent
    # foreign keys have been dropped.

    op.drop_column("links", "deleted_at")
