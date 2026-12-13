# Task: PointsLedger

Implement the class `PointsLedger` in `src/ledger.py`. It keeps the loyalty points of the members of
a shop: members earn points with purchases, spend them with redemptions, points expire, purchases
can be refunded, and every member has a tier that depends on recent spending.

```python
class PointsLedger:
    def __init__(self) -> None: ...
    def purchase(self, member: str, amount_cents: int, day: int) -> str: ...
    def redeem(self, member: str, points: int, day: int) -> str: ...
    def refund(self, txn_id: str, day: int) -> None: ...
    def balance(self, member: str, day: int) -> int: ...
    def tier(self, member: str, day: int) -> str: ...
```

Days are whole numbers (day 0, day 1, ...). Amounts are in cents. All results are integers or
strings; no floating point numbers are involved.

Rules:

- R1: **Members.** A member is identified by a string. Members are compared exactly (case-sensitive,
  no trimming). `balance` and `tier` of a member without any purchase return 0 and "basic"; such
  calls are valid (R4 still applies).
- R2: **Type errors.** `member` and `txn_id` must be of type `str`. `amount_cents`, `points` and `day`
  must be of type `int`; `bool` is not accepted. Otherwise the method raises `TypeError`.
- R3: **Value errors.** `member` must not be empty and must not consist only of spaces, tabs and
  newlines. `amount_cents` and `points` must be at least 1. `day` must be at least 0. Otherwise the
  method raises `ValueError`.
- R4: **Time order.** The `day` of every call of any method, including `balance` and `tier`, must be
  greater than or equal to the largest `day` of all previous successful calls of any method
  (including `balance` and `tier`) on the same ledger object. Otherwise the call raises `ValueError`.
  Several calls on the same day are allowed.
- R5: **Failed calls change nothing.** A call that raises an exception leaves the ledger exactly as
  it was: no points, refunds, transaction ids or days are recorded. If a call violates R2 and also
  any rule that raises `ValueError` (R3, R4, R11, R15), `TypeError` is raised.
- R6: **Transaction ids.** Every successful `purchase` and every successful `redeem` returns a new
  transaction id. The ids are "T1", "T2", "T3", ... in the order of these calls, counted over all
  members of the ledger object.
- R7: **Tier.** The qualifying spend of a member on day `d` is the sum of `amount_cents` of the
  member's purchases made on days `d-29` to `d` (inclusive) that have not been refunded.
  `tier(member, d)` is "gold" if the qualifying spend is at least 150000, "silver" if it is at least
  50000, and "basic" otherwise.
- R8: **Earning.** A purchase earns `amount_cents * rate // 10000` points (rounded down), where the
  rate is 100 for "basic", 125 for "silver" and 150 for "gold". The tier used is the member's tier on
  the purchase day *before* this purchase is counted; earlier purchases on the same day do count.
  Example: a "silver" member buying for 1999 cents earns 24 points.
- R9: **Lots and expiry.** The points earned by one purchase form a lot. A lot of a purchase made on
  day `p` is valid on the days `p` to `p + 89` (inclusive) and expired from day `p + 90` on. Points
  of an expired lot can no longer be used and are lost.
- R10: **Balance.** `balance(member, d)` is the sum of the points remaining in the member's lots
  that are valid on day `d`.
- R11: **Redeem validation.** `points` must be a multiple of 50. It must not be larger than
  `balance(member, day)`. Otherwise `redeem` raises `ValueError`.
- R12: **Redeem order.** A redemption takes its points from the member's valid lots, oldest lot
  first: earliest purchase day first; on the same day, the lot of the earlier purchase (smaller
  number in its id, e.g. T9 before T10) first. A lot is used up completely before the next one is
  used.
- R13: **Refund.** `refund(txn_id, day)` refunds a purchase. From then on the purchase no longer
  counts for the qualifying spend (R7), and the points remaining in its lot are removed.
  A refund does not recompute the points earned by other purchases, even if they were earned with a
  tier that included the refunded purchase. Other lots lose points only through R14.
- R14: **Clawback.** Let `n` be the number of points that redemptions took from the refunded
  purchase's lot (R12). `n` points are taken back from the member's other lots that are valid on the
  refund day, in the order of R12. If these lots do not hold enough points, they are emptied and the
  rest is not taken back; a balance never becomes negative. This also applies if the refunded lot
  has expired by the refund day; points that expired unused were not taken by redemptions. Points
  removed by a clawback do not count as taken by redemptions for a later refund of another purchase.
  Example: a lot of 100 points of which 50 were redeemed is refunded; the member's other valid lots
  lose 50 points.
- R15: **Refund errors.** `refund` raises `ValueError` if `txn_id` is not a transaction id returned
  by this ledger object, if it belongs to a redemption (redemptions are final), or if the purchase
  was already refunded.

Do not change the class name or the method signatures.
