"""Pitch sharing for the SP2 keyboard controller. All rates use game time."""
from math import sqrt
from altitude import fraction


def turn_priority(bank, requested, error, rate, progress, above, vy, path):
    """Weight given to maintaining a level or climbing turn.

    Signs have already been rotated into the requested turn direction.
    Never build pull on the strength of heading error alone. The slot
    must be turning too, and we must still be behind it.
    """
    projected = above + 1.5 * max(0., vy - path)
    return fraction(min((bank - 38.) / 15., (83. - bank) / 12.,
                        (requested - 43.) / 14., (error - 2.) / 8.,
                        (rate - 4.) / 4., (rate - progress - 1.) / 4.,
                        path + 1., (38. - projected) / 24.))


def dive_limits(height, speed, bank, path, vy):
    """Add descent authority for steep, nearly straight SP2 dives only.

    The extra allowance includes time to reverse the keyboard input
    and lose vertical speed. Altitude is relative to sea level in the
    game. This is a taper, with no knowledge of terrain or obstacles.
    """
    room = max(11., sqrt(6.*max(0., height-55.)))
    normal = min(55., .48*speed, room)
    straight = fraction((36.-abs(bank))/18.)
    steep = straight * fraction((-min(path,vy)-45.)/27.)
    steep *= fraction((height-155.)/180.)
    brake = sqrt(36.+15.*max(0., height-80.))-6.
    extra = min(96., .78*speed, brake)
    return normal+steep*max(0.,extra-normal), room+steep*max(0.,brake-room)


def catch_down(request, height, alt, vy, path, bank, room):
    """Close a large excess height after the Mac levels off.

    Retain the old controller near the slot, in a turn, during an
    upward reversal and near sea level. Anticipate the pullout from the
    closing rate to avoid replacing a height lag with an undershoot.
    """
    weight = fraction(min((-alt-45.)/70., (height-145.)/115.,
                          (36.-abs(bank))/18., (14.-path)/8.))
    if weight<=0. or request>0.:return request
    closing = max(0., path-vy)
    debt = max(0., -alt-1.4*closing)
    goal = max(-room, path-min(36.,.22*debt))
    return request + weight*min(0.,goal-request)


def push_weight(request, actual, path, height, bank, alt):
    """Longer W taps only with a sustained steep path and enough lag."""
    return fraction(min((-request-35.)/19., (-path-34.)/19.,
                        (actual-request-10.)/18., (height-180.)/200.,
                        (30.-abs(bank))/14., (-alt-4.)/14.))
