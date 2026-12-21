"""Global pytest fixtures: isolate update-checker network calls and cache."""

import pytest

import update_checker


@pytest.fixture(autouse=True)
def _isolate_update_checker(request, monkeypatch):
    """Prevent AppTest / UI tests from calling live api.github.com."""
    module_name = getattr(request.module, "__name__", "")
    if "test_update_checker" not in module_name:
        monkeypatch.setattr(
            update_checker,
            "check_for_update",
            lambda current_version, **kw: {
                "status": "up_to_date",
                "current": current_version,
                "latest": current_version,
                "release_url": None,
                "release_name": None,
                "asset_url": None,
                "asset_name": None,
                "error": None,
            },
        )
    yield
    update_checker.clear_cache()
