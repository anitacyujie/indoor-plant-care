# Limit recovery of deleted care events to 30 days

A grower may remove the wrong entry while logging care on a phone. Exclude deleted events immediately, allow recovery for 30 days from deletion and then purge them from the working database. The limited window trades indefinite recovery for bounded retention and keeps product archival separate from event deletion.
