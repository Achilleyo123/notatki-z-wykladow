"""One local lecture over several short OpenAI transcription sessions."""

import asyncio
import base64
import json
import math
import time
from collections import deque

from websockets.exceptions import WebSocketException


PCM_BYTES_PER_SECOND = 24000 * 2
COMMIT_BYTES = PCM_BYTES_PER_SECOND * 12
SILENCE_TAIL_SECONDS = 0.5
PREROLL_SECONDS = 0.8
SOUND_RMS_THRESHOLD = 0.0005
RECONNECT_DELAY_SECONDS = 5
MAX_BUFFER_BYTES = PCM_BYTES_PER_SECOND * 90


def has_sound(data: bytes) -> bool:
    """Detect an audible signal locally; zero PCM never reaches OpenAI."""
    if len(data) < 2 or len(data) % 2:
        return False
    samples = memoryview(data).cast("h")
    power = sum(sample * sample for sample in samples) / len(samples)
    return math.sqrt(power) / 32768 >= SOUND_RMS_THRESHOLD


class OpenAIStream:
    def __init__(self, context, upstream, browser_send, store, lecture_id, generation, opened_offset):
        self.context = context
        self.upstream = upstream
        self.browser_send = browser_send
        self.store = store
        self.lecture_id = lecture_id
        self.generation = generation
        self.opened_offset = opened_offset
        self.opened_at = time.monotonic()
        self.bytes_since_commit = 0
        self.commit_times = deque()
        self.item_times = {}
        self.pending = set()
        self.drained = asyncio.Event()
        self.drained.set()
        self.failure = None
        self.closing = False
        self.reader = asyncio.create_task(self._read())

    @classmethod
    async def open(cls, connect, key, model, browser_send, store, lecture_id, generation, opened_offset):
        context = connect("wss://api.openai.com/v1/realtime?intent=transcription",
                          additional_headers={"Authorization": f"Bearer {key}"}, max_size=2**22)
        upstream = await context.__aenter__()
        try:
            transcription = {"model": model}
            if model == "gpt-live-transcribe":
                transcription.update({"languages": ["pl", "en"], "delay": "low"})
            await upstream.send(json.dumps({"type": "session.update", "session": {"type": "transcription", "audio": {"input": {
                "format": {"type": "audio/pcm", "rate": 24000},
                "transcription": transcription,
                "turn_detection": None}}}}))
            async def wait_for_configuration():
                while True:
                    event = json.loads(await upstream.recv())
                    if event.get("type") == "session.updated":
                        return
                    if event.get("type") == "error":
                        raise RuntimeError(event.get("error", {}).get("message", "OpenAI odrzucił konfigurację"))
            await asyncio.wait_for(wait_for_configuration(), timeout=12)
            return cls(context, upstream, browser_send, store, lecture_id, generation, opened_offset)
        except BaseException:
            await context.__aexit__(None, None, None)
            raise

    def age(self, captured_offset):
        return max(time.monotonic() - self.opened_at, captured_offset - self.opened_offset)

    def check(self):
        if self.failure:
            raise self.failure
        if self.reader.done() and not self.closing:
            raise ConnectionError("Połączenie z OpenAI zostało zamknięte")

    async def append(self, data: bytes, end_offset: float):
        self.check()
        await self.upstream.send(json.dumps({"type": "input_audio_buffer.append",
                                             "audio": base64.b64encode(data).decode("ascii")}))
        self.bytes_since_commit += len(data)
        if self.bytes_since_commit >= COMMIT_BYTES:
            await self.commit(end_offset)

    async def commit(self, end_offset: float):
        if not self.bytes_since_commit:
            return
        self.check()
        self.commit_times.append(end_offset)
        self.drained.clear()
        self.bytes_since_commit = 0
        await self.upstream.send(json.dumps({"type": "input_audio_buffer.commit"}))

    async def _read(self):
        try:
            async for raw in self.upstream:
                msg = json.loads(raw)
                kind = msg.get("type")
                if kind == "input_audio_buffer.committed":
                    item_id = msg.get("item_id")
                    self.item_times[item_id] = self.commit_times.popleft() if self.commit_times else self.opened_offset
                    self.pending.add(item_id)
                elif kind == "conversation.item.input_audio_transcription.delta":
                    await self.browser_send({"type": "delta", "text": msg.get("delta", ""),
                                             "generation": self.generation})
                elif kind == "conversation.item.input_audio_transcription.completed":
                    item_id = msg.get("item_id")
                    end_offset = self.item_times.pop(item_id, self.opened_offset)
                    saved = self.store.add_segment(self.lecture_id, end_offset, msg.get("transcript", ""))
                    self.pending.discard(item_id)
                    if saved["segments"]:
                        segment = {"time": round(end_offset, 1), "text": msg.get("transcript", "").strip()}
                        if segment["text"]:
                            await self.browser_send({"type": "segment", "segment": segment,
                                                     "generation": self.generation})
                elif kind == "error":
                    raise RuntimeError(msg.get("error", {}).get("message", "Błąd transkrypcji OpenAI"))
                if not self.pending and not self.commit_times:
                    self.drained.set()
            if not self.closing:
                self.failure = ConnectionError("Połączenie z OpenAI zostało zamknięte")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.failure = exc
        finally:
            self.drained.set()

    async def finish(self, end_offset: float):
        try:
            await self.commit(end_offset)
            if self.pending or self.commit_times:
                await asyncio.wait_for(self.drained.wait(), timeout=20)
            if self.failure:
                raise self.failure
            if self.pending or self.commit_times:
                raise TimeoutError("Nie otrzymano ostatniego fragmentu transkrypcji")
        finally:
            await self.close()

    async def close(self):
        if self.closing:
            return
        self.closing = True
        try:
            await self.context.__aexit__(None, None, None)
        except (OSError, TimeoutError, ConnectionError, WebSocketException, RuntimeError):
            pass
        finally:
            self.reader.cancel()
            try:
                await self.reader
            except asyncio.CancelledError:
                pass


class LectureBridge:
    def __init__(self, browser, lecture_id, key, model, pause_seconds, store, connect, rollover_seconds):
        self.browser = browser
        self.lecture_id = lecture_id
        self.key = key
        self.model = model
        self.pause_seconds = pause_seconds
        self.store = store
        self.connect = connect
        self.rollover_seconds = rollover_seconds
        self.elapsed = 0.0
        self.quiet = 0.0
        self.speaking = False
        self.preroll = deque()
        self.preroll_duration = 0.0
        self.stream = None
        self.generation = 0
        self.closing_tasks = []
        self.browser_lock = asyncio.Lock()
        self.browser_gone = False
        self.next_rotation_attempt = 0.0
        self.next_connect_attempt = 0.0
        self.pending_audio = deque()
        self.pending_bytes = 0
        self.reconnecting = False
        self.buffer_overflowed = False
        self.ready_info = {}

    async def send_browser(self, message):
        if self.browser_gone:
            return
        async with self.browser_lock:
            try:
                await self.browser.send_json(message)
            except Exception:
                self.browser_gone = True

    async def open_stream(self):
        self.generation += 1
        last_error = None
        for attempt in range(3):
            try:
                return await OpenAIStream.open(self.connect, self.key, self.model, self.send_browser,
                                               self.store, self.lecture_id, self.generation, self.elapsed)
            except (OSError, TimeoutError, ConnectionError, WebSocketException) as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(0.5 * (2 ** attempt))
        raise last_error

    async def start(self):
        self.stream = await self.open_stream()
        await self.send_browser({"type": "ready", **self.ready_info})

    def remember(self, data, end_offset):
        duration = len(data) / PCM_BYTES_PER_SECOND
        self.preroll.append((data, end_offset))
        self.preroll_duration += duration
        while self.preroll_duration > PREROLL_SECONDS and len(self.preroll) > 1:
            old, _ = self.preroll.popleft()
            self.preroll_duration -= len(old) / PCM_BYTES_PER_SECOND

    async def rotate_if_needed(self):
        if (not self.stream or self.stream.age(self.elapsed) < self.rollover_seconds
                or time.monotonic() < self.next_rotation_attempt):
            return
        old = self.stream
        try:
            replacement = await self.open_stream()
        except (OSError, TimeoutError, ConnectionError, WebSocketException) as exc:
            self.next_rotation_attempt = time.monotonic() + 10
            await self.send_browser({"type": "warning", "message": f"Ponowię zmianę połączenia: {exc}"})
            return
        self.stream = replacement
        self.next_rotation_attempt = 0.0
        self.closing_tasks.append(asyncio.create_task(self.finish_old(old, self.elapsed)))
        await self.send_browser({"type": "rotated"})

    async def finish_old(self, stream, end_offset):
        try:
            await stream.finish(end_offset)
        except Exception as exc:
            await self.send_browser({"type": "warning", "message": f"Niepełny fragment przy zmianie połączenia: {exc}"})

    async def ensure_stream(self):
        if self.stream:
            try:
                self.stream.check()
            except Exception:
                if not self.reconnecting:
                    self.store.log_event(self.lecture_id, "upstream_lost", "ReaderEnded")
                self.reconnecting = True
                await self.send_browser({"type": "reconnecting"})
                await self.stream.close()
                self.stream = None
        if not self.stream:
            self.stream = await self.open_stream()
            await self.send_browser({"type": "resumed"})
        await self.rotate_if_needed()

    async def forward(self, data, end_offset):
        self.pending_audio.append((data, end_offset))
        self.pending_bytes += len(data)
        overflowed = False
        while self.pending_bytes > MAX_BUFFER_BYTES and len(self.pending_audio) > 1:
            dropped, _ = self.pending_audio.popleft()
            self.pending_bytes -= len(dropped)
            overflowed = True
        if overflowed and not self.buffer_overflowed:
            self.buffer_overflowed = True
            self.store.log_event(self.lecture_id, "audio_buffer_overflow")
            await self.send_browser({"type": "warning", "message": "Połączenie trwało zbyt długo; najstarszy dźwięk pominięto."})
        await self.flush_pending()

    async def flush_pending(self, force=False):
        if not self.pending_audio or (not force and time.monotonic() < self.next_connect_attempt):
            return
        try:
            await self.ensure_stream()
            while self.pending_audio:
                data, end_offset = self.pending_audio[0]
                await self.stream.append(data, end_offset)
                self.pending_audio.popleft()
                self.pending_bytes -= len(data)
            self.next_connect_attempt = 0.0
            self.buffer_overflowed = False
            if self.reconnecting:
                self.reconnecting = False
                self.store.log_event(self.lecture_id, "upstream_resumed")
                await self.send_browser({"type": "resumed"})
        except (OSError, TimeoutError, ConnectionError, WebSocketException, RuntimeError) as exc:
            if self.stream:
                old = self.stream
                self.stream = None
                await old.close()
            self.next_connect_attempt = time.monotonic() + RECONNECT_DELAY_SECONDS
            if not self.reconnecting:
                self.reconnecting = True
                self.store.log_event(self.lecture_id, "upstream_lost", type(exc).__name__)
                await self.send_browser({"type": "reconnecting"})
                await self.send_browser({"type": "warning", "message": "Utracono połączenie z transkrypcją. Dźwięk jest chwilowo buforowany lokalnie."})

    async def on_audio(self, data):
        if not data or len(data) % 2:
            return
        duration = len(data) / PCM_BYTES_PER_SECOND
        self.elapsed += duration
        if self.pending_audio:
            await self.flush_pending()
        if self.stream and self.stream.reader.done() and not self.stream.closing:
            self.store.log_event(self.lecture_id, "upstream_reader_ended")
            self.reconnecting = True
            await self.stream.close()
            self.stream = None
            await self.send_browser({"type": "reconnecting"})
        if has_sound(data):
            self.quiet = 0.0
            if not self.speaking:
                for buffered, end_offset in self.preroll:
                    await self.forward(buffered, end_offset)
                self.preroll.clear()
                self.preroll_duration = 0.0
            await self.forward(data, self.elapsed)
            self.speaking = True
            return

        self.quiet += duration
        if self.speaking and self.quiet <= SILENCE_TAIL_SECONDS + 0.0001:
            await self.forward(data, self.elapsed)
        else:
            if self.speaking and self.stream:
                try:
                    await self.stream.commit(self.elapsed)
                except (OSError, TimeoutError, ConnectionError, WebSocketException, RuntimeError):
                    old = self.stream
                    self.stream = None
                    await old.close()
                    self.next_connect_attempt = time.monotonic() + RECONNECT_DELAY_SECONDS
                    self.reconnecting = True
                    self.store.log_event(self.lecture_id, "upstream_commit_failed")
                    await self.send_browser({"type": "reconnecting"})
                self.speaking = False
            self.remember(data, self.elapsed)

        if self.stream and self.pause_seconds and self.quiet >= self.pause_seconds:
            old = self.stream
            self.stream = None
            await self.finish_old(old, self.elapsed)
            await self.send_browser({"type": "paused"})
        elif self.stream and not self.speaking and self.stream.age(self.elapsed) >= self.rollover_seconds:
            old = self.stream
            self.stream = None
            await self.finish_old(old, self.elapsed)

    async def stop(self):
        if self.pending_audio:
            await self.flush_pending(force=True)
            if self.pending_audio:
                await self.send_browser({"type": "warning", "message": "Nie udało się przesłać końcowego fragmentu dźwięku."})
        if self.stream:
            old = self.stream
            self.stream = None
            await self.finish_old(old, self.elapsed)
        if self.closing_tasks:
            await asyncio.gather(*self.closing_tasks)
        self.store.update(self.lecture_id, status="stopped", audio_seconds=round(self.elapsed, 1))
        await self.send_browser({"type": "stopped"})

    async def abort(self):
        if self.stream:
            await self.stream.close()
        for task in self.closing_tasks:
            if not task.done():
                task.cancel()
        self.store.update(self.lecture_id, status="stopped", audio_seconds=round(self.elapsed, 1))
