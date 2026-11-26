from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateColumn

from core.db import metadata


def ensure_columns(engine):
    """为既有演示库补齐后加的列（create_all 只建表不补列）。"""
    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            if table.name not in existing:
                continue
            present = {col['name'] for col in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in present:
                    continue
                ddl = str(CreateColumn(column).compile(dialect=engine.dialect))
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {ddl}'))
