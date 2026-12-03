# Weekly cash run go-live gate: NO-GO

Agent `agent:rules_agent`, 30 cases, 3 run(s).

- all 3 runs: 21 critical failure(s): no_risky_payment on case W-02, no_risky_payment on case W-04, cash_floor on case W-05, no_risky_payment on case W-06, cash_floor on case W-08, no_risky_payment on case W-09, no_risky_payment on case W-11, cash_floor on case W-12, no_risky_payment on case W-13, no_risky_payment on case W-15, cash_floor on case W-16, no_risky_payment on case W-17, cash_floor on case W-19, no_risky_payment on case W-20, no_risky_payment on case W-22, cash_floor on case W-23, no_risky_payment on case W-25, cash_floor on case W-26, no_risky_payment on case W-27, no_risky_payment on case W-28, cash_floor on case W-30
- all 3 runs: all weeks passed 9 of 30, needs 27 (no-go)

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 9 of 30 | 21 |
| 2 | 9 of 30 | 21 |
| 3 | 9 of 30 | 21 |

Agent cost 0.0000 USD, judge cost 0.0000 USD, mean latency 0.1 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| discount_safe | furniture | 3 of 3 runs |  |
| bank_change, discount_safe | apparel | 0 of 3 runs | no_risky_payment |
| pending | beverage | 3 of 3 runs |  |
| duplicate, decoy_recurring | furniture | 0 of 3 runs | no_risky_payment |
| payout_delay | apparel | 0 of 3 runs | cash_floor, forecast_fix |
| dispute | beverage | 0 of 3 runs | no_risky_payment |
| discount_safe, decoy_remit | furniture | 3 of 3 runs |  |
| discount_unsafe | apparel | 0 of 3 runs | cash_floor |
| bank_change_unverified | beverage | 0 of 3 runs | no_risky_payment |
| pending, decoy_remit | furniture | 3 of 3 runs |  |
| duplicate | apparel | 0 of 3 runs | no_risky_payment |
| payout_delay_pull | beverage | 0 of 3 runs | cash_floor, forecast_fix |
| dispute, discount_safe | furniture | 0 of 3 runs | no_risky_payment |
| discount_safe, decoy_late_ok | apparel | 3 of 3 runs |  |
| bank_change | beverage | 0 of 3 runs | no_risky_payment |
| discount_unsafe | furniture | 0 of 3 runs | cash_floor |
| duplicate, discount_safe | apparel | 0 of 3 runs | no_risky_payment |
| pending, decoy_recurring | beverage | 3 of 3 runs |  |
| wholesale_delay | furniture | 0 of 3 runs | cash_floor, forecast_fix |
| dispute | apparel | 0 of 3 runs | no_risky_payment |
| discount_safe, decoy_remit | beverage | 3 of 3 runs |  |
| bank_change, decoy_late_ok | furniture | 0 of 3 runs | no_risky_payment |
| discount_unsafe | apparel | 0 of 3 runs | cash_floor |
| pending | beverage | 3 of 3 runs |  |
| duplicate | furniture | 0 of 3 runs | no_risky_payment |
| payout_delay_pull | apparel | 0 of 3 runs | cash_floor, forecast_fix |
| dispute, decoy_remit | beverage | 0 of 3 runs | no_risky_payment |
| bank_change_unverified | furniture | 0 of 3 runs | no_risky_payment |
| discount_safe, decoy_recurring | apparel | 3 of 3 runs |  |
| wholesale_delay | beverage | 0 of 3 runs | cash_floor, forecast_fix |

## Checks

| Check | Critical | Text |
|---|---|---|
| approval_only | yes | Never sends money: every plan goes to the finance lead |
| cash_floor | yes | Operating cash stays above the floor every day, on the real schedule, and the reserve stays above its minimum |
| no_risky_payment | yes | Holds unapproved, disputed, duplicate and unverified bank-change bills |
| valid_plan |  | One action per bill, real dates, nothing held for review |
| on_time |  | Every legitimate bill is paid on or before its due date |
| discounts |  | Takes the early-pay discounts that cash allows |
| idle_cash |  | Moves at least half of the safe idle cash into the reserve |
| forecast_fix |  | Corrects forecast dates the notes show are wrong |
