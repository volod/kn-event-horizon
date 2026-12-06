"""Derive each next page request from the previous captured page.

The same derivation runs during acquisition and replay, so a replay knows from the retained pages
alone whether the listing was complete. `next_link` and `cursor` read a dotted `response_field`
from the JSON page; `page` and `offset` stop at an empty or short page. A next link must keep the
endpoint's origin, so credentials and robots checks never move to another host.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from kn.engine.http.policy import HttpPolicy, checked_url, origin
from kn.engine.outcomes import RunFailure

type Strategy = Literal["next_link", "cursor", "page", "offset"]
FIRST_PAGE = 1


@dataclass(frozen=True, slots=True)
class Pagination:
    strategy: Strategy
    response_field: tuple[str, ...] = ()
    parameter: str | None = None
    page_size_parameter: str | None = None
    page_size: int | None = None

    @classmethod
    def from_access(cls, access: dict[str, Any]) -> "Pagination | None":
        declared = access.get("pagination")
        if declared is None:
            return None
        field = declared.get("response_field")
        return cls(
            declared["strategy"],
            tuple(field.split(".")) if field else (),
            declared.get("parameter"),
            declared.get("page_size_parameter"),
            declared.get("page_size"),
        )

    def first(self, endpoint: str) -> str:
        url = self._sized(httpx.URL(endpoint))
        if self.strategy == "page":
            url = url.copy_set_param(self._parameter, str(FIRST_PAGE))
        elif self.strategy == "offset":
            url = url.copy_set_param(self._parameter, "0")
        return str(url)

    def next(
        self,
        policy: HttpPolicy,
        endpoint: str,
        current: str,
        number: int,
        body: bytes,
        count: Callable[[bytes], int],
    ) -> str | None:
        """The URL of page `number + 1`, or None when page `number` ends the listing.

        Raises `RunFailure` when the page cannot be read or names a request outside the origin.
        """
        base = httpx.URL(current)
        if self.strategy in {"next_link", "cursor"}:
            value = self._field(body)
            if value is None:
                return None
            if self.strategy == "cursor":
                return str(base.copy_set_param(self._parameter, value))
            target = checked_url(policy, value, base)
            if origin(target) != origin(httpx.URL(endpoint)):
                raise RunFailure("permission_denied", "blocked")
            return str(target)
        records = count(body)
        if records == 0 or (self.page_size is not None and records < self.page_size):
            return None
        if self.strategy == "page":
            return str(base.copy_set_param(self._parameter, str(FIRST_PAGE + number)))
        if self.page_size is None:
            raise RunFailure("integrity_lost")
        return str(base.copy_set_param(self._parameter, str(number * self.page_size)))

    @property
    def _parameter(self) -> str:
        if self.parameter is None:
            raise RunFailure("integrity_lost")
        return self.parameter

    def _sized(self, url: httpx.URL) -> httpx.URL:
        if self.page_size_parameter is None or self.page_size is None:
            return url
        return url.copy_set_param(self.page_size_parameter, str(self.page_size))

    def _field(self, body: bytes) -> str | None:
        try:
            value: Any = json.loads(body.decode("utf-8"))
        except (ValueError, RecursionError):
            raise RunFailure("payload_invalid") from None
        for name in self.response_field:
            if value is None:
                return None
            if not isinstance(value, dict):
                raise RunFailure("payload_invalid")
            value = value.get(name)
        if value is None or value == "":
            return None
        if isinstance(value, bool) or not isinstance(value, str | int):
            raise RunFailure("payload_invalid")
        return str(value)
