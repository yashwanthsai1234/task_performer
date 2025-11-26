#!/bin/bash

# Linear Visual Agent - Setup Script
# Automates the installation process

set -e  # Exit on error

echo "╔═══════════════════════════════════════════╗"
echo "║   Linear Visual Agent - Setup             ║"
echo "║   Installing dependencies...              ║"
echo "╚═══════════════════════════════════════════╝"
echo ""

# Check Python version
echo "Checking Python version..."
python_version=$(python3 --version 2>&1 | awk '{print $2}')
echo "✓ Found Python $python_version"
echo ""

# Install Python dependencies
echo "Installing Python packages..."
pip install -r requirements.txt
echo "✓ Python packages installed"
echo ""

# Install Playwright browsers
echo "Installing Playwright browsers..."
playwright install chromium
echo "✓ Playwright browser installed"
echo ""

# Create .env if it doesn't exist
if [ ! -f .env ]; then
    echo "Creating .env file from template..."
    cp .env.example .env
    echo "✓ .env file created"
    echo ""
    echo "⚠️  IMPORTANT: Edit .env and add your API keys!"
    echo ""
else
    echo "✓ .env file already exists"
    echo ""
fi

# Create outputs directory
mkdir -p outputs
echo "✓ Output directory created"
echo ""

# Print next steps
echo "╔═══════════════════════════════════════════╗"
echo "║   Setup Complete!                         ║"
echo "╚═══════════════════════════════════════════╝"
echo ""
echo "Next steps:"
echo "1. Edit .env and add your API keys:"
echo "   - GEMINI_API_KEY (get from: https://aistudio.google.com/apikey)"
echo "   - OPENAI_API_KEY (get from: https://platform.openai.com/api-keys)"
echo ""
echo "2. Run your first task:"
echo "   python run.py 'Create a test project'"
echo ""
echo "3. Log in manually when browser opens (one-time only)"
echo ""
echo "4. Run any task:"
echo "   python run.py 'Create a project called RocketLaunch'"
echo ""
echo "For help: python run.py --help"
echo ""
