"""Measure thread-to-loop callback latency in a disposable Python process."""

import asyncio
import json
import threading
import time


async def sample() -> float:
    loop = asyncio.get_running_loop()
    done = loop.create_future()

    def notify() -> None:
        # Give the loop time to enter its blocking selector.
        time.sleep(0.05)
        loop.call_soon_threadsafe(done.set_result, time.monotonic())

    # If the wakeup is lost, the selector gets another chance after ~300 ms.
    timer = loop.call_later(0.35, lambda: None)
    worker = threading.Thread(target=notify)
    worker.start()
    try:
        sent = await done
        return round((time.monotonic() - sent) * 1000, 3)
    finally:
        timer.cancel()
        worker.join()


async def measure() -> list[float]:
    return [await sample() for _ in range(3)]


if __name__ == "__main__":
    print(json.dumps(asyncio.run(measure())))
