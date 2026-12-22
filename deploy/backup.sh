#!/bin/sh
# Dump the database, then remove dumps older than KEEP_DAYS.
set -eu
umask 077
file="/backups/sentinel-$(date -u +%Y%m%d-%H%M%S).dump"
# A half-written dump keeps the .partial name, so it is never mistaken for a good one.
pg_dump --format=custom --file="$file.partial"
mv "$file.partial" "$file"
find /backups -name 'sentinel-*.dump*' -mtime "+${KEEP_DAYS:-14}" -delete
echo "Backup written: $(basename "$file")"
