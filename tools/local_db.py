"""Local-only fresh PostgreSQL 17 project. Never attaches to CLI volumes."""
from pathlib import Path
import hashlib
import secrets
import subprocess

DB = "bb-s2-safe-db-1"
OUT = Path("private/fix2")


def psql(statement):
    result = subprocess.run(["docker", "exec", "-i", DB, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1",
                             "-U", "postgres", "-d", "postgres"], input=statement,
                            capture_output=True, encoding="utf-8")
    if result.returncode:
        raise RuntimeError("Local database operation failed. Check the isolated project and migration history.")
    return result.stdout.strip()


def compose(*args):
    subprocess.run(["docker", "compose", "-p", "bb-s2-safe", "-f", "compose.yaml", *args], check=True)


def setup():
    OUT.mkdir(exist_ok=True, parents=True)
    env = OUT / "postgres.env"
    if not env.exists():
        env.write_text("POSTGRES_PASSWORD="+secrets.token_hex(32), encoding="ascii")
        (OUT/"operator").write_text("postgresql://bb_operator:"+secrets.token_hex(32)+"@127.0.0.1:54322/postgres",encoding="ascii")
        (OUT/"edge.env").write_text("BB_DATABASE_URL=postgresql://bb_intake:"+secrets.token_hex(32)+
                                   "@db:5432/postgres\nBB_ORIGIN=http://127.0.0.1:8787\nBB_LOCAL=compose",encoding="ascii")
    compose("up","-d","--wait","db")
    files = sorted(Path("supabase/migrations").glob("*.sql"))
    sql = "\n".join(f.read_text(encoding="utf-8") for f in files)
    version = hashlib.sha256(sql.encode()).hexdigest()
    if not psql("select to_regclass('crm.task')"):
        a = (OUT/"edge.env").read_text().splitlines()[0].split(":")[-2].split("@")[0]
        b = (OUT/"operator").read_text().split(":")[-2].split("@")[0]
        if not all(len(k)==64 and k.isalnum() for k in (a,b)):
            raise ValueError("Invalid local credentials")
        psql("begin; create role anon; create role authenticated; create role service_role bypassrls;\n"+
             sql+f"\nalter role bb_intake password '{a}'; alter role bb_operator password '{b}';"
             f"create table public.local_version as select '{version}'::text as version; commit;")
    if psql("select version from public.local_version") != version:
        raise RuntimeError("Different migration history. Preserve this volume and review before continuing.")
    compose("up","-d","intake")


if __name__ == "__main__":
    setup()
