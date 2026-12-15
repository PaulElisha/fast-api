import asyncio
import logging
from collections.abc import Callable
from typing import TypeVar

from sqlalchemy import Executable
from sqlalchemy.ext.asyncio import AsyncConnection
from typing_extensions import Awaitable

from config.db_config import engine, metadata

SEED_ROWS = [
  {
    "todo": "Review and finalize Q3 project proposal",
    "description": "Go through the draft proposal section by section, check the budget figures against the latest spreadsheet, incorporate feedback from the team meeting, and send the final version to stakeholders for approval by end of day Friday.",
  },
  {
    "todo": "Sync PostgreSQL todos sequence and verify POST /api/v1/todos/ endpoint",
    "description": "Run the setval query to align todos_id_seq with the maximum existing id, remove temporary debug print statements from create_todo, and test creating a new todo item.",
  },
  {
    "todo": "Verify POST /api/v1/todos/ without an explicit id and clean up debug logs",
    "description": "Send a POST request to /api/v1/todos/ omitting id to confirm todos_id_seq generates the next primary key, then remove temporary print statements from create_todo.",
  },
  {
    "todo": "Set Up Project Repository",
    "description": "Create a new Git repository, add a README, and push the initial commit to the remote host.",
  },
  {
    "todo": "Write Project Requirements Document",
    "description": "Draft a document outlining the project scope, goals, deliverables, and success criteria.",
  },
  {
    "todo": "Design Database Schema",
    "description": "Define tables, relationships, indexes, and constraints needed to support the application's data model.",
  },
  {
    "todo": "Build User Authentication",
    "description": "Implement sign-up, login, logout, and password reset flows with secure password hashing.",
  },
  {
    "todo": "Integrate Payment Gateway",
    "description": "Connect a payment provider (e.g., Stripe) to handle subscriptions and one-time payments.",
  },
  {
    "todo": "Write Unit Tests for Core Modules",
    "description": "Add test coverage for the main business logic, targeting at least 80% coverage.",
  },
  {
    "todo": "Fix Responsive Layout Bugs",
    "description": "Resolve UI issues on mobile and tablet breakpoints, including overflow and tap-target sizing.",
  },
  {
    "todo": "Set Up CI/CD Pipeline",
    "description": "Configure automated builds, tests, and deployment on every push to the main branch.",
  },
  {
    "todo": "Prepare Release Notes",
    "description": "Summarize new features, bug fixes, and breaking changes for the upcoming version release.",
  },
]

logger = logging.getLogger(__name__)

T = TypeVar("T")


class Tx:
  def __init__(self, conn: AsyncConnection):
    self.conn = conn

  async def query_one(self, statement: Executable):
    result = await self.conn.execute(statement)
    return result.mappings().first()

  async def query_all(self, statement: Executable):
    result = await self.conn.execute(statement)
    return result.mappings().all()

  async def execute(self, statement: Executable):
    return await self.conn.execute(statement)


class Database:
  def __init__(self, engine):
    self.engine = engine

  async def query_one(
    self,
    statement: Executable,
  ):
    async with self.engine.begin() as conn:
      result = await conn.execute(statement)
      return result.mappings().first()

  async def query_all(
    self,
    statement: Executable,
  ):
    async with self.engine.begin() as conn:
      result = await conn.execute(statement)
      return result.mappings().all()

  async def execute(
    self,
    statement: Executable,
  ):
    async with self.engine.begin() as conn:
      return await conn.execute(statement)

  async def transaction(self, fn: Callable[[Tx], Awaitable[T]]) -> T:
    async with self.engine.begin() as conn:
      tx = Tx(conn)
      return await fn(tx)


db = Database(engine)


async def seed_db() -> None:
  # stmt = pg_insert(todos).values(SEED_ROWS)

  # upsert = stmt.on_conflict_do_update(
  #   index_elements=[todos.c.id],
  #   set_={
  #     "todo": stmt.excluded.todo,
  #     "description": stmt.excluded.description,
  #     "updated_at": func.now(),
  #   },
  #   where=(
  #     (todos.c.todo != stmt.excluded.todo)
  #     | (todos.c.description != stmt.excluded.description)
  #   ),
  # )

  import module.auth.schema
  import module.todo.schema
  import module.user.schema

  _ = (module.auth.schema, module.user.schema, module.todo.schema)

  async with engine.begin() as conn:
    print("Tables in metadata:", list(metadata.tables.keys()))
    await conn.run_sync(metadata.create_all)
    # result = await conn.execute(upsert)
    logger.info(
      "seed upsert affected %s row(s)",
      # result.rowcount,
    )


if __name__ == "__main__":
  asyncio.run(seed_db())
