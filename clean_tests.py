#!/usr/bin/env python3
"""
Clean test runner wrapper that filters out verbose Django tracebacks
"""
import sys
import subprocess
import re
import os


def filter_test_output(line):
    """Filter individual lines of test output"""
    # Patterns to filter out
    filter_patterns = [
        r'^  File ".+django/.+", line \d+, in .+$',
        r'^    .+\^\^\^$',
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

    # Check if line matches any filter pattern
    for pattern in filter_patterns:
        if re.search(pattern, line):
            return False

    return True


def run_clean_tests():
    """Run tests with clean output"""
    # Build the command
    cmd = [
        sys.executable, 'manage.py', 'test',
        '--settings=wall_project.settings_test',
        '--verbosity=2'
    ]

    # Add any additional arguments
    if len(sys.argv) > 1:
        cmd.extend(sys.argv[1:])

    # Run the tests
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        bufsize=1
    )

    # Filter output line by line
    in_traceback = False

    for line in iter(process.stdout.readline, ''):
        # Check if this line should be filtered
        if filter_test_output(line):
            sys.stdout.write(line)
            sys.stdout.flush()
        else:
            # Mark that we're in a traceback
            in_traceback = True

    # Wait for process to complete
    process.wait()

    return process.returncode


if __name__ == '__main__':
    sys.exit(run_clean_tests())