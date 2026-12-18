class RedisCache:
    def __init__(self, url: str | None = None) -> None:
        self.url = url
