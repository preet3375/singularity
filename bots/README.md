# Week 1 market maker

Run `python bots/main.py --host 127.0.0.1 --port 9100` with the simulator's
address and port. The simulator sends the session limits, book snapshots,
inventory and step numbers. The exchange on its own does not drive steps.

The bot quotes up to five units per side, limited by available inventory
capacity. It waits for a price reference on an empty book. Outstanding
orders occupy their side until acknowledged, filled or cancelled. A frozen
session produces only end-of-step replies until termination.

See the [offline integration checks](../submission/README.md) for a complete run.
