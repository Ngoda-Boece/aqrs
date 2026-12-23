# Security

AQRS is meant to run on your own machine. The Docker services bind to `127.0.0.1` only, and the default database password in `.env.example` is for local development: change it before exposing anything. No broker adapter is active and no real order can be sent.

To report a vulnerability, please use GitHub's private reporting: **Security › Report a vulnerability** on this repository, rather than a public issue.
