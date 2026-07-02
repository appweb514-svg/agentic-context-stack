.PHONY: install install-full test benchmark clean

install:
	pip3 install -e . && pip3 install -r requirements.txt

install-full:
	pip3 install -e ".[full]" && pip3 install -r requirements.txt

test:
	python3 -m pytest tests/ -v

benchmark:
	python3 -m benchmark.runner

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".neuralmind" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name ".cache_headroom" -exec rm -f {} + 2>/dev/null || true
	rm -rf benchmark/output/
