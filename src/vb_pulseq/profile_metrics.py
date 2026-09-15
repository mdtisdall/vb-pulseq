"""Numbers that describe a 1D slice profile."""


def fwhm(x, profile):
    """Full width at half maximum: the distance between the outermost positions
    where the profile is at or above half its maximum."""
    above = x[profile >= profile.max() / 2]
    return above.max() - above.min()
