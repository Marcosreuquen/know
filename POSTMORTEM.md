# Postmortem

## Status: paused

This prototype set out to make documentation retrieval useful to AI coding agents. An exploratory comparison found that agents using the retrieval service were slower than agents searching files directly; token use did not show a consistent improvement. The sample was small, conditions varied, and run-to-run model latency was not controlled, so this is not a general conclusion about retrieval systems.

The isolated retrieval experiment measured different things from the agent workflow: short returned passages and engine latency do not guarantee lower end-to-end time or token use. Tests with shorter API responses, a direct CLI, and fewer tool restrictions did not establish the intended benefit. The historical results are not included, so those experiments cannot be reproduced here.

The reusable parts are heading-aware ingestion, hybrid retrieval, source provenance, an optional exact graph lookup, and the tests around them. Before resuming, define a target user and compare against a realistic baseline on an openly shareable dataset with repeated trials, quality labels, and total task time and cost.
