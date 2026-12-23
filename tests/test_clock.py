"""Injected time and its text form."""

from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from miyagi.clock import FixedClock, SystemClock, from_text, local, to_text


def test_system_clock_is_utc_to_the_second() -> None:
    """System clock is utc to the second."""
    now = SystemClock().now()

    assert now.tzinfo == UTC
    assert now.microsecond == 0


def test_fixed_clock_stands_still_until_advanced() -> None:
    """Fixed clock stands still until advanced."""
    clock = FixedClock(datetime(2026, 12, 1, 18, 0, 0, 500, tzinfo=UTC))

    assert clock.now() == datetime(2026, 12, 1, 18, 0, tzinfo=UTC)
    clock.advance(minutes=25, seconds=3)
    assert clock.now() == datetime(2026, 12, 1, 18, 25, 3, tzinfo=UTC)


def test_fixed_clock_converts_to_utc() -> None:
    """Fixed clock converts to utc."""
    clock = FixedClock(datetime(2026, 12, 1, 19, 0, tzinfo=timezone(timedelta(hours=1))))

    assert clock.now() == datetime(2026, 12, 1, 18, 0, tzinfo=UTC)


def test_text_round_trip_is_utc() -> None:
    """Text round trip is utc."""
    when = datetime(2026, 12, 1, 19, 0, 7, tzinfo=ZoneInfo("Europe/Berlin"))

    assert to_text(when) == "2026-12-01T18:00:07Z"
    assert from_text("2026-12-01T18:00:07Z") == datetime(2026, 12, 1, 18, 0, 7, tzinfo=UTC)


# @openspec practice-log#time-zone-change
def test_local_time_follows_the_zone() -> None:
    """A run logged at 18:00 in Berlin shows as 17:00 in London."""
    logged = to_text(datetime(2026, 12, 1, 18, 0, tzinfo=ZoneInfo("Europe/Berlin")))

    assert local(from_text(logged), tz=ZoneInfo("Europe/London")).hour == 17
    assert local(from_text(logged)).tzinfo is not None
