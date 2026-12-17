"""Process-wide isolation fixtures shared by the whole suite.

A sweep's lease registry, provenance store, and receipt sink all default to the
XDG state directory, and the lease guard only works when that directory is
writable. Without isolation a test inherits the host's real registry, so its
result depends on unrelated lease state and on the ambient directory's
permissions. The act runner made exactly that visible: a target was reported
``lease-unknown`` and skipped because the inherited registry was unusable.

Registering one autouse fixture here gives every test a private, owner-only
state and runtime directory without each suite arranging it.
"""

import pytest


@pytest.fixture(autouse=True)
def _isolate_xdg(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Give every test a private XDG state and runtime directory.

    ``monkeypatch`` restores the environment itself, so the fixture needs no
    teardown of its own.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Factory for a fresh temporary directory per test.
    monkeypatch : pytest.MonkeyPatch
        Fixture that scopes the environment change to the test.
    """
    private = tmp_path_factory.mktemp("xdg") / "private"
    private.mkdir(mode=0o700)
    for name in ("XDG_STATE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(private))
