"""Offline end-to-end checks. Run from the project root, or mount this file in /app."""
import csv
import json
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

HOST = "127.0.0.1"


def command(name, **values):
    for line in Path("horizon.yaml").read_text(encoding="utf-8").splitlines():
        if line.startswith(name + ":"):
            runner, *parts = line.split()[1:]
            assert runner == "python"
            return [sys.executable, *(part.format(**values) for part in parts)]
    raise ValueError(name)


def check_files(folder):
    prices = folder / "custom prices.csv"
    weights = folder / "decisions.csv"
    equity = folder / "curve.csv"
    header = "date,ticker,open,high,low,close,volume\n"
    rows = ["2024-01-02,A,30,35,29,33,10\n", "2024-01-01,A,20,22,19,21,11\n"]
    prices.write_text(header + "".join(rows), encoding="utf-8-sig")
    strategy = command("strategy", prices=prices, weights=weights)
    subprocess.run(strategy, check=True, timeout=30)
    before = weights.read_bytes()
    prices.write_text(header + "2024-01-03,B,1,2,1,1,1\n" + "".join(rows), encoding="utf-8")
    subprocess.run(strategy, check=True, timeout=30)
    assert weights.read_bytes().startswith(before)
    with weights.open() as stream:
        assert list(csv.reader(stream)) == [
            ["date", "ticker", "weight"], ["2024-01-01", "A", "0.200000000"],
            ["2024-01-02", "A", "0.200000000"], ["2024-01-03", "B", "0.200000000"]]
    subprocess.run(command("backtest", prices=prices, weights=weights, cash=1000,
                           cost=0.01, out=equity), check=True, timeout=30)
    with equity.open() as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == ["date", "equity"]
        result = [(row["date"], float(row["equity"])) for row in reader]
        assert result == [("2024-01-01", 1000), ("2024-01-02", 1018), ("2024-01-03", 1018)]


def send(sock, message):
    sock.sendall(json.dumps(message).encode() + b"\n")


def receive(stream):
    line = stream.readline()
    assert line.endswith(b"\n") and len(line) <= 4096, line
    return json.loads(line)


def start(stack, args):
    proc = subprocess.Popen(args)
    def stop():
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=5)
    stack.callback(stop)
    return proc


def check_network(sessions=1, steps=50):
    with ExitStack() as stack:
        with socket.socket() as probe:
            probe.bind((HOST, 0))
            port = probe.getsockname()[1]
        engine = start(stack, command("engine", port=port))
        streams = []
        clients = []
        for _ in range(4):
            deadline = time.monotonic() + 8
            while True:
                try:
                    sock = socket.create_connection((HOST, port), timeout=2)
                    break
                except OSError:
                    if time.monotonic() >= deadline or engine.poll() is not None:
                        raise
                    time.sleep(0.02)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            clients.append(stack.enter_context(sock))
            streams.append(stack.enter_context(sock.makefile("rb")))
            send(sock, {"type": "reset"})
            for file in streams:
                assert receive(file)["seq"] == 0

        def transact(owner, message):
            send(clients[owner], message)
            replies = [[] for _ in streams]
            for index, file in enumerate(streams):
                while (reply := receive(file))["type"] != "book_update":
                    replies[index].append(reply)
                if index == 0:
                    book = reply
                else:
                    assert reply == book
            return replies, book

        # The server must recover after an oversized frame split across TCP reads.
        clients[0].sendall(b"x" * 9000 + b"\n" + b'{"type":"reset"}\n')
        assert receive(streams[0]) == {"type": "error", "reason": "malformed"}
        for file in streams:
            assert receive(file)["seq"] == 1
            assert receive(file)["seq"] == 0

        for session in range(sessions):
            tick = (1, 5, 10)[session % 3]
            transact(0, dict(type="reset", tick=tick))
            for owner, side, price in ((1, "buy", 990), (2, "sell", 1010)):
                responses, book = transact(owner, dict(type="new_order", side=side,
                    client_id="depth", qty=10, price=price))
                assert responses[owner][0]["status"] == "accepted"
            with ExitStack() as trial:
                listener = trial.enter_context(socket.create_server((HOST, 0)))
                listener.settimeout(5)
                bot = start(trial, command("bot", host=HOST, port=listener.getsockname()[1]))
                conn = trial.enter_context(listener.accept()[0])
                conn.settimeout(2)
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                source = trial.enter_context(conn.makefile("rb"))
                send(conn, dict(type="session_start", session=str(session), tick=tick,
                                steps=steps, step_ms=100, max_inventory=100, max_msgs_per_step=5))
                inventory = 0
                fills = 0
                for n in range(steps):
                    send(conn, book)
                    send(conn, dict(type="step", n=n, inventory=inventory, cash=0, t_ms=n * 100))
                    actions = []
                    while (message := receive(source))["type"] != "end_step":
                        assert message["type"] in ("new_order", "cancel")
                        actions.append(message)
                        assert len(actions) <= 5
                    assert message["n"] == n
                    # Alternate sustained pressure so both inventory limits are exercised.
                    side = "sell" if (n // 25 + session) % 2 == 0 else "buy"
                    for owner, action in [*((0, a) for a in actions), (3, dict(
                            type="new_order", order_type="market", side=side,
                            qty=5, client_id=str(n)))]:
                        responses, book = transact(owner, action)
                        for event in responses[0]:
                            if event["type"] == "fill":
                                inventory += event["qty"] * (1 if event["side"] == "buy" else -1)
                                fills += 1
                                assert abs(inventory) <= 100
                            if event["type"] == "ack":
                                assert event["status"] != "rejected"
                            send(conn, event)
                assert fills > 0, "No bot trades"
                send(conn, dict(type="session_end", pnl=0, inventory=inventory, penalty=0))
                assert bot.wait(timeout=3) == 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check_files(Path(directory))
    check_network(sessions=10)
    print("Passed: strategy, backtest, four TCP clients and ten local simulated bot sessions.")
