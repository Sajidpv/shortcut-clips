# Shortcut Clips: shortcuts for ./run.sh and the test suites.  `make help` lists them.
.PHONY: help run dev stop status test test-py test-web update

help:
	@echo "make run     set up and start the app (production build)"
	@echo "make dev     same, with hot reload (next dev)"
	@echo "make stop    stop a running instance"
	@echo "make status  show what is running"
	@echo "make test    pytest + tsc + lint + e2e"
	@echo "make update  git pull + refresh dependencies, then start"

run:
	./run.sh

dev:
	./run.sh --dev

stop:
	./run.sh --stop

status:
	./run.sh --status

test: test-py test-web

test-py:
	.venv/bin/python -m pip install -q -r worker/requirements-dev.txt
	.venv/bin/python -m pytest worker/tests -q

test-web:
	cd web && npx tsc --noEmit
	cd web && npm run lint
	cd web && npx playwright install chromium
	cd web && npx playwright test

update:
	./run.sh --update
