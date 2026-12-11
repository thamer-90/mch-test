import os
import threading
import time
from http.server import ThreadingHTTPServer


class Server(ThreadingHTTPServer):
    def __init__(self, *args, **kwargs):
        self.slots = threading.BoundedSemaphore(int(os.getenv("OVR_MAX_CONNECTIONS","48")))
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            request.settimeout(10)
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def read_body(handler,length):
    deadline=time.monotonic()+10
    chunks=bytearray()
    while len(chunks)<length:
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise TimeoutError()
        handler.connection.settimeout(remaining)
        chunk=handler.rfile.read1(min(16384,length-len(chunks)))
        if not chunk:
            raise ValueError()
        chunks.extend(chunk)
    return bytes(chunks)
