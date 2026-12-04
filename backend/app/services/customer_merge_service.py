from app.entities.customer import Customer
from app.entities.customer_channel import CustomerChannel
from app.entities.tag import CustomerTag
from app.entities.errors import EntityNotFoundError
from app.entities.conversation import Conversation
from app.use_cases.ports import Repository


class CustomerMergeService:
    def __init__(
        self,
        customers: Repository[Customer],
        channels: Repository[CustomerChannel],
        conversations: Repository[Conversation],
        customer_tags: Repository[CustomerTag],
    ) -> None:
        self._customers = customers
        self._channels = channels
        self._conversations = conversations
        self._customer_tags = customer_tags

    async def merge(self, primary_id: str, duplicate_id: str) -> Customer:
        if primary_id == duplicate_id:
            raise ValueError("A customer cannot be merged into itself")
        primary = await self._customers.get(primary_id)
        duplicate = await self._customers.get(duplicate_id)
        if primary is None or primary.deleted:
            raise EntityNotFoundError("Customer", primary_id)
        if duplicate is None or duplicate.deleted:
            raise EntityNotFoundError("Customer", duplicate_id)

        external_ids = dict(primary.external_ids)
        if (
            primary.email is not None
            and duplicate.email is not None
            and primary.email.casefold() != duplicate.email.casefold()
        ):
            raise ValueError("Customers have conflicting email addresses")
        if (
            primary.phone is not None
            and duplicate.phone is not None
            and primary.phone != duplicate.phone
        ):
            raise ValueError("Customers have conflicting phone numbers")
        for channel, external_id in duplicate.external_ids.items():
            current_id = external_ids.get(channel)
            if current_id is not None and current_id != external_id:
                raise ValueError(
                    f"Customers have conflicting external IDs for {channel}"
                )
            external_ids[channel] = external_id

        await self._move_links(primary_id, duplicate_id)
        await self._move_conversations(primary_id, duplicate_id)
        await self._move_tags(primary_id, duplicate_id)
        updated = await self._customers.update(
            primary_id,
            {
                "email": primary.email or duplicate.email,
                "phone": primary.phone or duplicate.phone,
                "external_ids": external_ids,
            },
        )
        await self._customers.soft_delete(duplicate_id)
        return updated

    async def _move_links(self, primary_id: str, duplicate_id: str) -> None:
        while links := await self._channels.list(
            {"customer_id": duplicate_id}, limit=500
        ):
            for link in links:
                await self._channels.update(link.id, {"customer_id": primary_id})

    async def _move_conversations(
        self, primary_id: str, duplicate_id: str
    ) -> None:
        while conversations := await self._conversations.list(
            {"customer_id": duplicate_id}, limit=500
        ):
            for conversation in conversations:
                await self._conversations.update(
                    conversation.id, {"customer_id": primary_id}
                )

    async def _move_tags(self, primary_id: str, duplicate_id: str) -> None:
        while relations := await self._customer_tags.list(
            {"customer_id": duplicate_id, "deleted": False}, limit=500
        ):
            for relation in relations:
                existing = await self._customer_tags.find_one(
                    {
                        "customer_id": primary_id,
                        "tag_id": relation.tag_id,
                        "deleted": False,
                    }
                )
                if existing is None:
                    await self._customer_tags.update(
                        relation.id, {"customer_id": primary_id}
                    )
                else:
                    await self._customer_tags.soft_delete(relation.id)