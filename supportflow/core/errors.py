class SupportFlowError(Exception):
    code = "error"
    status = 400

    def __init__(self, message: str, details: object = None):
        super().__init__(message)
        self.message = message
        self.details = details


class ValidationError(SupportFlowError):
    code = "validation_error"
    status = 422


class NotFoundError(SupportFlowError):
    code = "not_found"
    status = 404


class ConflictError(SupportFlowError):
    code = "conflict"
    status = 409


class PermissionDenied(SupportFlowError):
    code = "forbidden"
    status = 403


class AuthError(SupportFlowError):
    code = "unauthorized"
    status = 401


class RateLimited(SupportFlowError):
    code = "rate_limited"
    status = 429
