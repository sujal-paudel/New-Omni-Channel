from app.entities.customer import Customer, LiveChatVisitor
from app.entities.errors import EntityNotFoundError
from app.use_cases.ports import SearchRepository


class CustomerUseCase:
    def __init__(self, customers: SearchRepository[Customer]) -> None:
        self._customers = customers

    async def list(
        self, *, query: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[Customer]:
        if query:
            return await self._customers.search(
                query, {"deleted": False}, limit=limit, offset=offset
            )
        return await self._customers.list({"deleted": False}, limit=limit, offset=offset)

    async def get(self, customer_id: str) -> Customer:
        customer = await self._customers.get(customer_id)
        if customer is None or customer.deleted:
            raise EntityNotFoundError("Customer", customer_id)
        return customer

    async def create(self, customer: Customer) -> Customer:
        return await self._customers.create(customer)

    async def create_live_chat_visitor(
        self, visitor: LiveChatVisitor
    ) -> Customer:
        customer = Customer(
            id=visitor.id,
            name=visitor.name,
            email=visitor.email,
            phone=visitor.phone,
        )
        return await self._customers.create(customer)

    async def update(
        self, customer_id: str, changes: dict[str, object]
    ) -> Customer:
        customer = await self.get(customer_id)
        return await self._customers.update(customer.id, changes)

    async def archive(self, customer_id: str) -> Customer:
        customer = await self.get(customer_id)
        return await self._customers.soft_delete(customer.id)