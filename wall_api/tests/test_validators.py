from django.test import TestCase
from django.core.exceptions import ValidationError
from wall_api.validators import SectionDataValidator


class SectionDataValidatorTest(TestCase):
    def test_valid_sections_data(self):
        """Test valid section data"""
        result = SectionDataValidator.validate_sections_data("10 15 20")
        self.assertEqual(result, [10, 15, 20])

    def test_valid_sections_data_single_section(self):
        """Test valid section data with single section"""
        result = SectionDataValidator.validate_sections_data("25")
        self.assertEqual(result, [25])

    def test_valid_sections_data_with_whitespace(self):
        """Test valid section data with extra whitespace"""
        result = SectionDataValidator.validate_sections_data("  10  15  20  ")
        self.assertEqual(result, [10, 15, 20])

    def test_valid_sections_data_maximum_allowed(self):
        """Test section data with exactly maximum allowed sections"""
        # Create data with 2000 sections (maximum allowed)
        data = "10 " * 1999 + "10"  # 2000 sections of height 10
        result = SectionDataValidator.validate_sections_data(data)
        self.assertEqual(len(result), 2000)
        self.assertTrue(all(height == 10 for height in result))

    def test_valid_boundary_heights(self):
        """Test valid boundary height values"""
        # Test minimum height (0)
        result = SectionDataValidator.validate_sections_data("0 10 30")
        self.assertEqual(result, [0, 10, 30])

    def test_empty_data(self):
        """Test empty section data"""
        with self.assertRaisesMessage(ValidationError, "Sections data cannot be empty"):
            SectionDataValidator.validate_sections_data("")

    def test_whitespace_only_data(self):
        """Test section data with only whitespace"""
        with self.assertRaisesMessage(ValidationError, "Sections data cannot be empty"):
            SectionDataValidator.validate_sections_data("   ")

    def test_too_many_sections(self):
        """Test section count limit exceeded"""
        # Create data with 2001 sections (exceeds limit)
        data = "0 " * 2001
        with self.assertRaisesMessage(ValidationError, "Maximum 2000 sections allowed"):
            SectionDataValidator.validate_sections_data(data)

    def test_non_integer_heights(self):
        """Test non-integer height values"""
        with self.assertRaisesMessage(ValidationError, "All heights must be integers"):
            SectionDataValidator.validate_sections_data("10 abc 20")

    def test_non_integer_heights_multiple_invalid(self):
        """Test multiple non-integer height values"""
        with self.assertRaisesMessage(ValidationError, "All heights must be integers"):
            SectionDataValidator.validate_sections_data("abc def ghi")

    def test_height_too_high(self):
        """Test height value too high"""
        with self.assertRaisesMessage(ValidationError, "Height 35 must be between 0 and 30"):
            SectionDataValidator.validate_sections_data("10 35 20")

    def test_height_negative(self):
        """Test negative height value"""
        with self.assertRaisesMessage(ValidationError, "Height -5 must be between 0 and 30"):
            SectionDataValidator.validate_sections_data("10 -5 20")

    def test_multiple_invalid_heights(self):
        """Test multiple invalid height values"""
        # Should report the first invalid height encountered
        with self.assertRaisesMessage(ValidationError, "Height 35 must be between 0 and 30"):
            SectionDataValidator.validate_sections_data("10 35 -5 40")

    def test_mixed_valid_invalid_data(self):
        """Test mix of valid and invalid data"""
        with self.assertRaisesMessage(ValidationError, "Height 31 must be between 0 and 30"):
            SectionDataValidator.validate_sections_data("10 15 31 20")

    def test_data_with_newlines(self):
        """Test section data with newline characters"""
        result = SectionDataValidator.validate_sections_data("10 15\n20")
        self.assertEqual(result, [10, 15, 20])

    def test_data_with_tabs(self):
        """Test section data with tab characters"""
        result = SectionDataValidator.validate_sections_data("10\t15\t20")
        self.assertEqual(result, [10, 15, 20])

    def test_zero_height_sections(self):
        """Test sections with zero height (already complete)"""
        result = SectionDataValidator.validate_sections_data("0 0 10")
        self.assertEqual(result, [0, 0, 10])

    def test_sections_at_maximum_height(self):
        """Test sections already at maximum height"""
        result = SectionDataValidator.validate_sections_data("30 30 30")
        self.assertEqual(result, [30, 30, 30])

    def test_large_valid_dataset(self):
        """Test with a large but valid dataset"""
        # Create 1000 sections with valid heights
        heights = [str(i % 31) for i in range(1000)]  # Heights 0-30 repeating
        data = " ".join(heights)
        result = SectionDataValidator.validate_sections_data(data)
        self.assertEqual(len(result), 1000)
        self.assertEqual([int(h) for h in heights], result)

    def test_unicode_whitespace_handling(self):
        """Test handling of various unicode whitespace characters"""
        # Test with various unicode whitespace characters
        data = "10\u00A015\u200920"  # Non-breaking space, thin space
        # Python's split() handles unicode whitespace correctly
        result = SectionDataValidator.validate_sections_data(data)
        self.assertEqual(result, [10, 15, 20])

    def test_return_type(self):
        """Test that validator returns list of integers"""
        result = SectionDataValidator.validate_sections_data("5 10 15")
        self.assertIsInstance(result, list)
        self.assertTrue(all(isinstance(x, int) for x in result))

    def test_validation_error_attributes(self):
        """Test ValidationError attributes"""
        try:
            SectionDataValidator.validate_sections_data("")
        except ValidationError as e:
            self.assertEqual(e.message, "Sections data cannot be empty")
            self.assertEqual(e.code, None)  # Default code