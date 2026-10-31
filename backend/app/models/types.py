"""
Database-agnostic type helpers.

Provides GUID — a UUID type that works with both:
- PostgreSQL (uses native UUID column type)
- SQLite (stores as VARCHAR(36) for testing)

Usage in models:
    from app.models.types import GUID
    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
"""
import uuid
from sqlalchemy import String, TypeDecorator, Dialect
from sqlalchemy.dialects.postgresql import UUID as PG_UUID


class GUID(TypeDecorator):
    """
    Platform-independent GUID type.

    - PostgreSQL: native UUID
    - SQLite / others: VARCHAR(36)
    """
    impl = String(36)
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(String(36))

    def process_bind_param(self, value, dialect: Dialect):
        if value is None:
            return value
        if dialect.name == "postgresql":
            return str(value) if isinstance(value, uuid.UUID) else value
        return str(value)

    def process_result_value(self, value, dialect: Dialect):
        if value is None:
            return value
        if not isinstance(value, uuid.UUID):
            try:
                return uuid.UUID(str(value))
            except (ValueError, AttributeError):
                return value
        return value
