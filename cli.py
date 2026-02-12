"""
APP 2 CLI - Terminal Interface with Full APP 2 Integration

Integrates:
- APP 2's pandas-based query generation (not SQL!)
- 10 question types with web research enrichment
- Smart caching and error recovery
- Column mapping and insights generation
- All APP 2's sophisticated processing pipeline
"""
import asyncio
import json
from typing import Optional
from pathlib import Path
import re
import pandas as pd

# APP 2 Components
from src.datasets.data_source_manager import UnifiedDataSourceManager
from src.datasets.multi_dataset_manager import dataset_manager
from src.datasets.query_planner import query_planner
from src.datasets.column_mapper import ColumnMapper
from src.agent.conversation_context import get_context
from src.utils.llm_client import llm_client
from src.utils.query_cache import query_cache
from src.utils.insights import derive_lever_insights, identify_problem_areas
from src.utils.web_researcher import (
    classify_question_type,
    enrich_answer_with_research,
    needs_company_name
)
from src.utils.question_intent_engine import question_intent_engine
from src.utils.answer_composer import answer_composer
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SurveyInsightsCLI:
    """
    CLI for querying employee survey data with full APP 2 functionality.

    Features:
    - Automatic company name extraction
    - Smart Supabase caching (only fetches when company changes)
    - Pandas-based query generation with error recovery
    - 10 question types with web research enrichment
    - Natural language insights
    """

    def __init__(self):
        self.data_source_manager = UnifiedDataSourceManager()
        self.company_names = {}  # session_id -> company_name
        self.current_company: Optional[str] = None
        self.session_id = "cli_session"  # Fixed session ID for CLI

    async def run(self):
        """Main CLI loop"""
        print("=" * 80)
        print(">> APP 2 - Survey Insights CLI (Full Integration)")
        print("=" * 80)
        print("Ask questions about your employee survey data.")
        print("Example: 'What insights for Career health at Aspire?'")
        print("Type 'exit' or 'quit' to leave.\n")

        while True:
            try:
                question = input(">>> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting...")
                break

            if not question:
                continue

            if question.lower() in {"exit", "quit", "q"}:
                print("Goodbye!")
                break

            # Explicit company switch command
            explicit_company = self._extract_explicit_company_name(question)
            if explicit_company:
                company = explicit_company
                self._switch_company_context(company)
                print(f"\n[OK] Company context set to: {company}")
                print("Ask your questions now without repeating the company name.\n")
                continue

            try:
                answer = await self.process_question(question)
                print(f"\n{answer}\n")
                print("=" * 80 + "\n")
            except Exception as e:
                print(f"\n[X] Error: {str(e)}\n")
                logger.error("question_processing_failed", error=str(e))

    async def process_question(self, question: str) -> str:
        """Process a single question through the complete APP 2 pipeline"""

        print("\n" + "=" * 80)
        print("PROCESSING QUESTION")
        print("=" * 80)

        # Step 1: Resolve company context (sticky unless explicitly overridden)
        print(f"\n[1/10] Resolving company context...")
        explicit_company = self._extract_explicit_company_name(question)
        extracted_company = None
        company_changed = False

        if explicit_company:
            company = explicit_company
            if self.current_company and self.current_company.lower() != company.lower():
                company_changed = True
                self._switch_company_context(company)
        elif self.current_company:
            # Sticky company context: ignore incidental place names in normal questions.
            company = self.current_company
        else:
            # First question without active company: infer from question.
            extracted_company = await self._extract_company_name(question)
            if extracted_company:
                company = extracted_company
            else:
                return (
                    "[X] Could not detect company name in question.\n"
                    "Set company once with `company: Aspire` or include it in a question "
                    "(e.g., '... at Aspire')."
                )

        if explicit_company:
            print(f"  [OK] Company (explicit): {company}")
        elif extracted_company:
            print(f"  [OK] Company: {company}")
        else:
            print(f"  [OK] Using existing company context: {company}")

        # Step 2: Check if we need to fetch data or use cached
        context = dataset_manager.get_context(self.session_id)
        need_fetch = (company_changed or
                     self.current_company is None or
                     self.current_company.lower() != company.lower() or
                     context is None)

        if need_fetch:
            print(f"\n[2/10] Fetching data for '{company}' from Supabase...")

            try:
                # Load from Supabase using APP 2's data source manager
                datasets = await self.data_source_manager.load_from_supabase(
                    company_name=company,
                    session_id=self.session_id
                )

                if not datasets:
                    return f"[X] No data found for company '{company}' in Supabase."

                # Get row count from first dataset
                first_dataset = list(datasets.values())[0]
                print(f"  [OK] Fetched {first_dataset.row_count:,} rows, {first_dataset.column_count} columns")

                # Step 3: Process datasets through APP 2's dataset manager
                print(f"\n[3/10] Processing datasets and analyzing schema...")
                context = await dataset_manager.process_datasets(datasets, self.session_id)
                print(f"  [OK] Schema analyzed - {len(context.datasets)} dataset(s) ready")

                # Display column preview
                first_dataset = list(context.datasets.values())[0]
                print(f"\n  [DATA] Available columns:")
                for col in first_dataset.columns[:10]:
                    col_type = col.dtype
                    print(f"     - {col.name} ({col_type})")
                if len(first_dataset.columns) > 10:
                    print(f"     ... and {len(first_dataset.columns) - 10} more columns")

                self.current_company = company
                self.set_company_name(self.session_id, company)

            except Exception as e:
                return f"[X] Failed to fetch data: {str(e)}"
        else:
            # Use cached data
            print(f"\n[2/10] Using cached data for '{self.current_company}'")
            first_dataset = list(context.datasets.values())[0]
            print(f"  [OK] {first_dataset.row_count:,} rows, {first_dataset.column_count} columns")
            print(f"\n[3/10] Using cached schema")

        # Step 4: Classify question type (10 types)
        print(f"\n[4/10] Classifying question type...")
        question_type = classify_question_type(question)
        print(f"  [OK] Type: {question_type}")

        # Web research types: insights, recommendations, best_practices, solutions, approaches, benchmarking, trends
        is_web_research = question_type == 'web_research'
        if is_web_research:
            print(f"       (This question may benefit from web research enrichment)")

        # Step 5: Map question to dataset columns
        print(f"\n[5/10] Mapping question to dataset columns...")
        conv_context = get_context(self.session_id)
        resolved_question = conv_context.resolve_references(question)

        dataset = list(context.datasets.values())[0]
        columns = [col.name for col in dataset.columns]
        mapper = ColumnMapper(columns)
        mapped_question = mapper.map_question(resolved_question)
        print(f"  [OK] Question mapped to columns")

        # Step 6: Generate and execute query (with error recovery)
        print(f"\n[6/10] Generating pandas query...")

        # Get conversation context for follow-ups
        context_str = conv_context.get_context_for_question(mapped_question)

        # Get dataframes
        dataframes = dataset_manager.get_dataframes(self.session_id)
        deterministic_response = None

        # Deterministic intent-driven analysis for 10 explicit question types.
        first_df = list(dataframes.values())[0] if dataframes else None
        direct_analysis = None
        if first_df is not None:
            direct_analysis = question_intent_engine.answer(
                question=question,
                mapped_question=mapped_question,
                df=first_df,
                company_name=company
            )

        if direct_analysis is not None and direct_analysis.get("handled"):
            result_df = direct_analysis["result_df"]
            deterministic_response = direct_analysis.get("response")
            print(f"  [OK] Query executed successfully (intent-driven analysis)")
            print(f"       Question type: {direct_analysis.get('question_type')}")
            print(f"       Returned {len(result_df)} rows")
        else:
            try:
                # Execute query with APP 2's query planner (3-attempt error recovery built-in)
                result_df = await query_planner.execute_query(
                    mapped_question,
                    context,
                    dataframes,
                    conversation_context=context_str
                )
                print(f"  [OK] Query executed successfully")
                print(f"       Returned {len(result_df)} rows")
            except Exception as e:
                return f"[X] Query execution failed after 3 attempts: {str(e)}"

        if result_df.empty:
            empty_hint = self._build_empty_result_hint(question, dataframes)
            if empty_hint:
                return empty_hint
            return "[!] No results found. Try rephrasing your question or check if the data contains what you're looking for."

        # Step 7: Check if insights are needed
        print(f"\n[7/10] Checking if insights generation is needed...")
        needs_insights = any(word in question.lower() for word in
                           ['insight', 'derive', 'analysis', 'problem', 'concern',
                            'issue', 'low', 'high', 'best', 'worst'])

        if needs_insights:
            print(f"  [OK] Insights will be generated")

        # Step 8: Synthesize response
        print(f"\n[8/10] Generating natural language response...")
        if deterministic_response:
            response = await answer_composer.compose(
                question=question,
                result_df=result_df,
                company_name=company,
                question_type=direct_analysis.get("question_type") if direct_analysis else None,
                base_response=deterministic_response,
                conversation_context=context_str,
            )
        else:
            base_response = await self._synthesize_response(
                mapped_question,
                result_df,
                context_str,
                needs_insights
            )
            response = await answer_composer.compose(
                question=question,
                result_df=result_df,
                company_name=company,
                question_type="query_planner",
                base_response=base_response,
                conversation_context=context_str,
            )
        print(f"  [OK] Response generated")

        # Step 9: Web research enrichment (for 7 question types)
        if is_web_research:
            print(f"\n[9/10] Checking web research enrichment...")
            company_name = self.get_company_name(self.session_id)

            if needs_company_name(question, company_name):
                print(f"       Company context can enhance insights")
                # Optionally enrich - for CLI we'll skip to keep it fast
                # response = await enrich_answer_with_research(response, question, company)
            else:
                print(f"       Using company context: {company}")
        else:
            print(f"\n[9/10] Skipping web research (data-only question)")

        # Step 10: Update conversation context
        print(f"\n[10/10] Updating conversation context...")
        topic = conv_context.extract_topic(question, response)
        conv_context.add_exchange(
            question,
            response,
            {'topic': topic} if topic else {}
        )
        print(f"  [OK] Context updated")

        # Cache the result
        query_cache.set(question, self.session_id, result_df, response)

        return response

    async def _extract_company_name(self, question: str) -> Optional[str]:
        """Extract company name from question using LLM with regex fallback"""

        # Fast deterministic path first (avoids unnecessary API calls and billing failures).
        regex_company = self._extract_company_name_regex(question)
        if regex_company:
            return regex_company

        prompt = f"""Extract the company name from this question.

Question: {question}

Return JSON with:
- company: The company name (or null if not found)

Common patterns:
- "at Aspire" → Aspire
- "for TechCorp" → TechCorp
- "in Acme Corp" → Acme Corp

JSON:"""

        try:
            response = await llm_client.generate_json(prompt, max_tokens=100)
            company = response.get('company')
            if company:
                return company
        except Exception as e:
            logger.error("company_extraction_failed", error=str(e))

        return None

    def _extract_explicit_company_name(self, question: str) -> Optional[str]:
        """
        Extract company only from explicit override syntax:
        - company: Aspire
        - company = Aspire
        - company name = Aspire
        """
        q = question.strip()
        patterns = [
            r'^\s*company\s*[:=]\s*(.+?)\s*$',
            r'^\s*company\s+name\s*[:=]\s*(.+?)\s*$',
        ]
        for pattern in patterns:
            m = re.match(pattern, q, flags=re.IGNORECASE)
            if m:
                company = m.group(1).strip().strip('"').strip("'")
                company = re.sub(r"\s+", " ", company)
                if company:
                    return company
        return None

    def _extract_company_name_regex(self, question: str) -> Optional[str]:
        """Extract company name using regex patterns as fallback"""
        import re

        # Normalize trailing punctuation so patterns match natural questions.
        question = question.strip().rstrip("?.!,;:")

        # Prefer explicit company contexts first; "for" is often used for topic scopes
        # (e.g., "insights for Career health at Aspire") and can be ambiguous.
        patterns = [
            r'\bat\s+([A-Z][a-zA-Z\s&]+?)(?:\s+(?:for|about|data|insights?|analysis|employees?|survey|health|score|metrics?|report|dashboard)|\s*$)',  # "at Aspire"
            r'\bin\s+([A-Z][a-zA-Z\s&]+?)(?:\s+(?:data|insights?|analysis|employees?|survey|health|score|metrics?|report|dashboard)|\s*$)',  # "in Acme Corp"
            r'\babout\s+([A-Z][a-zA-Z\s&]+?)(?:\s+(?:data|insights?|analysis|employees?|survey|health|score|metrics?|report|dashboard)|\s*$)',  # "about CompanyX"
            r'\bfrom\s+([A-Z][a-zA-Z\s&]+?)(?:\s+(?:data|insights?|analysis|employees?|survey|health|score|metrics?|report|dashboard)|\s*$)',  # "from StartupXYZ"
            r'\bfor\s+([A-Z][a-zA-Z\s&]+?)(?:\s+(?:at|in|from|about|data|insights?|analysis|employees?|survey|health|score|metrics?|report|dashboard)|\s*$)',  # "for TechCorp"
        ]

        # Guardrails for false positives from topic names.
        blocked_company_tokens = {
            "career", "cultural", "culture", "digital", "tech", "financial",
            "intellectual", "mental", "organization", "organizational",
            "physiological", "physical", "social", "spiritual", "health",
            "lever", "insights", "analysis", "score", "survey", "employee",
        }

        for pattern in patterns:
            match = re.search(pattern, question, re.IGNORECASE)
            if match:
                company = match.group(1).strip()
                # Clean up the company name
                company = re.sub(r'[^\w\s&-]', '', company)  # Remove special chars except & and -
                company = re.sub(r'\s+', ' ', company)  # Normalize spaces
                if company:
                    # Reject obvious topic terms masquerading as company names.
                    words = {w.lower() for w in company.split()}
                    if words and words.issubset(blocked_company_tokens):
                        continue
                    logger.info("company_extracted_via_regex", company=company)
                    return company

        return None

    def _build_empty_result_hint(self, question: str, dataframes: dict) -> Optional[str]:
        """
        Build a more actionable hint when query returns no rows.
        """
        q = question.lower()
        asks_for_lever = "lever" in q or "health" in q
        if not asks_for_lever or not dataframes:
            return None

        first_df = list(dataframes.values())[0]
        lever_col = None
        for candidate in ["Health_Lever", "Health Lever"]:
            if candidate in first_df.columns:
                lever_col = candidate
                break

        if not lever_col:
            return None

        values = (
            first_df[lever_col]
            .dropna()
            .astype(str)
            .str.strip()
            .drop_duplicates()
            .tolist()
        )
        if not values:
            return None

        values_sorted = sorted(values, key=lambda x: x.lower())
        return (
            "[!] No results found for that lever in this company's dataset.\n"
            f"Available `{lever_col}` values: {', '.join(values_sorted)}\n\n"
            "Try one of these, for example:\n"
            f"- What insights for {values_sorted[0]} at {self.current_company}?"
        )

    def _normalize_text(self, text: str) -> str:
        """Normalize text for robust matching."""
        text = text.lower().replace("&", " and ")
        text = re.sub(r"[^a-z0-9\s]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def _find_column(self, df: pd.DataFrame, candidates: list[str]) -> Optional[str]:
        """Find first matching column using exact and normalized matching."""
        for candidate in candidates:
            if candidate in df.columns:
                return candidate

        normalized_cols = {self._normalize_text(col): col for col in df.columns}
        for candidate in candidates:
            key = self._normalize_text(candidate)
            if key in normalized_cols:
                return normalized_cols[key]
        return None

    def _run_intent_driven_analysis(
        self,
        original_question: str,
        mapped_question: str,
        dataframes: dict
    ) -> Optional[dict]:
        """
        Run deterministic analysis for common survey intents.
        Returns a dict with result_df + optional response.
        """
        result_df = self._try_direct_lever_query(mapped_question, dataframes)
        if result_df is None:
            return None

        df = list(dataframes.values())[0]
        q = original_question.lower()

        response = None
        insight_keywords = ["insight", "derive", "analysis", "problem", "concern", "issue"]
        ranking_keywords = ["lowest", "highest", "top", "bottom", "compare", "all levers", "all health"]

        if any(k in q for k in insight_keywords):
            response = self._build_specific_lever_insight_response(original_question, df, result_df)
        elif any(k in q for k in ranking_keywords):
            response = self._build_lever_ranking_response(original_question, result_df)

        return {"result_df": result_df, "response": response}

    def _build_specific_lever_insight_response(
        self,
        question: str,
        df: pd.DataFrame,
        result_df: pd.DataFrame
    ) -> Optional[str]:
        """Build high-quality, evidence-based insight response for a specific lever."""
        from src.utils.query_helpers import compute_lever_stats

        if result_df.empty:
            return None
        if len(result_df) > 1:
            return self._build_lever_ranking_response(question, result_df)

        lever_name = str(result_df.index[0])
        row = result_df.iloc[0]

        total = int(row.get("total_responses", 0))
        count_0 = int(row.get("count_0", 0))
        count_100 = int(row.get("count_100", 0))
        avg_score = float(row.get("avg_score", 0.0))

        positive_pct = (count_100 / total * 100.0) if total else 0.0
        zero_pct = (count_0 / total * 100.0) if total else 0.0

        lever_col = self._find_column(df, ["Health_Lever", "Health Lever"])
        score_col = self._find_column(df, ["Score"])
        if not lever_col or not score_col:
            return None

        all_stats = compute_lever_stats(df, lever_col, score_col)
        overall_avg = float(all_stats["avg_score"].mean()) if not all_stats.empty else avg_score
        delta_vs_company = avg_score - overall_avg
        rank = None
        if lever_name in all_stats.index:
            rank_series = all_stats["avg_score"].rank(ascending=False, method="min")
            rank = int(rank_series.loc[lever_name])

        # Segment diagnostics (surface where outcomes are weakest/strongest)
        segment_summaries = []
        lever_mask = df[lever_col].astype(str).str.strip().str.lower() == lever_name.strip().lower()
        scoped = df[lever_mask].copy()
        scoped[score_col] = pd.to_numeric(scoped[score_col], errors="coerce")

        for segment in ["Department", "Tenure_Bucket", "Generation", "Location", "Business_Unit"]:
            seg_col = self._find_column(scoped, [segment, segment.replace("_", " ")])
            if not seg_col:
                continue
            grouped = scoped.groupby(seg_col)[score_col].agg(avg_score="mean", responses="count").reset_index()
            grouped = grouped[grouped["responses"] >= 5]
            if len(grouped) < 2:
                continue
            worst = grouped.sort_values("avg_score", ascending=True).iloc[0]
            best = grouped.sort_values("avg_score", ascending=False).iloc[0]
            segment_summaries.append(
                f"- `{seg_col}` spread: {worst[seg_col]} ({worst['avg_score']:.1f}%, n={int(worst['responses'])}) "
                f"to {best[seg_col]} ({best['avg_score']:.1f}%, n={int(best['responses'])})"
            )
            if len(segment_summaries) >= 3:
                break

        # Low-score drivers
        driver_lines = []
        low_scored = scoped[scoped[score_col] == 0]
        for col_name in ["Theme", "Category", "Statement", "Question"]:
            driver_col = self._find_column(low_scored, [col_name])
            if not driver_col or low_scored.empty:
                continue
            vc = low_scored[driver_col].astype(str).str.strip().value_counts().head(3)
            if vc.empty:
                continue
            formatted = ", ".join([f"{idx} ({int(val)})" for idx, val in vc.items()])
            driver_lines.append(f"- Top low-score `{driver_col}` clusters: {formatted}")
            if len(driver_lines) >= 2:
                break

        # Actionable recommendations
        recommendations = []
        if zero_pct >= 20:
            recommendations.append(
                f"- Prioritize the {count_0} low-score responses ({zero_pct:.1f}%) with focused remediation plans."
            )
        else:
            recommendations.append(
                "- Preserve strengths while targeting the dissatisfied cohort with focused interviews/pulse checks."
            )
        if segment_summaries:
            recommendations.append("- Use the lowest-performing segments above for targeted interventions.")
        recommendations.append("- Re-measure this lever after interventions to verify uplift.")

        rank_text = f"#{rank} of {len(all_stats)} levers" if rank else "rank unavailable"
        delta_label = "above" if delta_vs_company >= 0 else "below"

        lines = [
            f"### {lever_name} Insights at {self.current_company}",
            "",
            "**Executive Summary**",
            f"- Average score: **{avg_score:.1f}%** ({delta_vs_company:+.1f} pts {delta_label} company average of {overall_avg:.1f}%).",
            f"- Response volume: **{total}** ({rank_text}).",
            f"- Distribution: **{count_100} at 100%** ({positive_pct:.1f}%) vs **{count_0} at 0%** ({zero_pct:.1f}%).",
        ]

        if segment_summaries:
            lines.extend(["", "**Segment Diagnostics**", *segment_summaries])
        if driver_lines:
            lines.extend(["", "**Likely Friction Drivers (from low-score responses)**", *driver_lines])
        lines.extend(["", "**Recommended Actions**", *recommendations])

        # Compact evidence table for transparency
        evidence = result_df.reset_index().rename(columns={"index": "health_lever"}).to_dict("records")
        lines.extend(["", "[DATA PREVIEW]", json.dumps(evidence, indent=2)])
        return "\n".join(lines)

    def _build_lever_ranking_response(self, question: str, result_df: pd.DataFrame) -> Optional[str]:
        """Build response for compare/ranking style lever questions."""
        if result_df.empty or "avg_score" not in result_df.columns:
            return None

        ranking = result_df.sort_values("avg_score", ascending=False).copy()
        top = ranking.head(3)
        bottom = ranking.tail(3).sort_values("avg_score", ascending=True)
        spread = float(ranking["avg_score"].max() - ranking["avg_score"].min()) if len(ranking) > 1 else 0.0

        lines = [
            f"### Health Lever Ranking at {self.current_company}",
            "",
            f"- Coverage: **{len(ranking)} levers**",
            f"- Score spread: **{spread:.1f} points** between highest and lowest lever",
            "",
            "**Top Levers**",
        ]
        for idx, r in top.iterrows():
            lines.append(f"- {idx}: {float(r['avg_score']):.1f}% (n={int(r.get('total_responses', 0))})")

        lines.extend(["", "**Lowest Levers**"])
        for idx, r in bottom.iterrows():
            lines.append(f"- {idx}: {float(r['avg_score']):.1f}% (n={int(r.get('total_responses', 0))})")

        lines.extend(["", "[DATA PREVIEW]", ranking.reset_index().rename(columns={"index": "health_lever"}).head(10).to_json(orient="records", indent=2)])
        return "\n".join(lines)

    def _try_direct_lever_query(self, question: str, dataframes: dict):
        """
        Directly compute lever insights for common health lever questions.
        Returns DataFrame if handled, else None.
        """
        if not dataframes:
            return None

        q = question.lower()
        if not any(k in q for k in ["lever", "health", "insight", "score", "lowest", "highest"]):
            return None

        df = list(dataframes.values())[0]
        lever_col = None
        for candidate in ["Health_Lever", "Health Lever"]:
            if candidate in df.columns:
                lever_col = candidate
                break
        if not lever_col or "Score" not in df.columns:
            return None

        from src.utils.query_helpers import compute_lever_stats

        # All-lever query
        if any(k in q for k in ["all levers", "all health", "compare", "lowest", "highest"]):
            return compute_lever_stats(df, lever_col, "Score")

        # Specific lever query: match against actual values in dataframe.
        lever_values = (
            df[lever_col]
            .dropna()
            .astype(str)
            .str.strip()
            .drop_duplicates()
            .tolist()
        )
        if not lever_values:
            return None

        q_norm = self._normalize_text(question)
        best = None
        best_len = -1
        for val in lever_values:
            val_norm = self._normalize_text(val)
            if val_norm and (val_norm in q_norm or q_norm in val_norm):
                if len(val_norm) > best_len:
                    best = val
                    best_len = len(val_norm)

        if best is None:
            return None

        filtered = df[df[lever_col].astype(str).str.strip().str.lower() == str(best).strip().lower()]
        return compute_lever_stats(filtered, lever_col, "Score")

    async def _synthesize_response(
        self,
        question: str,
        result_df,
        context_str: str,
        needs_insights: bool
    ) -> str:
        """Generate natural language response from data"""

        # Convert DataFrame to dict for display
        result_data = result_df.head(20).to_dict('records')
        result_summary = f"{len(result_df)} rows returned"

        # Generate insights if needed
        insights_text = ""
        if needs_insights:
            # Check if this is health lever data
            if 'Health Lever' in result_df.columns:
                lever_name = None
                # Try to extract lever name from question
                for lever in ['Career', 'Cultural', 'Digital & Tech', 'Financial',
                            'Intellectual', 'Mental', 'Organization', 'Physiological',
                            'Social', 'Spiritual']:
                    if lever.lower() in question.lower():
                        lever_name = f"{lever} Health"
                        break

                insights_text = derive_lever_insights(result_df, lever_name)
                insights_text = f"\n\n[INSIGHTS]\n{insights_text}"

            # Identify problem areas if Score column exists
            if 'Score' in result_df.columns or 'score' in result_df.columns:
                problems = identify_problem_areas(result_df, threshold=30.0)
                if problems:
                    insights_text += f"\n\n[PROBLEM AREAS]\nAreas with low scores (< 30%):\n"
                    for problem in problems[:5]:
                        insights_text += f"  - {problem}\n"

        # Build the response
        prompt = f"""Convert this data into a clear, natural language response.

Question: {question}
Context: {context_str}

Data summary: {result_summary}
Data sample:
{json.dumps(result_data[:5], indent=2)}

{insights_text}

Provide a concise, helpful answer that:
1. Directly answers the question
2. Includes specific numbers from the data
3. Highlights key findings
4. Is easy to understand

Answer:"""

        try:
            answer = await llm_client.generate(prompt, max_tokens=500, temperature=0.3)

            # Add data preview if small dataset
            if len(result_df) <= 20:
                data_preview = "\n\n[DATA PREVIEW]\n" + json.dumps(result_data[:10], indent=2)
                if len(result_df) > 10:
                    data_preview += f"\n... and {len(result_df) - 10} more rows"
                answer += data_preview
            else:
                answer += f"\n\n[DATA] {len(result_df)} total rows"

            return answer
        except Exception as e:
            logger.error("response_synthesis_failed", error=str(e))
            # Fallback to simple data display
            return f"Found {len(result_df)} results:\n\n{json.dumps(result_data[:10], indent=2)}"

    def set_company_name(self, session_id: str, company_name: str):
        """Set company name for web research enrichment"""
        self.company_names[session_id] = company_name
        logger.info("company_name_set", session=session_id, company=company_name)

    def get_company_name(self, session_id: str) -> Optional[str]:
        """Get company name for session"""
        return self.company_names.get(session_id)

    def _switch_company_context(self, company_name: str):
        """
        Switch active company and clear stale in-session state so new questions
        operate only on the newly selected company.
        """
        previous = self.current_company
        self.current_company = company_name
        self.set_company_name(self.session_id, company_name)

        # Clear per-session query cache (old company answers should not leak)
        query_cache.clear_session(self.session_id)

        # Clear conversation context for clean follow-ups on new company
        conv_context = get_context(self.session_id)
        conv_context.history = []
        conv_context.entities_mentioned = {}
        conv_context.current_topic = None
        conv_context.awaiting_company_name = False

        # Optional memory cleanup: clear old company from supabase cache if changed
        if previous and previous.lower() != company_name.lower():
            try:
                self.data_source_manager.clear_supabase_cache(previous)
            except Exception:
                pass


async def main():
    """Entry point for CLI"""
    cli = SurveyInsightsCLI()
    await cli.run()


if __name__ == "__main__":
    asyncio.run(main())
