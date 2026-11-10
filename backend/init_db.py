"""
Database Initialization & Migration Runner
==========================================
Runs versioned SQL migrations in order to initialize or upgrade the database.
Safe for local development, Docker, and AWS RDS deployments.
"""

import os
import sys
import glob
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from dotenv import load_dotenv

# Load .env file
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

DB_HOST = os.getenv("PG_HOST", "localhost")
DB_PORT = int(os.getenv("PG_PORT", "5433"))
DB_USER = os.getenv("PG_USER", "postgres")
DB_PASSWORD = os.getenv("PG_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "milk_distributor_db")

def ensure_database():
    """Ensure the target database exists; if not, create it."""
    print(f">> Checking database '{DB_NAME}' on {DB_HOST}:{DB_PORT} as user '{DB_USER}'...")
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            dbname="postgres",
            connect_timeout=5
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM pg_catalog.pg_database WHERE datname = %s;", (DB_NAME,))
        exists = cur.fetchone()
        if not exists:
            print(f"Creating database '{DB_NAME}'...")
            cur.execute(f'CREATE DATABASE "{DB_NAME}";')
            print(f"Database '{DB_NAME}' created successfully.")
        else:
            print(f"Database '{DB_NAME}' already exists.")
        cur.close()
        conn.close()
        return True
    except Exception as e:
        print(f"Error ensuring database exists: {e}", file=sys.stderr)
        return False

def run_migrations():
    """Apply any pending SQL migrations in numerical order."""
    migrations_dir = os.path.join(os.path.dirname(__file__), "migrations")
    migration_files = sorted(glob.glob(os.path.join(migrations_dir, "*.sql")))

    if not migration_files:
        print("No migration files found.")
        return True

    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            dbname=DB_NAME
        )
        cur = conn.cursor()

        # Ensure schema_migrations table exists
        cur.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        conn.commit()

        # Fetch applied migrations
        cur.execute("SELECT version FROM schema_migrations ORDER BY version ASC;")
        applied_versions = {row[0] for row in cur.fetchall()}

        for file_path in migration_files:
            file_name = os.path.basename(file_path)
            try:
                version = int(file_name.split("_")[0])
            except ValueError:
                continue

            if version not in applied_versions:
                print(f"Applying migration {file_name} (version {version})...")
                with open(file_path, "r", encoding="utf-8") as f:
                    sql_content = f.read()

                # Execute migration script
                cur.execute(sql_content)
                cur.execute(
                    "INSERT INTO schema_migrations (version, name) VALUES (%s, %s) ON CONFLICT (version) DO NOTHING;",
                    (version, file_name)
                )
                conn.commit()
                print(f"Successfully applied {file_name}.")
            else:
                print(f"Migration {file_name} already applied.")

        cur.close()
        conn.close()
        print("All database migrations are up to date.")
        return True
    except Exception as e:
        print(f"Migration failed: {e}", file=sys.stderr)
        return False

def main():
    if not ensure_database():
        sys.exit(1)
    if not run_migrations():
        sys.exit(1)
    print("Database initialization complete.")

if __name__ == "__main__":
    main()
