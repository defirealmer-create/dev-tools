# Hosts or data?

Lanledger journals **neighbor-table observations**, not a host inventory.

| Framing | Meaning here |
|---------|----------------|
| **Data** | Each snapshot is a point-in-time dump of kernel neigh/ARP rows (`ip`, `mac`, `dev`, `state`). Events are deltas between dumps. |
| **Not hosts** | A row appearing does not prove a named machine, owner, or inventory record. Incomplete/FAILED neigh entries are still data. |
| **Stable id** | When a MAC is present it is preferred as the stable key (`ip_moved` follows the MAC). Without a MAC, identity falls back to IP. |

Use this ledger to answer “what changed in the table?” — then correlate elsewhere if you need asset names. Do not treat the journal as CMDB truth.
