import json
import re
from pathlib import Path
import yaml
import pandas as pd


class JSONToCSVConverter:
    def __init__(self, config_path: str = "converter_config.yaml"):
        self.config = self._load_config(config_path)
        self.input_dir = Path(self.config["input"]["directory"])
        self.output_file = Path(self.config["output"]["file"])
        
    def _load_config(self, config_path: str) -> dict:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _clean_price(self, price_text: str | None) -> float | None:
        """Convert price text to numeric value."""
        if not price_text:
            return None
        
        price_clean = re.sub(r'[^\d.,]', '', price_text)
        price_clean = price_clean.replace(',', '')
        
        try:
            return float(price_clean)
        except ValueError:
            return None
    
    def _extract_sku(self, product_data: dict) -> str | None:
        specifications = product_data.get('specifications', {})
        
        for category, attributes in specifications.items():
            if isinstance(attributes, dict):
                for key, value in attributes.items():
                    if key.lower() in ['sku', 'model number', 'product code']:
                        return value
        return None
    
    def _collect_all_specification_fields(self, products: list[dict]) -> list[str]:
        """Collect all unique spec fields across all products for CSV columns."""
        all_fields = set()
        
        for product in products:
            specifications = product.get('specifications', {})
            for category, attributes in specifications.items():
                if isinstance(attributes, dict):
                    for key in attributes.keys():
                        field_name = f"{category} - {key}"
                        all_fields.add(field_name)
        
        return sorted(all_fields)  # Consistent column order
    
    def _load_all_json_files(self) -> tuple[list[dict], int]:
        json_files = list(self.input_dir.glob("*.json"))
        products = []
        error_count = 0
        
        print(f"Found {len(json_files)} JSON files in {self.input_dir}")
        
        for json_file in json_files:
            try:
                # Handle encoding issues (£ symbols)
                try:
                    with open(json_file, 'r', encoding='utf-8') as f:
                        product_data = json.load(f)
                except UnicodeDecodeError:
                    with open(json_file, 'r', encoding='latin-1') as f:
                        product_data = json.load(f)
                
                product_data['_source_file'] = json_file.name
                products.append(product_data)
            except (json.JSONDecodeError, IOError) as e:
                print(f"Error reading {json_file}: {e}")
                error_count += 1
                
        return products, error_count
    
    def convert_to_csv(self) -> pd.DataFrame | None:
        products, error_count = self._load_all_json_files()
        
        if not products:
            print("No valid JSON files found in the input directory")
            return None
        
        print(f"Successfully loaded {len(products)} products")
        if error_count > 0:
            print(f"Failed to load {error_count} files")
        
        all_spec_fields = self._collect_all_specification_fields(products)
        print(f"Found {len(all_spec_fields)} unique specification fields")
        rows = []
        
        for product in products:
            row = {
                'sku': self._extract_sku(product),
                'scraped_at': product.get('scraped_at'),
                'url': product.get('url'),
                'title': product.get('title'),
                'non_member_price': self._clean_price(product.get('non_member_price')),
                'ao_member_price': self._clean_price(product.get('ao_member_price')),
                'product_summary': product.get('product_summary'),
            }
            
            specifications = product.get('specifications', {})
            for spec_field in all_spec_fields:
                if ' - ' in spec_field and (parts := spec_field.split(' - ', 1)):
                    category, key = parts
                    row[spec_field] = specifications.get(category, {}).get(key)
                else:
                    row[spec_field] = None
            
            rows.append(row)
        
        columns = [
            'sku', 'scraped_at', 'url', 'title', 
            'non_member_price', 'ao_member_price', 'product_summary'
        ] + all_spec_fields
        
        df = pd.DataFrame(rows, columns=columns)
        
        self.output_file.parent.mkdir(exist_ok=True)
        df.to_csv(self.output_file, index=False, encoding='utf-8-sig')
        
        print(f"\nConversion completed successfully!")
        print(f"Output file: {self.output_file}")
        print(f"Total products: {len(df)}")
        print(f"Total columns: {len(columns)}")
        print(f"Core columns: 7")
        print(f"Specification columns: {len(all_spec_fields)}")
        
        if all_spec_fields:
            print(f"\nFirst 5 specification columns:")
            for field in all_spec_fields[:5]:
                non_null_count = df[field].notna().sum()
                print(f"  - {field}: {non_null_count}/{len(df)} products have this field")
        
        return df


def main():
    output_name = input("Enter output CSV filename (press Enter for 'products.csv'): ").strip()
    if not output_name:
        output_name = "products.csv"
    elif not output_name.endswith('.csv'):
        output_name += '.csv'
    
    converter = JSONToCSVConverter()
    converter.output_file = Path("output") / output_name
    converter.convert_to_csv()


if __name__ == "__main__":
    main()