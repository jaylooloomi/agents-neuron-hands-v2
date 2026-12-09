"""錯誤類型。每個錯誤有穩定的英文 code、HTTP 狀態與是否可重試。"""

from __future__ import annotations

from typing import Any


class HandsError(Exception):
    code = "internal_error"
    http_status = 500
    retryable = False

    def __init__(self, message: str, *, details: Any = None):
        super().__init__(message)
        self.message = message
        self.details = details

    def to_dict(self) -> dict:
        body: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }
        if self.details is not None:
            body["details"] = self.details
        return body


class InvalidInput(HandsError):
    code = "invalid_input"
    http_status = 400


class NotFound(HandsError):
    code = "not_found"
    http_status = 404


class VersionConflict(HandsError):
    code = "version_conflict"
    http_status = 409


class RequestConflict(HandsError):
    """同一個 request_id 被用在不同內容的請求上。"""

    code = "request_id_conflict"
    http_status = 409


class DuplicateContent(HandsError):
    """更新後的內容會與另一筆成果完全相同。"""

    code = "duplicate_content"
    http_status = 409


class Busy(HandsError):
    code = "busy"
    http_status = 503
    retryable = True


class IncompatibleDatabase(HandsError):
    code = "incompatible_database"
    http_status = 500


class SetupError(HandsError):
    code = "setup_error"
    http_status = 500


class SyncError(HandsError):
    code = "sync_error"
    http_status = 502
    retryable = True
