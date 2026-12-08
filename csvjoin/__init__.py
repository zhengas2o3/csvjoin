"""csvjoin: join two CSV files on key columns.  Pure standard library."""

from .join import JoinError, join_tables, read_csv, write_csv

__version__ = "0.1.0"

__all__ = ["JoinError", "join_tables", "read_csv", "write_csv", "__version__"]
