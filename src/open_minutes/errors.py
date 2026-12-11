class OpenMinutesError(RuntimeError):
    """A user-facing failure: bad input, missing tool, rejected API call."""


class TranscriptionError(OpenMinutesError):
    """Raised when a recording cannot be prepared or transcribed."""
