import time
from collections import defaultdict, deque
from collections.abc import Callable

from app.core.errors import ApiError

# Past this many keys the store sweeps itself: a key per email tried would otherwise grow for
# ever, and spraying random emails would exhaust memory through the limiter itself.
MAX_KEYS = 10_000


class SlidingWindow:
    """Counts events per key inside a moving window.

    In-process and therefore per-worker: two instances each get their own budget. That is
    stated in docs/security.md rather than pretended away; a shared store is the fix if the
    API ever runs more than one process.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._events: dict[str, deque[float]] = defaultdict(deque)
        # Learned from the calls themselves: a constant here would silently disagree with a
        # longer window and sweep keys that are still live.
        self._longest_window = 0.0

    def _trim(self, key: str, window: float) -> deque[float]:
        events = self._events[key]
        cutoff = self._clock() - window
        while events and events[0] <= cutoff:
            events.popleft()
        return events

    def count(self, key: str, window: float) -> int:
        return len(self._trim(key, window))

    def _prune(self) -> None:
        cutoff = self._clock() - self._longest_window
        stale = [key for key, events in self._events.items() if not events or events[-1] <= cutoff]
        for key in stale:
            del self._events[key]

    def hit(self, key: str, window: float) -> None:
        self._longest_window = max(self._longest_window, window)
        if len(self._events) > MAX_KEYS:
            self._prune()
        self._trim(key, window).append(self._clock())

    def clear(self, key: str) -> None:
        self._events.pop(key, None)

    def reset(self) -> None:
        self._events.clear()


limiter = SlidingWindow()


def enforce(
    key: str, limit: int, window: float, message: str, store: SlidingWindow | None = None
) -> None:
    # Raise before recording: a rejected attempt must not extend the lockout for ever.
    if (store or limiter).count(key, window) >= limit:
        raise ApiError(429, "RATE_LIMITED", message)


def record(key: str, window: float, store: SlidingWindow | None = None) -> None:
    (store or limiter).hit(key, window)


def client_address(forwarded_for: str | None, peer: str | None, hops: int) -> str:
    """The caller's address, walking past the proxies in front of the API.

    X-Forwarded-For is a comma-separated list the proxies append to, so the client is `hops`
    entries from the right. Using the peer address instead would give every user the proxy's
    address and turn a per-caller budget into one shared budget.
    """
    if forwarded_for and hops > 0:
        parts = [part.strip() for part in forwarded_for.split(",") if part.strip()]
        if len(parts) >= hops:
            return parts[-hops]
    return peer or "unknown"
