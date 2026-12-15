"""GEO-0011: migrate() must not leak its advisory lock.

Regression: migrate() took a session-level pg_advisory_lock that was only
released on connection close. CLI commands keep their connection open for
the life of the process (`workflow run --daemon`), so the first daemon
held the lock forever and every later `python -m meridian ...` hung in
pg_advisory_lock (observed: three CLI processes blocked > 700 s)."""
import unittest

import psycopg.errors

from tests.db_util import requires_pg, fresh_conn


@requires_pg
class MigrateLockTest(unittest.TestCase):
    def test_long_lived_connection_does_not_block_other_migrators(self):
        from meridian import db
        a = fresh_conn()          # stands in for a worker daemon
        b = fresh_conn()
        try:
            db.migrate(a)
            a.commit()            # exactly what cli._pg() does, then stays open
            # a second process must be able to migrate while `a` lives on
            b.execute("SET lock_timeout = '3s'")
            db.migrate(b)         # pre-fix: LockNotAvailable after 3 s
            b.commit()
            held = a.execute(
                "SELECT count(*) FROM pg_locks WHERE locktype='advisory'"
                " AND pid=pg_backend_pid()").fetchone()[0]
            self.assertEqual(held, 0, "migrate() leaked an advisory lock")
        finally:
            a.close()
            b.close()

    def test_lock_released_even_when_migration_fails(self):
        import tempfile
        from pathlib import Path
        from meridian import db
        a = fresh_conn()
        b = fresh_conn()
        try:
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "9999_broken.sql").write_text(
                    "THIS IS NOT SQL;", encoding="utf-8")
                with self.assertRaises(psycopg.errors.SyntaxError):
                    db.migrate(a, Path(d))
            a.rollback()
            b.execute("SET lock_timeout = '3s'")
            db.migrate(b)                  # must not hang behind `a`
            b.commit()
        finally:
            a.close()
            b.close()

    def test_concurrent_migrators_still_serialise(self):
        """The original purpose of the lock: two fresh-DB migrators must
        not collide on the schema_migrations PK."""
        import threading
        from meridian import db
        errs = []

        def run():
            c = fresh_conn()
            try:
                db.migrate(c)
                c.commit()
            except Exception as exc:  # noqa: BLE001
                errs.append(repr(exc))
            finally:
                c.close()
        ts = [threading.Thread(target=run) for _ in range(4)]
        [t.start() for t in ts]
        [t.join(30) for t in ts]
        self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()
