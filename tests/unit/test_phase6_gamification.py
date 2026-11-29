from apps.gamification.services import level_for_xp


def test_level_threshold_edges():
    assert level_for_xp(0) == 0
    assert level_for_xp(99) == 0
    assert level_for_xp(100) == 1
    assert level_for_xp(400) == 2
    assert level_for_xp(2500) == 4
