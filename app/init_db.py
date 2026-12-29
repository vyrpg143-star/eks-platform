"""Create the table. Runs in an init container, before the API starts."""
import logging
import sys
import time

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.schema import CreateTable

from app.db import Note, make_engine

log = logging.getLogger("init-db")


def create_table(engine):
    # IF NOT EXISTS is safe when several pods start at the same moment.
    with engine.begin() as conn:
        conn.execute(CreateTable(Note.__table__, if_not_exists=True))


def main(attempts=30, wait=2):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    engine = make_engine()
    for attempt in range(1, attempts + 1):
        try:
            create_table(engine)
            log.info("Database table is ready")
            return 0
        except (SQLAlchemyError, ClientError, BotoCoreError) as exc:
            log.warning("Attempt %s of %s: %s", attempt, attempts, exc)
            time.sleep(wait)
    return 1


if __name__ == "__main__":
    sys.exit(main())
