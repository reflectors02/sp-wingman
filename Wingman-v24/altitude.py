"""Adaptive trim for the SimplePlanes 2 keyboard follower. No OS input."""
import math


def fraction(x):
    return max(0., min(1., x))


class PitchTrim:
    """Learn the steady S pressure needed for this flight from measured motion.

    The bias is expressed in the same units as the vertical rate error
    at the pitch mixer. It changes key timing, never the formation altitude.
    A new Hold owns a fresh instance after manual or link handback.
    """
    def __init__(self):
        self.bias = 0.
        self.shortfall = 0.
        self.extra = 0.
        self.applied = 0.
        self.banked = 0.

    def update(self, dt, request, actual, bank, below, sport):
        lag = request - actual
        # The controller may skip updates while a key is held. Count that
        # time once, without integrating across a stale stream or pause.
        if 0. < dt <= .45:
            # A sustained difference matters more than a single pitch pulse.
            self.shortfall += (1.-math.exp(-dt/.7))*(lag-self.shortfall)
            # Avoid learning a long pullout or a steep turn as level trim.
            if abs(bank)<35. and abs(request)<15. and abs(lag)<20.:
                self.bias += .34*max(-7., min(7., lag))*dt
                self.bias = max(0., min(14., self.bias))
            # Steady bank can need additional pressure. Keep this memory
            # separate so rolling level immediately removes that correction.
            if not sport or abs(bank)<35.:
                self.banked = 0.
            elif abs(request)<12. and abs(lag)<16.:
                self.banked += .15*max(-6., min(6., lag))*dt
                self.banked = max(0., min(8., self.banked))
        # Leave room for a deliberate push, and unwind immediately when
        # the plane is already rising too quickly.
        turn = self.banked*fraction((abs(bank)-35.)/5.) if sport else 0.
        self.applied = (self.bias+turn)*fraction((lag+10.)/7.)
        if request < -4.:
            self.applied *= fraction((request+12.)/8.)
        self.extra = min(fraction((self.shortfall-3.)/10.),
                         fraction((lag-3.)/9.), fraction(below/25.),
                         max(fraction((request+3.)/6.), fraction((lag-8.)/9.)))
