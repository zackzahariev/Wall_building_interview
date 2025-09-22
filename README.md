# Django Wall Construction API

A Django REST Framework implementation for tracking the construction of the Game of Thrones wall with multi-threaded team simulation.

## Features

- Track wall construction progress across multiple sections
- Support for both unlimited (single-threaded) and limited teams (multi-threaded)
- Daily ice usage and cost tracking
- Real-time team activity logging
- Cross-profile team management for efficient resource utilization

## Setup

### 1. Create Virtual Environment
```bash
# Create a new virtual environment
python3 -m venv venv

# Activate the virtual environment
# On macOS/Linux:
source venv/bin/activate

# On Windows:
venv\Scripts\activate
```

### 2. Install Requirements
```bash
# Install all required packages
pip install -r requirements.txt
```

### 3. Database Setup
```bash
# Create admin user and clean any previous DB data (you can also clean the data if you want to start over with that command)
python reset_db.py

# Create logs directory if it doesn't exist
mkdir -p logs

```

### 4. Run Development Server
```bash
# Start the development server
python manage.py runserver
```

The API will be available at `http://localhost:8000/`

## API Endpoints

### Profile Management
- `POST /api/v1/profiles/` - Create new wall profile
- `GET /api/v1/profiles/` - List all profiles
- `GET /api/v1/profiles/{id}/` - Get specific profile
- `DELETE /api/v1/profiles/{id}/` - Delete profile
- `POST /api/v1/profiles/load/` - Load profiles from file upload

### Progress Tracking
- `GET /api/v1/profiles/{id}/days/{day}/` - Daily ice usage
- `GET /api/v1/profiles/{id}/overview/` - Profile cost overview
- `GET /api/v1/profiles/{id}/overview/{day}` - Cost up to specific day
- `GET /api/v1/profiles/overview/` - Overall cost overview
- `GET /api/v1/profiles/overview/{day}` - Overall cost up to specific day

### File Upload
- `POST /api/v1/profiles/load/` - Upload file with profile data

The file upload endpoint accepts `.txt` files with the following format:
```
10 15 20 25
15 20 25 30 5
5 10 15 20 25 30
```

Each line contains:
- Section heights (space-separated integers)

Examples:
- `10 15 20` - 3 sections

## Manual Testing

### Testing Single-threaded Mode (Unlimited Teams)
```bash
# Create a profile with unlimited teams
curl -X POST http://localhost:8000/api/v1/profiles/ \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Single-threaded Test",
    "sections_data": "21 25 28 17 22",
    "num_teams": null
  }'

# Check profile (no team activities will be created)
curl http://localhost:8000/api/v1/profiles/{id}/
```

### Testing Multi-threaded Mode (Limited Teams)
```bash
# Create a profile with 3 teams (multi-threaded)
curl -X POST http://localhost:8000/api/v1/profiles/ \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Multi-threaded Test",
    "sections_data": "21 25 28 17 22 30 15 18",
    "num_teams": 3
  }'

# Monitor real-time activity log
tail -f logs/team_activities.log

# Get completion overview
curl http://localhost:8000/api/v1/profiles/{id}/overview/
```

### Testing File Upload
```bash
# Create a sample file
cat > wall_heights.txt << EOF
10 15 20 25
15 20 25 30 5
5 10 15 20 25 30
EOF

# Upload file with multiple profiles
curl -X POST http://localhost:8000/api/v1/profiles/load/ \
  -F "file=@wall_heights.txt"

# Check created profiles (they will have auto-generated names)
curl http://localhost:8000/api/v1/profiles/
```

## Business Logic

### Constants
- **Target Height**: 30 feet per section
- **Ice Usage**: 195 cubic yards per foot
- **Cost**: 1,900 Gold Dragons per cubic yard
- **Max Sections**: 2,000 per profile

### Team Modes

#### Unlimited Teams (`num_teams: null`)
- Single-threaded execution
- Each section progresses independently
- No TeamActivity records created
- Fastest completion time

#### Limited Teams (`num_teams: n`)
- Multi-threaded simulation with n concurrent teams
- Teams dynamically assigned to sections from a global queue
- Detailed TeamActivity logging showing which team worked on which section

## Testing

### Automated Testing with Clean Output
```bash
# Run tests with clean console output
python clean_tests.py
```

The `clean_tests.py` script:
- Runs all Django tests
- Filters out threading-related stack traces from SQLite concurrency issues
- Provides a clean test summary without the noise from thread exceptions
- This is necessary because SQLite has known limitations with concurrent writes that cause threading exceptions during testing

### Manual Test Commands
```bash
# Run all tests (noisy output due to threading)
python manage.py test

# Run specific test module
python manage.py test wall_api.tests.test_views

# Run with verbose output
python manage.py test -v 2
```

## Logging

Team activities are logged to `logs/team_activities.log` with real-time details:
- Team assignment to sections
- Section completion events
- Team seeking new work when idle
- Cross-profile team coordination

## Admin Interface

Access the Django admin at `http://localhost:8000/admin/` to view and manage:
- Wall Profiles
- Wall Sections
- Daily Progress
- Team Activities

## Technical Notes

### Database Considerations
- Uses SQLite by default (has threading limitations)
- For production, use PostgreSQL or MySQL for better concurrency
- Tests are designed to handle SQLite's threading limitations

### Threading Implementation
- Uses Python's threading module for concurrent simulation
- Thread-safe database operations with retry mechanisms
- Global job queue for efficient work distribution
- Database access protected with locks to prevent race conditions

### Code Generation
All tests, documentation and parts of the Django project structure have been AI generated, AI has also been used for formatting.