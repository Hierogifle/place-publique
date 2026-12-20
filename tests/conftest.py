"""The tests give the same result whether or not our trained weights (out of Git) are on the machine."""
import functools

import pytest

from app import inference


@pytest.fixture(autouse=True)
def original_settings(monkeypatch):
    """The settings of the original model, unless a test asks for the trained ones."""
    monkeypatch.setattr(inference, "settings", functools.partial(inference.settings, trained=False))
