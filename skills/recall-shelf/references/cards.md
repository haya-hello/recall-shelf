# Cards and commands

All commands below follow `python scripts/shelf.py --root ROOT`. Run them from the skill folder or supply an absolute script path. Quote values for the host shell and keep arbitrary text out of shell expressions.

## Make a compact card

Write one durable point per card. Include the conditions where it applies, the evidence that supports it, and what would trigger another check. Keep raw artifacts with their owner. A fictional draft follows.

```text
add --id dome-light --project lunar-garden --kind decision --title "Night lighting" --tag lamps --tag 夜灯 --source confirmed
```

Send the following body through standard input, then close the stream.

```markdown
For the model greenhouse, use amber lamps during simulated night.
The exhibit plan specifies this color to distinguish night from a power outage.
Recheck when the lighting plan changes. No visitor study has been run.
```

`--source confirmed` describes the origin. The default state is still a draft. Use `--confirmed` only when the user has approved the content and scope for active recall. Check the result with `verify`, then `find 夜灯 --project lunar-garden` and `read dome-light --project lunar-garden` for an active card.

| Field | Choices |
| --- | --- |
| ID and optional project | Lowercase ASCII letters and digits, single separating hyphens, up to 64 characters. IDs are unique across the whole store. Use neutral slugs. |
| `--kind` | `decision` for a choice, `project` for a pointer to current status, `principle` for a transferable rule, `procedure` for steps, `case` for a failure and its remedy, `tool` for a tested usage note, `template` for a reusable structure, `preference` for an explicit lasting preference |
| `--source` | `confirmed` for direct confirmation, `observed` for a reproduced result, `reference` for an attributed source, `inferred` for an authorized hypothesis that stays in draft or is retired |
| `--until` | Optional last valid UTC date, inclusive, in YYYY-MM-DD format |
| `--title`, `--tag` | One short title and up to 12 repeatable tags. Use vocabulary that will appear in later queries. |

Search matches any space-separated term against IDs, kinds, titles and tags. Exact IDs, kinds and tags score higher. Ties favor project cards and then sort by ID. `--limit` accepts 1 through 5. Without a project, only global cards are eligible. Project lookups include global cards. The CLI checks matching card files against the manifest before returning metadata or a body. No stemming, vector index or body search is performed.

## Maintenance

- `review --project lunar-garden --offset 0` returns up to five draft or expired active records. Increase the offset by five for each page before making changes. Use `read dome-light --draft --project lunar-garden` for a pending draft.
- `activate dome-light --project lunar-garden` promotes an approved, unexpired draft. `retire dome-light --project lunar-garden` excludes an obsolete active card or draft while retaining its text. Both operations require the exact project. Omit the project only for global cards.
- For a correction, write a new ID with the prior ID and reason in the body. Verify the new card, then retire the old one when authorized. If interrupted, check both records. Retiring a card preserves the data on disk.
- `verify` compares the generated files with all parsed cards. A valid index says nothing about the truth of the notes. `reindex` regenerates both files from the current cards. Inspect unexpected changes first, since rebuilding also accepts changed hashes.
- For migration, use a private backup that includes the hidden marker and ignore file, then run `verify` on the destination. Use a separate store for each trust boundary. A project flag filters results within one user's store and cannot enforce permissions.
- The tool uses an exclusive directory lock and replaces files individually. After a crash, check for running processes and back up the store before clearing a stale `.lock` or recovering incomplete writes. A successful command adds one audit line. A failure may leave a changed card or incomplete audit trail.
