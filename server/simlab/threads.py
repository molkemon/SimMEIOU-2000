"""Blocking work beside the event loop. Each listener has threads of its own (set by the app for everything a request starts), so
that slow work of visitors never makes the person at the machine wait for a free thread."""
import asyncio, contextvars, functools

POOL = contextvars.ContextVar('pool', default=None)             # None = the event loop's own


def in_thread(f, *args, **kw):
    """like asyncio.to_thread"""
    ctx = contextvars.copy_context()
    return asyncio.get_running_loop().run_in_executor(POOL.get(), functools.partial(ctx.run, f, *args, **kw))
