import json
import csv
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
import yaml
import pandas as pd
from collections import defaultdict


class JSONToCSVConverter:
    def __init__(self, config_path: str = "converter_config.yaml"):
        self.config = self._load_config(config_path)
        self.input_dir = Path(self.config["input"]["directory"])
        self.output_file = Path(self.config["output"]["file"])
        
    def _load_config(self, config_path: str) -> dict:
        """Load configuration from YAML file."""
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _clean_price(self, price_text: Optional[str]) -> Optional[float]:
        """Extract numeric value from price text, handling various currency symbols."""
        if not price_text:
            return None
        
        # Remove currency symbols and other non-numeric characters
        # This handles £, $, €, and other currency symbols
        price_clean = re.sub(r'[^\d.,]', '', price_text)
        
        # Handle potential comma as thousands separator
        price_clean = price_clean.replace(',', '')
        
        try:
            return float(price_clean)
        except ValueError:
            return None
    
    def _extract_sku(self, product_data: dict) -> Optional[str]:
        """Extract SKU from product specifications."""
        specifications = product_data.get('specifications', {})
        
        for category, attributes in specifications.items():
            if isinstance(attributes, dict):
                for key, value in attributes.items():
                    if key.lower() in ['sku', 'model number', 'product code']:
                        return value
        return None
    
    def _collect_all_specification_fields(self, products: List[dict]) -> List[str]:
        """Collect all unique specification fields from all products."""
        all_fields = set()
        
        for product in products:
            specifications = product.get('specifications', {})
            for category, attributes in specifications.items():
                if isinstance(attributes, dict):
                    for key in attributes.keys():
                        field_name = f"{category} - {key}"
                        all_fields.add(field_name)
        
        # Return sorted list for consistent column ordering
        return sorted(all_fields)
    
    def _load_all_json_files(self) -> Tuple[List[dict], int]:
        """Load all JSON files from the input directory."""
        json_files = list(self.input_dir.glob("*.json"))
        products = []
        error_count = 0
        
        print(f"Found {len(json_files)} JSON files in {self.input_dir}")
        
        for json_file in json_files:
            try:
                # Try UTF-8 first, then fall back to Latin-1
                try:
                    with open(json_file, 'r', encoding='utf-8') as f:
                        product_data = json.load(f)
                except UnicodeDecodeError:
                    with open(json_file, 'r', encoding='latin-1') as f:
                        product_data = json.load(f)
                
                # Add filename for debugging
                product_data['_source_file'] = json_file.name
                products.append(product_data)
            except (json.JSONDecodeError, IOError) as e:
                print(f"Error reading {json_file}: {e}")
                error_count += 1
                
        return products, error_count
    
    def convert_to_csv(self) -> Optional[pd.DataFrame]:
        """Convert all JSON files to a single CSV file."""
        # Load all JSON files
        products, error_count = self._load_all_json_files()
        
        if not products:
            print("No valid JSON files found in the input directory")
            return None
        
        print(f"Successfully loaded {len(products)} products")
        if error_count > 0:
            print(f"Failed to load {error_count} files")
        
        # Collect all unique specification fields across all products
        all_spec_fields = self._collect_all_specification_fields(products)
        print(f"Found {len(all_spec_fields)} unique specification fields")
        
        # Build rows for CSV
        rows = []
        
        for product in products:
            row = {}
            
            # Core fields
            row['sku'] = self._extract_sku(product)
            row['scraped_at'] = product.get('scraped_at')
            row['url'] = product.get('url')
            row['title'] = product.get('title')
            
            # Clean prices
            row['non_member_price'] = self._clean_price(product.get('non_member_price'))
            row['ao_member_price'] = self._clean_price(product.get('ao_member_price'))
            
            row['product_summary'] = product.get('product_summary')
            
            # Add all specification fields
            specifications = product.get('specifications', {})
            for spec_field in all_spec_fields:
                # Split the field name to get category and key
                if ' - ' in spec_field:
                    category, key = spec_field.split(' - ', 1)
                    value = specifications.get(category, {}).get(key)
                    row[spec_field] = value
                else:
                    row[spec_field] = None
            
            rows.append(row)
        
        # Define column order: core fields first, then specification fields
        columns = [
            'sku', 'scraped_at', 'url', 'title', 
            'non_member_price', 'ao_member_price', 'product_summary'
        ] + all_spec_fields
        
        # Create DataFrame
        df = pd.DataFrame(rows, columns=columns)
        
        # Ensure output directory exists
        self.output_file.parent.mkdir(exist_ok=True)
        
        # Write to CSV
        df.to_csv(self.output_file, index=False, encoding='utf-8')
        
        # Print summary statistics
        print(f"\nConversion completed successfully!")
        print(f"Output file: {self.output_file}")
        print(f"Total products: {len(df)}")
        print(f"Total columns: {len(columns)}")
        print(f"Core columns: 7")
        print(f"Specification columns: {len(all_spec_fields)}")
        
        # Show sample of specification columns
        if all_spec_fields:
            print(f"\nFirst 5 specification columns:")
            for field in all_spec_fields[:5]:
                non_null_count = df[field].notna().sum()
                print(f"  - {field}: {non_null_count}/{len(df)} products have this field")
        
        return df


def main():
    """Main entry point for the converter."""
    converter = JSONToCSVConverter()
    converter.convert_to_csv()


if __name__ == "__main__":
    main()