import asyncio
import json
import re
import random
from pathlib import Path
from datetime import datetime
import yaml
import pandas as pd
from bs4 import BeautifulSoup
from crawlee.crawlers import PlaywrightCrawler, PlaywrightCrawlingContext
from crawlee.configuration import Configuration
from crawlee import ConcurrencySettings


class AOScraper:
    def __init__(self, config_path: str = "scraper_config.yaml"):
        self.config = self._load_config(config_path)
        self.state_file = Path(self.config["state"]["state_file"])
        self.output_dir = Path(self.config["output"]["directory"])
        self.scraped_urls = self._load_state()
        self.output_dir.mkdir(exist_ok=True)
                
    def _load_config(self, config_path: str) -> dict:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _load_state(self) -> set:
        if self.state_file.exists():
            with open(self.state_file, 'r') as f:
                return set(json.load(f))
        return set()
    
    def _save_state(self):
        with open(self.state_file, 'w') as f:
            json.dump(list(self.scraped_urls), f, indent=2)
    
    def _extract_sku(self, specifications: dict) -> str | None:
        for category, attributes in specifications.items():
            if isinstance(attributes, dict):
                for key, value in attributes.items():
                    if key.lower() in ['sku', 'model number', 'product code']:
                        return value
        return None
    
    async def _stealth_hook(self, page, request):
        """Bypass bot detection."""
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            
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
            
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
            );
        """)
    
    def parse_product_page(self, html_content: str) -> dict:
        soup = BeautifulSoup(html_content, 'html.parser')
        product_data = {}

        # Try JS data first (more reliable)
        product_overview_data = {}
        if script_tag := soup.find('script', string=re.compile(r'window\.productOverviewData')):
            if json_text_match := re.search(r'window\.productOverviewData\s*=\s*({.*?});', script_tag.string, re.DOTALL):
                try:
                    product_overview_data = json.loads(json_text_match.group(1))
                except json.JSONDecodeError:
                    pass
        if title_elem := soup.select_one('h1#pageTitle'):
            product_data['title'] = title_elem.get_text(strip=True)
        else:
            product_data['title'] = None

        if non_member_elem := soup.select_one('div[data-testid="standard-price-pod"] div.text-display'):
            product_data['non_member_price'] = non_member_elem.get_text(strip=True)
        else:
            product_data['non_member_price'] = None

        if member_elem := soup.select_one('div[data-testid="member-price-pod"] div.mr-1'):
            product_data['ao_member_price'] = member_elem.get_text(strip=True)
        else:
            product_data['ao_member_price'] = None
            
        product_data['product_summary'] = None
        if summary_html := product_overview_data.get('summary'):
            product_data['product_summary'] = BeautifulSoup(summary_html, 'html.parser').get_text(strip=True)
        elif summary_div := soup.select_one('div#product-summary-webshop'):
            product_data['product_summary'] = summary_div.get_text(strip=True)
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
    
    async def scrape_urls(self, urls: list[str]):
        if self.config["state"]["skip_existing"]:
            urls_to_scrape = [url for url in urls if url not in self.scraped_urls]
            print(f"Skipping {len(urls) - len(urls_to_scrape)} already scraped URLs")
        else:
            urls_to_scrape = urls
        
        if not urls_to_scrape:
            print("No new URLs to scrape")
            return
        # Configure memory for 16GB system
        crawler_config = Configuration(
            headless=self.config["browser"]["headless"],
            memory_mbytes=self.config["crawling"].get("memory_mbytes", 12288),  # 12GB for 16GB system
            available_memory_ratio=self.config["crawling"].get("available_memory_ratio", 0.75)  # Use 75% of available memory
        )
        
        # Configure concurrency settings
        concurrency_settings = ConcurrencySettings(
            min_concurrency=self.config["crawling"].get("min_concurrency", 1),
            max_concurrency=self.config["crawling"].get("max_concurrency", 50),
            desired_concurrency=self.config["crawling"].get("desired_concurrency", 10),
            max_tasks_per_minute=self.config["crawling"].get("max_tasks_per_minute", float('inf'))
        )
        
        crawler = PlaywrightCrawler(
            configuration=crawler_config,
            concurrency_settings=concurrency_settings,
            max_requests_per_crawl=len(urls_to_scrape),
            max_request_retries=self.config["crawling"]["max_retries"],
            max_session_rotations=self.config["crawling"].get("max_session_rotations", 3),
            browser_type='chromium',
            use_session_pool=True
        )
        
        @crawler.pre_navigation_hook
        async def pre_navigation_hook(context):
            context.page.set_default_navigation_timeout(self.config["crawling"]["page_timeout"] * 1000)
            await self._stealth_hook(context.page, context.request)
        
        @crawler.router.default_handler
        async def request_handler(context: PlaywrightCrawlingContext):
            url = context.request.url
            context.log.info(f'Processing: {url}')
            
            wait_time = self.config["crawling"]["wait_after_load"]
            await context.page.wait_for_timeout(wait_time * 1000)
            
            html_content = await context.page.content()
            product_info = self.parse_product_page(html_content)
            product_info['url'] = url
            
            sku = self._extract_sku(product_info['specifications'])
            if sku:
                sanitized_sku = sku.replace('/', '_').replace('\\', '_')
                filename = f"{sanitized_sku}.json"
            else:
                filename = f"{url.split('/')[-1].split('.')[0]}.json"
            
            filepath = self.output_dir / filename
            with open(filepath, 'w', encoding='utf-8') as f:
                if self.config["output"]["pretty_print"]:
                    json.dump(product_info, f, indent=2, ensure_ascii=False)
                else:
                    json.dump(product_info, f, ensure_ascii=False)
            
            context.log.info(f'Saved to: {filepath}')
            
            self.scraped_urls.add(url)
            self._save_state()
            
            delay = random.uniform(
                self.config["crawling"]["request_interval_min"],
                self.config["crawling"]["request_interval_max"]
            )
            await asyncio.sleep(delay)
        
        print(f"Starting scraper for {len(urls_to_scrape)} URLs...")
        await crawler.run(urls_to_scrape)
        print("Scraping completed!")
    
    @classmethod
    async def from_config(cls, config_path: str = "scraper_config.yaml"):
        """Factory method to create and run scraper from config."""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        csv_path = config["Input"]["file"]
        
        if not Path(csv_path).exists():
            print(f"Please create a CSV file named '{csv_path}' with a column 'URL' containing AO product URLs")
            return
        
        df = pd.read_csv(csv_path)
        if 'URL' not in df.columns:
            print("CSV file must have a column named 'URL'")
            return
        
        urls = df['URL'].dropna().tolist()
        print(f"Found {len(urls)} URLs to scrape")
        
        scraper = cls(config_path)
        await scraper.scrape_urls(urls)


async def main():
    await AOScraper.from_config()


if __name__ == "__main__":
    asyncio.run(main())