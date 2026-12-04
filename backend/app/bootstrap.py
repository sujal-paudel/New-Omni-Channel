import asyncio

from app.adapters.dependencies import get_rushdb_provider


async def main() -> None:
    await get_rushdb_provider().ensure_text_indexes()
    print("RushDB text indexes are ready")


if __name__ == "__main__":
    asyncio.run(main())
