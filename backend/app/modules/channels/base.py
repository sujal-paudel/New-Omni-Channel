from abc import ABC, abstractmethod


class ChannelProvider(ABC):
    @abstractmethod
    async def send_message(self, conversation: dict, text: str) -> str:
        raise NotImplementedError
