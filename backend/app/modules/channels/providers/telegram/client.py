import httpx


class TelegramClient:
    def __init__(self, bot_token: str) -> None:
        self.bot_token = bot_token
