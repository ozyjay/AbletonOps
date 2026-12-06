---
name: design-review
description: Review AbletonOps code for design smells, assess architecture changes, or triage recurring complexity reports. Use for changes that move responsibilities across boundaries or alter public contracts and failure recovery, and for explicit design reviews.
---

# Review AbletonOps design

1. Read the repository's [design guide](../../design.md) and the affected component's instructions. For a change review, use the diff and trace callers through the affected entry point. For a scheduled review, start with the latest design-smell report and inspect adjacent code and tests.
2. Trace who owns decisions, who performs I/O, and what callers observe when an operation fails halfway through. Compare similar code for shared invariants. Check for coupling and abstraction costs even where the scan reports nothing.
3. For each confirmed finding, give a location, the concrete maintenance or behavior risk, and the smallest corrective change with a way to verify it. Group metrics for the same cause. Keep intentional complexity when simplifying would obscure required behavior, and explain why.
4. Fix in-scope issues when asked to implement a change. In a review or scheduled scan, report findings for triage using the guide. Preserve CLI contracts, existing data, and Live write safeguards during refactors.
