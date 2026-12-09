from django.dispatch import Signal

# Sent after the transaction of an adoption commits; kwarg: `amendment_id`.
amendment_adopted = Signal()
