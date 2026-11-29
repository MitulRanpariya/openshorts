"""Retry behaviour of the Gemini scoring/detail stage.

Prod (22-jul-2026) lost 3 jobs to Gemini answering 200 with an empty body.
That raises while parsing, not while calling, so it used to escape the retry
loop and kill the job on the first blip.
"""
import types
import pytest

# main pulls in cv2/torch/mediapipe at import time; the minimal CI env lacks
# them, so skip there. Runs fully in the container/local where deps exist.
main = pytest.importorskip("main")


class _FakeResponse:
    def __init__(self, parsed=None):
        self.parsed = parsed
        self.candidates = []
        self.usage_metadata = None

    @property
    def text(self):
        return "" if self.parsed is None else "{}"


class _FakeModels:
    """Returns an empty body for the first `blips` calls, then a good one."""

    def __init__(self, blips, payload=None):
        self.blips = blips
        self.calls = 0
        self.payload = payload if payload is not None else {"windows": [{"id": "w0", "score": 90}]}

    def generate_content(self, **kwargs):
        self.calls += 1
        if self.calls <= self.blips:
            return _FakeResponse(parsed=None)
        return _FakeResponse(parsed=self.payload)


def _client(models):
    return types.SimpleNamespace(models=models)


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(main.time, "sleep", lambda *_: None)


def test_recovers_from_a_single_empty_body(monkeypatch):
    models = _FakeModels(blips=1)
    parsed, _cost = main._run_gemini_stage(_client(models), "m", "prompt", object)
    assert models.calls == 2
    assert parsed["windows"][0]["score"] == 90


def test_recovers_from_two_consecutive_blips():
    models = _FakeModels(blips=2)
    parsed, _cost = main._run_gemini_stage(_client(models), "m", "prompt", object)
    assert models.calls == 3
    assert parsed["windows"]


def test_gives_up_after_three_attempts():
    models = _FakeModels(blips=99)
    with pytest.raises(Exception) as exc:
        main._run_gemini_stage(_client(models), "m", "prompt", object)
    assert models.calls == 3
    assert "empty response body" in str(exc.value)


def test_non_transient_errors_are_not_retried():
    class _Boom:
        calls = 0

        def generate_content(self, **kwargs):
            _Boom.calls += 1
            raise ValueError("400 INVALID_ARGUMENT: bad request")

    with pytest.raises(ValueError):
        main._run_gemini_stage(_client(_Boom()), "m", "prompt", object)
    assert _Boom.calls == 1


def test_succeeds_without_retrying_when_the_first_call_is_fine():
    models = _FakeModels(blips=0)
    main._run_gemini_stage(_client(models), "m", "prompt", object)
    assert models.calls == 1


class _BlockedResponse:
    """Mimics the real prod shape: 200, empty candidates, block_reason set."""
    text = ""
    candidates = []
    usage_metadata = None

    class _PF:
        class _Reason:
            name = "PROHIBITED_CONTENT"
        block_reason = _Reason()

    prompt_feedback = _PF()


def test_policy_block_fails_fast_without_retrying():
    # Prod 23-jul-2026: PROHIBITED_CONTENT is deterministic — 3 retries just
    # burned quota and reported a misleading "empty response body".
    class _Models:
        calls = 0

        def generate_content(self, **kwargs):
            _Models.calls += 1
            return _BlockedResponse()

    import gemini_worker
    with pytest.raises(gemini_worker.GeminiBlockedError) as exc:
        main._run_gemini_stage(_client(_Models()), "m", "prompt", object)
    assert _Models.calls == 1
    assert "PROHIBITED_CONTENT" in str(exc.value)


def test_blocked_finish_reason_also_raises():
    import gemini_worker

    class _Cand:
        class _FR:
            name = "SAFETY"
        finish_reason = _FR()
        content = None

    class _Resp:
        prompt_feedback = None
        candidates = [_Cand()]

    with pytest.raises(gemini_worker.GeminiBlockedError):
        gemini_worker.raise_if_blocked(_Resp())


def test_clean_response_is_not_flagged_as_blocked():
    import gemini_worker

    class _Resp:
        prompt_feedback = None
        candidates = []

    gemini_worker.raise_if_blocked(_Resp())  # must not raise


class _Overloaded:
    """503 for the models in ``busy``, a good answer from any other."""

    def __init__(self, busy):
        self.busy = set(busy)
        self.calls = []

    def generate_content(self, model=None, **kwargs):
        self.calls.append(model)
        if model in self.busy:
            raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
        return _FakeResponse(parsed={"windows": []})


def test_an_overloaded_model_falls_back(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "busy-too,spare")
    models = _Overloaded({"m", "busy-too"})
    parsed, _ = main._run_gemini_stage(_client(models), "m", "prompt", object)
    assert parsed == {"windows": []}
    # A busy model hands over at once: no retries while a backup waits.
    assert models.calls == ["m", "busy-too", "spare"]


def test_fallback_off_and_non_overload_errors_still_raise(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    monkeypatch.setenv("GEMINI_OVERLOAD_ROUNDS", "1")
    with pytest.raises(RuntimeError):
        main._run_gemini_stage(_client(_Overloaded({"m"})), "m", "prompt", object)
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "spare")

    class _Bad:
        calls = 0

        def generate_content(self, **kwargs):
            _Bad.calls += 1
            raise ValueError("400 INVALID_ARGUMENT")

    with pytest.raises(ValueError):
        main._run_gemini_stage(_client(_Bad()), "m", "prompt", object)
    assert _Bad.calls == 1


def test_fallback_list_skips_the_primary(monkeypatch):
    monkeypatch.delenv("GEMINI_FALLBACK_MODELS", raising=False)
    assert main.gemini_fallback_models("gemini-3.5-flash") == [
        "gemini-3.5-flash-lite", "gemini-flash-lite-latest"]


def test_a_retired_fallback_is_skipped(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "retired,spare")

    class _M(_Overloaded):
        def generate_content(self, model=None, **kwargs):
            if model == "retired":
                self.calls.append(model)
                raise RuntimeError("404 NOT_FOUND. models/retired is no longer available")
            return super().generate_content(model=model, **kwargs)

    models = _M({"m"})
    parsed, _ = main._run_gemini_stage(_client(models), "m", "prompt", object)
    assert parsed == {"windows": []} and models.calls[-2:] == ["retired", "spare"]


def test_a_busy_spell_is_waited_out_in_rounds(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "spare")
    monkeypatch.setenv("GEMINI_OVERLOAD_ROUNDS", "3")

    class _Later(_Overloaded):
        def generate_content(self, model=None, **kwargs):
            if len(self.calls) >= 2:      # Google recovers during round 2
                self.busy = set()
            return super().generate_content(model=model, **kwargs)

    models = _Later({"m", "spare"})
    parsed, _ = main._run_gemini_stage(_client(models), "m", "prompt", object)
    assert parsed == {"windows": []}
    assert models.calls == ["m", "spare", "m"]


def test_without_a_backup_a_busy_model_is_still_retried(monkeypatch):
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    monkeypatch.setenv("GEMINI_OVERLOAD_ROUNDS", "1")

    class _Blip(_Overloaded):
        def generate_content(self, model=None, **kwargs):
            if len(self.calls) >= 1:
                self.busy = set()
            return super().generate_content(model=model, **kwargs)

    models = _Blip({"m"})
    parsed, _ = main._run_gemini_stage(_client(models), "m", "prompt", object)
    assert parsed == {"windows": []} and models.calls == ["m", "m"]
