"""Errors any layer may raise and any adapter may translate."""


class AppError(Exception):
    """Base class for errors this application raises on purpose."""


class NotFoundError(AppError):
    """The thing that was asked for does not exist."""


class InvalidRequestError(AppError):
    """What was asked for cannot be done as it was asked."""
