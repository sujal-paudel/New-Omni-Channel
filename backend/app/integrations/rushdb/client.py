def create_rushdb_client(api_key: str, engine_url: str | None = None, **options):
    from rushdb import RushDB

    if api_key:
        return RushDB(api_key)
    return RushDB(options.pop("engine_token", "local-token"), direct=True, engine_url=engine_url, **options)
