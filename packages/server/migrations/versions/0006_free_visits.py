"""Allow free requests alongside existing point rewards."""

import sqlalchemy as sa
from alembic import op

revision = "0006_free_visits"
down_revision = "0005_atlas"


def upgrade():
    conn = op.get_bind()
    condition = "amount BETWEEN 0 AND 20"
    if conn.dialect.name == "sqlite":
        # The original unnamed constraint is omitted by Alembic's SQLite copy.
        # Child rows refer to this table, so check all links before committing.
        with op.get_context().autocommit_block():
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
            try:
                conn.exec_driver_sql("BEGIN IMMEDIATE")
                with op.batch_alter_table("visit_tasks", recreate="always") as batch:
                    batch.create_check_constraint("ck_visit_amount", condition)
                if conn.exec_driver_sql("PRAGMA foreign_key_check").first():
                    raise RuntimeError("Invalid reference after rebuilding visit_tasks")
                conn.exec_driver_sql("COMMIT")
            except Exception:
                conn.exec_driver_sql("ROLLBACK")
                raise
            finally:
                conn.exec_driver_sql("PRAGMA foreign_keys=ON")
    else:
        for chk in sa.inspect(conn).get_check_constraints("visit_tasks"):
            if "amount" in chk["sqltext"]:
                op.drop_constraint(chk["name"], "visit_tasks", type_="check")
        op.create_check_constraint("ck_visit_amount", "visit_tasks", condition)
