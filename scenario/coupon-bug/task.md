Fix the checkout. Buying three $100 seats costs $200, but applying BUILD20
makes the price jump to $240. It should drop to $160.

Every third seat is free, including the sixth and ninth. BUILD20 takes 20%
off the remaining paid seats once. Removing the coupon must keep the free
seats. Changing quantity with a coupon active must keep both offers (going
from two to six seats should cost $320). For all quantities 1–10, show the
full subtotal, combined savings and final total. Keep repeated applications
idempotent, preserve invalid-code handling and reset to one seat with no coupon.
Add a regression test for these interactions.
