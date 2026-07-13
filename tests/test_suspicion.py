"""Tests for the suspicion timer and refutation (chapter 04).

SUSPECT is no longer a dead end. It is a timed state: a suspect that is not
cleared in time becomes DEAD, and a node that hears it is suspected can clear its
own name by raising its incarnation.
"""

from swimcluster.clock import FakeClock
from swimcluster.membership import Address, Member, MemberState
from tests.support import FakeTransport, make_detector, make_membership, state_of

ME: Address = ("10.0.0.1", 7946)
A: Address = ("10.0.0.2", 7946)


def alive(addr: Address, inc: int) -> Member:
    return Member(address=addr, state=MemberState.ALIVE, incarnation=inc)


def suspect(addr: Address, inc: int) -> Member:
    return Member(address=addr, state=MemberState.SUSPECT, incarnation=inc)


def dead(addr: Address, inc: int) -> Member:
    return Member(address=addr, state=MemberState.DEAD, incarnation=inc)


class TestSuspicionTimer:
    def test_a_suspect_becomes_dead_after_the_timeout(self) -> None:
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(
            membership, FakeTransport(), clock, probe_timeout=0.3, suspicion_timeout=3.0
        )

        det.tick()  # probe A
        clock.advance(0.3)
        det.check()  # A has no helpers, so it is suspected now
        assert state_of(membership, A) == MemberState.SUSPECT

        clock.advance(2.9)
        det.check()
        assert state_of(membership, A) == MemberState.SUSPECT  # not yet

        clock.advance(0.1)  # reach the suspicion deadline
        det.check()
        assert state_of(membership, A) == MemberState.DEAD

    def test_a_refuted_suspect_never_dies(self) -> None:
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(
            membership, FakeTransport(), clock, probe_timeout=0.3, suspicion_timeout=3.0
        )

        det.tick()
        clock.advance(0.3)
        det.check()
        assert state_of(membership, A) == MemberState.SUSPECT

        # A defends itself: an ALIVE at a higher incarnation reaches us.
        det.handle_update(alive(A, 1))

        clock.advance(5.0)
        det.check()
        assert state_of(membership, A) == MemberState.ALIVE


class TestLearningAboutOthers:
    def test_hearing_a_suspicion_starts_a_timer_that_kills(self) -> None:
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), clock, suspicion_timeout=2.0)

        det.handle_update(suspect(A, 0))
        assert state_of(membership, A) == MemberState.SUSPECT

        clock.advance(2.0)
        det.check()
        assert state_of(membership, A) == MemberState.DEAD

    def test_hearing_a_recovery_clears_the_timer(self) -> None:
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), clock, suspicion_timeout=2.0)

        det.handle_update(suspect(A, 0))
        det.handle_update(alive(A, 1))  # recovered at a higher incarnation

        clock.advance(10.0)
        det.check()
        assert state_of(membership, A) == MemberState.ALIVE

    def test_stale_news_is_reported_as_not_news(self) -> None:
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), FakeClock())

        det.handle_update(alive(A, 5))
        assert det.handle_update(alive(A, 2)) is None  # older, ignored

    def test_a_failed_probe_does_not_resurrect_an_already_dead_peer(self) -> None:
        # We are probing A when gossip tells us A is already DEAD. When the probe
        # then times out, we must not drag A back up to SUSPECT.
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), clock, probe_timeout=0.3)

        det.tick()  # probing A
        det.handle_update(dead(A, 0))  # gossip: A is gone
        clock.advance(0.3)
        det.check()  # probe times out, but A is not ALIVE, so nothing happens

        assert state_of(membership, A) == MemberState.DEAD


class TestRefutingNewsAboutMyself:
    def test_being_suspected_makes_me_bump_my_incarnation(self) -> None:
        membership = make_membership(ME, [])
        det = make_detector(membership, FakeTransport(), FakeClock())

        refutation = det.handle_update(suspect(ME, 0))

        assert refutation == alive(ME, 1)
        assert membership.get(ME) == alive(ME, 1)

    def test_being_declared_dead_is_also_refuted(self) -> None:
        membership = make_membership(
            ME,
            [],
        )
        det = make_detector(membership, FakeTransport(), FakeClock())

        # Start our incarnation at 4 so we can check the refutation clears it.
        membership.apply(alive(ME, 4))
        refutation = det.handle_update(dead(ME, 4))

        assert refutation == alive(ME, 5)

    def test_stale_bad_news_about_me_needs_no_refutation(self) -> None:
        membership = make_membership(ME, [])
        det = make_detector(membership, FakeTransport(), FakeClock())
        membership.apply(alive(ME, 3))

        assert det.handle_update(suspect(ME, 2)) is None  # older than us
        assert membership.get(ME) == alive(ME, 3)  # unchanged

    def test_others_cannot_raise_my_incarnation_with_good_news(self) -> None:
        membership = make_membership(ME, [])
        det = make_detector(membership, FakeTransport(), FakeClock())

        assert det.handle_update(alive(ME, 9)) is None  # ignored
        assert membership.get(ME) == alive(ME, 0)  # still our own value
