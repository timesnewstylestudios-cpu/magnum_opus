# Multiplayer notes

Not implemented. This is the design to build later, so the single-player save
format does not grow a coin.

## Goal

Two or more peers share one planet. There is no server operator, no account,
and no currency. Agreement is about **which blocks exist**, not about who is
rich.

## Transport

Peers find each other over a direct channel (start with a manual address or a
local broadcast; a later hole-punch can sit in front of the same messages).
Each peer simulates its own player locally. Block edits and circuit toggles
are the shared events.

## Ledger, without coins

Every shared change is a record:

```
index, previous_hash, peer_id, time_s, edits[], signature
```

`previous_hash` chains the records. Peers keep the chain. A new peer copies
it and then regenerates terrain from the save header (seed, face size, depth)
and replays the edits, which is the same operation as loading a `.mop` file.

Rules that keep it from becoming a token system:

- Records are not transferable value. There is no balance, mint, or fee.
- A peer's identity is a signing key they generate locally. Losing it means
  you cannot append as that peer. It does not spend anything, because nothing
  is spent.
- Conflicts (two peers write the same cell) resolve by chain order: the
  earlier record stands, the later one is a new edit on top if the authors
  still want it. There is no auction.
- The chain is append-only for history. Compaction may snapshot the resulting
  edit map into an ordinary `.mop` plus a hash of the chain tip, so old
  records can be archived without inventing a side economy.

## What is deliberately absent

No coin, token, wallet, gas, marketplace, or reward. The ledger is a log of
the world.
