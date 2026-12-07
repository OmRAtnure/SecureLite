from alembic import context
from backend.database import engine, verify_migration_target
from backend.models import Base


if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine().begin() as connection:
        verify_migration_target(connection, context.get_x_argument(as_dictionary=True).get("target", ""))
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
