import unittest
import json
import tempfile
import shutil
from pathlib import Path
import pandas as pd
import yaml
from converter import JSONToCSVConverter


class TestJSONToCSVConverter(unittest.TestCase):
    """Comprehensive test suite for JSONToCSVConverter."""
    
    def setUp(self):
        """Set up test environment before each test."""
        # Create temporary directories
        self.test_dir = tempfile.mkdtemp()
        self.input_dir = Path(self.test_dir) / "test_scraped"
        self.output_dir = Path(self.test_dir) / "test_output"
        self.input_dir.mkdir()
        self.output_dir.mkdir()
        
        # Create test config
        self.config_path = Path(self.test_dir) / "test_config.yaml"
        self.test_config = {
            "input": {"directory": str(self.input_dir)},
            "output": {"file": str(self.output_dir / "test_products.csv")}
        }
        
        with open(self.config_path, 'w') as f:
            yaml.dump(self.test_config, f)
            
        # Initialize converter with test config
        self.converter = JSONToCSVConverter(str(self.config_path))
        
    def tearDown(self):
        """Clean up test environment after each test."""
        shutil.rmtree(self.test_dir)
    
    def create_test_json(self, filename: str, data: dict):
        """Helper method to create test JSON files."""
        filepath = self.input_dir / filename
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
    
    def test_price_cleaning(self):
        """Test various price formats are cleaned correctly."""
        test_cases = [
            ("£399", 399.0),
            ("£1,299.99", 1299.99),
            ("$99.99", 99.99),
            ("€150.50", 150.50),
            ("1234", 1234.0),
            ("£", None),
            ("", None),
            (None, None),
            ("abc123", 123.0),
            ("12.34.56", None),  # Invalid format
        ]
        
        for input_price, expected in test_cases:
            result = self.converter._clean_price(input_price)
            self.assertEqual(result, expected, 
                           f"Failed for input: {input_price}")
    
    def test_sku_extraction(self):
        """Test SKU extraction from various specification structures."""
        # Test with SKU in different locations
        test_data_1 = {
            "specifications": {
                "Product Detail": {
                    "SKU": "TEST123",
                    "Color": "Black"
                }
            }
        }
        self.assertEqual(self.converter._extract_sku(test_data_1), "TEST123")
        
        # Test with Model Number instead of SKU
        test_data_2 = {
            "specifications": {
                "Key Information": {
                    "Model Number": "MODEL456",
                    "Brand": "TestBrand"
                }
            }
        }
        self.assertEqual(self.converter._extract_sku(test_data_2), "MODEL456")
        
        # Test with no SKU
        test_data_3 = {
            "specifications": {
                "Features": {
                    "Color": "Blue",
                    "Size": "Large"
                }
            }
        }
        self.assertIsNone(self.converter._extract_sku(test_data_3))
    
    def test_specification_field_collection(self):
        """Test collecting all unique specification fields from multiple products."""
        products = [
            {
                "specifications": {
                    "Category A": {"Field 1": "Value", "Field 2": "Value"},
                    "Category B": {"Field 3": "Value"}
                }
            },
            {
                "specifications": {
                    "Category A": {"Field 1": "Value", "Field 4": "Value"},
                    "Category C": {"Field 5": "Value"}
                }
            }
        ]
        
        expected_fields = [
            "Category A - Field 1",
            "Category A - Field 2", 
            "Category A - Field 4",
            "Category B - Field 3",
            "Category C - Field 5"
        ]
        
        result = self.converter._collect_all_specification_fields(products)
        self.assertEqual(sorted(result), sorted(expected_fields))
    
    def test_single_product_conversion(self):
        """Test converting a single product JSON to CSV."""
        product_data = {
            "title": "Test Product",
            "non_member_price": "£299.99",
            "ao_member_price": "£249.99",
            "product_summary": "This is a test product summary.",
            "url": "https://example.com/product",
            "scraped_at": "2024-01-01T12:00:00",
            "specifications": {
                "Product Detail": {
                    "SKU": "TEST001",
                    "Brand": "TestBrand"
                },
                "Features": {
                    "Color": "Black",
                    "Size": "Medium"
                }
            }
        }
        
        self.create_test_json("test_product.json", product_data)
        
        # Run conversion
        df = self.converter.convert_to_csv()
        
        # Verify output
        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)
        
        # Check core fields
        row = df.iloc[0]
        self.assertEqual(row['sku'], "TEST001")
        self.assertEqual(row['title'], "Test Product")
        self.assertEqual(row['non_member_price'], 299.99)
        self.assertEqual(row['ao_member_price'], 249.99)
        self.assertEqual(row['product_summary'], "This is a test product summary.")
        
        # Check specification fields
        self.assertEqual(row['Product Detail - SKU'], "TEST001")
        self.assertEqual(row['Product Detail - Brand'], "TestBrand")
        self.assertEqual(row['Features - Color'], "Black")
        self.assertEqual(row['Features - Size'], "Medium")
    
    def test_multiple_products_different_specs(self):
        """Test converting multiple products with different specification fields."""
        product1 = {
            "title": "Product 1",
            "non_member_price": "£100",
            "specifications": {
                "Category A": {"Field 1": "Value1", "Field 2": "Value2"},
                "Product Detail": {"SKU": "SKU001"}
            }
        }
        
        product2 = {
            "title": "Product 2",
            "non_member_price": "£200",
            "specifications": {
                "Category B": {"Field 3": "Value3", "Field 4": "Value4"},
                "Product Detail": {"SKU": "SKU002"}
            }
        }
        
        product3 = {
            "title": "Product 3",
            "non_member_price": "£300",
            "specifications": {
                "Category A": {"Field 1": "Value5"},
                "Category C": {"Field 5": "Value6"},
                "Product Detail": {"SKU": "SKU003"}
            }
        }
        
        self.create_test_json("product1.json", product1)
        self.create_test_json("product2.json", product2)
        self.create_test_json("product3.json", product3)
        
        # Run conversion
        df = self.converter.convert_to_csv()
        
        # Verify all products are included
        self.assertEqual(len(df), 3)
        
        # Verify all specification columns exist
        expected_spec_columns = [
            'Category A - Field 1',
            'Category A - Field 2',
            'Category B - Field 3',
            'Category B - Field 4',
            'Category C - Field 5',
            'Product Detail - SKU'
        ]
        
        for col in expected_spec_columns:
            self.assertIn(col, df.columns)
        
        # Verify NaN values for missing fields
        self.assertTrue(pd.isna(df.loc[df['sku'] == 'SKU002', 'Category A - Field 1'].iloc[0]))
        self.assertTrue(pd.isna(df.loc[df['sku'] == 'SKU001', 'Category B - Field 3'].iloc[0]))
    
    def test_empty_directory(self):
        """Test behavior with empty input directory."""
        df = self.converter.convert_to_csv()
        self.assertIsNone(df)
    
    def test_invalid_json_handling(self):
        """Test handling of invalid JSON files."""
        # Create valid JSON
        valid_data = {"title": "Valid Product", "specifications": {}}
        self.create_test_json("valid.json", valid_data)
        
        # Create invalid JSON
        invalid_json_path = self.input_dir / "invalid.json"
        with open(invalid_json_path, 'w') as f:
            f.write("{invalid json content")
        
        # Should still process valid files
        df = self.converter.convert_to_csv()
        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)
    
    def test_missing_fields_handling(self):
        """Test handling of products with missing core fields."""
        product_minimal = {
            "specifications": {
                "Product Detail": {"SKU": "MINIMAL001"}
            }
        }
        
        product_complete = {
            "title": "Complete Product",
            "non_member_price": "£99.99",
            "ao_member_price": "£89.99",
            "product_summary": "Summary",
            "url": "https://example.com",
            "scraped_at": "2024-01-01",
            "specifications": {
                "Product Detail": {"SKU": "COMPLETE001"}
            }
        }
        
        self.create_test_json("minimal.json", product_minimal)
        self.create_test_json("complete.json", product_complete)
        
        df = self.converter.convert_to_csv()
        
        # Both products should be included
        self.assertEqual(len(df), 2)
        
        # Minimal product should have None/NaN for missing fields
        minimal_row = df[df['sku'] == 'MINIMAL001'].iloc[0]
        self.assertTrue(pd.isna(minimal_row['title']))
        self.assertTrue(pd.isna(minimal_row['non_member_price']))
    
    def test_special_characters_in_specifications(self):
        """Test handling of special characters in specification names."""
        product = {
            "title": "Special Chars Product",
            "specifications": {
                "Features & Benefits": {
                    "Size (inches)": "42",
                    "Weight/Mass": "10kg",
                    "Price: Original": "£500"
                },
                "Product Detail": {"SKU": "SPECIAL001"}
            }
        }
        
        self.create_test_json("special.json", product)
        df = self.converter.convert_to_csv()
        
        # Verify columns are created correctly
        self.assertIn("Features & Benefits - Size (inches)", df.columns)
        self.assertIn("Features & Benefits - Weight/Mass", df.columns)
        self.assertIn("Features & Benefits - Price: Original", df.columns)
        
        # Verify values
        row = df.iloc[0]
        self.assertEqual(row["Features & Benefits - Size (inches)"], "42")
        self.assertEqual(row["Features & Benefits - Weight/Mass"], "10kg")
    
    def test_unicode_handling(self):
        """Test handling of Unicode characters in product data."""
        product = {
            "title": "Test Product™ with Unicode®",
            "non_member_price": "€299",
            "product_summary": "Product with special chars: café, naïve, 中文",
            "specifications": {
                "Product Detail": {
                    "SKU": "UNICODE001",
                    "Special™": "Value®"
                }
            }
        }
        
        self.create_test_json("unicode.json", product)
        df = self.converter.convert_to_csv()
        
        # Verify Unicode is preserved
        row = df.iloc[0]
        self.assertIn("™", row['title'])
        self.assertIn("中文", row['product_summary'])
        self.assertEqual(row['Product Detail - Special™'], "Value®")
    
    def test_csv_output_format(self):
        """Test that CSV output is properly formatted."""
        product = {
            "title": "CSV Test Product",
            "non_member_price": "£99.99",
            "specifications": {
                "Product Detail": {"SKU": "CSV001"}
            }
        }
        
        self.create_test_json("csv_test.json", product)
        df = self.converter.convert_to_csv()
        
        # Verify CSV file exists
        csv_path = Path(self.test_config["output"]["file"])
        self.assertTrue(csv_path.exists())
        
        # Read CSV back and verify
        df_read = pd.read_csv(csv_path)
        self.assertEqual(len(df_read), 1)
        self.assertEqual(df_read.iloc[0]['sku'], "CSV001")
        self.assertEqual(df_read.iloc[0]['non_member_price'], 99.99)


if __name__ == "__main__":
    # Run tests with verbose output
    unittest.main(verbosity=2)