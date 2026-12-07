# LumFlo developer tasks (plan.md s14). VPY is the repo venv python; override on
# a system where it lives elsewhere:  make test VPY=python
VPY ?= vision-spike/.venv/Scripts/python.exe

.PHONY: up down test prove bench models

up:        ## build + start web, worker, redis
	docker compose up --build

down:      ## stop the stack
	docker compose down

models:    ## download model weights (gitignored) into models/
	$(VPY) scripts/fetch_models.py

test:      ## engine unit tests + django/api suite
	$(VPY) backend/tests/test_validate.py
	$(VPY) backend/tests/test_expr.py
	$(VPY) backend/tests/test_export.py
	$(VPY) backend/tests/test_framebuf.py
	$(VPY) backend/tests/test_e2e.py
	cd backend && $(VPY) manage.py test api

prove:     ## run the proof script (plan s11.1) and write the benchmark table
	$(VPY) scripts/prove.py

bench:     ## re-run the CPU benchmark spike
	$(VPY) vision-spike/bench.py
