from sqlalchemy import inspect

from database import engine
import models
from notification_models import (
    Notification,
    NotificationPreference,
)


def main():
    Notification.__table__.create(
        bind=engine, checkfirst=True
    )

    NotificationPreference.__table__.create(
        bind=engine, checkfirst=True
    )

    inspector = inspect(engine)

    for table_name in (
        "notifications",
        "notification_preferences",
    ):
        if not inspector.has_table(table_name):
            raise RuntimeError(
                f"Table not found: {table_name}"
            )

        print(f"SUCCESS: {table_name} table exists.")

        columns = inspector.get_columns(table_name)

        for column in columns:
            print(f"  - {column['name']}")

    print("Notification database setup completed.")


if __name__ == "__main__":
    main()
