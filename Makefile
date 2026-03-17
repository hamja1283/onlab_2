up:
	docker compose up --build

down:
	docker compose down

test:
	docker compose run --rm app pytest

lint:
	docker compose run --rm app ruff check .

format:
	docker compose run --rm app ruff format .

shell:
	docker compose run --rm app bash
