from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from config.env import settings

metadata = MetaData()
engine: AsyncEngine = create_async_engine(settings.DB_URL)
