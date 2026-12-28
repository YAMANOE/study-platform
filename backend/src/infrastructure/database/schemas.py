"""The PostgreSQL schemas, one per module boundary (D200, D250)."""

from sqlalchemy import Connection, MetaData, event, text

MODULE_SCHEMAS: tuple[str, ...] = (
    "s01_identity",
    "s02_schools",
    "s03_finance",
    "s04_entitlements",
    "s05_library",
    "s06_content_prep",
    "s07_quality",
    "s08_practice",
    "s09_exams",
    "s10_assistant",
    "s11_progress",
    "s12_agent_ops",
    "s13_support",
    "s14_messaging",
    "s15_marketing",
    "s16_admin",
)


def create_schemas_before_tables(metadata: MetaData) -> None:
    """Make ``metadata.create_all`` create the module schemas first, as the migrations do."""

    def create_schemas(target: MetaData, connection: Connection, **options: object) -> None:
        if connection.dialect.name != "postgresql":
            return

        for schema in MODULE_SCHEMAS:
            connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))

    event.listen(metadata, "before_create", create_schemas)
