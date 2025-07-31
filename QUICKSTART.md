# AO Scraper Quick Start Guide

## 1. Setup Environment

```bash
# Install uv if you haven't already
pip install uv

# Clone/navigate to the project directory
cd ao_scraper

# Install dependencies
uv sync
```

## 2. Prepare Input File

Create a file named `urls.csv` with your AO product URLs:

```csv
URL
https://ao.com/product/your-product-url-1.aspx
https://ao.com/product/your-product-url-2.aspx
```

Or use the provided example:
```bash
cp urls_example.csv urls.csv
```

## 3. Configure Settings (Optional)

Edit `config.yaml` to adjust:
- Wait times between requests
- Number of concurrent browsers
- Output directory
- Retry settings

## 4. Run the Scraper

```bash
uv run python scraper.py
```

## 5. Check Results

- Look in the `scraped/` directory for JSON files
- Files are named by product SKU (e.g., `KTR15NWEAG.json`)
- Check `scraped_urls.json` to see tracked URLs

## 6. Run Tests

```bash
uv run pytest tests/ -v
```

## Common Issues

**"No new URLs to scrape"**
- Delete `scraped_urls.json` to rescrape URLs
- Or set `skip_existing: false` in config.yaml

**Cloudflare blocking**
- Reduce `max_concurrency` to 1 or 2
- Increase wait times in config
- Try with `headless: false` to debug

**Missing data in output**
- The website structure may have changed
- Open an issue with the problematic URL