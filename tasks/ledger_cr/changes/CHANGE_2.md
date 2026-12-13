# Change request 2: partial refunds

The requirements in SPEC.md, as changed by CHANGE_1.md, change as described below. Rules that are
not mentioned here stay exactly as they are.

The signature of `refund` becomes:

```python
    def refund(self, txn_id: str, day: int, amount_cents: int | None = None) -> None: ...
```

- R2 is extended: `amount_cents` of `refund` must be `None` or of type `int`; `bool` is not
  accepted. Otherwise `refund` raises `TypeError`.
- R3 is extended: if `amount_cents` of `refund` is an `int`, it must be at least 1. Otherwise
  `refund` raises `ValueError`.
- R13 is replaced by: **Refund.** A purchase can be refunded in one or more parts. The *refunded
  amount* of a purchase is the sum of the amounts of all its successful refunds (a refund with
  `amount_cents=None` refunds, and counts with, the remaining amount at that time); its *remaining
  amount* is its `amount_cents` minus its refunded amount. `refund(txn_id, day, amount_cents)`
  refunds `amount_cents` of the purchase; `amount_cents=None` refunds its whole remaining amount.
  The qualifying spend (R7) counts a purchase with its remaining amount instead of its full amount.
  A refund does not recompute the points earned by any purchase.
- R14 is replaced by: **Points of a refund.** Let `E` be the points the purchase earned, `A` its
  `amount_cents`, and `F_before` and `F_after` its refunded amount before and after this refund.
  The refund removes `k = E * F_after // A - E * F_before // A` points, in two steps:
  1. From the purchase's own lot: if the lot is valid on the refund day, `m = min(k, points
     remaining in the lot)` points are removed from it; otherwise `m = 0`.
  2. Clawback: let `n` be the number of points that redemptions took from this lot (R12) and `c` the
     sum of the clawback amounts of the purchase's earlier refunds. The clawback amount of this
     refund is `min(k - m, n - c)`. That many points are taken from the member's other lots that are
     valid on the refund day, in the order of R12. If these lots do not hold enough points, they are
     emptied and the rest is not taken back; a balance never becomes negative. The clawback amount
     counts in full for `c`, even if not all of it could be taken.
  Points removed in step 1 or by a clawback do not count as taken by redemptions.
  Example: `E = 100`, `A = 10000`, no earlier refund, refund of 2500 cents: `k = 25`.
- R15 is replaced by: **Refund errors.** `refund` raises `ValueError` if `txn_id` is not a
  transaction id returned by this ledger object, if it belongs to a redemption (redemptions are
  final), if the purchase's remaining amount is 0, or if `amount_cents` is larger than the
  purchase's remaining amount.
