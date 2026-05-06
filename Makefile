.PHONY: install install-backend install-frontend run-backend run-frontend run-infra test clean

install: install-backend install-frontend

install-backend:
	cd backend && pip install -r requirements.txt

install-frontend:
	cd frontend-vue && npm install

run-infra:
	docker-compose up -d neo4j chroma

run-backend:
	cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

run-frontend:
	cd frontend-vue && npm run dev

test:
	cd backend && pytest tests/ -v

clean:
	docker-compose down -v
