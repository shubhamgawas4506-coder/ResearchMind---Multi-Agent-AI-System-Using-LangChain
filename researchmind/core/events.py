from contextvars import ContextVar

event_sink = ContextVar("research_event_sink", default=None)


def publish_event(event):

    sink = event_sink.get()

    if sink is not None:
        sink(dict(event))
