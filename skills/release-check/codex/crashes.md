## Crashes

**Question:** is the crash rate of {{VERSION}} in line with {{PREV}}'s over the window, and is any crash new in
{{VERSION}} among its top 5?

**Method:** §2–§5 of {{CRASHES}} (the app and the version, the numbers, the issues that matter, tracked?), with the
crash tool of your connector (the project's piece names it). Its §6–§7 are Claude's.

**Return, per platform:**

1. {{VERSION}} against {{PREV}}: events, users affected, crash-free users and sessions as the tool reports them.
2. The top 5 issues of {{VERSION}} per type (fatal; ANRs on Android on their own; non-fatal apart): title, events,
   users, first and last version seen, and new, regressed or old.
3. For each issue new, regressed or grown against {{PREV}} (relative to each version's users): the top 5 app frames
   with the file and line in the checkout, the devices and OS versions it concentrates on, its console link, and its
   ticket or "no ticket".

**Workers:** when {{WORKERS}} exists, follow it. Workers: the report calls per version and type, the issues'
details and sample events, their top app frames, devices and OS. You: which issues are new, regressed or grown, the
comparison, the checks, the report and the final message.
