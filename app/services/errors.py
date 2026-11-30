class ServiceError(Exception):
    """Business-rule failure with a user-facing message."""


class NotFound(ServiceError):
    pass


class Ambiguous(ServiceError):
    pass


class ValidationFailed(ServiceError):
    pass
