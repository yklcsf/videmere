from videmere.update import is_newer


def test_calendar_versions():
    assert is_newer("v27.2", "27.1")
    assert is_newer("27.1.1", "27.1")
    assert is_newer("28.1", "27.9.9")
    assert not is_newer("v27.1", "27.1")
    assert not is_newer("27.1", "27.1.0")


def test_unknown_versions_are_never_newer():
    assert not is_newer("beta", "27.1")
    assert not is_newer("27.2-beta", "27.1")
    assert not is_newer("27.2", "dev")
