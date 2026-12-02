"""Match bounded robots.txt rules for the KN crawler."""

import re
from dataclasses import dataclass
from urllib.parse import quote

AGENT = "KNEventHorizon"
_UNRESERVED = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_ESCAPED = re.compile(r"%([0-9a-fA-F]{2})")


def _normalize(path: str) -> str:
    def normalize_escape(match: re.Match[str]) -> str:
        byte = int(match[1], 16)
        return chr(byte) if byte in _UNRESERVED else f"%{byte:02X}"

    return _ESCAPED.sub(normalize_escape, quote(path, safe="/%!*'();:@&=+$,?[]-._~"))


@dataclass(frozen=True, slots=True)
class Rule:
    pattern: str
    allow: bool

    def matches(self, path: str) -> bool:
        anchored = self.pattern.endswith("$")
        head, *parts = self.pattern.removesuffix("$").split("*")
        if not parts:
            return path == head if anchored else path.startswith(head)
        if not path.startswith(head):
            return False
        remainder = path[len(head) :]
        if anchored:
            tail = parts.pop()
            if tail:
                if not remainder.endswith(tail):
                    return False
                remainder = remainder[: -len(tail)]
        for part in parts:
            index = remainder.find(part)
            if index < 0:
                return False
            remainder = remainder[index + len(part) :]
        return True


@dataclass(frozen=True, slots=True)
class Robots:
    rules: tuple[Rule, ...] = ()

    @classmethod
    def parse(cls, text: str) -> "Robots":
        by_agent: dict[str, list[Rule]] = {}
        agents: set[str] = set()
        had_rules = False
        for line in text.splitlines():
            field, _, value = line.partition("#")[0].partition(":")
            field, value = field.strip().casefold(), value.strip()
            if field == "user-agent" and value:
                if had_rules:
                    agents.clear()
                    had_rules = False
                agent = value.casefold()
                agents.add(agent)
                by_agent.setdefault(agent, [])
            elif field in {"allow", "disallow"} and agents:
                had_rules = True
                rule = _rule(field, value)
                for agent in agents:
                    by_agent[agent].extend(rule)
        return cls(tuple(by_agent.get(AGENT.casefold(), by_agent.get("*", []))))

    def allows(self, request_target: bytes) -> bool:
        path = _normalize(request_target.decode("ascii"))
        rule = max(
            (rule for rule in self.rules if rule.matches(path)),
            key=lambda rule: (len(rule.pattern), rule.allow),
            default=None,
        )
        return rule is None or rule.allow


def _rule(field: str, value: str) -> tuple[Rule, ...]:
    return (Rule(_normalize(value), field == "allow"),) if value.startswith("/") else ()
