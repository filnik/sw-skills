## Logs and errors

**Question:** are the production errors of {{VERSION}} in line with {{PREV}}'s?

**Return, per platform** (the services, the version field and the user field are in the project's piece):

1. Distinct users per version.
2. The share of the version's logs at ERROR, {{VERSION}} against {{PREV}}.
3. The share of the version's users with at least one ERROR.
4. The top 10 error signatures of {{VERSION}} (the message with ids and numbers stripped): events, distinct users,
   and the same signature on {{PREV}} as a share of its users. Mark the ones new in {{VERSION}} (absent or nearly so
   on {{PREV}}) and the ones that grew most, with one or two sample bodies cut to their first line and the code that
   logs them (file and line in the checkout) when the message or its logger names it.
5. The success signal the project's piece names (a completed sync, say): the share of the version's users with it,
   {{VERSION}} against {{PREV}}.
6. For each area the piece or the "Known" list names as new in {{VERSION}}: how it behaves, its errors and its
   success lines.

**Workers:** when {{WORKERS}} exists, follow it. Workers: the counts per version and the signature lists. You: the
normalisation of the signatures, which are new or grew, the code they point to, the report and the final message.
