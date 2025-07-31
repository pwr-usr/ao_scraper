import pytest
import json
import asyncio
from pathlib import Path
from unittest.mock import Mock, patch, AsyncMock, mock_open
import sys
sys.path.append(str(Path(__file__).parent.parent))

from scraper import AOScraper


@pytest.fixture
def sample_config(tmp_path):
    """Create a sample configuration file."""
    config = {
        "crawling": {
            "max_concurrency": 2,
            "request_interval_min": 1,
            "request_interval_max": 2,
            "page_timeout": 30,
            "wait_after_load": 1,
            "max_retries": 2,
            "retry_delay": 1
        },
        "browser": {
            "headless": True,
            "rotate_user_agent": True,
            "stealth_mode": True
        },
        "output": {
            "directory": str(tmp_path / "scraped"),
            "pretty_print": True
        },
        "state": {
            "state_file": str(tmp_path / "scraped_urls.json"),
            "skip_existing": True
        }
    }
    config_path = tmp_path / "config.yaml"
    import yaml
    with open(config_path, 'w') as f:
        yaml.dump(config, f)
    return str(config_path)


@pytest.fixture
def sample_html():
    """Sample HTML content for testing."""
    return """
        <html>
        <head>
            <script>
                window.productOverviewData = {
                    "summary": "<p>This is a test product summary</p>"
                };
            </script>
        </head>
        <body>
            <h1 id="pageTitle">Test Product - Bosch Fridge</h1>
            <div data-testid="standard-price-pod">
                <div class="text-display">£299.00</div>
            </div>
            <div data-testid="member-price-pod">
                <div class="mr-1">£279.00</div>
            </div>
            <div id="product-spec">
                <div data-accordion="specification-features">
                    <h3 class="sectionTitle">Product Details</h3>
                    <div data-accordion-content>
                        <div>
                            <div class="text-body-sm">SKU</div>
                            <span class="ml-auto">TEST123</span>
                        </div>
                        <div>
                            <div class="text-body-sm">Brand</div>
                            <span class="ml-auto">Bosch</span>
                        </div>
                    </div>
                </div>
            </div>
        </body>
        </html>
        """


class TestAOScraper:
    def test_config_loading(self, sample_config):
        """Test configuration loading."""
        scraper = AOScraper(sample_config)
        assert scraper.config["crawling"]["max_concurrency"] == 2
        assert scraper.config["browser"]["headless"] is True
        assert scraper.config["output"]["pretty_print"] is True
    
    def test_state_management(self, sample_config, tmp_path):
        """Test state loading and saving."""
        scraper = AOScraper(sample_config)
        
        # Test empty state
        assert len(scraper.scraped_urls) == 0
        
        # Add URLs and save
        scraper.scraped_urls.add("https://example.com/1")
        scraper.scraped_urls.add("https://example.com/2")
        scraper._save_state()
        
        # Load state in new instance
        scraper2 = AOScraper(sample_config)
        assert len(scraper2.scraped_urls) == 2
        assert "https://example.com/1" in scraper2.scraped_urls
    
    def test_sku_extraction(self, sample_config):
        """Test SKU extraction from specifications."""
        scraper = AOScraper(sample_config)
        
        specs = {
            "Product Details": {
                "SKU": "TEST123",
                "Brand": "Bosch"
            },
            "Dimensions": {
                "Height": "180cm"
            }
        }
        
        sku = scraper._extract_sku(specs)
        assert sku == "TEST123"
        
        # Test with different key name
        specs2 = {
            "Details": {
                "Model Number": "MODEL456"
            }
        }
        sku2 = scraper._extract_sku(specs2)
        assert sku2 == "MODEL456"
        
        # Test with no SKU
        specs3 = {
            "Details": {
                "Brand": "Test"
            }
        }
        sku3 = scraper._extract_sku(specs3)
        assert sku3 is None
    
    def test_parse_product_page(self, sample_config, sample_html):
        """Test HTML parsing functionality."""
        scraper = AOScraper(sample_config)
        product_data = scraper.parse_product_page(sample_html)
        
        assert product_data["title"] == "Test Product - Bosch Fridge"
        assert product_data["non_member_price"] == "£299.00"
        assert product_data["ao_member_price"] == "£279.00"
        assert product_data["product_summary"] == "This is a test product summary"
        assert product_data["specifications"]["Product Details"]["SKU"] == "TEST123"
        assert product_data["specifications"]["Product Details"]["Brand"] == "Bosch"
        assert "scraped_at" in product_data
    
    def test_parse_product_page_missing_elements(self, sample_config):
        """Test parsing with missing elements."""
        scraper = AOScraper(sample_config)
        minimal_html = "<html><body><h1>Test</h1></body></html>"
        product_data = scraper.parse_product_page(minimal_html)
        
        assert product_data["title"] is None
        assert product_data["non_member_price"] is None
        assert product_data["ao_member_price"] is None
        assert product_data["product_summary"] is None
        assert product_data["specifications"] == {}
    
    @pytest.mark.asyncio
    async def test_scrape_urls_skip_existing(self, sample_config):
        """Test URL scraping with skip existing functionality."""
        scraper = AOScraper(sample_config)
        scraper.scraped_urls = {"https://example.com/1", "https://example.com/2"}
        
        urls = [
            "https://example.com/1",
            "https://example.com/2", 
            "https://example.com/3"
        ]
        
        with patch('scraper.PlaywrightCrawler') as mock_crawler:
            mock_instance = AsyncMock()
            mock_crawler.return_value = mock_instance
            
            await scraper.scrape_urls(urls)
            
            # Should only scrape the new URL
            assert mock_instance.run.called
            requests = mock_instance.run.call_args[0][0]
            assert len(requests) == 1
            assert requests[0].url == "https://example.com/3"


class TestMainFunction:
    @pytest.mark.asyncio
    async def test_main_no_csv(self, tmp_path, monkeypatch):
        """Test main function when CSV doesn't exist."""
        monkeypatch.chdir(tmp_path)
        
        with patch('builtins.print') as mock_print:
            from scraper import main
            await main()
            
        mock_print.assert_called_with(
            "Please create a CSV file named 'urls.csv' with a column 'URL' containing AO product URLs"
        )
    
    @pytest.mark.asyncio
    async def test_main_invalid_csv(self, tmp_path, monkeypatch):
        """Test main function with invalid CSV."""
        monkeypatch.chdir(tmp_path)
        
        # Create CSV without URL column
        import pandas as pd
        df = pd.DataFrame({"Link": ["https://example.com"]})
        df.to_csv("urls.csv", index=False)
        
        with patch('builtins.print') as mock_print:
            from scraper import main
            await main()
            
        mock_print.assert_called_with("CSV file must have a column named 'URL'")
    
    @pytest.mark.asyncio
    async def test_main_valid_csv(self, tmp_path, monkeypatch, sample_config):
        """Test main function with valid CSV."""
        monkeypatch.chdir(tmp_path)
        
        # Create valid CSV
        import pandas as pd
        df = pd.DataFrame({
            "URL": [
                "https://ao.com/product/1",
                "https://ao.com/product/2"
            ]
        })
        df.to_csv("urls.csv", index=False)
        
        # Create config
        import yaml
        config = yaml.safe_load(open(sample_config))
        config["output"]["directory"] = str(tmp_path / "scraped")
        config["state"]["state_file"] = str(tmp_path / "state.json")
        with open("config.yaml", 'w') as f:
            yaml.dump(config, f)
        
        with patch('scraper.AOScraper.scrape_urls') as mock_scrape:
            mock_scrape.return_value = asyncio.Future()
            mock_scrape.return_value.set_result(None)
            
            from scraper import main
            await main()
            
            mock_scrape.assert_called_once()
            urls = mock_scrape.call_args[0][0]
            assert len(urls) == 2
            assert "https://ao.com/product/1" in urls
            assert "https://ao.com/product/2" in urls


@pytest.fixture
def mock_playwright_response(sample_html):
    """Mock Playwright page response."""
    mock_page = AsyncMock()
    mock_page.content.return_value = sample_html
    mock_page.wait_for_timeout = AsyncMock()
    mock_page.add_init_script = AsyncMock()
    return mock_page


class TestIntegration:
    
    @pytest.mark.asyncio
    async def test_full_scraping_flow(self, tmp_path, sample_config, mock_playwright_response):
        """Test complete scraping workflow."""
        scraper = AOScraper(sample_config)
        
        # Mock the crawler
        with patch('scraper.PlaywrightCrawler') as mock_crawler_class:
            mock_crawler = AsyncMock()
            mock_crawler_class.return_value = mock_crawler
            
            # Capture the request handler
            request_handler = None
            def capture_handler(*args, **kwargs):
                nonlocal request_handler
                request_handler = kwargs.get('request_handler')
                return mock_crawler
            
            mock_crawler_class.side_effect = capture_handler
            
            # Start scraping
            urls = ["https://ao.com/product/test"]
            await scraper.scrape_urls(urls)
            
            # Simulate the request handler being called
            if request_handler:
                mock_context = AsyncMock()
                mock_context.request.url = urls[0]
                mock_context.page = mock_playwright_response
                mock_context.log.info = Mock()
                
                await request_handler(mock_context)
                
                # Check that file was created
                output_file = scraper.output_dir / "TEST123.json"
                assert output_file.exists()
                
                # Verify content
                with open(output_file) as f:
                    data = json.load(f)
                    assert data["title"] == "Test Product - Bosch Fridge"
                    assert data["specifications"]["Product Details"]["SKU"] == "TEST123"
                    assert data["url"] == urls[0]
                
                # Verify state was updated
                assert urls[0] in scraper.scraped_urls


# Run tests with pytest
if __name__ == "__main__":
    pytest.main([__file__, "-v"])