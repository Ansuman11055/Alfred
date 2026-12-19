"""Token streaming for agent replies.

OpenJarvis's `_handle_agent_stream` runs the whole agent loop, then sends the finished answer as
one chunk, so the voice could not start speaking until the last word was written (15 s for a long
answer). This replacement runs the same agent (same tools, gateway, memory) but forwards the
model's text as it arrives, via core.agent.TOKEN_SINK.
"""
import asyncio
import json
import logging
import threading
import uuid

from openjarvis.server import routes
from openjarvis.server.models import ChatCompletionChunk, DeltaMessage, StreamChoice
from starlette.responses import StreamingResponse

from core.agent import TOKEN_SINK

log = logging.getLogger("alfred.streaming")

# Ollama runs one request at a time, and memory's fact extraction is an LLM call: run right after
# each reply, it made a quick follow-up question wait up to ~5 s. Exchanges are held until the
# conversation has been quiet for MEMORY_IDLE_SEC, then all are handed to memory.
# shortcut: held exchanges are lost if Alfred is stopped within 15 s of them; persist the queue
# if that ever loses a fact you cared about.
MEMORY_IDLE_SEC = 15.0
_pending: list[tuple] = []
_lock = threading.Lock()
_timer: threading.Timer | None = None


def _flush() -> None:
    with _lock:
        batch = _pending[:]
        _pending.clear()
    for memory_service, query, content, bus in batch:
        routes._record_completed_exchange(memory_service, query, content, bus=bus,
                                          source="server.chat.stream")


def remember_later(memory_service, query: str, content: str, bus) -> None:
    """Queue an exchange for memory; every new exchange pushes the flush back."""
    global _timer
    with _lock:
        _pending.append((memory_service, query, content, bus))
        if _timer is not None:
            _timer.cancel()
        _timer = threading.Timer(MEMORY_IDLE_SEC, _flush)
        _timer.daemon = True
        _timer.start()


async def agent_stream(agent, model: str, req, complexity_info=None, *, trace_store=None,
                       bus=None, memory_service=None):
    chunk_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"
    query_text = next((m.content for m in reversed(req.messages) if m.role == "user" and m.content), "")

    def chunk(**delta) -> str:
        c = ChatCompletionChunk(id=chunk_id, model=model,
                                choices=[StreamChoice(delta=DeltaMessage(**delta))])
        return f"data: {c.model_dump_json()}\n\n"

    async def generate():
        yield chunk(role="assistant")
        loop, q = asyncio.get_running_loop(), asyncio.Queue()

        def work():
            TOKEN_SINK.set(lambda text: loop.call_soon_threadsafe(q.put_nowait, text))
            return routes._handle_agent(agent, model, req, complexity_info,
                                        trace_store=trace_store, bus=bus)

        task = asyncio.ensure_future(asyncio.to_thread(work))
        while True:
            getter = asyncio.ensure_future(q.get())
            done, _ = await asyncio.wait({getter, task}, return_when=asyncio.FIRST_COMPLETED)
            if getter in done:
                yield chunk(content=getter.result())
                continue
            getter.cancel()
            break
        while not q.empty():  # text that arrived in the same tick the agent finished
            yield chunk(content=q.get_nowait())
        try:
            response = task.result()
        except Exception as exc:  # same behaviour as OpenJarvis's handler
            log.exception("agent stream error")
            yield chunk(content=f"Sorry, an error occurred: {exc}")
            yield "data: [DONE]\n\n"
            return

        content = routes._response_content(response)
        finish = json.loads(ChatCompletionChunk(
            id=chunk_id, model=model,
            choices=[StreamChoice(delta=DeltaMessage(), finish_reason="stop")]).model_dump_json())
        finish["usage"] = response.usage.model_dump()
        yield f"data: {json.dumps(finish)}\n\n"
        remember_later(memory_service, query_text, content, bus)
        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "Connection": "keep-alive"})


def install() -> None:
    routes._handle_agent_stream = agent_stream  # chat_completions looks it up at call time
