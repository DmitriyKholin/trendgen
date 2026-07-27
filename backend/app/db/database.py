import os
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
# Для асинхронного движка SQLAlchemy нужен префикс psycopg_async
ASYNC_DB_URL = DATABASE_URL.replace("postgresql+psycopg", "postgresql+psycopg_async")

engine = create_async_engine(ASYNC_DB_URL, echo=False)
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)

Base = declarative_base()

async def get_db():
    async with async_session_maker() as session:
        yield session
