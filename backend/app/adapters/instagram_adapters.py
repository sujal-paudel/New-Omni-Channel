from app.adapters.meta_webhook import MetaWebhookAdapter, ProviderInboundMessage


class InstagramWebhookAdapter(MetaWebhookAdapter):
    expected_object = "instagram"

    def parse(self, payload: object) -> list[ProviderInboundMessage]:
        return self.parse_payload(payload)