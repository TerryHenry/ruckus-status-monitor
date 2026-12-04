# RUCKUS status monitor

Checks <https://status.ruckus.cloud/> every 5 minutes with GitHub Actions and
sends an email (through a GitHub issue) when any product, component or region
leaves **Operational**, for example **Degraded** or **Unavailable**.

- Something goes down: an issue is opened. GitHub emails the repo owner.
- More changes while it is open: a comment on the same issue (another email).
- Everything Operational again: a "recovered" comment, then the issue closes.
- Status page unreachable for about 30 minutes: an issue as well.

The last-seen states are in `state.json`. To check that email alerts reach
you, run the workflow by hand (Actions -> RUCKUS status monitor -> Run
workflow) with **test** ticked.

Emails need GitHub's notification setting for watched repos to include email:
Settings -> Notifications -> Watching -> Email.
