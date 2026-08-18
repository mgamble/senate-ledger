# Senate Ledger

An event-sourced ledger for the Einstein Senate.

## CLI

Run the CLI through `uv`:

```console
uv run senate-ledger --help
```

Commands use `senate-ledger.sqlite` in the current directory by default. Choose a
different database with `--database PATH` on any command, or set the
`SENATE_LEDGER_DB` environment variable.

Add and list senators:

```console
uv run senate-ledger senator add "Ada Lovelace" \
  --email ada@example.org \
  --voting-unit faculty \
  --member-type regular \
  --position senator \
  --term-start 2026-01-01 \
  --term-end 2026-12-31

uv run senate-ledger senator list
```

Schedule a meeting and record attendance using the IDs printed by the CLI:

```console
uv run senate-ledger meeting schedule 2026-09-01
uv run senate-ledger meeting attendance MEETING_ID MEMBER_ID [MEMBER_ID ...]
```

`MEMBER_ID` may identify a senator or a seated alternate. A present seated
alternate prevents the represented senator from being charged an absence.

Other useful commands include:

```console
uv run senate-ledger senator standing --date 2026-09-01
uv run senate-ledger senator fallen --date 2026-09-01
uv run senate-ledger quorum --date 2026-09-01
uv run senate-ledger alternate --help
uv run senate-ledger meeting --help
```
