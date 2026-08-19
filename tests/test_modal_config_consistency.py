"""
tests/test_modal_config_consistency.py
----------------------------------------
modal_corpus.py is deployed standalone to a remote Modal container
(`modal deploy modal_corpus.py`) and deliberately does NOT import config.py
-- see the comment above FILTER_KEYWORDS in that file. That means its
`launch_event` filter keys (gpt-5 / claude-opus-4 / gemini-3-pro) are a
hand-maintained duplicate of config.py's LAUNCHES keys.

This test is the tripwire for that duplication: if a launch is ever added,
renamed or removed in config.py without the matching edit in
modal_corpus.py, this fails loudly instead of the Corpus Explorer's
launch_event filter silently going stale in production.

`modal_corpus.py` is parsed with `ast` rather than imported, because
importing it requires the `modal` package (a Modal-deploy-only dependency
not installed in this project's dev/CI environment -- see
requirements-ci.txt / requirements-dev.txt).
"""

import ast
from pathlib import Path

import config

REPO_ROOT = Path(__file__).resolve().parents[1]
MODAL_CORPUS_PATH = REPO_ROOT / "modal_corpus.py"


def _load_filter_keywords() -> dict:
    """Parse modal_corpus.py's source and evaluate the FILTER_KEYWORDS
    module-level assignment, without importing the module (and therefore
    without needing the `modal` package installed)."""
    tree = ast.parse(MODAL_CORPUS_PATH.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == "FILTER_KEYWORDS":
            return ast.literal_eval(node.value)
    raise AssertionError("FILTER_KEYWORDS assignment not found in modal_corpus.py")


def test_modal_corpus_file_exists():
    assert MODAL_CORPUS_PATH.exists()


def test_launch_event_keys_match_config_launches():
    filter_keywords = _load_filter_keywords()
    modal_launch_slugs = set(filter_keywords["launch_event"].keys())
    config_launch_slugs = set(config.LAUNCHES.keys())
    assert modal_launch_slugs == config_launch_slugs, (
        f"modal_corpus.py FILTER_KEYWORDS['launch_event'] keys {sorted(modal_launch_slugs)} "
        f"no longer match config.LAUNCHES keys {sorted(config_launch_slugs)} -- "
        "update modal_corpus.py (and redeploy with `modal deploy modal_corpus.py`)."
    )
