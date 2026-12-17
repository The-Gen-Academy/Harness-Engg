# Frontend debugging procedure

Use this procedure for bug-fixing work in a browser-based application.

1. Reproduce the reported behavior before changing code.
2. Identify the underlying state transition that produces the behavior.
3. Fix the root cause rather than only hiding the visible symptom.
4. Make the smallest reasonable change.
5. Add a regression test without weakening or deleting existing tests.
6. Test adjacent user flows that depend on the same state.
7. Report the change and the evidence supporting completion.

For this coupon scenario, the harness reproduces the `combined_offers` and `seat_changes` flows
before model work and supplies the current contents of `app.js`,
`tests/test_checkout.py`, and `tests/conftest.py`. Treat that evidence as
authoritative and do not spend turns repeating those reads or checks.

Keep only quantity and activeCoupon in state. Delete the totalCents field
and all state.totalCents reads and writes from every function. Handlers
update inputs and call render. Preserve all selectors, validation and reset.

In render, trace the money in cents in this order using local constants.

1. Gross subtotal is the list price of all seats.
2. Paid seats exclude one free seat per complete group of three.
3. Base price is paid seats times the seat price.
4. Final total is the base price with no coupon, or 80% of the base price
   rounded to cents with BUILD20. Use this local value for #total.
5. Combined savings is gross subtotal minus final total. Keep the existing
   currency formatter and Unicode minus for #discount.

Check the arithmetic before submitting. Three seats save $100 even with no
coupon. With the coupon the savings are $140, which includes the free seat.
An invalid code leaves any active discount unchanged.

Add the regression test under a new descriptive filename such as
`tests/test_coupon_regression.py`. Follow the existing Playwright test style: use
the `checkout_page` fixture, `locator(...)`, and `inner_text()` or
`text_content()`. The regression must fail against the buggy starter and pass
against the candidate. Test 3 seats ($200), apply twice ($160), remove ($200),
reapply, change to 6 ($320), reset ($100). Fill `#quantity` and
blur it to commit a change. Check intermediate totals, not only the final reset.
A failed write tool call means no change occurred and must
not be reported as completed.

After a successful submit_candidate, return a short change summary immediately.
The harness automatically runs pytest and browser verification on submission
when you return. Leave time for its independent checks and revision feedback.
