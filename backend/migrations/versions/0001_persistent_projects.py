"""Create project, analysis, layout, recommendation and storage tables.

Revision ID: 0001_persistent_projects
Revises:
Create Date: 2026-12-22
"""

from alembic import op
import sqlalchemy as sa
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql


revision = "0001_persistent_projects"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "user_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), unique=True),
        sa.Column("full_name", sa.String(200)),
        sa.Column("profile_data", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["id"], ["auth.users.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("location", sa.String(300)),
        sa.Column("intended_land_use", sa.String(100)),
        sa.Column("input_method", sa.String(30)),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("selected_layout_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["owner_id"], ["user_profiles.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_projects_owner_id", "projects", ["owner_id"])
    op.create_index("ix_projects_owner_updated", "projects", ["owner_id", "updated_at"])

    op.create_table(
        "land_boundaries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("original_coordinates", postgresql.JSONB(), nullable=False),
        sa.Column("source_crs", sa.String(30), nullable=False, server_default="EPSG:4326"),
        sa.Column("geographic_geometry", Geometry("POLYGON", srid=4326, spatial_index=False), nullable=False),
        sa.Column("local_coordinates", postgresql.JSONB(), nullable=False),
        sa.Column("local_geometry", Geometry("POLYGON", srid=0, spatial_index=False), nullable=False),
        sa.Column("projection_metadata", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("area", sa.Float(), nullable=False),
        sa.Column("perimeter", sa.Float(), nullable=False),
        sa.Column("boundary_source", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_land_boundaries_geographic_geometry",
        "land_boundaries",
        ["geographic_geometry"],
        postgresql_using="gist",
    )
    op.create_index(
        "ix_land_boundaries_local_geometry",
        "land_boundaries",
        ["local_geometry"],
        postgresql_using="gist",
    )

    op.create_table(
        "land_analyses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("classification", postgresql.JSONB(), nullable=False),
        sa.Column("shape_category", sa.String(80)),
        sa.Column("is_convex", sa.Boolean()),
        sa.Column("metrics", postgresql.JSONB(), nullable=False),
        sa.Column("explanations", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "planning_preferences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("planning_mode", sa.String(30), nullable=False, server_default="automatic"),
        sa.Column("plot_width", sa.Float()),
        sa.Column("plot_length", sa.Float()),
        sa.Column("road_width", sa.Float(), nullable=False, server_default="4.0"),
        sa.Column("setback_distance", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("open_space_percentage", sa.Float(), nullable=False, server_default="10.0"),
        sa.Column("preferred_orientation", sa.String(20), nullable=False, server_default="auto"),
        sa.Column("planning_rule_set", sa.String(100)),
        sa.Column("land_type", sa.String(100)),
        sa.Column("planning_area", sa.String(80), nullable=False, server_default="unknown"),
        sa.Column("building_preferences", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("planning_constraints", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "generated_layouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("layout_json", postgresql.JSONB(), nullable=False),
        sa.Column("generation_result", postgresql.JSONB(), nullable=False),
        sa.Column("plot_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("land_area", sa.Float(), nullable=False, server_default="0"),
        sa.Column("buildable_area", sa.Float(), nullable=False, server_default="0"),
        sa.Column("road_area", sa.Float(), nullable=False, server_default="0"),
        sa.Column("open_space_area", sa.Float(), nullable=False, server_default="0"),
        sa.Column("utilization_metrics", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(20), nullable=False, server_default="processing"),
        sa.Column("failure_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('processing', 'completed', 'failed')", name="ck_layout_generation_status"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("project_id", "version", name="uq_layout_project_version"),
    )
    op.create_index("ix_layouts_project_created", "generated_layouts", ["project_id", "created_at"])

    op.create_foreign_key(
        "fk_projects_selected_layout",
        "projects",
        "generated_layouts",
        ["selected_layout_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "layout_recommendations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("layout_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_layouts", postgresql.JSONB(), nullable=False),
        sa.Column("scores", postgresql.JSONB(), nullable=False),
        sa.Column("rankings", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("recommended_layout", sa.String(100)),
        sa.Column("explanations", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("model_version", sa.String(100)),
        sa.Column("model_provenance", sa.String(100)),
        sa.Column("method", sa.String(50)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["layout_id"], ["generated_layouts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "planning_validations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("layout_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_set", sa.String(100)),
        sa.Column("is_valid", sa.Boolean(), nullable=False),
        sa.Column("passed_constraints", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("failed_constraints", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("warnings", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("explanations", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("rule_set_source", sa.String(300)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["layout_id"], ["generated_layouts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
    )

    op.create_table(
        "project_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("layout_id", postgresql.UUID(as_uuid=True)),
        sa.Column("file_type", sa.String(30), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("bucket", sa.String(100), nullable=False),
        sa.Column("object_path", sa.String(700), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(150), nullable=False),
        sa.Column("generation_status", sa.String(20), nullable=False, server_default="completed"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["layout_id"], ["generated_layouts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("bucket", "object_path", name="uq_project_asset_object"),
    )
    op.create_index("ix_project_assets_project", "project_assets", ["project_id", "created_at"])

    _enable_owner_rls()


def _enable_owner_rls() -> None:
    op.execute("GRANT USAGE ON SCHEMA public TO authenticated")
    _create_owner_policies("user_profiles", "id = auth.uid()")
    _create_owner_policies("projects", "owner_id = auth.uid()")
    for table in (
        "land_boundaries",
        "land_analyses",
        "planning_preferences",
        "generated_layouts",
        "layout_recommendations",
        "planning_validations",
    ):
        owner_condition = (
            f"EXISTS (SELECT 1 FROM projects p "
            f"WHERE p.id = {table}.project_id AND p.owner_id = auth.uid())"
        )
        if table in {"layout_recommendations", "planning_validations"}:
            owner_condition += (
                f" AND EXISTS (SELECT 1 FROM generated_layouts g "
                f"WHERE g.id = {table}.layout_id "
                f"AND g.project_id = {table}.project_id)"
            )
        _create_owner_policies(table, owner_condition)

    project_assets_owner = (
        "EXISTS (SELECT 1 FROM projects p "
        "WHERE p.id = project_assets.project_id AND p.owner_id = auth.uid()) "
        "AND project_assets.bucket = '3D LAND' "
        "AND (project_assets.layout_id IS NULL OR EXISTS ("
        "SELECT 1 FROM generated_layouts g "
        "WHERE g.id = project_assets.layout_id "
        "AND g.project_id = project_assets.project_id)) "
        "AND ((project_assets.file_type = 'glb' AND "
        "project_assets.object_path ~ ('^' || auth.uid()::text || '/' || "
        "project_assets.project_id::text || '/layouts/[0-9a-f]{32}\\.glb$')) "
        "OR (project_assets.file_type = 'survey_csv' AND "
        "project_assets.object_path ~ ('^' || auth.uid()::text || '/' || "
        "project_assets.project_id::text || '/uploads/[0-9a-f]{32}\\.csv$')))"
    )
    _create_owner_policies("project_assets", project_assets_owner)


def _create_owner_policies(table: str, owner_condition: str) -> None:
    backend_context = "current_setting('app.vinyasa_backend', true) = 'true'"
    backend_owner_condition = f"({owner_condition}) AND {backend_context}"
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table} TO authenticated"
    )
    op.execute(
        f"CREATE POLICY {table}_owner_select ON {table} "
        f"FOR SELECT USING ({owner_condition})"
    )
    op.execute(
        f"CREATE POLICY {table}_owner_insert ON {table} "
        f"FOR INSERT WITH CHECK ({backend_owner_condition})"
    )
    op.execute(
        f"CREATE POLICY {table}_owner_update ON {table} "
        f"FOR UPDATE USING ({backend_owner_condition}) "
        f"WITH CHECK ({backend_owner_condition})"
    )
    op.execute(
        f"CREATE POLICY {table}_owner_delete ON {table} "
        f"FOR DELETE USING ({backend_owner_condition})"
    )


def downgrade() -> None:
    for table in (
        "project_assets",
        "planning_validations",
        "layout_recommendations",
    ):
        op.drop_table(table)
    op.drop_constraint(
        "fk_projects_selected_layout", "projects", type_="foreignkey"
    )
    op.drop_index("ix_layouts_project_created", table_name="generated_layouts")
    op.drop_table("generated_layouts")
    op.drop_table("planning_preferences")
    op.drop_table("land_analyses")
    op.drop_index("ix_land_boundaries_local_geometry", table_name="land_boundaries")
    op.drop_index(
        "ix_land_boundaries_geographic_geometry", table_name="land_boundaries"
    )
    op.drop_table("land_boundaries")
    op.drop_index("ix_projects_owner_updated", table_name="projects")
    op.drop_index("ix_projects_owner_id", table_name="projects")
    op.drop_table("projects")
    op.drop_table("user_profiles")
