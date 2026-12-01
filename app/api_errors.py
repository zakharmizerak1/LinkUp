"""Stable API error codes with localized, display-safe messages."""
from fastapi import HTTPException


class ApiError(HTTPException):
    def __init__(self, status_code: int, code: str, detail: str, fields=None):
        super().__init__(status_code, detail)
        self.code = code
        self.fields = fields
