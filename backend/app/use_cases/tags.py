from __future__ import annotations

import asyncio

from app.entities.customer import Customer
from app.entities.errors import EntityNotFoundError
from app.entities.tag import CustomerTag, Tag
from app.use_cases.ports import Repository


class TagUseCase:
    def __init__(
        self,
        tags: Repository[Tag],
        customer_tags: Repository[CustomerTag],
        customers: Repository[Customer],
    ) -> None:
        self._tags = tags
        self._customer_tags = customer_tags
        self._customers = customers

    async def list(self) -> list[Tag]:
        return await self._tags.list(limit=500)

    async def create(self, tag: Tag) -> Tag:
        return await self._tags.create(tag)

    async def list_for_customer(self, customer_id: str) -> list[Tag]:
        customer = await self._customers.get(customer_id)
        if customer is None or customer.deleted:
            raise EntityNotFoundError("Customer", customer_id)
        relations = await self._customer_tags.list(
            {"customer_id": customer_id, "deleted": False}, limit=500
        )
        tags = await asyncio.gather(
            *(self._tags.get(relation.tag_id) for relation in relations)
        )
        return [tag for tag in tags if tag is not None]

    async def assign(self, customer_id: str, tag_id: str) -> CustomerTag:
        customer = await self._customers.get(customer_id)
        if customer is None or customer.deleted:
            raise EntityNotFoundError("Customer", customer_id)
        tag = await self._tags.get(tag_id)
        if tag is None:
            raise EntityNotFoundError("Tag", tag_id)
        existing = await self._customer_tags.find_one(
            {
                "customer_id": customer_id,
                "tag_id": tag_id,
                "deleted": False,
            }
        )
        if existing is not None:
            return existing
        return await self._customer_tags.create(
            CustomerTag(customer_id=customer_id, tag_id=tag_id)
        )

    async def remove(self, customer_id: str, tag_id: str) -> None:
        relation = await self._customer_tags.find_one(
            {
                "customer_id": customer_id,
                "tag_id": tag_id,
                "deleted": False,
            }
        )
        if relation is None:
            raise EntityNotFoundError("CustomerTag", f"{customer_id}:{tag_id}")
        await self._customer_tags.soft_delete(relation.id)
