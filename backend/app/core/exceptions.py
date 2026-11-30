"""Domain errors. The app's exception handler turns these into HTTP responses."""


class AppError(Exception):
    """Base class. `str(err)` is safe to show to the user."""

    status_code = 500


class NotFoundError(AppError):
    status_code = 404


class InvalidInputError(AppError):
    status_code = 400


class UnauthorizedError(AppError):
    status_code = 401


class ServiceUnavailableError(AppError):
    status_code = 503
