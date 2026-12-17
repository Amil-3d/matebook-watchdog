# matebook-watchdog

Off-site health check for Amil's assistant bot, which runs on a home server with a suspended Render
service as the backup.

- **Watchdog** (every 5 minutes): checks the home server. If it stays down for about 8 minutes, it
  removes the server's Inkbox webhook (the server then stops itself), resumes Render, and texts Amil.
- **Switch** (run by hand): `status`, `matebook` or `render`.
- **Keep alive** (monthly): one commit so GitHub keeps the schedule on.

Only one copy may run at a time; the Inkbox webhook decides which. Every key and address is in
encrypted repository secrets: `MATEBOOK_URL`, `INKBOX_API_KEY`, `TICK_TOKEN`, `RENDER_API_KEY`,
`RENDER_SERVICE_ID`, `MY_NUMBER`.