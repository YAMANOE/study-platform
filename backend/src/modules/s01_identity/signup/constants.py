"""Constants of signing up."""

from datetime import timedelta

SIGNUP = "signup"
"""What a sign-up's token is good for."""

SIGNUP_LIFETIME = timedelta(hours=1)
"""From the first step to the last. No document gives a number."""

SIGNUP_STARTED = "SignupStarted"
SIGNUP_CONTACT_CHANGED = "SignupContactChanged"
