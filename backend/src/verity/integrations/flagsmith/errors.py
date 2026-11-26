"""Errors raised by the Flagsmith integration. Messages never contain credentials."""


class FlagsmithError(Exception):
    """Base class for Flagsmith integration errors."""


class FlagsmithUnreachable(FlagsmithError):
    """The Flagsmith API could not be contacted (network error or timeout)."""


class FlagsmithAuthError(FlagsmithError):
    """The API answered 401/403.

    For experimentation endpoints a 403 is ambiguous: Flagsmith's ``ExperimentationPermission``
    also denies access when ``EXPERIMENTATION_ENABLED`` is not true or the caller is not an
    administrator of the environment.
    """


class FlagsmithNotFound(FlagsmithError):
    """The API answered 404 (unknown environment key, path, or experiment)."""


class FlagsmithAPIError(FlagsmithError):
    """Any other unexpected HTTP status."""


class FlagsmithParseError(FlagsmithError):
    """A response did not have the shape Verity expects."""
