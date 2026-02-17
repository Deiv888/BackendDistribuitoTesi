from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base 
from .config import settings

# Stringa di connessione: "postgresql+asyncpg"
SQLALCHEMY_DATABASE_URL = f'postgresql+asyncpg://{settings.DATABASE_USERNAME}:{settings.DATABASE_PASSWORD}@{settings.DATABASE_HOSTNAME}:{settings.DATABASE_PORT}/{settings.DATABASE_NAME}'

# Creazione del motore ASINCRONO con gli STESSI parametri del sincrono
engine = create_async_engine(
    SQLALCHEMY_DATABASE_URL,
    echo=False,              #
    pool_size=20,           # STESSO del sincrono
    max_overflow=20,        # STESSO del sincrono
    pool_timeout=30,        # STESSO del sincrono
    pool_recycle=1800,
    pool_pre_ping=True      # STESSO del sincrono
)

# Configurazione della Sessione
SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autoflush=False,
    autocommit=False,       #
    expire_on_commit=False  #
)

Base = declarative_base()

# Dependency Injection
async def get_db():
    async with SessionLocal() as session:
        yield session