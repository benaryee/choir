"""Tests for the backend. Run from ``backend/`` with ``python -m unittest``.

Every test module shares one throwaway data directory, set here before the
app is imported so that nothing touches real data.
"""
import os
import tempfile

_DATA = tempfile.mkdtemp(prefix="choir-tests-")
os.environ.update(
    DATA_DIR=_DATA,
    USE_CELERY="false",
    STORAGE_BACKEND="local",
    PUBLIC_BASE_URL="",
    SIGNUP_CODES="VBCI-DOM, other-choir",
    COOKIE_SECURE="false",
    # No engine and no synthesiser: the pipeline's own behaviour is not under test here.
    AUDIVERIS_CMD="",
    ANTHROPIC_API_KEY="",
    SOUNDFONT_PATH="",
)
