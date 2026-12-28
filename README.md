# Beanpost

Beanpost sells coffee subscriptions. `legacy/app.py` is the whole backend, on one SQLite database.
The shop kiosks (`clients/kiosk.js`) and the support team's admin page call it.

    make legacy     # fresh copy of data/beanpost.db, served on :8080
    make new        # the Go service on :8081, using run/new.db
    make smoke      # quick check of the Go service

Needs Python 3.9+ and Go 1.26+. The Go packages are in `vendor/`.
