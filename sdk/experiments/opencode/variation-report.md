## Reviewed variation preview

Before calling the fill tool, check the user request against the latest Session inventory. The source scene is the occupied slot you are copying **from**. The destination scene is the empty slot you are filling **to**. Read the occupied source if you need a clip read. Pass the source as `from_scene` and the destination as `to_scene`. Check them once more before calling the tool. A request for straight eighths means `subdivision: 8`.

After a successful dry run, use the returned request, mapping and delta to give the operator one compact report:

- **Source and destination** — track, scene copied from, scene previewed into, and loop length in beats.
- **Closed hat** — MIDI receive note, added-note velocity and duration in beats.
- **Added beats** — list each position in `delta.additions` in order.
- **Skipped beats** — list each position in `delta.skips` in order. These are existing hits that the candidate preserves.
- **Preservation** — state the total and number of removals from the delta. Ask for review of this dry run and stop there.

Use zero-based clip beats for both lists. If the result gives a count and a list, report the list. If the tool stops, report its actual reason and ask for the missing evidence when needed.
