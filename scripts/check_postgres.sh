#!/usr/bin/env bash
# Apply the PostgreSQL DDL to an empty scratch database and probe its constraints.
# Usage: scripts/check_postgres.sh postgresql://user@host:port/scratch_db
set -euo pipefail
url="$1"
root="$(cd "$(dirname "$0")/.." && pwd)"
run() { psql "$url" -X -q -v ON_ERROR_STOP=1 "$@"; }
run -f "$root/migrations/sql/0001_initial.postgresql.sql"
ticket="INSERT INTO tickets (reference,customer_name,customer_email,customer_type,subject,
description,channel,external_id,status,needs_human,escalated,team_locked,priority_locked,
category_locked,created_at,updated_at) VALUES"
row() { echo "('$1','n','a@example.com','standard','s','d','$2','$3','$4',false,false,false,false,false,now(),now())"; }
run -c "$ticket $(row A email x1 open)"
expect_fail() { if run -c "$2" >/dev/null 2>&1; then echo "FAIL $1"; exit 1; else echo "PASS $1"; fi; }
expect_fail "invalid status rejected" "$ticket $(row B email x2 lost)"
expect_fail "duplicate external id rejected" "$ticket $(row C email x1 open)"
expect_fail "duplicate reference rejected" "$ticket $(row A web x3 open)"
expect_fail "orphan message rejected" "INSERT INTO messages (ticket_id,author_type,author_name,body,created_at) VALUES (999,'note','n','b',now())"
run -c "INSERT INTO messages (ticket_id,author_type,author_name,body,created_at) VALUES (1,'note','n','b',now())"
expect_fail "ticket with history cannot be deleted" "DELETE FROM tickets WHERE id=1"
run -At -c "SELECT 'tables: '||count(*) FROM information_schema.tables WHERE table_schema='public'"
