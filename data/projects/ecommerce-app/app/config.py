import os


class Settings:
    PAYSURE_KEY = os.getenv("PAYSURE_KEY", "")
    NIMBUS_KEY = os.getenv("NIMBUS_KEY", "")
    # Major version of the Nimbus chat model used for product descriptions.
    DESCRIPTION_MODEL_VERSION = "3"


settings = Settings()
