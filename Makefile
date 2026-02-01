.PHONY: install run-gateway run-customer demo test clean

install:
	python -m pip install -r requirements.txt

run-gateway:
	python -m uvicorn src.main:app --port 8000 --reload

run-customer:
	python -m uvicorn mock.customer_server:app --port 8001 --reload

demo:
	python demo.py

test:
	pytest -v

test-cov:
	pytest --cov=src --cov-report=term-missing

clean:
	rm -rf __pycache__ .pytest_cache htmlcov .coverage *.db
	find . -type d -name __pycache__ -exec rm -rf {} +
