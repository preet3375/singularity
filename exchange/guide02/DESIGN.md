# Matching design

Divit Sambodhi · Assigned reviewer Chintan Makvana

[The row format](README.md#protocol) converts whole rupees to integer paise before matching. A market's zero is a placeholder. Only a positive maker price can reach a trade.

## State after event 4

| Priority | Bids | Asks |
|---|---|---|
| Best | 99 → D × 6 | 101 → B × 3 → C × 5 |
| Next | empty | 102 → A × 4 |

OrderBook stores a min-heap of ask prices and a min-heap of negated bids. Each price maps to a deque of IDs, with aggregate live volume stored separately. An ID dictionary holds immutable order snapshots. Replacing a snapshot preserves insertion order, so scanning active snapshots yields arrival order even when price priority differs.

Replay tracks every accepted ID, including incoming orders that never rest. Filling, cancelling or expiring never frees the ID. X removes the live remainder only. Unknown, terminal and repeated cancels reject. The book marks cancelled snapshots and skips them lazily when a queue reaches them. The funded API separately keys retries by trader and client ID.

## Processing an arrival

1. Validate fields and ID. The exercise gives each ID a distinct participant and uses an isolated book. The funded API locks, reserves and checks the executable path for self-trades before settlement.
2. Inspect the opposite best queue. A buy limit stops above its limit and a sell limit stops below it. Markets have no price boundary. An empty opposite side ends matching.
3. Trade the smaller remainder at the maker's price. Reduce both sides equally. A partial maker keeps its place. At event 5, E consumes B's three then three from C at 101. C keeps two ahead of A. A filled head leaves the queue.
4. Repeat until done or blocked. Append a limit remainder to its queue, expire a market remainder immediately, or mark a complete order filled. Emit fills in execution order.

Both paths use MatchingEngine._execute. Only the funded path settles accounts. It quotes all executable asks under the lock for market buys and reserves the requested shares for market sells. It releases unused sell inventory immediately.

## Costs and trade-offs

For H heap entries, P active prices and N historical orders, dictionary lookup, lazy cancellation and append at an existing level average O(1). Adding a new heap price costs O(log H). A clean best quote reads one heap root and one queue head in O(1). A sweep with F fills, D dead queue entries skipped and K heap removals costs O(F + D + K log H) plus any insertion. Each dead entry is removed at most once. Final OPEN scans O(N). The funded preflight sorts levels and visits queue entries, up to O(P log P + N) per scan, including the extra market buy quotes. History uses O(N) book space plus trade records.

A single unsorted list would scan all orders for the best price. Sorted arrays shift entries on insertion. A heap per order complicates middle cancellation and time ties. Price heaps plus queues keep FIFO explicit, at the cost of retained snapshots and occasional cleanup.

## Scope

One in-memory stock, sequential exercise events, no persistence or network recovery. Week 2 adds the actual Contract 2 TCP adapter with newline-delimited JSON new_order and cancel messages, ack, fill and book_update responses, participant identity and connection handling. Keep protocol validation separate and rerun these fixtures against the same matcher.
