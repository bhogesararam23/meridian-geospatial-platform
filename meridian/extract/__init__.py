"""Source-record extraction staging (M2/GEO-0004).

Adapters turn archived source bytes into immutable SourceRecords.
Extractors NEVER write canonical tables — output is staging only;
canonical changes flow through proposals.
"""
