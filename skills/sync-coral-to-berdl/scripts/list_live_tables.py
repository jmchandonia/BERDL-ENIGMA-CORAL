import sys, os
sys.path.insert(0, "tools")
import get_schema as g
headers = {"Authorization": f"Bearer {os.environ['KB_AUTH_TOKEN']}", "Content-Type": "application/json"}
tables = sorted(g.list_tables(headers))
print(len(tables), "live tables in", g.DB_NAME)
open(f"{sys.argv[1]}/ingest/live_iceberg_tables.txt", "w").write("\n".join(tables) + "\n")
