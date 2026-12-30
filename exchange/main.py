"""Single-event-loop TCP server. Run with python -m exchange.main --port PORT."""
import argparse
import asyncio
import json
from itertools import count

from exchange.protocol import Session


def encode(message):
    return json.dumps(message, separators=(",", ":")).encode() + b"\n"


class Server:
    def __init__(self):
        self.session = Session()
        self.clients = {}
        self.ids = count(1)

    def dispatch(self, sender, line):
        # No await between processing an input and queuing ALL of its outputs.
        replies, snapshot = self.session.process(sender, line)
        for recipient, message in replies:
            writer = self.clients.get(recipient)
            if writer is not None:
                writer.write(encode(message))
        update = encode(snapshot)
        for writer in self.clients.values():
            writer.write(update)

    async def connect(self, reader, writer):
        client = next(self.ids)
        self.clients[client] = writer
        try:
            # Discard oversized frames through their newline without retaining
            # unlimited bytes or interpreting a suffix as another command.
            partial = bytearray()
            while chunk := await reader.read(8192):
                for part in split_frames(chunk):
                    partial.extend(part[:4097 - len(partial)])
                    if part.endswith(b"\n"):
                        self.dispatch(client, bytes(partial))
                        partial.clear()
                        await writer.drain()
            if partial:
                self.dispatch(client, b"")
        except ConnectionError:
            pass
        finally:
            self.clients.pop(client, None)
            writer.close()


def split_frames(chunk):
    start = 0
    while (end := chunk.find(b"\n", start)) >= 0:
        yield chunk[start:end + 1]
        start = end + 1
    if start < len(chunk):
        yield chunk[start:]


async def serve(port):
    server = await asyncio.start_server(Server().connect, "0.0.0.0", port)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(serve(parser.parse_args().port))
