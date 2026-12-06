"""Shared ingestion steps (S09-S10, #121): raw items -> idea cards -> chunks -> kb-db rows.

Used by the scheduled ingestion job (jobs/ingestion) and by kb POST /ingest (on-demand
scouting), so both produce exactly the same cards and chunk ids.
"""
