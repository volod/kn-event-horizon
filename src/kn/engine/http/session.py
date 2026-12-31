"""Run one acquisition's requests on one event loop with one fetcher."""

import asyncio
from datetime import UTC, datetime

from kn.engine.http import network
from kn.engine.http.client import Fetcher, Response, Usage
from kn.engine.http.policy import HttpPolicy, Validators
from kn.engine.sampling import SamplingDecision


class Session:
    """One acquisition: pages share the robots rules, request budget and deadline."""

    def __init__(
        self,
        policy: HttpPolicy,
        endpoint: str,
        usage: Usage,
        credential: str | None,
        validators: Validators | None,
        *,
        sampling: SamplingDecision | None = None,
    ) -> None:
        self.sampling = sampling
        self._runner = asyncio.Runner()
        try:
            self._fetcher = self._runner.run(
                self._start(policy, endpoint, usage, credential, validators)
            )
        except BaseException:
            self._runner.close()
            raise

    async def _start(
        self,
        policy: HttpPolicy,
        endpoint: str,
        usage: Usage,
        credential: str | None,
        validators: Validators | None,
    ) -> Fetcher:
        fetcher = Fetcher(policy, endpoint, usage, credential, validators)
        if self.sampling is not None:
            self.sampling.check_expiry()
            remaining = (self.sampling.expires_at - datetime.now(UTC)).total_seconds()
            fetcher.deadline = min(fetcher.deadline, asyncio.get_running_loop().time() + remaining)
        return fetcher

    def fetch(self, target: str | None = None) -> Response:
        return self._runner.run(self._fetch(target))

    async def _fetch(self, target: str | None) -> Response:
        try:
            async with asyncio.timeout_at(self._fetcher.deadline):
                return await self._fetcher.snapshot(target)
        except TimeoutError:
            if self.sampling is not None:
                self.sampling.check_expiry()
            if self._fetcher.arrived is not None:
                return self._fetcher.arrived
            raise network.failed_exchange(TimeoutError()) from None

    def close(self) -> None:
        self._runner.close()
