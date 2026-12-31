# Appointment review and recovery

[Voice Studio](voice.md) · [Database tests](testing.md)

The calendar is a simulation in Europe/Berlin. Before confirming, check the appointment type, full date, local time, final readback and explicit agreement. A correction invalidates the earlier proposal. A refusal stops follow-up. If evidence is incomplete, save without a booking or leave the review pending.

The [booking transaction](../app/booking/storage.py) rechecks availability, scopes the case and records the outcome, summary, internal action and appointment when appropriate. A competing booking can take a slot after it appeared free. Refresh the calendar and obtain new agreement before choosing a replacement.

After an interrupted save, use the existing request key and check the same CRM record. Avoid duplicate requests. A reviewed amendment adds a decision without silently replacing the original evidence. No external invitation is sent.
