from django.dispatch import Signal

# Sent inside the withdrawal transaction, after the amendment row is locked and before the
# journal write; kwarg: `amendment`. Receivers must lock before they write the journal.
amendment_withdrawn = Signal()
