"""What one internet address may ask for. The limits of a number, an email and a sign-up are in ``codes``.

A school, and a mobile operator, is one address with many students behind it.
"""

from crudauth.ratelimit import KeyBy, RateLimit

from ....infrastructure.auth.setup import auth

CODES_SENT = "contact_code_sent"
CODES_SENT_PER_IP = RateLimit(60, 3600)
CODES_TRIED = "contact_code_tried"
CODES_TRIED_PER_IP = RateLimit(200, 3600)

count_a_code_sent = auth.rate_limit(CODES_SENT, CODES_SENT_PER_IP, key=KeyBy.IP)
count_a_code_tried = auth.rate_limit(CODES_TRIED, CODES_TRIED_PER_IP, key=KeyBy.IP)
