import asyncio
import json
import re
import os
import random
import time
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
import yaml
import pandas as pd
from bs4 import BeautifulSoup
from crawlee.crawlers import PlaywrightCrawler, PlaywrightCrawlingContext
from crawlee.configuration import Configuration


class AOScraper:
    def __init__(self, config_path: str = "config.yaml"):
        self.config = self._load_config(config_path)
        self.state_file = Path(self.config["state"]["state_file"])
        self.output_dir = Path(self.config["output"]["directory"])
        self.scraped_urls = self._load_state()
        self.output_dir.mkdir(exist_ok=True)
                
    def _load_config(self, config_path: str) -> dict:
        """Load configuration from YAML file."""
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _load_state(self) -> set:
        """Load previously scraped URLs from state file."""
        if self.state_file.exists():
            with open(self.state_file, 'r') as f:
                return set(json.load(f))
        return set()
    
    def _save_state(self):
        """Save scraped URLs to state file."""
        with open(self.state_file, 'w') as f:
            json.dump(list(self.scraped_urls), f, indent=2)
    
    def _extract_sku(self, specifications: dict) -> Optional[str]:
        """Extract SKU from product specifications."""
        for category, attributes in specifications.items():
            if isinstance(attributes, dict):
                for key, value in attributes.items():
                    if key.lower() in ['sku', 'model number', 'product code']:
                        return value
        return None
    
    async def _stealth_hook(self, page, request):
        """Add stealth modifications to avoid detection."""
        await page.add_init_script("""
            // Remove webdriver property
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            
            // Mock plugins
            Object.defineProperty(navigator, 'plugins', {
                get: () => [
                    {
                        0: {type: "application/x-google-chrome-pdf", suffixes: "pdf", description: "Portable Document Format"},
                        description: "Portable Document Format",
                        filename: "internal-pdf-viewer",
                        length: 1,
                        name: "Chrome PDF Plugin"
                    }
                ]
            });
            
            // Mock permissions
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
            );
        """)
    
    def parse_product_page(self, html_content: str) -> dict:
        """
        Parses the HTML of a product page to extract key details.
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        product_data = {}

        # Extract data from embedded JavaScript object
        product_overview_data = {}
        try:
            script_tag = soup.find('script', string=re.compile(r'window\.productOverviewData'))
            json_text_match = re.search(r'window\.productOverviewData\s*=\s*({.*?});', script_tag.string, re.DOTALL)
            if json_text_match:
                product_overview_data = json.loads(json_text_match.group(1))
        except (AttributeError, json.JSONDecodeError):
            pass

        # Extract individual fields
        try:
            product_data['title'] = soup.select_one('h1#pageTitle').get_text(strip=True)
        except AttributeError:
            product_data['title'] = None

        try:
            product_data['non_member_price'] = soup.select_one('div[data-testid="standard-price-pod"] div.text-display').get_text(strip=True)
        except AttributeError:
            product_data['non_member_price'] = None

        try:
            product_data['ao_member_price'] = soup.select_one('div[data-testid="member-price-pod"] div.mr-1').get_text(strip=True)
        except AttributeError:
            product_data['ao_member_price'] = None
            
        # Use the reliable script data first, then fall back to HTML selectors
        product_data['product_summary'] = None
        if summary_html := product_overview_data.get('summary'):
            product_data['product_summary'] = BeautifulSoup(summary_html, 'html.parser').get_text(strip=True)
        elif summary_div := soup.select_one('div#product-summary-webshop'):
            product_data['product_summary'] = summary_div.get_text(strip=True)
        
        # Extract all Product Specifications Dynamically
        specifications = {}
        spec_container = soup.select_one('div#product-spec')
        if spec_container:
            categories = spec_container.select('div[data-accordion="specification-features"]')
            for category in categories:
                try:
                    category_title = category.select_one('h3.sectionTitle').get_text(strip=True)
                    attributes = {}
                    rows = category.select('div[data-accordion-content] > div')
                    for row in rows:
                        key_element = row.select_one('div.text-body-sm')
                        value_element = row.select_one('span.ml-auto')
                        if key_element and value_element:
                            key = key_element.get_text(strip=True)
                            value = value_element.get_text(strip=True)
                            attributes[key] = value
                    if attributes:
                        specifications[category_title] = attributes
                except AttributeError:
                    continue
        product_data['specifications'] = specifications
        product_data['scraped_at'] = datetime.now().isoformat()
        
        return product_data
    
    async def scrape_urls(self, urls: List[str]):
        """Main method to scrape multiple URLs."""
        # Filter out already scraped URLs if configured
        if self.config["state"]["skip_existing"]:
            urls_to_scrape = [url for url in urls if url not in self.scraped_urls]
            print(f"Skipping {len(urls) - len(urls_to_scrape)} already scraped URLs")
        else:
            urls_to_scrape = urls
        
        if not urls_to_scrape:
            print("No new URLs to scrape")
            return
        
        # Configure crawler with advanced settings for Cloudflare bypass
        crawler_config = Configuration(
            headless=self.config["browser"]["headless"],
            max_used_cpu_ratio=self.config["crawling"]["max_used_cpu_ratio"],
            max_used_memory_ratio=self.config["crawling"]["max_used_memory_ratio"]
        )
        
        # Create crawler
        crawler = PlaywrightCrawler(
            configuration=crawler_config,
            max_requests_per_crawl=len(urls_to_scrape),
            max_request_retries=self.config["crawling"]["max_retries"],
            browser_type='chromium',
            use_session_pool=True
        )
        
        # Add pre-navigation hook for stealth
        @crawler.pre_navigation_hook
        async def pre_navigation_hook(context):
            # Set navigation timeout
            context.page.set_default_navigation_timeout(self.config["crawling"]["page_timeout"] * 1000)
            # Apply stealth modifications
            await self._stealth_hook(context.page, context.request)
        
        # Add request handler
        @crawler.router.default_handler
        async def request_handler(context: PlaywrightCrawlingContext):
            """Processes the page content after it's loaded by the browser."""
            url = context.request.url
            context.log.info(f'Processing: {url}')
            
            # Wait for dynamic content
            wait_time = self.config["crawling"]["wait_after_load"]
            await context.page.wait_for_timeout(wait_time * 1000)
            
            html_content = await context.page.content()
            
            # Parse the page
            product_info = self.parse_product_page(html_content)
            product_info['url'] = url
            
            # Save to file named by SKU
            sku = self._extract_sku(product_info['specifications'])
            if sku:
                # Sanitize SKU by replacing forward/back slashes with underscores
                sanitized_sku = sku.replace('/', '_').replace('\\', '_')
                filename = f"{sanitized_sku}.json"
            else:
                # Fallback to URL-based naming
                filename = f"{url.split('/')[-1].split('.')[0]}.json"
            
            filepath = self.output_dir / filename
            with open(filepath, 'w', encoding='utf-8') as f:
                if self.config["output"]["pretty_print"]:
                    json.dump(product_info, f, indent=2, ensure_ascii=False)
                else:
                    json.dump(product_info, f, ensure_ascii=False)
            
            context.log.info(f'Saved to: {filepath}')
            
            # Update state
            self.scraped_urls.add(url)
            self._save_state()
            
            # Random delay between requests
            delay = random.uniform(
                self.config["crawling"]["request_interval_min"],
                self.config["crawling"]["request_interval_max"]
            )
            await asyncio.sleep(delay)
        
        print(f"Starting scraper for {len(urls_to_scrape)} URLs...")
        await crawler.run(urls_to_scrape)
        print("Scraping completed!")
    
    @classmethod
    async def from_config(cls, config_path: str = "config.yaml"):
        """Create scraper and run with URLs from config file."""
        # Load config to get CSV path
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        csv_path = config["Input"]["file"]
        
        # Check if CSV exists
        if not Path(csv_path).exists():
            print(f"Please create a CSV file named '{csv_path}' with a column 'URL' containing AO product URLs")
            return
        
        # Load URLs from CSV
        df = pd.read_csv(csv_path)
        if 'URL' not in df.columns:
            print("CSV file must have a column named 'URL'")
            return
        
        urls = df['URL'].dropna().tolist()
        print(f"Found {len(urls)} URLs to scrape")
        
        # Create scraper and run
        scraper = cls(config_path)
        await scraper.scrape_urls(urls)


async def main():
    """Main entry point for the scraper."""
    await AOScraper.from_config()


if __name__ == "__main__":
    asyncio.run(main())