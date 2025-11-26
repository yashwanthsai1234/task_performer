.PHONY: help install run clean

help:
	@echo "Visual UI Agent"
	@echo "==============="
	@echo ""
	@echo "  make install   - Setup everything (packages + browser)"
	@echo "  make run TASK=\"Your task\"  - Run agent"
	@echo "  make clean     - Clean cache"

install:
	@echo "🚀 Installing..."
	uv pip install -e .
	@echo "✅ Done! Run: make run TASK=\"Create a project\""

run:
ifndef TASK
	@echo "Usage: make run TASK=\"Create a project\""
	@exit 1
endif
	python run.py "$(TASK)"

clean:
	@echo "🧹 Cleaning..."
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@echo "✅ Done!"
