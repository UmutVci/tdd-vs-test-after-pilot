# Change request 1: platinum tier and tier-dependent expiry

The requirements in SPEC.md change as described below. Rules that are not mentioned here stay
exactly as they are in SPEC.md.

- R7 is replaced by: **Tier.** The qualifying spend of a member on day `d` is the sum of
  `amount_cents` of the member's purchases made on days `d-29` to `d` (inclusive) that have not been
  refunded. `tier(member, d)` is "platinum" if the qualifying spend is at least 400000, "gold" if it
  is at least 150000, "silver" if it is at least 50000, and "basic" otherwise.
- R8 is replaced by: **Earning.** A purchase earns `amount_cents * rate // 10000` points (rounded
  down), where the rate is 100 for "basic", 125 for "silver", 150 for "gold" and 200 for "platinum".
  The tier used is the member's tier on the purchase day *before* this purchase is counted; earlier
  purchases on the same day do count. This tier is called the lot's *earning tier*.
- R9 is replaced by: **Lots and expiry.** The points earned by one purchase form a lot. The validity
  length `L` of a lot depends on its earning tier: 90 days for "basic", 120 for "silver", 180 for
  "gold" and 365 for "platinum". A lot of a purchase made on day `p` is valid on the days `p` to
  `p + L - 1` (inclusive) and expired from day `p + L` on. Points of an expired lot can no longer be
  used and are lost. The earning tier of a lot is fixed when the purchase is made. Later purchases,
  refunds and changes of the member's tier change neither the points nor the validity of existing
  lots.
