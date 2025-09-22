"""
Custom test runner to suppress thread exception output during tests
"""
import io
import sys
import re
from django.test.runner import DiscoverRunner


class QuietTestRunner(DiscoverRunner):
    """Test runner that suppresses verbose traceback output from database errors"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Patterns to identify traceback lines we want to filter
        self.traceback_patterns = [
            r'^  File ".+django/.+", line \d+, in .+$',
            r'^    return.+\^\^\^$',
            r'^    .+\~\~\~\~\^\^\^\^\^$',
            r'^    return.+$',
            r'^sqlite3\.OperationalError: database table is locked$',
            r'^django\.db\.utils\.OperationalError: database table is locked$',
            r'^The above exception was the direct cause of the following exception:$',
            r'^Traceback \(most recent call last\):$',
            r'^  File ".+django/db/backends", line \d+, in .+$',
            r'^  File ".+django/db/models", line \d+, in .+$',
            r'^  File ".+django/db/utils\.py", line \d+, in .+$',
            r'^  File ".+_thread\.py", line \d+, in .+$',
            r'^  File ".+threading\.py", line \d+, in .+$',
            r'^  File ".+sqlite3/.+", line \d+, in .+$',
        ]

        self.compiled_patterns = [re.compile(pattern) for pattern in self.traceback_patterns]

    def is_traceback_line(self, line):
        """Check if a line is part of a database-related traceback"""
        return any(pattern.search(line) for pattern in self.compiled_patterns)

    def filter_test_output(self, output):
        """Filter the test output to remove verbose tracebacks"""
        if not output:
            return output

        lines = output.split('\n')
        filtered_lines = []
        skip_block = False

        # Test result patterns that should end any traceback skipping
        test_result_patterns = [
            r'^test_\w+ \([^)]+\)',
            r'^\.\.\.$',
            r'^ok$',
            r'^FAIL$',
            r'^ERROR$',
            r'^skipped',
        ]

        for i, line in enumerate(lines):
            # Check if we're at a test result line
            is_test_result = any(re.search(pattern, line) for pattern in test_result_patterns)

            # Start of traceback detection
            if (self.is_traceback_line(line) or
                'The above exception was the direct cause of the following exception:' in line):
                skip_block = True
                continue

            # If we're skipping, look for the end
            if skip_block:
                # Check if this line marks the end of the traceback
                if (is_test_result or
                    line.strip() == '' or
                    (i < len(lines) - 1 and
                     any(re.search(pattern, lines[i + 1]) for pattern in test_result_patterns))):
                    skip_block = False
                    # Only keep empty lines if they're not between tracebacks
                    if line.strip() == '':
                        # Check next line to see if it's a test result
                        if (i < len(lines) - 1 and
                            any(re.search(pattern, lines[i + 1]) for pattern in test_result_patterns)):
                            filtered_lines.append(line)
                continue

            # Special handling for test names with tracebacks
            if 'test_' in line and '...' in line:
                # This is a test line, keep it
                filtered_lines.append(line)
                # Check the next few lines for tracebacks to skip
                j = i + 1
                while j < len(lines) and (lines[j].strip() == '' or self.is_traceback_line(lines[j])):
                    if self.is_traceback_line(lines[j]):
                        # Mark to skip until next test result
                        skip_block = True
                        break
                    j += 1
            else:
                # Keep the line if we're not skipping
                filtered_lines.append(line)

        return '\n'.join(filtered_lines)

    def run_tests(self, test_labels, extra_tests=None, **kwargs):
        # Save both stdout and stderr
        original_stdout = sys.stdout
        original_stderr = sys.stderr

        # Create string buffers to capture output
        stdout_buffer = io.StringIO()
        stderr_buffer = io.StringIO()

        try:
            # Redirect both stdout and stderr
            sys.stdout = stdout_buffer
            sys.stderr = stderr_buffer

            # Run the tests
            result = super().run_tests(test_labels, extra_tests=extra_tests, **kwargs)

            return result
        finally:
            # Restore stdout and stderr
            sys.stdout = original_stdout
            sys.stderr = original_stderr

            # Get and filter the captured output
            stdout_content = stdout_buffer.getvalue()
            stderr_content = stderr_buffer.getvalue()

            # Filter and print stdout
            if stdout_content:
                filtered_stdout = self.filter_test_output(stdout_content)
                if filtered_stdout.strip():
                    print(filtered_stdout, file=original_stdout, end='')

            # Filter and print stderr
            if stderr_content:
                filtered_stderr = self.filter_test_output(stderr_content)
                if filtered_stderr.strip():
                    print(filtered_stderr, file=original_stderr, end='')