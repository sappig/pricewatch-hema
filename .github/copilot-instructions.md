- [x] Verify workspace requirements and inspect HEMA robots.txt/public product structure
- [x] Scaffold the HEMA Price Watcher project
- [x] Implement scraper, database, notifications, scheduler, and dashboard
- [x] Add fixtures and automated tests
- [x] Install dependencies and compile
- [x] Create launch task
- [x] Complete Docker and README instructions

Project: HEMA Price Watcher (FastAPI, SQLite, Docker, ntfy, SMTP).
Keep local-network binding by default. Never log secrets or expose credentials.
Validate HEMA URLs and prevent redirects/DNS to private addresses.
Preserve baseline behavior: only successful valid extraction may update state.
Live extraction was verified against one public HEMA product page; HEMA page structure may change and should be monitored.
