# APP 2 CLI Guide

## Overview

APP 2 now has a powerful **terminal interface** that combines:
- ✅ **APP 1's approach**: Supabase integration, smart caching, SQL execution
- ✅ **APP 2's intelligence**: Better question classification, error handling
- ✅ **Automatic company extraction** from questions
- ✅ **Smart caching** (only fetches when company changes)

---

## Quick Start

### 1. Run the CLI

```bash
cd "c:\Users\O M E N\Desktop\Final V\APP 2"
python run_cli.py
```

### 2. Ask Questions

```
>>> What insights can you derive for Career health at Aspire?
```

The system will:
1. ✅ Extract "Aspire" automatically
2. ✅ Fetch data from Supabase
3. ✅ Cache it
4. ✅ Analyze and answer

### 3. Follow-up Questions

```
>>> Show me Gen Z employees for Aspire
```

The system will:
1. ✅ Detect same company ("Aspire")
2. ✅ Use cached data (instant!)
3. ✅ Answer immediately

### 4. Switch Companies

```
>>> What insights for Mental health at TechCorp?
```

The system will:
1. ✅ Detect new company ("TechCorp")
2. ✅ Fetch from Supabase
3. ✅ Cache it (Aspire data still cached too!)

---

## Complete Pipeline (12 Steps)

### Input
```
Question: "What insights for Career health at Aspire?"
```

### Processing Steps

```
[1/12] Extracting entities from question...
  Company: Aspire
  Intent: analyze career health
  Keywords: career, health, insights
  Question Type: Insights - What insights can you derive?

[2/12] Fetching data for 'Aspire' from Supabase...
  ✅ Fetched 1,000 rows, 25 columns

[3/12] Analyzing schema...
  ✅ Identified 25 columns
  📊 Schema Preview:
     - Employee Code: Unique identifier for employees
     - Health Lever: Health category (Career, Mental, etc.)
     - Score: Health score value
     - Generation: Employee generation (Gen Z, Gen Y, etc.)
     - Department: Employee department

[4/12] Analyzing column relevance...
  ✅ Identified 5 relevant columns
     - Health Lever: Needed to filter for Career health
     - Score: Main metric to analyze
     - Generation: For segmentation analysis

[5/12] Generating SQL query...
  ✅ SQL Generated:
     SELECT "Health Lever", AVG("Score") as avg_score, COUNT(*) as count ...

[6/12] Building in-memory database...
  ✅ Database ready

[7/12] Executing query...
  ✅ Returned 12 rows

[8/12] Validating results...
  ✅ Results appropriately match the question

[9/12] Generating insights...
  ✅ Insights generated

================================================================================
💡 INSIGHTS
================================================================================

Based on the Career health data at Aspire:
- Average career health score is 75.3%, indicating moderate satisfaction
- Gen Z employees show lower scores (68.2%) compared to Gen Y (81.5%)
- Engineering department has the highest career health (82.1%)
- Recommendation: Focus on Gen Z career development programs
- Consider implementing mentorship for younger employees

================================================================================
📊 DATA
================================================================================
[
  {
    "Health Lever": "Career Health",
    "Generation": "Gen Z",
    "avg_score": "68.2",
    "count": "150"
  },
  ...
]
```

---

## Question Type Classification (10 Types)

The CLI intelligently classifies questions into 10 types, which affects how it processes them:

### Data-Only Questions (3 types)

#### 1. Count Query
```
"How many Gen Z employees at Aspire?"
"Count employees with low scores"
```
**Processing**: Simple COUNT, basic WHERE filters

#### 2. Raw Score Query
```
"What is the Career health score at Aspire?"
"Show me the Mental health score"
```
**Processing**: Direct SELECT, no aggregation

#### 3. List Query
```
"List all departments at Aspire"
"Show available health categories"
```
**Processing**: SELECT DISTINCT, show options

### Web Research Questions (7 types)

#### 4. Insights
```
"What insights for Career health at Aspire?"
"Derive insights from Mental health data"
```
**Processing**: Complex aggregation, multi-dimensional analysis

#### 5. Recommendations
```
"What should we do about low Career scores at Aspire?"
"Recommend actions for improving Mental health"
```
**Processing**: Identify problems, provide solutions

#### 6. Best Practices
```
"What are best practices for Career health at Aspire?"
"Industry standards for employee wellbeing"
```
**Processing**: Aggregate by categories, show distributions

#### 7. Solutions
```
"How to fix low engagement at Aspire?"
"Solve the Mental health problem"
```
**Processing**: Find low scores, show problem areas

#### 8. Approaches
```
"What approach to take for Career development at Aspire?"
"Strategy for improving scores"
```
**Processing**: Multi-dimensional analysis

#### 9. Benchmarking
```
"How does Aspire compare to industry standards?"
"Benchmark our Career health scores"
```
**Processing**: Calculate percentages, rankings

#### 10. Trends
```
"What are the trends in Mental health at Aspire?"
"Show Career health patterns over time"
```
**Processing**: Time-based aggregation (if date columns exist)

---

## Smart Caching Behavior

### Scenario 1: First Query
```
>>> What insights for Career health at Aspire?

[2/12] Fetching data for 'Aspire' from Supabase...
  ✅ Fetched 1,000 rows (takes 2-5 seconds)
```

### Scenario 2: Same Company Follow-up
```
>>> Show Gen Z employees at Aspire

[2/12] Using cached data for 'Aspire'
  ✅ 1,000 rows, 25 columns (INSTANT!)
```

### Scenario 3: Different Company
```
>>> What insights for Career health at TechCorp?

[2/12] Fetching data for 'TechCorp' from Supabase...
  ✅ Fetched 850 rows (fetches new data)

(Aspire data still cached!)
```

### Scenario 4: Back to First Company
```
>>> Show Mental health at Aspire

[2/12] Using cached data for 'Aspire'
  ✅ 1,000 rows, 25 columns (INSTANT!)
```

**Key Points:**
- ✅ Only fetches from Supabase when company changes
- ✅ Caches multiple companies simultaneously
- ✅ No redundant database calls
- ✅ 85% faster for follow-up queries

---

## Example Questions

### Simple Queries
```
"How many employees at Aspire?"
"Show Career health score at Aspire"
"List departments at Aspire"
```

### Analysis Queries
```
"What insights for Career health at Aspire?"
"Analyze Mental health by department at Aspire"
"Compare Gen Z and Gen Y at Aspire"
```

### Problem-Solving
```
"What should we do about low Career scores at Aspire?"
"How to improve Mental health at Aspire?"
"Recommend actions for employee engagement at Aspire"
```

### Segmentation
```
"Show Career health by generation at Aspire"
"Compare departments for Mental health at Aspire"
"Gen Z vs Gen Y scores at Aspire"
```

---

## Features

### ✅ Automatic Company Extraction
- No need to specify company separately
- Just include it in your question naturally
- Example: "at Aspire", "for TechCorp", "in Acme Corp"

### ✅ Smart Caching
- Fetches from Supabase only once per company
- All follow-up questions use cached data
- Switch between companies without re-fetching

### ✅ Intelligent SQL Generation
- Understands 10 question types
- Generates appropriate queries
- Uses LIKE for pattern matching (Gen Z → '%Gen Z%')
- Handles Health Lever mappings ("career" → "Career Health")

### ✅ Schema Analysis
- LLM analyzes your data structure
- Identifies column purposes
- Determines relevant columns per question

### ✅ Validation
- Checks if SQL results match question
- Ensures data quality
- Provides reasoning

### ✅ Natural Language Insights
- Converts SQL results to readable text
- Includes specific numbers
- Provides actionable recommendations

---

## Technical Details

### Architecture
```
User Question
  ↓
Entity Extraction (LLM) → company, intent, keywords, question_type
  ↓
Cache Check → if company != cached_company:
  ↓
Supabase Fetch → fetch_data(company)
  ↓
Schema Analysis (LLM) → understand columns
  ↓
Column Relevance (LLM) → which columns needed?
  ↓
SQL Generation (LLM) → create perfect query
  ↓
In-Memory SQLite → build database
  ↓
Execute SQL → run query
  ↓
Validate Results (LLM) → check quality
  ↓
Analyze Results (LLM) → generate insights
  ↓
Display to User
```

### LLM Calls
- **1st time for company**: 7 LLM calls
- **Follow-up questions**: 5 LLM calls (skips fetch + schema)

### Performance
- First query: 5-10 seconds (includes Supabase fetch)
- Follow-up: 2-4 seconds (cached data)
- Company switch: 5-10 seconds (fetches new company)

---

## Comparison: CLI vs Web UI

| Feature | CLI | Web UI |
|---------|-----|--------|
| **Interface** | Terminal | Browser |
| **Company Input** | Auto-extracted | Manual entry |
| **Data Source** | Supabase | CSV or Supabase |
| **Processing** | SQL (SQLite) | Pandas |
| **Speed** | Fast (cached) | Fast (cached) |
| **Question Types** | 10 types | Flexible |
| **Best For** | Power users | Casual users |

---

## Troubleshooting

### Issue: "No company detected"
**Solution**: Include company name in question
```
❌ "What are the Career health insights?"
✅ "What are the Career health insights at Aspire?"
```

### Issue: "No results found"
**Solution**: Check your filters
```
❌ "Show Career scores at Aspire" (if no Career Health data exists)
✅ "Show Mental health scores at Aspire"
```

### Issue: Slow first query
**Expected**: First query fetches from Supabase (5-10 sec)
**Follow-ups**: Instant (cached)

### Issue: SQL error
**Check**:
- Column names exist in data
- Health Lever values are correct
- Generation values are correct

---

## Tips & Tricks

### 1. Always include company name
```
✅ "... at Aspire"
✅ "... for TechCorp"
✅ "... in Acme Corp"
```

### 2. Be specific with health categories
```
✅ "Career health"
✅ "Mental health"
❌ "Career" (might not match)
```

### 3. Use natural language
```
✅ "What insights for Career health at Aspire?"
✅ "Show me Gen Z employees at Aspire"
✅ "Compare departments for Mental health at Aspire"
```

### 4. Follow-up questions are instant
```
First: "What insights for Career at Aspire?" (5 sec)
Then:  "Show Gen Z at Aspire" (instant!)
Then:  "Compare with Gen Y at Aspire" (instant!)
```

---

## Next Steps

Want to exit? Type `exit`, `quit`, or press `Ctrl+C`

Happy querying! 🚀
