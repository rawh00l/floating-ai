"""Dedicated background workers for continuous OCR extraction and AI answering."""

from __future__ import annotations

from dataclasses import dataclass
import queue
import threading
from typing import Callable

from gemini_client import GeminiError, build_user_parts, stream_gemini_reply


@dataclass
class OCRJob:
    png_bytes: bytes
    auto_triggered: bool
    width: int
    height: int


@dataclass
class AnswerJob:
    prompt: str
    display_label: str
    display_body: str
    png_bytes: bytes | None = None
    history: list[dict] | None = None
    preferred_model: str = ""
    from_ocr: bool = False


class AnswerWorker:
    """Dedicated worker thread that answers any input arriving in its queue."""

    def __init__(
        self,
        get_settings: Callable[[], tuple[str, str, str]],
        emit_ui: Callable[[str, object], None],
    ) -> None:
        self._get_settings = get_settings
        self._emit = emit_ui
        self._queue: queue.Queue[AnswerJob | None] = queue.Queue()
        self._lock = threading.Lock()
        self._pending = 0
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @property
    def is_busy(self) -> bool:
        with self._lock:
            return self._pending > 0

    def submit(self, job: AnswerJob) -> None:
        with self._lock:
            self._pending += 1
            self._queue.put(job)

    def clear_pending(self) -> None:
        """Drop any queued (not yet started) answer jobs."""
        with self._lock:
            while True:
                try:
                    item = self._queue.get_nowait()
                    if item is None:
                        self._queue.put(None)
                        break
                    self._pending = max(0, self._pending - 1)
                except queue.Empty:
                    break

    def stop(self) -> None:
        self.clear_pending()
        self._queue.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            if job is None:
                break
            try:
                self._emit("answer_start", (job.display_label, job.display_body, job.from_ocr))
                api_key, model, cached_model = self._get_settings()
                preferred = job.preferred_model or cached_model
                contents = (
                    job.history
                    if job.history is not None
                    else [{"role": "user", "parts": build_user_parts(job.prompt, job.png_bytes)}]
                )
                reply, used_model = stream_gemini_reply(
                    api_key=api_key,
                    model=model,
                    history=contents,
                    on_chunk=lambda c: self._emit("chunk", c),
                    preferred_model=preferred,
                )
                self._emit("answer_done", (job, reply, used_model))
            except GeminiError as exc:
                self._emit("worker_error", str(exc))
            except Exception as exc:  # pragma: no cover - defensive fallback
                self._emit("worker_error", f"Unexpected error: {exc}")
            finally:
                with self._lock:
                    self._pending = max(0, self._pending - 1)


class OCRWorker:
    """Dedicated worker thread that extracts text from region screenshots and feeds AnswerWorker."""

    OCR_INSTRUCTION = (
        "Extract ALL visible text from this cropped screen region verbatim as plain text. "
        "Preserve questions, options, numbers, tables, and code accurately. "
        "Output only the extracted text, no extra commentary."
    )

    ANSWER_TEMPLATE = (
        "Read the following text extracted from the user's screen. "
        "If it contains a question, MCQ, coding problem, or error, give the direct, accurate answer/solution concisely. "
        "Otherwise, explain or summarize the key points clearly:\n\n{text}"
    )

    def __init__(
        self,
        get_settings: Callable[[], tuple[str, str, str]],
        answer_worker: AnswerWorker,
        emit_ui: Callable[[str, object], None],
    ) -> None:
        self._get_settings = get_settings
        self._answer_worker = answer_worker
        self._emit = emit_ui
        self._queue: queue.Queue[OCRJob | None] = queue.Queue()
        self._lock = threading.Lock()
        self._pending = 0
        self._last_ocr_text: str = ""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @property
    def is_busy(self) -> bool:
        with self._lock:
            return self._pending > 0

    def reset_dedup(self) -> None:
        self._last_ocr_text = ""

    def submit(self, job: OCRJob) -> None:
        with self._lock:
            self._pending += 1
            self._queue.put(job)

    def clear_pending(self) -> None:
        """Drop any queued (not yet started) OCR jobs."""
        with self._lock:
            while True:
                try:
                    item = self._queue.get_nowait()
                    if item is None:
                        self._queue.put(None)
                        break
                    self._pending = max(0, self._pending - 1)
                except queue.Empty:
                    break

    def stop(self) -> None:
        self.clear_pending()
        self._queue.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _drain_to_latest_auto(self, current: OCRJob) -> tuple[OCRJob, int]:
        """If multiple auto-triggered screenshots queued up, keep only the newest."""
        latest = current
        drained = 0
        with self._lock:
            while True:
                try:
                    nxt = self._queue.get_nowait()
                    if nxt is None:
                        self._queue.put(None)
                        return latest, drained
                    drained += 1
                    if nxt.auto_triggered or not latest.auto_triggered:
                        latest = nxt
                except queue.Empty:
                    return latest, drained

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            if job is None:
                break
            job, drained = self._drain_to_latest_auto(job)
            try:
                tag = "Auto OCR extracting" if job.auto_triggered else "OCR extracting"
                self._emit("worker_status", f"{tag} ({job.width}x{job.height})...")
                api_key, model, cached_model = self._get_settings()
                extracted, ocr_model = stream_gemini_reply(
                    api_key=api_key,
                    model=model,
                    history=[
                        {
                            "role": "user",
                            "parts": build_user_parts(self.OCR_INSTRUCTION, job.png_bytes),
                        }
                    ],
                    on_chunk=lambda _c: None,
                    preferred_model=cached_model,
                )
                clean_ocr = extracted.strip()
                if job.auto_triggered and clean_ocr and clean_ocr == self._last_ocr_text:
                    self._emit("ocr_skipped", ocr_model)
                    continue

                self._last_ocr_text = clean_ocr
                label = (
                    f"OCR Input ({'Auto' if job.auto_triggered else 'Area'} {job.width}x{job.height})\n"
                )
                self._answer_worker.submit(
                    AnswerJob(
                        prompt=self.ANSWER_TEMPLATE.format(text=clean_ocr),
                        display_label=label,
                        display_body=clean_ocr,
                        preferred_model=ocr_model,
                        from_ocr=True,
                    )
                )
            except GeminiError as exc:
                self._emit("worker_error", str(exc))
            except Exception as exc:  # pragma: no cover - defensive fallback
                self._emit("worker_error", f"Unexpected error: {exc}")
            finally:
                with self._lock:
                    self._pending = max(0, self._pending - (1 + drained))
