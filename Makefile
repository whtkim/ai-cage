.PHONY: up down restart logs status shell open build
up:
	docker compose up -d --build
down:
	docker compose down
restart:
	docker compose restart desktop
logs:
	docker compose logs -f desktop
status:
	docker compose ps
shell:
	docker compose exec -u abc desktop bash
open:
	open "http://$$(docker compose port desktop 3000)/"
build:
	docker compose build desktop

.PHONY: check
check:
	sh scripts/check-desktop.sh

.PHONY: files-in files-out
files-in:
	python3 desktop/runtime/fileboard.py in
files-out:
	python3 desktop/runtime/fileboard.py out
