# What Play reports, fixed before release

Written in truth session 8 (2026-12-12), before any visitor played. A change to anything below is
recorded with its reason in the truth log before it ships.

## The assignment

- At **Start**, the page draws three 32-bit numbers with `crypto.getRandomValues`, in the visitor's
  browser.
- **The arm:** SYNAPSE's suggested order is shown at every decision exactly when the first draw is
  odd. The visitor cannot choose it, see it beforehand, or change it during the game. A reviewer of
  the plan's first version made this point: letting players choose would confound the comparison
  (PLAN section 16).
- **The demand:** the other two draws form the store's 63-bit seed. The same seed drives the
  visitor's store, the strong rule's and SYNAPSE's, so all three meet the same customers.
- **Disclosure:** the draw and the arm are shown to the visitor when the coin is flipped and again
  with the results.

## What the visitor sees

- **At each decision**, for the products ordered from that supplier:
  - the units on the shelf;
  - those that spoil before this order arrives;
  - the units already on the way;
  - the units sold since the last order;
  - only in the advice arm, SYNAPSE's suggested order: what freeze C's composition orders given the
    visitor's own store.
- **At the end**, for the six featured products over the days played, in the visitor's store, the
  rule's and SYNAPSE's:
  - the share of customers served (fill);
  - the units sold, lost and wasted;
  - the money lost: the sealed objective's per-product cost (PREREG-1 section 2) of missed margin,
    spoiled stock and holding;
  - the money lost, product by product.
- **The words beside the results:** one game is mostly luck. The fair comparison is on the proof page,
  where SYNAPSE was never much worse than the rule and not shown better. In most situations SYNAPSE
  orders exactly what the rule orders, so the game is the visitor against both.

## What is collected

Nothing. The game runs in the visitor's browser tab and is never sent anywhere (the floor has no
write path: PLAN, bet B6; decision D-15). "Save my game" writes a file to the visitor's own
computer. A browser test proves that no request leaves the page or its worker once Play is ready.

## If sharing is ever approved: the analysis, fixed now (exploratory, C6)

Sharing is not part of the release's floor, and only the operator can approve it. It would need
consent and a privacy notice, under India's DPDP Act and the GDPR. If it is approved, the analysis
is this one:

1. **The unit:** one completed game.
2. **The outcome:** the visitor's money lost on the six products minus the rule's, on the same seed.
   The pairing removes most of the luck of the customers.
3. **The estimate:** the difference in mean outcome between the advice arm and the other, with a 95%
   bootstrap interval (10,000 resamples of games within each arm).
4. **Beside it:** in the advice arm, the share of orders equal to the suggestion (adherence).
5. **Reporting:** labelled exploratory, published whatever its sign, with the number of games in
   each arm. The plan's bet B5 put the chance of a usable sample at 50%.
