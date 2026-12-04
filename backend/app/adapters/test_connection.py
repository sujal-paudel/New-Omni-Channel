import asyncio

from app.adapters.rushdb_repo import RushDBClientProvider


async def main() -> None:
    connected = await RushDBClientProvider().ping()
    if not connected:
        raise ConnectionError("RushDB ping returned an unsuccessful response")
    print("RushDB connection successful")


if __name__ == "__main__":
    asyncio.run(main())