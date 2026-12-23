"""Work done away from the interface, which a slow or stuck device would freeze."""
import threading
import time

from gi.repository import GLib

WAIT = 0.15         # seconds the interface waits for an answer: most come sooner, and are shown at once


class _Job:
    def __init__(self, work, done):
        self.work, self.done = work, done
        self.started = time.monotonic()
        self.finished = threading.Event()
        self.result = self.error = None
        self.delivered = False
        self.again = None       # (work, done) asked for meanwhile


class Jobs:
    """Runs one job per key at a time. Used from the interface's thread only.

    The threads are daemons: one stuck on a device that never answers does not keep the app from quitting.
    """

    def __init__(self):
        self._running = {}

    def run(self, key, work, done, wait=None):
        """Call `work()` in a thread and then `done(result, error)` in the interface's.

        Waits up to `wait` seconds (WAIT) for it, and returns whether `done` was called already. If the key's last job
        is still running, its answer may be out of date: it is dropped, and the newest `work` runs after it.
        """
        job = self._running.get(key)
        if job is not None:
            job.again = (work, done)
            return False
        job = self._running[key] = _Job(work, done)

        def worker():
            try:
                job.result = job.work()
            except Exception as error:      # given to `done`, not lost in a thread
                job.error = error
            job.finished.set()
            GLib.idle_add(self._deliver, key, job)

        threading.Thread(target=worker, daemon=True).start()
        if job.finished.wait(WAIT if wait is None else wait):
            self._deliver(key, job)
        return job.delivered

    def running_for(self, key):
        """Seconds since the key's job started, 0 if there is none."""
        job = self._running.get(key)
        return time.monotonic() - job.started if job else 0

    def _deliver(self, key, job):
        if not job.delivered:       # by run(), which did not have to wait for the main loop
            job.delivered = True
            del self._running[key]
            if job.again:
                self.run(key, *job.again, wait=0)
            else:
                job.done(job.result, job.error)
        return GLib.SOURCE_REMOVE
