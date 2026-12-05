"""Day-0 smoke test ensuring the metrobike package resolves cleanly on Python's path."""


def test_package_imports() -> None:
    import metrobike

    assert metrobike is not None
