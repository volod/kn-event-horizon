"""Observe KN execution and accesses to a warmed identity state on the submitting thread.

A proxy owns no copy of the history. A native consumer requiring a concrete list or dict
must fail visibly instead of silently traversing an unobserved built-in container.
Sets, values inside large mappings, mmap and other processes are outside these counters.
"""

import os
import sys
from collections import Counter, UserDict
from collections.abc import ItemsView, Iterator, KeysView, MutableSequence, ValuesView
from contextlib import contextmanager
from dataclasses import fields, is_dataclass
from pathlib import Path
from threading import get_ident
from types import CodeType
from typing import Any, SupportsIndex

import kn

SOURCE = str(Path(kn.__file__).parent) + os.sep
THREAD_IO = "/proc/thread-self/io"
THREAD_IO_LIMIT = 4096
WATCHED_LENGTH = 100
_MONITOR = sys.monitoring
_STEPS = (_MONITOR.events.LINE, _MONITOR.events.JUMP, _MONITOR.events.PY_START)


def _reserve_tool() -> int:
    # Prefer the two slots without an assigned debugger, coverage, profiler or optimizer.
    for tool in (4, 3, 2, 1, 0, 5):
        try:
            _MONITOR.use_tool_id(tool, __name__)
        except ValueError:
            continue
        return tool
    raise RuntimeError("No free sys.monitoring slot for the identity work counter")


def _read_bytes(*, before: bool = False) -> int:
    """Linux rchar includes the read of the previous snapshot itself."""
    try:
        with open(THREAD_IO, "rb", buffering=0) as stream:
            content = stream.read(THREAD_IO_LIMIT)
    except OSError as error:
        raise RuntimeError(f"Identity file measurement requires Linux {THREAD_IO}") from error
    counted = int(content.split(maxsplit=2)[1])
    return counted if before else counted + len(content)


class Work:
    """Count one operation. `whole` observes a structure from creation, before it is large.

    It wraps collections of any size, including those stored later as values of a watched mapping.
    """

    def __init__(self, *, whole: bool = False) -> None:
        self.whole = whole
        self.steps_run: Counter[str] = Counter()
        self.elements_read: Counter[str] = Counter()
        self.file_bytes = 0
        self.thread = get_ident()

    @property
    def steps(self) -> int:
        return self.steps_run.total()

    @property
    def elements(self) -> int:
        return self.elements_read.total()

    def _step(self, code: CodeType, *_: object) -> object:
        if not code.co_filename.startswith(SOURCE):
            return _MONITOR.DISABLE
        if get_ident() == self.thread:
            self.steps_run[f"{code.co_filename[len(SOURCE) :]} {code.co_qualname}"] += 1
        return None

    def read(self, name: str, count: int = 1) -> None:
        if get_ident() == self.thread:
            self.elements_read[name] += count

    @contextmanager
    def counted(self, *, files: bool = False) -> Iterator[None]:
        self.steps_run.clear()
        self.elements_read.clear()
        self.file_bytes = 0
        self.thread = get_ident()
        tool = _reserve_tool()
        try:
            for event in _STEPS:
                _MONITOR.register_callback(tool, event, self._step)
            start = _read_bytes() if files else 0
            _MONITOR.set_events(tool, sum(_STEPS))
            yield
            if files:
                self.file_bytes = _read_bytes(before=True) - start
        finally:
            _MONITOR.set_events(tool, _MONITOR.events.NO_EVENTS)
            for event in _STEPS:
                _MONITOR.register_callback(tool, event, None)
            _MONITOR.free_tool_id(tool)

    def watch(self, value: Any, name: str = "") -> Any:
        """Wrap the large collections once, then point them at the current sample."""
        minimum = 0 if self.whole else WATCHED_LENGTH
        if isinstance(value, (CountedList, CountedDict)):
            value.work = self
        elif type(value) is list and len(value) >= minimum:
            return CountedList(value, self, name)
        elif type(value) is dict and len(value) >= minimum:
            return CountedDict(value, self, name)
        elif type(value) is dict:
            value.update({key: self.watch(item, f"{name}.{key}") for key, item in value.items()})
        elif is_dataclass(value):
            for item in fields(value):
                path = f"{name}.{item.name}" if name else item.name
                setattr(value, item.name, self.watch(getattr(value, item.name), path))
        return value


def unobserved(value: Any, name: str = "") -> list[str]:
    """Fields of a watched structure that hold a plain collection, because code replaced them."""
    if type(value) in (list, dict):
        return [name]
    if not is_dataclass(value):
        return []
    return [
        found
        for item in fields(value)
        for found in unobserved(
            getattr(value, item.name), f"{name}.{item.name}" if name else item.name
        )
    ]


class CountedList(MutableSequence[Any]):
    """Iteration, membership, index and count use the sequence's indexed reads."""

    def __init__(self, items: list[Any], work: Work, name: str) -> None:
        self._items, self.work, self.name = items, work, name

    def __repr__(self) -> str:
        return repr(list(self))

    def __len__(self) -> int:
        return len(self._items)

    def __getitem__(self, key: Any) -> Any:
        value = self._items[key]
        self.work.read(self.name, len(value) if isinstance(key, slice) else 1)
        return value

    def __setitem__(self, key: Any, value: Any) -> None:
        first = self._first(key)
        self._items[key] = value
        if isinstance(key, slice):
            self._moved(first)

    def __delitem__(self, key: Any) -> None:
        first = self._first(key)
        del self._items[key]
        self._moved(first)

    def insert(self, index: int, value: Any) -> None:
        first = slice(index, None).indices(len(self))[0]
        self._items.insert(index, value)
        self._moved(first + 1)

    def _first(self, key: Any) -> int:
        """The lowest position that a change of `key` touches."""
        if not isinstance(key, slice):
            return range(len(self))[key]
        found = range(len(self))[key]
        return min(found[0], found[-1]) if found else key.indices(len(self))[0]

    def _moved(self, first: int) -> None:
        """A native list moves every entry after a changed position."""
        if count := len(self) - first:
            self.work.read(self.name, count)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, (list, CountedList)):
            return NotImplemented
        return len(self) == len(other) and all(
            a is b or a == b for a, b in zip(self, other, strict=True)
        )

    def __add__(self, other: Any) -> Any:
        return list(self) + other

    def __radd__(self, other: Any) -> Any:
        return other + list(self)

    def __mul__(self, times: int) -> list[Any]:
        return list(self) * times if times > 0 else []

    __rmul__ = __mul__

    def copy(self) -> list[Any]:
        return list(self)

    def __reduce_ex__(self, _: SupportsIndex) -> tuple[Any, ...]:
        """The copy module reads the entries and returns a real list."""
        return list, (list(self),)

    def sort(self, **options: Any) -> None:
        self.work.read(self.name, len(self))
        self._items.sort(**options)


class _Keys(KeysView[Any]):
    def __reversed__(self) -> Iterator[Any]:
        return reversed(self._mapping)


class _Items(ItemsView[Any, Any]):
    def __reversed__(self) -> Iterator[Any]:
        return ((key, self._mapping[key]) for key in reversed(self._mapping))


class _Values(ValuesView[Any]):
    def __reversed__(self) -> Iterator[Any]:
        return (self._mapping[key] for key in reversed(self._mapping))


class CountedDict(UserDict[Any, Any]):
    """Lookups use the underlying index. The mapping views iterate through this proxy."""

    def __init__(self, items: dict[Any, Any], work: Work, name: str) -> None:
        self.data, self.work, self.name = items, work, name

    def __setitem__(self, key: Any, value: Any) -> None:
        if self.work.whole and type(value) in (dict, list):
            value = self.work.watch(value, f"{self.name}[]")
        self.data[key] = value

    def __repr__(self) -> str:
        return repr(dict(self))

    def keys(self) -> _Keys:
        return _Keys(self)

    def values(self) -> _Values:
        return _Values(self)

    def items(self) -> _Items:
        return _Items(self)

    def __iter__(self) -> Iterator[Any]:
        for key in self.data:
            self.work.read(self.name)
            yield key

    def __reversed__(self) -> Iterator[Any]:
        for key in reversed(self.data):
            self.work.read(self.name)
            yield key

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, (dict, CountedDict)):
            return NotImplemented
        return len(self) == len(other) and all(
            key in other and (value is other[key] or value == other[key])
            for key, value in self.items()
        )

    def __or__(self, other: Any) -> Any:
        return dict(self) | other

    def __ror__(self, other: Any) -> Any:
        return other | dict(self)

    def __ior__(self, other: Any) -> Any:
        self.update(other)
        return self

    def copy(self) -> dict[Any, Any]:
        return dict(self)

    __copy__ = copy

    def __reduce_ex__(self, _: SupportsIndex) -> tuple[Any, ...]:
        return dict, (dict(self),)
