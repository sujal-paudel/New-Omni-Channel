from .base import ChannelProvider


class ChannelRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, ChannelProvider] = {}

    def register(self, name: str, provider: ChannelProvider) -> None:
        self._providers[name] = provider

    def get(self, name: str) -> ChannelProvider | None:
        return self._providers.get(name)
