"""Errors shared by the model adapters and the transport under them."""


class ModelError(Exception):
    """The model call failed in a way the run cannot recover from."""
