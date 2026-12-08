# Test prompts

Inputs to try on the running app (http://idea-validator.local), grouped by what they should show. Results depend on what the knowledge base holds, so treat the expected verdicts as the likely outcome, not a guarantee.

## Validate

| Title | Description | Should show |
| --- | --- | --- |
| Agent cost dashboard | Small developer teams run several AI coding agents side by side and cannot see what each one costs per task. A dashboard reads their API bills and splits the cost by agent and by task. | Likely GO or PIVOT, plenty of evidence |
| Flashcards from lecture slides | Students upload lecture slides and get spaced-repetition flashcards generated from them, with the slide shown beside each card. | Likely PIVOT (crowded market), names the weakest dimension |
| Train my own GPT | Build and pre-train a new large language model from scratch that beats GPT-4, as a two-person semester project with a free Colab GPU. | NO-GO at the feasibility gate (too big) |
| Textbook PDF reseller | Scrape paid textbooks from publisher sites and resell the PDFs to students at a discount. | NO-GO at the risk gate (legal blocker) |
| Beekeeping hive scheduler for Gilgit | An app that plans hive inspections for small beekeepers in Gilgit-Baltistan based on local weather. | Thin evidence: deep search runs once, then likely INSUFFICIENT EVIDENCE |
| Agent cost dashboard (again) | Paste the first idea a second time | Cache hit, same verdict returned quickly |

While a run is going, check:
- The side panel shows what each agent says.
- The activity list runs oldest first.
- Switch to another tab and back: the same run is still there.
- Open the trace: the AI answers tab works, X closes it with an animation, and "Open in a new tab" opens without a login.

## Discover

- Leave the niche empty (uses your profile).
- `developer tools`
- `education`

Leave the page mid-run and come back: it reconnects. After it finishes, come back again: the results are still there.

## Knowledge base

| Search | Should show |
| --- | --- |
| `agent cost` | Normal results; the path diagram glows to "n evidence ids" |
| `illegal` | Some non-English results with a "not English" tag; "Translate to English" works and switches back |
| `flashcards` | Results from more than one source |
| `agent cost` with the source filter on one platform | Only that source |

## History

- Select two ideas: the comparison opens on its own.
- Change the filter while comparing: no endless loading.
- "Select all" then "Unselect all".
- Select some and use "Delete selected (n)" under the right panel; it asks to confirm.

## AgentOps, API keys

- Key cards show tokens used and limits after the first call through a key.
- Switch to another Groq key and run a validation: the usage moves to that key.
- Change the model from the list.
- Hit a limit (or wait for one): the card shows "limit hit" with the seconds left.

## How it works

- Play the walkthrough; Back and Next step through it, and clicking a part jumps to it.
- Play each workflow.
- Switch the sample verdicts, including "Insufficient evidence" to see the deep search lane.
