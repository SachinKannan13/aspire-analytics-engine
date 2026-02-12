# Supabase Integration Guide

## Overview

APP 2 now supports **dual data sources**:
1. **CSV Upload** - Upload files via browser
2. **Supabase Connection** - Fetch data from PostgreSQL database

This guide covers the Supabase integration with intelligent company-based caching.

---

## Features

### Smart Company-Based Caching ✅
- **Only fetches data when company name changes**
- Caches data in memory for fast repeated queries
- No redundant database calls
- Automatic cache management

### Unified Processing Pipeline ✅
- Supabase data flows through APP 2's complete pipeline
- Automatic data cleaning and type conversion
- Error recovery works with Supabase data
- Web research integration
- Conversation context tracking
- Semantic caching

### Clean Architecture ✅
- Data source abstraction layer
- Easy to extend (Google Sheets, BigQuery, etc.)
- Separation of concerns
- Type-safe implementation

---

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

This installs `supabase==2.3.4` along with other dependencies.

### 2. Configure Environment

Add to your `.env` file:

```bash
# Enable Supabase
ENABLE_SUPABASE=true

# Supabase Credentials
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_SERVICE_KEY=your_service_role_key

# Optional: Export data to CSV
EXPORT_SUPABASE_DATA=true
SUPABASE_EXPORT_DIR=data_exports
```

**Where to find credentials:**
1. Go to your Supabase project dashboard
2. Click "Settings" → "API"
3. Copy:
   - **URL**: Project URL
   - **Service Role Key**: `service_role` secret (⚠️ Keep this secure!)

### 3. Prepare Your Database

**Table Naming Convention:**
- Tables must be named after company names (lowercased, underscores)
- Example: `aspire`, `techcorp`, `acme_corporation`

**Schema Requirements:**
- No specific schema required
- APP 2 automatically detects columns and types
- Works with any employee survey structure

**Example Table:**
```sql
CREATE TABLE aspire (
    "Employee Code" TEXT,
    "Health Lever" TEXT,
    "Score" TEXT,
    "Generation" TEXT,
    "Department" TEXT,
    ...
);
```

---

## Usage

### Web UI

1. **Start the server:**
   ```bash
   uvicorn src.api.main:app --reload
   ```

2. **Open browser:**
   ```
   http://localhost:8000
   ```

3. **Select "Supabase" tab**

4. **Enter company name:**
   - Type the company name (e.g., "Aspire")
   - Click "Connect to Supabase"

5. **Query your data:**
   - Click "Go to Query Interface"
   - Ask natural language questions

### REST API

**Connect to Supabase:**
```bash
curl -X POST "http://localhost:8000/api/connect/supabase" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your_api_key" \
  -d '{
    "session_id": "your_session_id",
    "company_name": "Aspire"
  }'
```

**Response:**
```json
{
  "status": "connected",
  "message": "Successfully connected to Supabase and loaded data for Aspire",
  "company": "Aspire",
  "session_id": "your_session_id",
  "dataset": {
    "name": "Aspire_survey_data",
    "rows": 1000,
    "columns": 25,
    "identifier_columns": ["Employee Code"],
    "sample_columns": ["Employee Code", "Health Lever", "Score", ...]
  },
  "source": "supabase",
  "ready_for_queries": true
}
```

**Query the data:**
```bash
curl -X POST "http://localhost:8000/api/query" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your_api_key" \
  -d '{
    "session_id": "your_session_id",
    "question": "What insights can you derive for Career health?",
    "response_format": "json"
  }'
```

---

## How Smart Caching Works

### First Connection (New Company)
```
User: Connect to "Aspire"
  ↓
System: Cache miss → Fetch from Supabase
  ↓
✅ Data fetched (1000 rows)
✅ Cached in memory
✅ Ready for queries
```

### Same Company (Subsequent Queries)
```
User: Query "Show Gen Z data"
  ↓
System: Cache hit → Use cached data
  ↓
✅ No Supabase call
✅ Instant response
✅ Same fast processing
```

### Different Company
```
User: Connect to "TechCorp"
  ↓
System: Different company → Fetch from Supabase
  ↓
✅ New data fetched
✅ Cached alongside "Aspire" data
✅ Can switch between companies
```

---

## Architecture

### File Structure

```
APP 2/
├── src/
│   ├── datasets/
│   │   ├── data_source.py           # Abstract base class
│   │   ├── supabase_loader.py       # Supabase implementation
│   │   ├── data_source_manager.py   # Unified manager
│   │   └── multi_dataset_manager.py # Existing pipeline
│   ├── api/
│   │   └── routes/
│   │       ├── api_routes.py        # Supabase endpoint added
│   │       └── web_routes_enhanced.py # Dual UI
│   └── config/
│       └── settings.py              # Supabase config added
```

### Data Flow

```
User Request
  ↓
Data Source Manager
  ↓
Supabase Loader (with caching)
  ↓
Supabase Database
  ↓
DataFrame
  ↓
Multi-Dataset Manager (cleaning, schema extraction)
  ↓
Query Planner (pandas operations)
  ↓
Error Recovery Agent (auto-fix)
  ↓
Response Formatter
  ↓
User Response
```

---

## API Reference

### POST /api/connect/supabase

Connect to Supabase and load company data.

**Request:**
```json
{
  "session_id": "string",
  "company_name": "string"
}
```

**Response:**
```json
{
  "status": "connected",
  "message": "string",
  "company": "string",
  "session_id": "string",
  "dataset": {
    "name": "string",
    "rows": 0,
    "columns": 0,
    "identifier_columns": ["string"],
    "sample_columns": ["string"]
  },
  "source": "supabase",
  "ready_for_queries": true
}
```

**Errors:**
- `400` - Invalid company name or table not found
- `500` - Supabase connection failed
- `503` - Supabase not enabled in config

### POST /api/supabase/clear-cache

Clear Supabase data cache.

**Query Parameters:**
- `company_name` (optional) - Clear specific company, or all if omitted

**Response:**
```json
{
  "status": "success",
  "message": "Cache cleared for {company}",
  "company": "string"
}
```

---

## Differences from APP 1

| Feature | APP 1 | APP 2 |
|---------|-------|-------|
| **Caching** | ❌ None | ✅ Company-based |
| **Data Processing** | SQL (SQLite) | Pandas (in-memory) |
| **Error Recovery** | ❌ None | ✅ Autonomous |
| **Web Research** | ❌ None | ✅ Integrated |
| **Conversation Context** | ❌ None | ✅ Full support |
| **Architecture** | Flat (messy) | Modular (clean) |
| **LLM Calls** | 7 per question | 2-3 per question |
| **Cache Strategy** | None | Smart company-based |

---

## Best Practices

### 1. Security
- ⚠️ **Never** commit `.env` with real credentials
- Use `service_role` key only on server-side
- Add `.env` to `.gitignore`

### 2. Table Naming
- Use lowercase company names
- Replace spaces with underscores
- Example: "Acme Corp" → `acme_corp`

### 3. Data Export
- Enable `EXPORT_SUPABASE_DATA=true` for debugging
- Check `data_exports/` folder for fetched data
- `latest.csv` is always the most recent

### 4. Performance
- First connection may be slow (fetches all data)
- Subsequent queries are instant (cached)
- Clear cache if data changes in Supabase

### 5. Error Handling
- If connection fails, check Supabase credentials
- Verify table exists in Supabase
- Check network connectivity

---

## Troubleshooting

### Problem: "Supabase integration is not enabled"
**Solution:** Set `ENABLE_SUPABASE=true` in `.env`

### Problem: "Company 'XYZ' not found"
**Solution:**
- Check table name matches company name
- Verify table exists in Supabase
- Check spelling (case-insensitive)

### Problem: "Failed to fetch data"
**Solution:**
- Verify `SUPABASE_URL` is correct
- Check `SUPABASE_SERVICE_KEY` is valid
- Ensure network connection to Supabase

### Problem: Data seems outdated
**Solution:** Clear cache:
```bash
curl -X POST "http://localhost:8000/api/supabase/clear-cache" \
  -H "X-API-Key: your_api_key"
```

---

## Example Usage

### Scenario: Analyze Aspire's Survey Data

1. **Connect to Supabase:**
   ```
   Open http://localhost:8000
   Click "Supabase" tab
   Enter "Aspire"
   Click "Connect"
   ```

2. **Query the data:**
   ```
   "What insights for Career health at Aspire?"
   ```

3. **Follow-up questions:**
   ```
   "Show me Gen Z employees"
   "Compare with Mental health"
   "What are the top concerns?"
   ```

4. **Switch company:**
   ```
   Back to Home
   Enter "TechCorp"
   Connect
   (New data fetched, Aspire data still cached)
   ```

---

## Migration from APP 1

If you're migrating from APP 1:

### What Changed
- ✅ Supabase client is cleaner and simpler
- ✅ Smart caching added (APP 1 had none)
- ✅ No more SQL generation (uses pandas)
- ✅ All APP 2 features work with Supabase

### What to Update
1. Update `.env` with new variables
2. Install new dependencies
3. Use new API endpoints
4. Update any custom integrations

### What Stays the Same
- Supabase credentials (URL + Service Key)
- Table structure (no changes needed)
- Company-based access pattern

---

## Future Enhancements

Possible future additions:
- [ ] Google Sheets integration
- [ ] BigQuery connector
- [ ] Real-time data sync
- [ ] Row-level security
- [ ] Multi-company sessions
- [ ] Data versioning

---

## Support

For issues or questions:
1. Check troubleshooting section
2. Review API documentation
3. Check logs for errors
4. Verify configuration

---

**Congratulations! Your APP 2 now has clean, intelligent Supabase integration! 🎉**
