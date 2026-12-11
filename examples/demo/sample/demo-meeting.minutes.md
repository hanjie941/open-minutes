# Fernleaf Product Sync - Minutes

## Meeting Details

| Field     | Value |
|-----------|-------|
| Date      | [TO BE CONFIRMED] |
| Time      | [TO BE CONFIRMED] |
| Location  | [TO BE CONFIRMED] |
| Recording | demo-meeting.m4a |
| Duration  | 00:01:04 |

## Attendees

- Maya - product manager, facilitator *(inferred)*
- Daniel - engineering lead *(inferred)*
- Priya - growth and onboarding *(inferred)*

## Agenda

1. Beta launch date
2. Onboarding redesign
3. Analytics migration to Postgres

## Summary

The team agreed to launch the Fernleaf beta on Monday the fourteenth, conditional on a fix for
the older-Android-tablet crash being merged by Wednesday. The shorter onboarding flow looks
promising but will be validated with an A/B test before adoption. The Postgres analytics
migration was left open pending a hosting cost estimate.

## Topics Discussed

### 1. Beta launch readiness [00:00:10]

- QA signed off on build 42; the only open issue is a crash on older Android tablets [00:00:10].
- The crash affects roughly two percent of the test group, and a fix is expected by Wednesday [00:00:19].
- Marketing needs at least three days' notice for the announcement, which shaped the proposed date [00:00:23].

### 2. Onboarding redesign [00:00:37]

- The new flow reduces sign-up from seven steps to four [00:00:37].
- Early tests show higher completion, but the sample is too small to rely on [00:00:37].
- The team prefers to confirm the result with a controlled experiment before committing [00:00:43].

### 3. Analytics migration to Postgres [00:00:52]

- Moving analytics to Postgres is proposed, but the hosting cost has not yet been confirmed with finance [00:00:52].

## Decisions Made

| # | Decision | Timestamp |
|---|----------|-----------|
| 1 | Launch the beta on Monday the fourteenth, provided the tablet crash fix is merged by Wednesday. | [00:00:29] |
| 2 | Validate the new onboarding flow with an A/B test before adopting it. | [00:00:46] |

## Next Steps / Action Plan

| # | Action | Owner | Due | Timestamp |
|---|--------|-------|-----|-----------|
| 1 | Merge the fix for the older-Android-tablet crash. | Daniel *(inferred)* | Wednesday | [00:00:19] |
| 2 | Set up the onboarding A/B test and share results. | Priya | In two weeks | [00:00:46] |
| 3 | Confirm the Postgres hosting cost with finance and bring the estimate to the next sync. | Daniel | Next week's sync | [00:00:58] |
| 4 | Prepare the beta announcement (needs three days' lead time). | [TO BE CONFIRMED] | [TO BE CONFIRMED] | [00:00:23] |

## Open Questions

- Should analytics move to Postgres? Parked until the cost estimate is available [00:00:58].
- Does the beta date slip if the tablet fix misses Wednesday? Not discussed [00:00:29].
