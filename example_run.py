#!/usr/bin/env python3
"""
Example script to demonstrate the AO scraper functionality.
This creates a sample CSV and runs the scraper.
"""

import asyncio
import pandas as pd
from pathlib import Path
from scraper import AOScraper


async def demo_scraper():
    """Demonstrate the scraper with a single URL."""
    
    # Create a sample CSV file
    sample_urls = [
        "https://ao.com/product/ktr15nweag-bosch-series-2-fridge-white-105185-30.aspx"
    ]
    
    df = pd.DataFrame({"URL": sample_urls})
    df.to_csv("demo_urls.csv", index=False)
    print("Created demo_urls.csv with sample URL")
    
    # Initialize the scraper
    scraper = AOScraper()
    
    # Run the scraper
    print("\nStarting scraper...")
    await scraper.scrape_urls(sample_urls)
    
    # Show results
    output_dir = Path(scraper.config["output"]["directory"])
    if output_dir.exists():
        print(f"\nScraped files saved to: {output_dir}")
        for json_file in output_dir.glob("*.json"):
            print(f"  - {json_file.name}")
    
    print("\nDemo completed!")


if __name__ == "__main__":
    print("AO Scraper Demo")
    print("=" * 50)
    asyncio.run(demo_scraper())