from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings

# SQLite connection args for multi-threaded FastAPI concurrency
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def initialize_database():
    """Create tables and add nullable attribution fields to existing telemetry."""
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        columns = {column["name"] for column in inspect(connection).get_columns("electricity_telemetry")}
        if "asset_id" not in columns:
            connection.execute(text(
                "ALTER TABLE electricity_telemetry ADD COLUMN asset_id VARCHAR(50) "
                "REFERENCES assets(id) ON DELETE SET NULL"
            ))
        if "model_features" not in columns:
            connection.execute(text("ALTER TABLE electricity_telemetry ADD COLUMN model_features TEXT"))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_electricity_telemetry_asset_id ON electricity_telemetry (asset_id)"
        ))


def get_db():
    """FastAPI dependency for database session lifecycle."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
