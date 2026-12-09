import json

from django.db import connection


def raw_update_payload(seq: int, payload: dict) -> None:
    """Rewrite a journal payload with plain SQL, simulating direct database access."""
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE journal_journalentry SET payload = %s WHERE seq = %s",
            [json.dumps(payload), seq],
        )
