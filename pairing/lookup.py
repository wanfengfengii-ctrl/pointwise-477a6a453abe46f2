from pairing.releases import PairRelease


def list_released_pairs(release: PairRelease):
    return release.pairs


def find_released_pair(release: PairRelease, overhead, side):
    return next((item for item in list_released_pairs(release) if item.key == (overhead, side)), None)


def allows_pair(release: PairRelease, overhead, side):
    return find_released_pair(release, overhead, side) is not None
