# Decision records

Architecture Decision Records (ADRs) capture Raicho's notable design choices,
conventions, and trade-offs. The [working agreement](../contributing/working-agreement.md#durable-decisions)
defines why these are the durable project record.

## Conventions

- One file per decision, named by the filename convention in
  [documentation organisation](../contributing/documentation-organisation.md#naming).
  The date prefix and the Date line give the day the record was created or
  accepted. A consolidated record is dated by its consolidation and names the
  files it replaced.
- Copy [template.md](template.md) to start a record.
- Accepted records are immutable. Only their status and links change. The
  Deciders line may be corrected only with the maintainer's explicit exception.
  [Compaction](../contributing/review-and-maintenance.md#compaction) removes
  whole replaced records, and a surviving record changes only in its status
  and links, such as a link that pointed at a removed record. A record that is
  new on an unmerged branch, such as a consolidated record, can still change in
  that pull request until it merges.
- To change a decision, write a new ADR and mark the old one
  ``superseded by `YYYYMMDD-slug` ``. When the new ADR replaces only part of the
  old one, mark the old one ``accepted, amended by `YYYYMMDD-slug` `` instead.
  List several amenders with `and`, as in ``accepted, amended by `YYYYMMDD-first` and `YYYYMMDD-second` ``.
  The guard requires the backticks around each record name.
- `make lint-repo` runs the `check_decision_records` guard. It checks that the
  Status, Date, and Deciders lines exist, that the Date equals the filename
  date, that the Status uses the [template](template.md) vocabulary, and that
  every record a status names exists.
- Keep context, decision, and consequences short and factual. Name the actual
  deciders and distinguish proposals from accepted decisions.

## Records

The dated files in this directory are the index. Use `ls docs/decisions/` to
find them. There is no hand-maintained list for every PR to append to.
