# AO Product Scraper - Technical Documentation

## Overview

This scraper is designed to extract product information from AO.com using modern web scraping techniques with Cloudflare bypass capabilities. It's built with Python 3.11+ standards and uses Crawlee with Playwright for robust browser automation.

## System Architecture

### Core Components

```
ao_scraper/
├── scraper.py          # Main scraper implementation
├── config.yaml         # User configuration
├── urls.csv           # Input URLs (user-created)
├── scraped/           # Output directory for JSON files
├── scraped_urls.json  # State tracking file
└── tests/             # Test suite
```

### Class Structure

#### AOScraper Class

The main scraper class encapsulates all scraping functionality:

```python
class AOScraper:
    def __init__(self, config_path: str = "config.yaml")
    def _load_config(self, config_path: str) -> dict
    def _load_state(self) -> set
    def _save_state(self)
    def _extract_sku(self, specifications: dict) -> Optional[str]
    def parse_product_page(self, html_content: str) -> dict
    async def scrape_urls(self, urls: List[str])
```

## Implementation Details

### 1. Configuration Management

The scraper uses YAML configuration for flexibility:

- **Crawling Settings**: Control concurrency, delays, and retries
- **Browser Settings**: Headless mode, user agent rotation
- **Output Settings**: File formatting and directory structure
- **State Management**: URL tracking and duplicate handling

### 2. CSV Input Processing

```python
df = pd.read_csv(csv_path)
urls = df['URL'].dropna().tolist()
```

- Reads CSV with pandas for reliability
- Validates column existence
- Handles missing values gracefully

### 3. State Management System

```python
self.scraped_urls = self._load_state()
self.scraped_urls.add(url)
self._save_state()
```

- Maintains persistent state across runs
- JSON-based storage for simplicity
- Set-based lookups for O(1) performance

### 4. SKU Extraction Logic

```python
def _extract_sku(self, specifications: dict) -> Optional[str]:
    for category, attributes in specifications.items():
        if isinstance(attributes, dict):
            for key, value in attributes.items():
                if key.lower() in ['sku', 'model number', 'product code']:
                    return value
    return None
```

- Searches common SKU field names
- Case-insensitive matching
- Fallback to URL-based naming

### 5. HTML Parsing Strategy

The parser uses a multi-layered approach:

1. **JavaScript Object Extraction**: Searches for `window.productOverviewData`
2. **CSS Selectors**: Falls back to specific element selectors
3. **Dynamic Specification Parsing**: Handles accordion-style specifications

### 6. Cloudflare Bypass Techniques

#### Fingerprint Management
```python
browser_pool_options={
    'use_fingerprints': True,
    'fingerprint_options': {
        'fingerprint_generator_options': {
            'browsers': [{'name': 'chrome', 'min_version': 96}],
            'devices': ['desktop'],
            'operating_systems': ['windows'],
        }
    }
}
```

#### Stealth JavaScript Injection
```javascript
Object.defineProperty(navigator, 'webdriver', {
    get: () => undefined
});
```

- Removes automation markers
- Mocks browser plugins
- Overrides permission queries

#### Session Management
- Persistent sessions reduce suspicion
- Cookies maintained across requests
- Configurable session lifetime

### 7. Error Handling

- **Retry Logic**: Automatic retries with exponential backoff
- **Timeout Protection**: Configurable page and navigation timeouts
- **Graceful Degradation**: Missing elements don't crash the scraper

### 8. Output Generation

```python
filepath = self.output_dir / filename
with open(filepath, 'w') as f:
    if self.config["output"]["pretty_print"]:
        json.dump(product_info, f, indent=2, ensure_ascii=False)
```

- UTF-8 encoding for international characters
- Pretty printing for human readability
- Automatic directory creation

## Performance Considerations

### Concurrency Control
- Limited browser instances prevent resource exhaustion
- Configurable based on system capabilities

### Request Throttling
- Random delays between requests
- Prevents rate limiting and detection

### Memory Management
- Browser instances properly closed
- State updates are atomic
- No memory leaks in long-running sessions

## Security Considerations

### Data Privacy
- No credentials stored in code
- State files contain only URLs
- Output limited to public product data

### Network Security
- HTTPS connections enforced
- No proxy credentials in configuration
- Browser certificates handled by Playwright

## Testing Strategy

### Unit Tests
- Configuration loading
- SKU extraction logic
- HTML parsing functions

### Integration Tests
- Full scraping workflow
- State management persistence
- Error recovery scenarios

### End-to-End Tests
- Multi-URL scraping
- Cloudflare bypass verification
- Output file validation

## Deployment Considerations

### Environment Setup
```bash
uv sync              # Install dependencies
uv run pytest       # Run tests
uv run python scraper.py  # Execute scraper
```

### Production Recommendations
1. Use environment variables for sensitive config
2. Implement logging aggregation
3. Monitor success rates
4. Set up alerts for failures
5. Regular state file backups

## Maintenance Guide

### Common Updates
1. **Selector Changes**: Update CSS selectors in `parse_product_page`
2. **New Fields**: Add extraction logic and output mapping
3. **Cloudflare Updates**: Adjust fingerprint and stealth settings

### Debugging Tips
1. Run with `headless: false` to see browser behavior
2. Check Crawlee logs for detailed errors
3. Validate HTML structure hasn't changed
4. Test individual URLs before bulk scraping

## API Reference

### Main Entry Point
```python
async def main():
    scraper = AOScraper()
    await scraper.scrape_urls(urls)
```

### Configuration Schema
```yaml
crawling:
  max_concurrency: int (1-10)
  request_interval_min: float (seconds)
  request_interval_max: float (seconds)
  page_timeout: int (seconds)
  wait_after_load: int (seconds)
  max_retries: int
  retry_delay: int (seconds)

browser:
  headless: bool
  rotate_user_agent: bool
  stealth_mode: bool

output:
  directory: str (path)
  pretty_print: bool

state:
  state_file: str (filename)
  skip_existing: bool
```

### Output Schema
```json
{
  "title": "string",
  "non_member_price": "string",
  "ao_member_price": "string",
  "product_summary": "string",
  "specifications": {
    "category": {
      "attribute": "value"
    }
  },
  "url": "string",
  "scraped_at": "ISO 8601 timestamp"
}
```