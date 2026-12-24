import pytest
from app.core.ratelimit import SlidingWindow, enforce, limiter, record


def test_the_window_counts_events_inside_it():
    now = [1000.0]
    window = SlidingWindow(clock=lambda: now[0])

    window.hit("k", 60)
    window.hit("k", 60)
    assert window.count("k", 60) == 2

    now[0] += 61
    assert window.count("k", 60) == 0, "events older than the window must not count"


def test_keys_are_independent():
    now = [0.0]
    window = SlidingWindow(clock=lambda: now[0])

    window.hit("a", 60)
    assert window.count("a", 60) == 1
    assert window.count("b", 60) == 0


def test_clear_empties_one_key():
    now = [0.0]
    window = SlidingWindow(clock=lambda: now[0])

    window.hit("a", 60)
    window.clear("a")
    assert window.count("a", 60) == 0


def test_enforce_raises_only_at_the_limit():
    from app.core.errors import ApiError

    limiter.reset()
    for _ in range(3):
        enforce("key", 3, 60, "slow down")
        record("key", 60)

    with pytest.raises(ApiError) as caught:
        enforce("key", 3, 60, "slow down")
    assert caught.value.status == 429
    assert caught.value.code == "RATE_LIMITED"
    limiter.reset()


def test_a_rejected_attempt_does_not_extend_the_lockout():
    # Otherwise a caller who keeps hammering never gets back in, and the window slides forever.
    from app.core.errors import ApiError

    now = [0.0]
    window = SlidingWindow(clock=lambda: now[0])
    for _ in range(3):
        window.hit("k", 60)

    for _ in range(10):
        with pytest.raises(ApiError):
            enforce("k", 3, 60, "slow down", store=window)

    now[0] += 61
    assert window.count("k", 60) == 0


def test_the_caller_address_skips_the_proxies():
    from app.core.ratelimit import client_address

    # One proxy: the header holds the client.
    assert client_address("1.2.3.4", "10.0.0.1", 1) == "1.2.3.4"
    # Two proxies (Vercel -> Render): the client is the second entry from the right.
    assert client_address("1.2.3.4, 5.6.7.8", "10.0.0.1", 2) == "1.2.3.4"
    # No header at all: fall back to the peer.
    assert client_address(None, "10.0.0.1", 1) == "10.0.0.1"
    # A shorter header than the configured hops must not crash or invent an address.
    assert client_address("1.2.3.4", "10.0.0.1", 3) == "10.0.0.1"


def test_a_key_inside_a_longer_window_is_not_swept():
    # The sweep used to use a hard-coded hour; raise the window and it would delete live keys,
    # resetting a lockout that should still be counting.
    from app.core.ratelimit import SlidingWindow

    now = [0.0]
    window = SlidingWindow(clock=lambda: now[0])
    window.hit("k", 7200)

    now[0] += 4000
    window._prune()

    assert window.count("k", 7200) == 1


def test_the_store_does_not_grow_without_bound():
    # A key per email tried: spraying random addresses would exhaust memory through the very
    # feature meant to stop the spraying.
    from app.core.ratelimit import MAX_KEYS, SlidingWindow

    now = [0.0]
    window = SlidingWindow(clock=lambda: now[0])
    for index in range(MAX_KEYS + 500):
        window.hit(f"email{index}@example.com", 300)

    now[0] += 10_000  # every event is now outside the longest window
    window.hit("one-more@example.com", 300)

    assert len(window._events) < MAX_KEYS, "expired keys must be swept, not kept for ever"
