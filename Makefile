URL ?= http://127.0.0.1:8081

.PHONY: legacy new smoke

legacy:
	mkdir -p run && rm -f run/legacy.db && cp data/beanpost.db run/legacy.db
	BEANPOST_DB=run/legacy.db python3 legacy/app.py

new:
	mkdir -p run && go run ./cmd/server

smoke:
	python3 scripts/smoke.py $(URL)
