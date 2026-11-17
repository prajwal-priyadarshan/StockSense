from stocksense_push.conflation import ConflationBuffer


def test_update_keeps_only_latest_message_per_channel() -> None:
    buffer = ConflationBuffer()
    buffer.update("live:INFY", {"ltp": 100})
    buffer.update("live:INFY", {"ltp": 101})
    buffer.update("live:TCS", {"ltp": 500})

    assert len(buffer) == 2
    drained = buffer.drain()
    assert drained == {"live:INFY": {"ltp": 101}, "live:TCS": {"ltp": 500}}


def test_drain_clears_the_buffer() -> None:
    buffer = ConflationBuffer()
    buffer.update("live:INFY", {"ltp": 100})
    buffer.drain()
    assert len(buffer) == 0
    assert buffer.drain() == {}
