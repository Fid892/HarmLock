"""Create the monitoring table in the configured database."""

from database import engine
import models
import search_models
from monitoring_models import MonitoredSearch


def main():
    MonitoredSearch.__table__.create(
        bind=engine,
        checkfirst=True,
    )
    print("SUCCESS: Monitoring table is ready.")


if __name__ == "__main__":
    main()
