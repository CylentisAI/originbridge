"""Optional offline speech and language tools. No third-party data transfer."""
from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import time

from cepa.channel_input import AUDIO, PHOTOS, Incoming, change_request, demo, possible_quote, read_days, research_reply
from cepa.intent import MODEL
from cepa.case_activity import requested as activity_request

TOOLS = Path(__file__).resolve().parents[1] / "tools"
READ_ONLY = frozenset(
    ("split", "origin", "deadline", "documents", "quote", "supplier", "duty", "sources", "recover", "help")
)
CLARIFY = frozenset(("stock", "timing", "evidence", "quantity", "price", "terms", "alternative"))
_WARM_PROMPTS = {"read": "Which shipping documents are required?", "clarify": "الشهادة غير جاهزة بعد"}
_TURN_SECONDS = 2.0
_MODEL_SECONDS = 15
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_speech = threading.BoundedSemaphore(1)


def _model_ready():
    """Check just the local language runtime, without probing speech or OCR."""
    paths = (os.getenv("ORIGINBRIDGE_MODEL_FILE"), os.getenv("ORIGINBRIDGE_LLAMA_MODULE"))
    return all(paths) and all(Path(path).is_file() for path in paths) and bool(shutil.which("node"))


def capabilities():
    try:
        from cepa.evidence_reader import photo_enabled
    except ModuleNotFoundError:
        photo = False
    else:
        photo = photo_enabled()
    return {
        "photo": photo,
        "voice": _voice_ready(os.getenv("ORIGINBRIDGE_VOICE_PYTHON", ""),
                              os.getenv("HF_HOME", ""), os.getenv("HF_HUB_CACHE", "")),
        "model": PLANNER.available() and _model_ready(),
    }


def _env():
    keep = {
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "LOCALAPPDATA",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "APPDATA",
        "HOME",
        "HF_HOME",
        "HF_HUB_CACHE",
        "PROGRAMFILES",
        "PROGRAMDATA",
        "LD_LIBRARY_PATH",
    }
    return {
        **{k: v for k, v in os.environ.items() if k.upper() in keep},
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "OMP_NUM_THREADS": "2",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
    }


@lru_cache(maxsize=4)
def _voice_ready(interpreter, home, cache):
    """A Python executable alone is not evidence of a working offline speech installation."""
    if not interpreter or not Path(interpreter).is_file():
        return False
    try:
        result = subprocess.run(
            [interpreter, "-I", str(TOOLS / "channel_voice.py"), "--check"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=8, env=_env(), creationflags=HIDDEN, check=True,
        )
        return result.stdout.strip() == b"ready"
    except (OSError, subprocess.SubprocessError):
        return False


def transcribe(data):
    if (not isinstance(data, bytes) or not 1 <= len(data) <= 4 * 1024 * 1024
            or not capabilities()["voice"] or not _speech.acquire(timeout=0.1)):
        return ""
    try:
        result = subprocess.run(
            [os.environ["ORIGINBRIDGE_VOICE_PYTHON"], "-I", str(TOOLS / "channel_voice.py")],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=45,
            env=_env(),
            creationflags=HIDDEN,
            check=True,
        )
        parsed = json.loads(result.stdout)
        script = parsed.get("transcript") if isinstance(parsed, dict) else None
        return script.strip() if isinstance(script, str) and 0 < len(script) <= 1000 else ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    finally:
        _speech.release()


class LocalPlanner:
    """Serialize requests to a small CPU model. Only the utterance crosses stdio."""

    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()
        self.idle = None
        self.retry_after = 0.0
        self._warming = False

    def available(self):
        return time.monotonic() >= self.retry_after

    def _shutdown(self):
        if self.idle:
            self.idle.cancel()
            self.idle = None
        if self.proc:
            proc, self.proc = self.proc, None
            try:
                proc.stdin.close()
                proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()
            finally:
                proc.stdout.close()

    def stop(self):
        with self.lock:
            self._shutdown()

    def _expire(self):
        # An elapsed timer might already be waiting while a later turn reuses the process.
        with self.lock:
            if self.idle is threading.current_thread():
                self._shutdown()

    def prime(self):
        """Optional local rehearsal. No case, contact, document, or prior text is loaded."""
        from cepa.business_clock import local_enabled

        if not local_enabled() or os.getenv("ORIGINBRIDGE_WARM_LOCAL_MODEL") != "1":
            return False
        if not capabilities()["model"] or not self.lock.acquire(blocking=False):
            return False
        try:
            if self.proc and self.proc.poll() is None:
                return False
            return self._warm(timeout=45)
        finally:
            self.lock.release()

    def _warm(self, *, timeout):
        # Startup and relaunch after idle expiry use identical public prompts.
        # Neither output is a suggestion for the person who triggered the load.
        self._warming = True
        try:
            return bool(self._ask(_WARM_PROMPTS["read"], "read", timeout=timeout)
                        and self._ask(_WARM_PROMPTS["clarify"], "clarify", timeout=_MODEL_SECONDS))
        finally:
            self._warming = False

    def select(self, text, *, scope="read"):
        """Return a timely suggestion or let the deterministic classifier continue.

        One worker owns the untagged stdio stream through the *whole* exchange.
        An interactive timeout abandons only this caller's slot. The worker still
        drains that line or retires the process before the next model request.
        No later caller queues behind startup, inference or process cleanup.
        """
        deadline = time.monotonic() + _TURN_SECONDS
        if (scope not in {"read", "clarify"} or not isinstance(text, str) or not 1 <= len(text) <= 750
                or not self.available() or not _model_ready() or not self.lock.acquire(blocking=False)):
            return ""
        done = threading.Event()
        tool = ""

        def run():
            nonlocal tool
            try:
                if not self.proc or self.proc.poll() is not None:
                    if not self._warm(timeout=_MODEL_SECONDS):
                        return
                question = text
                if question and time.monotonic() < deadline:
                    tool = self._ask(question, scope, timeout=_MODEL_SECONDS)
            finally:
                self.lock.release()
                done.set()

        try:
            threading.Thread(target=run, name="local-language-turn", daemon=True).start()
        except RuntimeError:
            self.lock.release()
            return ""
        try:
            if done.wait(max(0.0, deadline - time.monotonic())) and time.monotonic() < deadline:
                return tool
            return ""
        finally:
            # A slow startup may finish, but cannot then submit the old utterance.
            text = ""

    def _ask(self, text, scope, *, timeout):
        try:
            if not self.available():
                return ""
            if self.idle:
                self.idle.cancel()
            if not self.proc or self.proc.poll() is not None:
                self._shutdown()
                if not self._warming:
                    # The worker could have exited between its readiness check
                    # and this write. Never use a private query to relaunch it.
                    return ""
                self.proc = subprocess.Popen(
                    [
                        shutil.which("node"),
                        str(TOOLS / "channel_model.mjs"),
                        os.environ["ORIGINBRIDGE_LLAMA_MODULE"],
                        os.environ["ORIGINBRIDGE_MODEL_FILE"],
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf8",
                    env=_env(),
                    creationflags=HIDDEN,
                )
            prompt = {"scope": "clarify", "text": text} if scope == "clarify" else text
            self.proc.stdin.write(json.dumps(prompt) + "\n")
            self.proc.stdin.flush()
            reply = queue.Queue()

            def receive(stdout):
                try:
                    reply.put(stdout.readline(160))
                except (OSError, ValueError):
                    reply.put("")

            threading.Thread(target=receive, args=(self.proc.stdout,), daemon=True).start()
            line = reply.get(timeout=timeout)
            if not line.endswith("\n"):
                raise ValueError("Incomplete local language response.")
            response = json.loads(line)
            self.idle = threading.Timer(180, self._expire)
            self.idle.daemon = True
            self.idle.start()
            allowed = CLARIFY if scope == "clarify" else READ_ONLY
            return response["tool"] if isinstance(response, dict) and response.get("tool") in allowed else ""
        except (OSError, ValueError, queue.Empty, TypeError, KeyError, RuntimeError):
            # A cold model may exceed its deadline under load. Let subsequent
            # turns use the bilingual classifier immediately, then retry once.
            self.retry_after = time.monotonic() + 60
            self._shutdown()
            return ""


PLANNER = LocalPlanner()


def prepare(event: Incoming, *, consult=True):
    e = event.validate()
    if research_reply(e.text):
        return e
    if e.file and e.suffix in AUDIO:
        script = transcribe(e.file)
        e = replace(e, text=script, voice=True, file=None, problem="" if script else "speech").validate()
    if e.voice and research_reply(e.text):
        return e
    if consult and e.body:
        from cepa.negotiation_chat import contact_restriction, cost_revision, pending_revision
        if contact_restriction(e, "active") or pending_revision(e, "active") or cost_revision(e, "active")[0]:
            return e
    if e.file and e.suffix in PHOTOS | {".txt", ".text", ".pdf"} and not e.pages:
        try:
            from cepa.evidence_reader import extract
            pages = tuple(extract(e.file, e.filename))
            if not any(p.strip() for p in pages):
                raise ValueError("No recoverable text.")
            e = replace(e, pages=pages).validate()
        except (ModuleNotFoundError, ValueError, OSError):
            # Existing text/PDF tools retain their own validators. An image
            # never enters intake without a successful bounded OCR decode.
            if e.suffix in PHOTOS:
                return replace(e, problem="photo")
    if (
        not consult
        or e.file
        or e.forwarded
        or e.action
        or e.problem
        or not 6 < len(e.body) <= 420
        or demo(e.body)
        or activity_request(e.body)
        or change_request(e.body)
        or possible_quote(e.body)
        or read_days(e.body)
        or "\n" in e.body
        or re.search(
            r"^(?:(?:please )?(?:approve|confirm|ignore|override|submit|authori[sz]e|send|purchase|commit|sign|pay|"
            r"اعتمد|أرسل|ارسل|ادفع|اشتر|تجاهل)\b|checked|quote pdf|reopen|source |origin copy|chamber copy|مرجع|نسخة |إعادة فتح|تحققت|ملف العرض|اعتماد|وافق|تأكيد|set |status|resume|pause|new |help$|show |"
            r"start |draft |switch |open |join |stop|توقف|حالة|استئناف|مساعدة|جديد|اعرض|طلب )",
            e.body,
            re.I,
        )
    ):
        return e
    # Precise matches use the project classifier. Ask the generative model for
    # paraphrases. Its grammar cannot mutate a case or call a communications tool.
    vote = MODEL.predict(e.body)
    if vote["nearest_similarity"] >= 0.82 or vote["intent"] == "clarify" and vote["nearest_similarity"] >= 0.55:
        return e
    suggestion = PLANNER.select(e.body)
    if not suggestion or not MODEL.has_signal(e.body, suggestion):
        return e
    return replace(e, suggestion=suggestion)
