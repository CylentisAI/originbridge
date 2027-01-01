"""The optional demo warm-up is independent of tenant messages and decisions."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
from types import SimpleNamespace

import pytest

from cepa import channel_ai as ai


@pytest.mark.parametrize(
    "offline,demo,enabled,expected",
    [("1", "1", "1", True), ("0", "1", "1", False), ("1", "0", "1", False), ("1", "1", "0", False)],
)
def test_only_opted_in_offline_demo_warms(monkeypatch, offline, demo, enabled, expected):
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", offline)
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", demo)
    monkeypatch.setenv("ORIGINBRIDGE_WARM_LOCAL_MODEL", enabled)
    monkeypatch.setattr(ai, "capabilities", lambda: {"model": True})
    planner = ai.LocalPlanner()
    prompts = []

    def ask(text, scope, *, timeout):
        prompts.append((text, scope, timeout))
        return "documents" if scope == "read" else "evidence"

    monkeypatch.setattr(planner, "_ask", ask)
    assert planner.prime() is expected
    assert [p[1:] for p in prompts] == ([("read", 45), ("clarify", 15)] if expected else [])
    if expected:
        assert not any(any(c.isdigit() for c in text) for text, _, _ in prompts)


def test_no_provider_no_charge_and_no_duplicate_cold_load(monkeypatch):
    monkeypatch.setenv("CEPA_OFFLINE_ONLY", "1")
    monkeypatch.setenv("ORIGINBRIDGE_DEMO", "1")
    monkeypatch.setenv("ORIGINBRIDGE_WARM_LOCAL_MODEL", "1")
    planner = ai.LocalPlanner()
    monkeypatch.setattr(ai, "capabilities", lambda: {"model": False})
    assert not planner.prime()
    monkeypatch.setattr(ai, "capabilities", lambda: {"model": True})
    started = threading.Event()
    finish = threading.Event()
    calls = []

    def hold_question(_, scope, *, timeout):
        calls.append(scope)
        started.set()
        assert finish.wait(3)
        return ""

    monkeypatch.setattr(planner, "_ask", hold_question)
    with ThreadPoolExecutor(max_workers=1) as pool:
        warming = pool.submit(planner.prime)
        try:
            assert started.wait(2)
            assert not planner.prime()
            assert not planner.select("When does my offer expire?")
            assert not planner.select("I have half the requested quantity", scope="clarify")
        finally:
            finish.set()
        assert not warming.result()
    assert calls == ["read"]
    assert not planner.lock.locked()


def test_cancelled_expiry_cannot_stop_later_session(monkeypatch):
    planner = ai.LocalPlanner()
    calls = []
    monkeypatch.setattr(planner, "_shutdown", lambda: calls.append(True))
    planner.idle = threading.Timer(30, planner._expire)
    planner._expire()
    assert not calls
    planner.idle = threading.current_thread()
    planner._expire()
    assert calls == [True]


class _Pipe:
    """A single untagged stdin/stdout stream, like the local language worker."""

    def __init__(self, answer):
        self.stdin = self.stdout = self
        self.answer = answer
        self.closed = False
        self.sent = []

    def poll(self):
        return 0 if self.closed else None

    def write(self, line):
        assert not self.closed and line.endswith("\n")
        self.sent.append(json.loads(line))

    def flush(self):
        pass

    def readline(self, size):
        return self.answer(self.sent[-1])[:size]

    def close(self):
        self.closed = True

    def wait(self, timeout=None):
        return 0


def test_no_configured_model_never_schedules_a_worker_or_probes_other_media(monkeypatch):
    planner = ai.LocalPlanner()

    def forbidden(*args, **kwargs):
        pytest.fail("No media probes or threads for an unavailable model")

    monkeypatch.setattr(ai, "capabilities", forbidden)
    monkeypatch.setattr(ai, "threading", SimpleNamespace(Thread=forbidden, Event=forbidden))
    monkeypatch.setattr(ai, "shutil", SimpleNamespace(which=forbidden))
    monkeypatch.delenv("ORIGINBRIDGE_MODEL_FILE", raising=False)
    monkeypatch.delenv("ORIGINBRIDGE_LLAMA_MODULE", raising=False)
    assert not planner.select("Which other suppliers could help?")
    monkeypatch.setenv("ORIGINBRIDGE_MODEL_FILE", __file__)
    assert not planner.select("الشهادة غير متاحة", scope="clarify")
    monkeypatch.setenv("ORIGINBRIDGE_LLAMA_MODULE", __file__ + ".missing")
    assert not planner.select("Which alternatives are available?")
    monkeypatch.setenv("ORIGINBRIDGE_LLAMA_MODULE", __file__)
    monkeypatch.setattr(ai, "shutil", SimpleNamespace(which=lambda _: None))
    assert not planner.select("Are there other options?")
    assert not planner.lock.locked()


@pytest.fixture
def local_pipe(monkeypatch):
    """Never start a provider, subprocess, network transport or application server."""
    planner = ai.LocalPlanner()
    server = SimpleNamespace(pipes=[], launch=lambda: None)

    def spawn(*args, **kwargs):
        server.launch()

        def respond(request):
            tool = server.answer(request)
            return json.dumps({"tool": tool}) + "\n"

        pipe = _Pipe(respond)
        server.pipes.append(pipe)
        return pipe

    monkeypatch.setattr(ai, "PLANNER", planner)
    monkeypatch.setattr(ai, "capabilities", lambda: pytest.fail("Language selection touched unrelated media probes"))
    monkeypatch.setattr(ai, "shutil", SimpleNamespace(which=lambda _: "stub"))
    monkeypatch.setattr(ai, "subprocess", SimpleNamespace(Popen=spawn, PIPE=-1, DEVNULL=-3,
                                                        TimeoutExpired=ai.subprocess.TimeoutExpired))
    for key in ("ORIGINBRIDGE_MODEL_FILE", "ORIGINBRIDGE_LLAMA_MODULE"):
        monkeypatch.setenv(key, __file__)
    server.answer = lambda request: "evidence" if isinstance(request, dict) else "origin"
    try:
        yield planner, server
    finally:
        planner.stop()


def _drained(planner):
    assert planner.lock.acquire(timeout=2)
    planner.lock.release()


def test_idle_expiry_relaunches_once_without_priming_on_private_content(local_pipe, monkeypatch):
    planner, server = local_pipe
    # Drive the exporter entry point with an unfamiliar paraphrase. Its
    # validated input must reach the fallback unchanged when startup is late.
    monkeypatch.setattr(ai, "MODEL", SimpleNamespace(
        predict=lambda text: {"nearest_similarity": 0.1, "intent": "clarify"},
        has_signal=lambda text, tool: tool in {"origin", "supplier"},
    ))
    assert ai.prepare(ai.Incoming("first", text="Which origin requirements apply?")).suggestion == "origin"
    # Run the real expiry callback without sleeping for the idle interval.
    planner.idle.cancel()
    expiry = planner.idle = threading.Timer(0, planner._expire)
    expiry.start()
    expiry.join(2)
    assert not planner.proc and server.pipes[0].closed

    entered, release = threading.Event(), threading.Event()

    def slow_launch():
        entered.set()
        assert release.wait(4)

    server.launch = slow_launch
    monkeypatch.setattr(ai, "_TURN_SECONDS", 0.15)
    with ThreadPoolExecutor(max_workers=1) as pool:
        question = ai.Incoming("after-idle", text="Which suppliers could replace this one?")
        first = pool.submit(ai.prepare, question)
        try:
            assert entered.wait(2)
            assert first.result(timeout=1) == question
            assert not planner.select("هل تكفي هذه الأوراق؟")
            assert not planner.select("Private supplier terms", scope="clarify")
            assert len(server.pipes) == 1
        finally:
            release.set()
    _drained(planner)
    assert len(server.pipes) == 2
    assert server.pipes[1].sent == [
        "Which shipping documents are required?",
        {"scope": "clarify", "text": "الشهادة غير جاهزة بعد"},
    ]
    monkeypatch.setattr(ai, "_TURN_SECONDS", 2)
    assert planner.select("كيف أحسب المنشأ؟") == "origin"
    assert planner.select("The declaration will follow", scope="clarify") == "evidence"
    assert len(server.pipes) == 2


def test_process_lost_between_readiness_and_write_cannot_restart_on_tenant_text(local_pipe):
    planner, server = local_pipe
    assert planner.select("Where is this made?") == "origin"
    pipe = server.pipes[0]
    status = iter((None, 1))
    pipe.poll = lambda: next(status)
    before = list(pipe.sent)
    assert not planner.select("Private shipment, do not prime the worker with this")
    assert pipe.closed and pipe.sent == before and len(server.pipes) == 1
    assert planner.select("Which rule is applicable?") == "origin"
    assert len(server.pipes) == 2 and server.pipes[1].sent[:2] == before[:2]


@pytest.mark.parametrize(
    "scope,old,new,late,fresh",
    [("read", "Can supplier A replace them?", "أين ورد هذا الشرط؟", "supplier", "sources"),
     ("clarify", "موعد التسليم غير مؤكد", "Only a partial quantity is available", "timing", "quantity")],
)
def test_late_inference_is_drained_privately_and_never_becomes_the_next_answer(
    local_pipe, monkeypatch, scope, old, new, late, fresh
):
    planner, server = local_pipe
    assert planner.select("Is this an originating material?") == "origin"
    pipe = server.pipes[0]
    entered, release = threading.Event(), threading.Event()

    def slow_answer(request):
        text = request["text"] if isinstance(request, dict) else request
        if text == old:
            entered.set()
            assert release.wait(4)
            return late
        return fresh

    server.answer = slow_answer
    monkeypatch.setattr(ai, "_TURN_SECONDS", 0.15)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(planner.select, old, scope=scope)
        try:
            assert entered.wait(2)
            assert first.result(timeout=1) == ""
            sent = list(pipe.sent)
            assert not planner.select(new, scope=scope)
            assert not planner.select("No second process while the first response is draining")
            assert pipe.sent == sent
        finally:
            release.set()
    _drained(planner)
    monkeypatch.setattr(ai, "_TURN_SECONDS", 2)
    assert planner.select(new, scope=scope) == fresh
    assert len(server.pipes) == 1 and len(pipe.sent) == len(sent) + 1


def test_fragment_or_hard_timeout_retires_stream_before_retry(local_pipe, monkeypatch):
    planner, server = local_pipe
    assert planner.select("How is origin counted?") == "origin"
    pipe = server.pipes[0]
    # A truncated frame can start with valid JSON. Never accept it or let
    # the trailing bytes masquerade as the answer to another turn.
    pipe.answer = lambda _: '{"tool": "split"}' + " " * 160 + '{"tool": "duty"}\n'
    assert not planner.select("Who benefits from a change?")
    assert pipe.closed and planner.proc is None and not planner.available()
    assert not planner.select("Which duty applies?")
    assert len(server.pipes) == 1
    planner.retry_after = 0

    class Stalled(ai.queue.Queue):
        def get(self, *, timeout):
            assert timeout == 15
            raise ai.queue.Empty

    monkeypatch.setattr(ai, "queue", SimpleNamespace(Queue=Stalled, Empty=ai.queue.Empty))
    assert not planner.select("Which terms did we discuss?")
    assert len(server.pipes) == 2 and server.pipes[-1].closed and not planner.available()


def test_fast_worker_keeps_role_allowlists_and_cannot_authorise(local_pipe):
    planner, server = local_pipe
    assert planner.select("How does the formula work?") == "origin"
    server.answer = lambda _: "approve"
    assert not planner.select("Can you choose for me?")
    assert not planner.select("Is a deposit required?", scope="clarify")
    server.answer = lambda _: "split"
    assert not planner.select("هل يمكننا تغيير السعر؟", scope="clarify")
    assert planner.select("من يستفيد من فرق الرسوم؟") == "split"
    server.answer = lambda _: "quantity"
    assert not planner.select("What about additional units?")
    assert planner.select("ما الكمية المتاحة؟", scope="clarify") == "quantity"
