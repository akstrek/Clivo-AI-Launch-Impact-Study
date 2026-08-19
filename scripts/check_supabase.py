import asyncio
import os
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

sys.path.insert(0, str(config.CORPUS_DIR))
import corpus  # loads .env, sets POSTGRES_* vars  # noqa: E402

host = os.environ["POSTGRES_HOST"]
port = int(os.environ.get("POSTGRES_PORT", 5432))

print(f"Host : {host}")
print(f"Port : {port}")
print()

# Step 1: plain DNS resolution (no SSL, no asyncpg)
print("Step 1 — DNS resolution …")
try:
    results = socket.getaddrinfo(host, port, socket.AF_UNSPEC, socket.SOCK_STREAM)
    print(f"  OK — resolved to: {[r[4][0] for r in results]}")
except socket.gaierror as e:
    print(f"  FAIL — {e}")
    print()
    # Project ref moved to a comment (was hardcoded in this string) --
    # replace with your own Supabase project's dashboard URL:
    #   https://supabase.com/dashboard/project/<your-project-ref>/settings/database
    print("  Fix: go to your Supabase dashboard's Settings > Database page")
    print("  Copy the exact Host from 'Connection string > URI' and update SUPABASE_URL in:")
    print(f"  {config.CORPUS_DIR / '.env'}")
    sys.exit(1)

# Step 2: asyncpg connection
print()
print("Step 2 — asyncpg connect …")
import asyncpg


async def check():
    conn = await asyncpg.connect(
        host=host,
        port=port,
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        database=os.environ["POSTGRES_DATABASE"],
        ssl="require",
        timeout=15,
    )
    version = await conn.fetchval("SELECT version()")
    print(f"  Connected OK")
    print(f"  Server : {version[:60]}")
    await conn.close()


asyncio.run(check())
