from uuid import uuid4

import pytest

from event_schema import Delivery, SequenceTracker


def test_in_order_delivery():
    tracker, run = SequenceTracker(), uuid4()
    assert [tracker.observe(run, s) for s in range(3)] == [Delivery.NEW] * 3
    assert tracker.resume_after(run) == 2
    assert tracker.missing(run) == []


def test_duplicates_are_dropped():
    tracker, run = SequenceTracker(), uuid4()
    tracker.observe(run, 0)
    tracker.observe(run, 2)
    assert tracker.observe(run, 0) is Delivery.DUPLICATE
    assert tracker.observe(run, 2) is Delivery.DUPLICATE


def test_gap_is_reported_then_filled():
    tracker, run = SequenceTracker(), uuid4()
    for s in (0, 1, 4, 6):
        tracker.observe(run, s)
    assert tracker.missing(run) == [2, 3, 5]
    assert tracker.resume_after(run) == 1
    for s in (2, 3, 5):
        assert tracker.observe(run, s) is Delivery.NEW
    assert tracker.missing(run) == []
    assert tracker.resume_after(run) == 6


def test_runs_are_independent():
    tracker, a, b = SequenceTracker(), uuid4(), uuid4()
    tracker.observe(a, 0)
    assert tracker.observe(b, 0) is Delivery.NEW
    assert tracker.resume_after(uuid4()) == -1
    assert tracker.missing(uuid4()) == []


def test_first_event_missing_is_a_gap():
    tracker, run = SequenceTracker(), uuid4()
    tracker.observe(run, 2)
    assert tracker.missing(run) == [0, 1]
    assert tracker.resume_after(run) == -1


def test_negative_sequence_rejected():
    with pytest.raises(ValueError):
        SequenceTracker().observe(uuid4(), -1)
