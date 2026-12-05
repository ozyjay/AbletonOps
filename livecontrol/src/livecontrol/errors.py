"""Errors shared by the CLI, application and backend."""


class LiveControlError(Exception):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.details = details
