"""What a rules file may contain, and the checks it has to pass. The app ships without any trades or numbers:
the owner uploads them as JSON (docs/config.md) and they are kept in the database."""

import re
from dataclasses import MISSING, dataclass, field, fields

SHORT_PUT, LONG_PUT, SHORT_CALL, LONG_CALL = "short_put", "long_put", "short_call", "long_call"
LEGS = [SHORT_PUT, LONG_PUT, SHORT_CALL, LONG_CALL]
PUTS, CALLS = (SHORT_PUT, LONG_PUT), (SHORT_CALL, LONG_CALL)
SYMBOL = re.compile(r"^[A-Z0-9.\-^=]{1,12}$")
KEY = re.compile(r"^[a-z0-9_]{1,20}$")


class RulesError(Exception):
    pass


@dataclass(frozen=True, kw_only=True)
class Kind:
    """A trade the owner picks and records by hand. The other types build on it."""

    key: str
    name: str
    about: str = ""
    symbols: tuple = ()  # empty: any company
    legs: tuple = ()
    needs_stock: bool = False
    after_put: str = ""  # what to do next once shares are bought through the put, or sold through the call
    after_call: str = ""

    pays = False  # bought rather than sold

    def problem(self) -> str | None:
        if not self.legs or any(leg not in LEGS for leg in self.legs):
            return f"legs must list some of {', '.join(LEGS)}"


@dataclass(frozen=True, kw_only=True)
class Spread(Kind):
    """A credit spread on an index. Shares are fractions: 0.5 is 50%."""

    min_days: int
    max_days: int
    max_delta: float
    min_adjusted_otm: float
    min_arorc: float
    target_arorc: float = 0  # aim here rather than for the furthest strike that qualifies
    min_kelly: float
    average_loss: float  # as a share of the risk
    level_buffer: float = 0  # how far beyond the second floor or ceiling
    level_required: bool = False
    exit_delta: float
    exit_probability: float = 0  # also exit when the chance of expiring worthless drops below this
    last_day_margin: float = 0  # on the last trading day, exit if the price is this close to the short strike

    def problem(self):
        if self.legs not in (PUTS, CALLS):
            return f"legs must be {list(PUTS)} or {list(CALLS)}"
        return self._numbers()

    def _numbers(self):
        if not self.symbols:
            return "symbols is empty"
        if not 0 < self.min_days <= self.max_days:
            return "min_days must be above 0 and not above max_days"
        if not (
            0 < self.max_delta < 1
            and 0 < self.exit_delta < 1
            and self.min_arorc > 0
            and self.average_loss > 0
        ):
            return "deltas must be between 0 and 1, and min_arorc and average_loss above 0"


@dataclass(frozen=True, kw_only=True)
class Condor(Spread):
    """Two spreads at once: the best `put_side` and `call_side`, which name other trades in the file."""

    legs: tuple = PUTS + CALLS
    put_side: str
    call_side: str

    def problem(self):
        return "legs can't be set" if self.legs != PUTS + CALLS else self._numbers()


@dataclass(frozen=True, kw_only=True)
class Hedge(Kind):
    """A long-dated put on an index, bought when any one of three conditions holds."""

    legs: tuple = (LONG_PUT,)
    days: int
    otm: float
    new_high_vix: float  # a new high with the VIX under this
    low_vix: float  # or the VIX under this
    max_cost: float  # or a put costing under this share of its strike
    exit_vix: float
    asset_share: float = 0

    pays = True

    def problem(self):
        return "symbols is empty" if not self.symbols else None


@dataclass(frozen=True, kw_only=True)
class CashPut(Kind):
    """A put on a company, sold at a strike that would make the shares cost the buy price or less."""

    legs: tuple = (SHORT_PUT,)
    min_days: int
    max_days: int
    min_arorc: float


@dataclass(frozen=True, kw_only=True)
class DeepCall(Kind):
    """The longest-dated call on a company costing about `cost` of the share price."""

    legs: tuple = (LONG_CALL,)
    cost: float

    pays = True


TYPES = {
    "manual": Kind,
    "spread": Spread,
    "condor": Condor,
    "hedge": Hedge,
    "cash_put": CashPut,
    "deep_call": DeepCall,
}


@dataclass(frozen=True, kw_only=True)
class Zone:
    """A band of prices measured against the sticker price, up to and including `up_to`."""

    name: str
    fits: str = ""
    up_to: float = float("inf")


@dataclass(frozen=True, kw_only=True)
class TickerEntry:
    symbol: str
    name: str = ""
    index_symbol: str = ""


@dataclass(frozen=True, kw_only=True)
class CompanyEntry:
    symbol: str
    name: str = ""
    floor: float | None = None
    ceiling: float | None = None
    sticker_price: float | None = None
    buy_price: float | None = None


@dataclass(frozen=True, kw_only=True)
class Book:
    trades: dict = field(default_factory=dict)
    zones: tuple = ()
    tickers: tuple = ()
    companies: tuple = ()
    max_bankroll_share: float = 1
    buy_share: float = 0.5  # of the sticker price, for companies without a buy price of their own

    def zone(self, price, sticker):
        """(number, zone) for a price, or None."""
        for number, zone in enumerate(self.zones, start=1):
            if price <= zone.up_to * sticker:
                return number, zone


def _value(kind, value):
    """`value` as the type a field asks for, or None if it isn't that."""
    if kind is tuple:
        return (
            tuple(value) if isinstance(value, list) and all(isinstance(one, str) for one in value) else None
        )
    if kind in (str, bool):
        return value if isinstance(value, kind) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    if kind is int:
        return value if isinstance(value, int) else None
    return float(value)


def _build(cls, raw, where):
    if not isinstance(raw, dict):
        raise RulesError(f"{where} should be an object in braces")
    known = {item.name: item for item in fields(cls)}
    if unknown := sorted(set(raw) - set(known)):
        raise RulesError(f"{where}: unknown setting {', '.join(unknown)}")
    if missing := [
        n for n, f in known.items() if n not in raw and f.default is MISSING and f.default_factory is MISSING
    ]:
        raise RulesError(f"{where}: {', '.join(missing)} is missing")
    values = {}
    for name, value in raw.items():
        if value is None and known[name].default is None:
            continue
        kind = known[name].type
        values[name] = _value(kind if isinstance(kind, type) else float, value)
        if values[name] is None:
            raise RulesError(f"{where}: {name} has the wrong kind of value")
    return cls(**values)


def _list(raw, name):
    found = raw.get(name, [])
    if not isinstance(found, list):
        raise RulesError(f"{name} should be a list in brackets")
    return found


def _once(names, where):
    if repeated := {name for name in names if names.count(name) > 1}:
        raise RulesError(f"{where}: {', '.join(sorted(repeated))} appears twice")


def parse(raw) -> Book:
    """Raises RulesError, worded for the person who wrote the file."""
    if not isinstance(raw, dict):
        raise RulesError("The file should hold one object in braces")
    sections = {item.name for item in fields(Book)}
    if unknown := sorted(set(raw) - sections):
        raise RulesError(f"Unknown section {', '.join(unknown)}")

    trades = {}
    for number, entry in enumerate(_list(raw, "trades"), start=1):
        where = f"Trade {number}"
        if isinstance(entry, dict):
            where += f" ({entry.get('key', 'no key')})"
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("type"), str)
            or entry["type"] not in TYPES
        ):
            raise RulesError(f"{where}: type must be one of {', '.join(TYPES)}")
        kind = _build(TYPES[entry["type"]], {k: v for k, v in entry.items() if k != "type"}, where)
        if not KEY.match(kind.key) or kind.key in trades:
            raise RulesError(f"{where}: key must be unique, in small letters, digits and _, at most 20")
        if problem := kind.problem() or next(
            (f"{s} isn't a symbol" for s in kind.symbols if not SYMBOL.match(s)), None
        ):
            raise RulesError(f"{where}: {problem}")
        trades[kind.key] = kind
    for kind in trades.values():
        if isinstance(kind, Condor):
            for side, legs in ((kind.put_side, PUTS), (kind.call_side, CALLS)):
                other = trades.get(side)
                if other is None or other.legs != legs or other.symbols != kind.symbols:
                    raise RulesError(
                        f"{kind.name}: {side} isn't a {legs[0][6:]} spread in this file on the same symbols"
                    )

    zones = tuple(_build(Zone, one, f"Zone {n}") for n, one in enumerate(_list(raw, "zones"), start=1))
    if [zone.up_to for zone in zones] != sorted(zone.up_to for zone in zones):
        raise RulesError("Zones have to run from the lowest up_to to the highest")
    lists = {}
    for name, cls in (("tickers", TickerEntry), ("companies", CompanyEntry)):
        lists[name] = tuple(
            _build(cls, one, f"{name}, entry {n}") for n, one in enumerate(_list(raw, name), start=1)
        )
        for one in lists[name]:
            if not SYMBOL.match(one.symbol):
                raise RulesError(f"{name}: {one.symbol} isn't a Yahoo symbol in capitals")
        _once([one.symbol for one in lists[name]], name)
    for one in lists["companies"]:
        if one.floor and one.ceiling and one.floor >= one.ceiling:
            raise RulesError(f"companies: the ceiling of {one.symbol} has to be above its floor")
    shares = {}
    for name in ("max_bankroll_share", "buy_share"):
        if name in raw:
            shares[name] = _value(float, raw[name])
            if not shares[name] or shares[name] > 1:
                raise RulesError(f"{name} must be above 0 and at most 1")
    return Book(trades=trades, zones=zones, **lists, **shares)
