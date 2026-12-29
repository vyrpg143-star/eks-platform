"""Database table and connection."""
import json
import os

import boto3
from botocore.config import Config
from sqlalchemy import URL, String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Note(Base):
    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(String(500))


def make_engine(url=None):
    if url:
        return create_engine(url)

    options = {"connect_timeout": 3}
    if os.getenv("DB_SSL_CA"):
        options["ssl"] = {"ca": os.environ["DB_SSL_CA"]}  # encrypts and checks the server
    engine = create_engine(
        URL.create("mysql+pymysql", host=os.environ["DB_HOST"], port=3306, database=os.environ["DB_NAME"]),
        pool_pre_ping=True,
        connect_args=options,
    )
    login = login_source()

    @event.listens_for(engine, "do_connect")
    def add_login(dialect, record, args, params):
        params["user"], params["password"] = login()

    return engine


def login_source():
    """Return a function that gives the current user name and password.

    On AWS the password is read for every new connection, not once at start-up,
    because RDS replaces it automatically every 7 days.
    """
    secret_arn = os.getenv("DB_SECRET_ARN")
    if not secret_arn:
        return lambda: (os.environ["DB_USER"], os.environ["DB_PASSWORD"])

    limits = Config(connect_timeout=2, read_timeout=2, retries={"total_max_attempts": 2})
    client = boto3.client("secretsmanager", config=limits)

    def from_secrets_manager():
        secret = json.loads(client.get_secret_value(SecretId=secret_arn)["SecretString"])
        return secret["username"], secret["password"]

    return from_secrets_manager
