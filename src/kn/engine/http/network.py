"""Pin a vetted address while preserving HTTP authority and TLS hostname checks."""

import asyncio
import logging
import socket
import ssl
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, suppress
from contextvars import ContextVar
from ipaddress import IPv6Address, ip_address, ip_network
from threading import Thread

import httpx

from kn.engine.outcomes import RunFailure

_LOG = logging.getLogger(__name__)
_TRANSLATION_NETWORKS = tuple(ip_network(cidr) for cidr in ("64:ff9b::/96", "64:ff9b:1::/48"))
_PRIVATE_EXCHANGE = ContextVar("kn_private_exchange", default=False)


def _safe_library_log(record: logging.LogRecord) -> bool:
    return not _PRIVATE_EXCHANGE.get()


# HTTP Core's HTTP/1 traces contain the raw response headers and protocol exceptions.
for _name in ("httpcore.http11", "httpcore.connection"):
    logging.getLogger(_name).addFilter(_safe_library_log)


def public_address(value: str) -> bool:
    address = ip_address(value)
    if not address.is_global or address.is_reserved or address.is_multicast:
        return False
    if isinstance(address, IPv6Address):
        return not (
            address.scope_id
            or address.is_site_local
            or address.ipv4_mapped
            or address.sixtofour
            or address.teredo
            or any(address in network for network in _TRANSLATION_NETWORKS)
        )
    return True


async def _resolve(host: str, port: int) -> tuple[str, ...]:
    loop = asyncio.get_running_loop()
    pending: asyncio.Future[tuple[str, ...]] = loop.create_future()

    def complete(addresses: tuple[str, ...]) -> None:
        if not pending.done():
            pending.set_result(addresses)

    def lookup() -> None:
        try:
            results = socket.getaddrinfo(
                host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
            )
            addresses = tuple(dict.fromkeys(str(row[4][0]) for row in results))
        except OSError as error:
            _LOG.warning("the name was not resolved: %s", type(error).__name__)
            addresses = ()
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(complete, addresses)

    # Cancelling the fetch must not make asyncio.run wait for a blocked system resolver.
    Thread(target=lookup, daemon=True).start()
    return await pending


async def address_for(host: str, port: int, retry: int = 0) -> str:
    addresses = await _resolve(host, port)
    if not addresses:
        raise RunFailure("transient_network")
    if not all(public_address(address) for address in addresses):
        raise RunFailure("permission_denied", "blocked")
    return addresses[retry % len(addresses)]


def _causes(error: BaseException | None) -> Iterator[BaseException]:
    while error is not None:
        yield error
        error = error.__cause__ or error.__context__


def tls_refused(error: BaseException | None) -> bool:
    return any(isinstance(cause, ssl.SSLError) for cause in _causes(error))


def failed_exchange(error: Exception) -> RunFailure:
    """The outcome of a network error. The log names classes only: a text can hold an address."""
    names = [type(cause).__name__ for cause in _causes(error)]
    origin = f", caused by {names[-1]}" if names[-1] != names[0] else ""
    _LOG.warning("the exchange failed: %s%s", names[0], origin)
    if tls_refused(error):
        return RunFailure("permission_denied", "blocked")
    return RunFailure("transient_network")


@asynccontextmanager
async def exchange(
    url: httpx.URL,
    address: str,
    headers: dict[str, str],
    *,
    trust: ssl.SSLContext,
    method: str = "GET",
    content: bytes | None = None,
) -> AsyncIterator[httpx.Response]:
    # A fresh pool per exchange prevents reuse across different TLS origins on a shared IP.
    # Send directly through the transport so HTTPX never logs URIs, handles cookies or redirects.
    request = httpx.Request(
        method,
        url.copy_with(host=address),
        headers={**headers, "Host": url.netloc.decode("ascii")},
        content=content,
        extensions={"sni_hostname": url.host},
    )
    token = _PRIVATE_EXCHANGE.set(True)
    try:
        async with httpx.AsyncHTTPTransport(verify=trust, trust_env=False) as transport:
            response = await transport.handle_async_request(request)
            response.request = request
            try:
                yield response
            finally:
                await response.aclose()
    except httpx.TransportError as error:
        raise failed_exchange(error) from None
    finally:
        _PRIVATE_EXCHANGE.reset(token)
