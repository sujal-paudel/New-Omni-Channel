from app.adapters.meta_webhook import MetaWebhookAdapter, ProviderInboundMessage


class MessengerWebhookAdapter(MetaWebhookAdapter):
    expected_object = "page"

    def parse(self, payload: object) -> list[ProviderInboundMessage]:
        return self.parse_payload(payload)