#!/usr/bin/env python
"""
Reset database and create admin user
"""
import os
import sys
import subprocess
import django
from django.core.management import execute_from_command_line

def main():
    print("=== Django Database Reset ===\n")

    # Change to django directory
    django_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(django_dir)

    # Set Django settings
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'wall_project.settings')
    django.setup()

    # Confirm action
    response = input("This will delete the database and create a new admin user. Continue? (y/N): ")
    if response.lower() != 'y':
        print("Cancelled.")
        return

    print("\n1. Deleting database file...")
    db_path = os.path.join(django_dir, 'db.sqlite3')
    if os.path.exists(db_path):
        os.remove(db_path)
        print("   ✓ Database deleted")
    else:
        print("   ✓ No database file found")

    print("\n2. Removing migrations...")
    migrations_dir = os.path.join(django_dir, 'wall_api', 'migrations')
    if os.path.exists(migrations_dir):
        for file in os.listdir(migrations_dir):
            if file.startswith('0') and file.endswith('.py'):
                os.remove(os.path.join(migrations_dir, file))
                print(f"   ✓ Removed {file}")

    print("\n3. Creating new migrations...")
    execute_from_command_line(['manage.py', 'makemigrations'])

    print("\n4. Applying migrations...")
    execute_from_command_line(['manage.py', 'migrate'])

    print("\n5. Resetting auto-increment counters...")
    from django.db import connection

    # Get all table names
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()

        # Reset auto-increment for all tables
        for table in tables:
            table_name = table[0]
            if table_name != 'sqlite_sequence':  # Skip the sequence table itself
                try:
                    cursor.execute(f"DELETE FROM sqlite_sequence WHERE name='{table_name}';")
                    print(f"   ✓ Reset auto-increment for {table_name}")
                except:
                    pass  # Some tables might not have auto-increment

    print("\n6. Creating admin user...")
    from django.contrib.auth.models import User

    # Check if admin user already exists
    if User.objects.filter(username='admin').exists():
        print("   ✓ Admin user already exists")
    else:
        User.objects.create_superuser('admin', 'admin@example.com', 'admin')
        print("   ✓ Admin user created")
        print("   Username: admin")
        print("   Password: admin")

    print("\n=== Setup Complete! ===")
    print("\nYou can now run:")
    print("  python manage.py runserver")
    print("\nAnd access the admin at:")
    print("  http://localhost:8000/admin/")

if __name__ == '__main__':
    main()