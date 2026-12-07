from nimbus import NimbusClient

from app.config import settings

client = NimbusClient(api_key=settings.NIMBUS_KEY)


def generate_description(product):
    """Generate a short marketing description for a product."""
    model_name = f"nimbus-chat-{settings.DESCRIPTION_MODEL_VERSION}"
    return client.complete(
        model=model_name,
        prompt=f"Write a two-line product description for: {product.name}",
    )
