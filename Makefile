.DEFAULT_GOAL := up
TASKS_EXTRA := mounts mounts-check shared network network-check proxy-check dns-check ports
TASKS := up down restart logs status shell open build version update rollback check backup backup-list restore reset migrate files-in files-out
TASKS += $(TASKS_EXTRA)
.PHONY: $(TASKS) test
$(TASKS):
	@python3 scripts/manage.py $@
test:
	@python3 scripts/acceptance.py
