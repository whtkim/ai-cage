.DEFAULT_GOAL := up
TASKS := up down restart logs status shell open build version update rollback check backup backup-list restore reset migrate files-in files-out
.PHONY: $(TASKS) test
$(TASKS):
	@python3 scripts/manage.py $@
test:
	@python3 scripts/acceptance.py
