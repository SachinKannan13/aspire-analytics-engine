"""
Intent-driven question engine for deterministic analytics.

Provides explicit handling for 10 question types:
1. count
2. raw_score
3. list
4. insights
5. recommendations
6. best_practices
7. solutions
8. approaches
9. benchmarking
10. trends
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
import re
import pandas as pd

from src.utils.query_helpers import compute_lever_stats
from src.utils.logger import get_logger

logger = get_logger(__name__)


QUESTION_TYPES = [
    "count",
    "raw_score",
    "list",
    "insights",
    "recommendations",
    "best_practices",
    "solutions",
    "approaches",
    "benchmarking",
    "trends",
]


class QuestionIntentEngine:
    """Deterministic, calculation-first question handler."""

    def classify(self, question: str) -> str:
        q = question.lower().strip()

        if any(k in q for k in ["how many", "count", "number of", "total"]):
            return "count"
        if any(k in q for k in ["list", "show all", "display all", "give me all"]):
            return "list"
        if any(k in q for k in ["benchmark", "vs", "versus", "compare to", "relative to"]):
            return "benchmarking"
        if any(k in q for k in ["trend", "over time", "monthly", "quarterly", "yearly"]):
            return "trends"
        if any(k in q for k in ["best practice", "best practices"]):
            return "best_practices"
        if any(k in q for k in ["approach", "plan", "roadmap", "strategy"]):
            return "approaches"
        if any(k in q for k in ["recommend", "recommendation", "what should", "improve"]):
            return "recommendations"
        if any(k in q for k in ["solution", "fix", "resolve"]):
            return "solutions"
        if any(k in q for k in ["insight", "derive", "analysis", "analyze"]):
            return "insights"
        if any(k in q for k in ["score", "average", "avg", "mean"]):
            return "raw_score"

        # Default pragmatic type.
        return "insights"

    def answer(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Return deterministic response for recognized question types.
        """
        qtype = self.classify(question)

        # Safety contract: deterministic question types must always return handled=True.
        if qtype not in QUESTION_TYPES:
            return {
                "handled": True,
                "question_type": "insights",
                "result_df": pd.DataFrame(),
                "response": "The requested computation could not be completed due to missing columns or filters in the dataset.",
            }

        try:
            if self._force_calculation_mode(question):
                result_df, response = self._execute_precise_calculation(question, df)
                return {
                    "handled": True,
                    "question_type": "calculation",
                    "result_df": result_df,
                    "response": response,
                }

            # Deterministic response even for visualization-style prompts.
            if self._should_defer_to_planner(question):
                return {
                    "handled": True,
                    "question_type": qtype,
                    "result_df": pd.DataFrame(),
                    "response": "Visualization-style requests are not directly renderable in CLI. Ask for the underlying table/summary and I will compute it deterministically.",
                }

            handler_map = {
                "count": self._handle_count,
                "raw_score": self._handle_raw_score,
                "list": self._handle_list,
                "insights": self._handle_insights,
                "recommendations": self._handle_recommendations,
                "best_practices": self._handle_best_practices,
                "solutions": self._handle_solutions,
                "approaches": self._handle_approaches,
                "benchmarking": self._handle_benchmarking,
                "trends": self._handle_trends,
            }
            result_df, response = handler_map[qtype](question, mapped_question, df, company_name)
            return {
                "handled": True,
                "question_type": qtype,
                "result_df": result_df,
                "response": response,
            }
        except Exception as e:
            logger.warning("intent_engine_safe_fallback", error=str(e), question_type=qtype)
            return {
                "handled": True,
                "question_type": qtype,
                "result_df": pd.DataFrame(),
                "response": "The requested computation could not be completed due to missing columns or filters in the dataset.",
            }

    def _should_defer_to_planner(self, question: str) -> bool:
        q = question.lower()
        planner_only_tokens = [
            "chart", "plot", "graph", "visual", "visualize", "dashboard",
            "histogram", "scatter", "bar chart", "line chart", "pie chart",
        ]
        return any(token in q for token in planner_only_tokens)

    def _force_calculation_mode(self, question: str) -> bool:
        """
        Detect if the question demands strict numeric calculation.
        """
        q = question.lower()
        calculation_tokens = [
            "how many",
            "count",
            "number of",
            "total",
            "sum",
            "average",
            "mean",
            "median",
            "min",
            "max",
            "percentage",
            "ratio",
            "distribution",
            "group by",
            "per",
            "each",
            "distinct",
            "unique",
            "wise",
        ]
        return any(token in q for token in calculation_tokens)

    def _normalize_text(self, text: str) -> str:
        t = text.lower().replace("&", " and ")
        t = re.sub(r"[^a-z0-9\s]", " ", t)
        t = re.sub(r"\s+", " ", t).strip()
        return t

    def _find_column(self, df: pd.DataFrame, candidates: list[str]) -> Optional[str]:
        for c in candidates:
            if c in df.columns:
                return c
        norm_cols = {self._normalize_text(c): c for c in df.columns}
        for c in candidates:
            key = self._normalize_text(c)
            if key in norm_cols:
                return norm_cols[key]
        return None

    def _score_column(self, df: pd.DataFrame) -> Optional[str]:
        score = self._find_column(df, ["Score", "score", "User_Response_Value"])
        if score:
            return score
        for col in df.columns:
            if "score" in col.lower():
                return col
        return None

    def _employee_id_column(self, df: pd.DataFrame) -> Optional[str]:
        return self._find_column(
            df,
            [
                "Employee_Code", "Employee Code", "Employee_ID", "Employee ID",
                "Emp_Code", "Emp ID", "Employee Number", "Staff_ID", "User_ID",
                "User ID", "User_Code", "Person_ID", "Person ID"
            ],
        )

    def _clean_identifier(self, series: pd.Series) -> pd.Series:
        s = series.astype(str).str.strip()
        invalid = {"", "nan", "none", "null"}
        return s[~s.str.lower().isin(invalid)]

    def _numeric_columns(self, df: pd.DataFrame) -> list[str]:
        cols: list[str] = []
        for col in df.columns:
            s = df[col]
            if pd.api.types.is_numeric_dtype(s):
                cols.append(col)
                continue
            converted = pd.to_numeric(s, errors="coerce")
            if len(s) and (converted.notna().sum() / len(s) >= 0.7):
                cols.append(col)
        return cols

    def _best_numeric_column(self, question: str, df: pd.DataFrame) -> Optional[str]:
        qn = self._normalize_text(question)
        score_col = self._score_column(df)
        if any(token in qn for token in ["score", "health", "sentiment", "rating"]) and score_col:
            return score_col

        numeric_cols = self._numeric_columns(df)
        if not numeric_cols:
            return None

        best = None
        best_len = -1
        for col in numeric_cols:
            coln = self._normalize_text(col)
            if coln and (coln in qn or qn in coln):
                if len(coln) > best_len:
                    best = col
                    best_len = len(coln)
        return best or score_col or numeric_cols[0]

    def _aggregate_op(self, question: str) -> str:
        q = question.lower()
        if any(k in q for k in ["max", "highest", "top", "maximum"]):
            return "max"
        if any(k in q for k in ["min", "lowest", "bottom", "minimum"]):
            return "min"
        if any(k in q for k in ["median", "p50"]):
            return "median"
        return "mean"

    def _metric_unit(self, col_name: str) -> str:
        return "%" if "score" in col_name.lower() else ""

    def _lever_column(self, df: pd.DataFrame) -> Optional[str]:
        return self._find_column(df, ["Health_Lever", "Health Lever", "lever"])

    def _prepare_score(self, df: pd.DataFrame, score_col: str) -> pd.Series:
        raw = df[score_col]
        if raw.dtype == "object":
            raw = raw.astype(str).str.strip().str.replace("%", "", regex=False)
        return pd.to_numeric(raw, errors="coerce")

    def _to_int(self, value: Any) -> int:
        try:
            if pd.isna(value):
                return 0
            return int(value)
        except Exception:
            return 0

    def _target_lever(self, question: str, df: pd.DataFrame, lever_col: str) -> Optional[str]:
        values = df[lever_col].dropna().astype(str).str.strip().drop_duplicates().tolist()
        if not values:
            return None
        qn = self._normalize_text(question)
        best = None
        best_len = -1
        for v in values:
            vn = self._normalize_text(v)
            if vn and (vn in qn or qn in vn):
                if len(vn) > best_len:
                    best = v
                    best_len = len(vn)
        return best

    def _best_group_col(self, question: str, df: pd.DataFrame) -> Optional[str]:
        qn = self._normalize_text(question)
        candidates = [
            "Department", "Designation", "Business_Unit", "Location", "Gender",
            "Generation", "Tenure_Bucket", "Category", "Theme", "Health_Lever",
            "Health Lever"
        ]
        for c in candidates:
            col = self._find_column(df, [c])
            if not col:
                continue
            cn = self._normalize_text(col)
            if cn in qn:
                return col

        for c in df.columns:
            if df[c].dtype == "object":
                return c
        return None

    def _department_column(self, df: pd.DataFrame) -> Optional[str]:
        return self._find_column(df, ["Department", "Dept", "Function", "Business_Unit", "Business Unit"])

    def _apply_filters(self, df: pd.DataFrame, filters: Dict[str, str]) -> pd.DataFrame:
        out = df
        for col, val in filters.items():
            norm_val = self._normalize_text(val)
            out = out[
                out[col]
                .astype(str)
                .map(self._normalize_text)
                .str.contains(re.escape(norm_val), regex=True, na=False)
            ]
        return out

    def _infer_filters(self, question: str, df: pd.DataFrame) -> Dict[str, str]:
        """
        Infer column filters from natural language using dataset values.
        Example: 'employees in Chennai' -> {'Location': 'Chennai'}
        """
        qn = self._normalize_text(question)
        filters: Dict[str, str] = {}

        for col in df.columns:
            if not (df[col].dtype == "object" or str(df[col].dtype).startswith("string")):
                continue
            values = (
                df[col]
                .dropna()
                .astype(str)
                .str.strip()
                .loc[lambda s: s != ""]
                .drop_duplicates()
            )
            if values.empty or len(values) > 250:
                continue

            best_val = None
            best_len = -1
            for raw_val in values.tolist():
                vn = self._normalize_text(raw_val)
                if len(vn) < 3:
                    continue
                if re.search(rf"\b{re.escape(vn)}\b", qn):
                    if len(vn) > best_len:
                        best_val = raw_val
                        best_len = len(vn)
            if best_val is not None:
                filters[col] = str(best_val)

        return filters

    def _detect_count_target_column(self, question: str, df: pd.DataFrame) -> Optional[str]:
        qn = self._normalize_text(question)
        if any(k in qn for k in ["employee", "employees", "people", "staff", "users", "headcount"]):
            return self._employee_id_column(df)
        if "department" in qn or "departments" in qn or "dept" in qn:
            return self._department_column(df)

        # Try direct column-name mention
        best = None
        best_len = -1
        for col in df.columns:
            cn = self._normalize_text(col)
            if cn and re.search(rf"\b{re.escape(cn)}\b", qn):
                if len(cn) > best_len:
                    best = col
                    best_len = len(cn)
        return best

    def _universal_distinct_count(self, question: str, df: pd.DataFrame) -> Tuple[pd.DataFrame, str]:
        """
        Strict universal counting engine.
        - Entity/dimension asks -> distinct count
        - Explicit rows/records/entries asks -> row count
        - Unknown target -> controlled error (no silent row fallback)
        """
        qn = self._normalize_text(question)

        # Explicit row count intent
        if any(k in qn for k in ["records", "rows", "entries"]):
            return pd.DataFrame({"row_count": [len(df)]}), f"Exact row count: {len(df)}"

        # Dynamic target column detection from question terms
        best_col = None
        best_len = -1
        for col in df.columns:
            cn = self._normalize_text(col)
            if not cn:
                continue
            if re.search(rf"\b{re.escape(cn)}\b", qn):
                if len(cn) > best_len:
                    best_col = col
                    best_len = len(cn)

        if best_col and best_col in df.columns:
            series = self._clean_identifier(df[best_col])
            value = int(series.nunique())
            return (
                pd.DataFrame({"count_column": [best_col], "distinct_count": [value]}),
                f"Distinct `{best_col}` count: {value}",
            )

        # Employee-like fallback uses id column for distinct employee count
        if any(k in qn for k in ["employee", "employees", "people", "staff", "users", "headcount"]):
            id_col = self._employee_id_column(df)
            if id_col and id_col in df.columns:
                series = self._clean_identifier(df[id_col])
                value = int(series.nunique())
                return (
                    pd.DataFrame({"employee_id_column": [id_col], "distinct_count": [value]}),
                    f"Distinct employees: {value}",
                )

        raise ValueError("Count target could not be detected. Refusing to default to row count.")

    def _execute_precise_calculation(self, question: str, df: pd.DataFrame) -> Tuple[pd.DataFrame, str]:
        """
        Universal calculation engine.
        Dynamically detects target, filters, grouping, and aggregation.
        """
        filters = self._infer_filters(question, df)
        filtered_df = self._apply_filters(df, filters) if filters else df

        group_col = self._best_group_col(question, filtered_df)
        metric_col = self._best_numeric_column(question, filtered_df)
        target_col = self._detect_count_target_column(question, filtered_df)

        q = question.lower()
        asks_count = any(k in q for k in ["how many", "count", "number of", "total"])

        if asks_count:
            return self._universal_distinct_count(question, filtered_df)

        if metric_col and metric_col in filtered_df.columns:
            s = self._prepare_score(filtered_df, metric_col)
            if "sum" in q:
                value = float(s.sum())
            elif "median" in q:
                value = float(s.median())
            elif "min" in q:
                value = float(s.min())
            elif "max" in q:
                value = float(s.max())
            else:
                value = float(s.mean())
            return pd.DataFrame({"result": [value]}), f"Exact {metric_col} value: {value}"

        if group_col and group_col in filtered_df.columns:
            counts = (
                filtered_df[group_col]
                .astype(str)
                .str.strip()
                .value_counts()
                .reset_index()
            )
            counts.columns = [group_col, "count"]
            return counts, "Grouped exact counts computed."

        return pd.DataFrame({"result": [0]}), "No computable metric detected."

    def _ensure_df(self, data: Dict[str, Any]) -> pd.DataFrame:
        return pd.DataFrame([data])

    def _handle_count(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        q = question.lower()
        qn = self._normalize_text(question)
        group_col = self._best_group_col(question, df)
        employee_ask = any(k in q for k in ["employee", "employees", "people", "staff", "users", "headcount"])
        asks_department_count = any(k in qn for k in ["department", "departments", "dept"])
        employee_id_col = self._employee_id_column(df)
        filters = self._infer_filters(question, df)
        filtered_df = self._apply_filters(df, filters) if filters else df

        # Multi-count ask: e.g., "How many departments ... and how many employees in Chennai?"
        if employee_ask and asks_department_count:
            dept_col = self._department_column(df)
            dept_total = 0
            if dept_col and dept_col in df.columns:
                dept_total = int(self._clean_identifier(df[dept_col]).nunique())
            if employee_id_col:
                if employee_id_col in filtered_df.columns:
                    emp_total = int(self._clean_identifier(filtered_df[employee_id_col]).nunique())
                else:
                    emp_total = 0
            else:
                emp_total = len(filtered_df)
            where_text = (
                " with filters: " + ", ".join([f"{k}={v}" for k, v in filters.items()])
                if filters else ""
            )
            response = (
                f"Count summary for {company_name or 'the dataset'}:\n"
                f"- Total departments: {dept_total}\n"
                f"- Employees{where_text}: {emp_total}"
            )
            return self._ensure_df(
                {
                    "department_column": dept_col or "",
                    "employee_id_column": employee_id_col or "",
                    "total_departments": dept_total,
                    "employee_count_filtered": emp_total,
                }
            ), response

        if group_col and group_col in filtered_df.columns and any(k in q for k in ["by", "per", "each"]):
            if employee_ask and employee_id_col and employee_id_col in filtered_df.columns:
                ids = self._clean_identifier(filtered_df[employee_id_col])
                scoped = filtered_df.loc[ids.index, [group_col]].copy()
                scoped["_eid"] = ids
                counts = (
                    scoped
                    .groupby(group_col)["_eid"]
                    .nunique()
                    .sort_values(ascending=False)
                    .rename_axis(group_col)
                    .reset_index(name="employee_count")
                )
                total = int(counts["employee_count"].sum())
                response = (
                    f"Employee count by {group_col} for {company_name or 'the dataset'}:\n\n"
                    f"- Total distinct employees: {total}\n"
                    f"- Distinct {group_col}: {len(counts)}\n"
                    f"- Largest group: {counts.iloc[0][group_col]} ({int(counts.iloc[0]['employee_count'])})"
                )
                return counts, response

            counts = (
                filtered_df[group_col]
                .astype(str)
                .str.strip()
                .value_counts(dropna=False)
                .rename_axis(group_col)
                .reset_index(name="count")
            )
            total = int(counts["count"].sum())
            top3 = counts.head(3)
            concentration = (int(top3["count"].sum()) / total * 100.0) if total else 0.0
            response = (
                f"{group_col} count insights for {company_name or 'the dataset'}:\n\n"
                "Executive summary:\n"
                f"- Total records: {total}\n"
                f"- Distinct {group_col}: {len(counts)}\n"
                f"- Largest group: {counts.iloc[0][group_col]} ({int(counts.iloc[0]['count'])})\n\n"
                "Distribution signal:\n"
                f"- Top 3 groups account for {concentration:.1f}% of all records\n"
                f"- This indicates {'high' if concentration >= 60 else 'moderate/low'} concentration across {group_col}"
            )
            return counts, response

        target_col = self._detect_count_target_column(question, df)
        if employee_ask and employee_id_col and employee_id_col in filtered_df.columns:
            ids = self._clean_identifier(filtered_df[employee_id_col])
            distinct_employees = int(ids.nunique())
            where_text = (
                " with filters: " + ", ".join([f"{k}={v}" for k, v in filters.items()])
                if filters else ""
            )
            response = (
                f"Total employees at {company_name or 'this company'}{where_text}: {distinct_employees}\n"
                f"- Counted as distinct `{employee_id_col}` values."
            )
            return self._ensure_df({"employee_id_column": employee_id_col, "total_employees": distinct_employees}), response

        if employee_ask and not employee_id_col:
            return self._ensure_df({"total_records": len(filtered_df)}), (
                "Employee count requested, but no employee identifier column was found. "
                "Returned total filtered records instead."
            )

        if target_col and target_col in filtered_df.columns:
            target_series = self._clean_identifier(filtered_df[target_col])
            distinct_count = int(target_series.nunique())
            where_text = (
                " with filters: " + ", ".join([f"{k}={v}" for k, v in filters.items()])
                if filters else ""
            )
            response = (
                f"Distinct count for `{target_col}` at {company_name or 'this company'}{where_text}: {distinct_count}"
            )
            return self._ensure_df({"count_column": target_col, "distinct_count": distinct_count}), response

        if target_col and target_col not in filtered_df.columns:
            return self._ensure_df({"count_column": target_col, "distinct_count": 0}), (
                f"The requested count column `{target_col}` is not present in the dataset."
            )

        total = len(filtered_df)
        response = (
            f"Volume insight for {company_name or 'the dataset'}:\n"
            f"- Total records: {total}\n"
            "- Use grouped counts (by department/location/tenure) for more actionable breakdowns."
        )
        return self._ensure_df({"total_records": total}), response

    def _handle_raw_score(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        metric_col = self._best_numeric_column(question, df)
        if not metric_col:
            return self._ensure_df({"error": "No numeric column found"}), "No numeric column found for this aggregation."

        s = self._prepare_score(df, metric_col)
        op = self._aggregate_op(question)
        unit = self._metric_unit(metric_col)
        agg_value = {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "min": float(s.min()),
            "max": float(s.max()),
        }[op]
        summary = {
            "metric_column": metric_col,
            "aggregate": op,
            "value": agg_value,
            "avg_score": float(s.mean()),
            "median_score": float(s.median()),
            "min_score": float(s.min()),
            "max_score": float(s.max()),
            "responses": int(s.notna().sum()),
        }

        lever_col = self._lever_column(df)
        if lever_col:
            target = self._target_lever(question, df, lever_col)
            if target:
                scoped = df[df[lever_col].astype(str).str.strip().str.lower() == target.strip().lower()].copy()
                ss = self._prepare_score(scoped, metric_col)
                scoped_agg = {
                    "mean": float(ss.mean()),
                    "median": float(ss.median()),
                    "min": float(ss.min()),
                    "max": float(ss.max()),
                }[op]
                detail = {
                    "lever": target,
                    "metric_column": metric_col,
                    "aggregate": op,
                    "value": scoped_agg,
                    "avg_score": float(ss.mean()),
                    "median_score": float(ss.median()),
                    "p25_score": float(ss.quantile(0.25)) if ss.notna().sum() else float("nan"),
                    "p75_score": float(ss.quantile(0.75)) if ss.notna().sum() else float("nan"),
                    "responses": int(ss.notna().sum()),
                }
                iqr = detail["p75_score"] - detail["p25_score"] if detail["responses"] else float("nan")
                response = (
                    f"{target} metric analysis at {company_name or 'this company'}:\n\n"
                    f"- Requested {op}: {detail['value']:.2f}{unit} on `{metric_col}`\n"
                    "Central tendency:\n"
                    f"- Average: {detail['avg_score']:.1f}{unit}\n"
                    f"- Median: {detail['median_score']:.1f}{unit}\n\n"
                    "Spread:\n"
                    f"- P25: {detail['p25_score']:.1f}{unit}, P75: {detail['p75_score']:.1f}{unit}, IQR: {iqr:.1f}{unit}\n"
                    f"- Responses: {detail['responses']}"
                )
                return self._ensure_df(detail), response

        response = (
            f"Overall metric analysis for {company_name or 'the dataset'}:\n\n"
            f"- Requested {op}: {summary['value']:.2f}{unit} on `{metric_col}`\n"
            "Central tendency:\n"
            f"- Average: {summary['avg_score']:.1f}{unit}\n"
            f"- Median: {summary['median_score']:.1f}{unit}\n\n"
            "Range and scale:\n"
            f"- Range: {summary['min_score']:.1f}{unit} to {summary['max_score']:.1f}{unit}\n"
            f"- Responses: {summary['responses']}"
        )
        return self._ensure_df(summary), response

    def _handle_list(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        col = self._best_group_col(question, df)
        if not col:
            preview = pd.DataFrame({"columns": list(df.columns)})
            return preview, f"Available columns: {', '.join(list(df.columns)[:20])}"

        values = (
            df[col]
            .dropna()
            .astype(str)
            .str.strip()
            .loc[lambda s: s != ""]
            .drop_duplicates()
            .head(50)
        )
        out = pd.DataFrame({col: values.tolist()})
        response = (
            f"{col} listing for {company_name or 'the dataset'}:\n"
            f"- Unique values returned: {len(out)}\n"
            f"- Sample: {', '.join(out[col].astype(str).head(8).tolist())}\n"
            "- Use this as a valid filter set for more focused analysis."
        )
        return out, response

    def _lever_stats(self, df: pd.DataFrame) -> Optional[Tuple[pd.DataFrame, str, str]]:
        lever_col = self._lever_column(df)
        score_col = self._score_column(df)
        if not lever_col or not score_col:
            return None
        dfc = df.copy()
        dfc[score_col] = self._prepare_score(dfc, score_col)
        return compute_lever_stats(dfc, lever_col, score_col), lever_col, score_col

    def _handle_insights(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        stats_pack = self._lever_stats(df)
        if not stats_pack:
            return self._handle_raw_score(question, mapped_question, df, company_name)

        stats, lever_col, score_col = stats_pack
        target = self._target_lever(question, df, lever_col)
        scoped = df.copy()

        if target and target in stats.index:
            scoped = df[df[lever_col].astype(str).str.strip().str.lower() == target.strip().lower()].copy()
            scoped[score_col] = self._prepare_score(scoped, score_col)
            row = stats.loc[target]
            overall = float(stats["avg_score"].mean())
            rank = int(stats["avg_score"].rank(ascending=False, method="min").loc[target])
            total_levers = len(stats)
            avg_score = float(row["avg_score"])
            count_0 = self._to_int(row["count_0"])
            count_100 = self._to_int(row["count_100"])
            total = self._to_int(row["total_responses"])
            pct_0 = (count_0 / total * 100.0) if total else 0.0
            pct_100 = (count_100 / total * 100.0) if total else 0.0

            # Segment diagnostics: where outcomes vary most
            segment_lines = []
            for seg in ["Department", "Tenure_Bucket", "Generation", "Location", "Business_Unit"]:
                seg_col = self._find_column(scoped, [seg, seg.replace("_", " ")])
                if not seg_col:
                    continue
                g = scoped.groupby(seg_col)[score_col].agg(avg_score="mean", n="count").reset_index()
                g = g[g["n"] >= 5].dropna(subset=["avg_score"])
                if len(g) < 2:
                    continue
                worst = g.sort_values("avg_score", ascending=True).iloc[0]
                best = g.sort_values("avg_score", ascending=False).iloc[0]
                segment_lines.append(
                    f"- {seg_col}: {worst[seg_col]} ({worst['avg_score']:.1f}%, n={int(worst['n'])}) "
                    f"to {best[seg_col]} ({best['avg_score']:.1f}%, n={int(best['n'])})"
                )
                if len(segment_lines) >= 3:
                    break

            # Likely friction drivers from low-score responses
            low_df = scoped[scoped[score_col] == 0].copy()
            driver_lines = []
            for c in ["Category", "Theme", "Statement", "Question"]:
                col = self._find_column(low_df, [c])
                if not col or low_df.empty:
                    continue
                vc = low_df[col].astype(str).str.strip()
                vc = vc[vc.str.lower() != "nan"].value_counts().head(3)
                if vc.empty:
                    continue
                parts = ", ".join([f"{k} ({int(v)})" for k, v in vc.items()])
                driver_lines.append(f"- {col}: {parts}")
                if len(driver_lines) >= 2:
                    break

            rec_lines = []
            if pct_0 >= 20:
                rec_lines.append(
                    f"- High-risk cohort detected ({pct_0:.1f}% at 0%). Start with targeted remediation."
                )
            else:
                rec_lines.append(
                    f"- Strength is high ({pct_100:.1f}% at 100%); focus on converting the dissatisfied minority."
                )
            if segment_lines:
                rec_lines.append("- Prioritize interventions in the weakest segment bands above.")
            rec_lines.append("- Track monthly movement in average score and 0% response share.")

            response_parts = [
                f"{target} insights at {company_name or 'this company'}:",
                "",
                "Executive summary:",
                f"- Average score: {avg_score:.1f}% ({avg_score - overall:+.1f} pts vs company lever average {overall:.1f}%)",
                f"- Rank: #{rank} of {total_levers} levers",
                f"- Distribution quality: {count_100} at 100% ({pct_100:.1f}%) vs {count_0} at 0% ({pct_0:.1f}%)",
            ]
            if segment_lines:
                response_parts.extend(["", "Segment diagnostics:", *segment_lines])
            if driver_lines:
                response_parts.extend(["", "Likely friction drivers (from low-score responses):", *driver_lines])
            response_parts.extend(["", "Action priorities:", *rec_lines])
            response = "\n".join(response_parts)
            return stats.loc[[target]], response

        ranked = stats.sort_values("avg_score", ascending=False)
        top = ranked.head(1)
        bottom = ranked.tail(1)
        spread = float(top.iloc[0]["avg_score"] - bottom.iloc[0]["avg_score"])
        response = (
            f"Company-level lever insights for {company_name or 'this company'}:\n"
            f"- Highest lever: {top.index[0]} ({float(top.iloc[0]['avg_score']):.1f}%)\n"
            f"- Lowest lever: {bottom.index[0]} ({float(bottom.iloc[0]['avg_score']):.1f}%)\n"
            f"- Spread: {spread:.1f} points\n"
            f"- Recommendation: prioritize uplift on `{bottom.index[0]}` while preserving strengths in `{top.index[0]}`."
        )
        return ranked, response

    def _diagnostic_actions(self, stats: pd.DataFrame) -> Tuple[str, str, str]:
        worst = stats.sort_values("avg_score", ascending=True).iloc[0]
        best = stats.sort_values("avg_score", ascending=False).iloc[0]
        worst_name = stats.sort_values("avg_score", ascending=True).index[0]
        best_name = stats.sort_values("avg_score", ascending=False).index[0]
        return (
            f"Prioritize `{worst_name}` ({float(worst['avg_score']):.1f}%) for improvement.",
            f"Replicate patterns from `{best_name}` ({float(best['avg_score']):.1f}%).",
            "Track monthly delta in low-score (0%) response rate.",
        )

    def _handle_recommendations(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        stats_pack = self._lever_stats(df)
        if not stats_pack:
            base_df, _ = self._handle_raw_score(question, mapped_question, df, company_name)
            return base_df, "Insufficient lever structure for recommendations. Use score summary to define actions."
        stats, _, _ = stats_pack
        a1, a2, a3 = self._diagnostic_actions(stats)
        ordered = stats.sort_values("avg_score")
        worst = ordered.index[0]
        best = ordered.index[-1]
        response = (
            f"Recommendations for {company_name or 'this company'}:\n\n"
            "Priority diagnosis:\n"
            f"- Lowest lever: {worst} ({float(ordered.iloc[0]['avg_score']):.1f}%)\n"
            f"- Highest lever: {best} ({float(ordered.iloc[-1]['avg_score']):.1f}%)\n\n"
            "Action plan:\n"
            f"- {a1}\n"
            f"- {a2}\n"
            f"- {a3}"
        )
        return ordered, response

    def _handle_best_practices(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        stats_pack = self._lever_stats(df)
        if not stats_pack:
            return self._handle_recommendations(question, mapped_question, df, company_name)
        stats, _, _ = stats_pack
        _, a2, _ = self._diagnostic_actions(stats)
        ranked = stats.sort_values("avg_score", ascending=False)
        response = (
            f"Best-practice blueprint for {company_name or 'this company'}:\n\n"
            "What to standardize:\n"
            f"- {a2}\n"
            "- Convert high-performing segment behaviors into standard playbooks.\n"
            "- Use a 30/60/90 day review cadence on weakest lever outcomes.\n\n"
            "Governance:\n"
            "- Assign owners per lever and track KPI movement weekly."
        )
        return ranked, response

    def _handle_solutions(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        stats_pack = self._lever_stats(df)
        if not stats_pack:
            return self._handle_recommendations(question, mapped_question, df, company_name)
        stats, _, _ = stats_pack
        ordered = stats.sort_values("avg_score", ascending=True)
        worst_name = ordered.index[0]
        response = (
            f"Solution blueprint for {company_name or 'this company'}:\n\n"
            "Problem framing:\n"
            f"- Primary problem area: `{worst_name}`.\n"
            f"- Baseline score: {float(ordered.iloc[0]['avg_score']):.1f}%\n\n"
            "Solution design:\n"
            "- Segment affected cohorts, run targeted root-cause interviews, then deploy targeted interventions.\n"
            "- Measure lift by reduction in 0% responses and increase in average score.\n"
            "- If uplift < 5 points after one cycle, redesign intervention mix."
        )
        return ordered, response

    def _handle_approaches(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        stats_pack = self._lever_stats(df)
        if not stats_pack:
            return self._handle_recommendations(question, mapped_question, df, company_name)
        stats, _, _ = stats_pack
        ordered = stats.sort_values("avg_score")
        response = (
            f"Execution approach for {company_name or 'this company'}:\n\n"
            "Phase plan:\n"
            "- Phase 1: Diagnose lowest levers and affected segments.\n"
            "- Phase 2: Pilot interventions with measurable KPIs.\n"
            "- Phase 3: Scale what improves average scores and reduces 0% responses.\n\n"
            "Control metrics:\n"
            f"- Start with `{ordered.index[0]}` and track weekly score and low-score share."
        )
        return ordered, response

    def _handle_benchmarking(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        stats_pack = self._lever_stats(df)
        if not stats_pack:
            return self._handle_raw_score(question, mapped_question, df, company_name)
        stats, lever_col, _ = stats_pack
        target = self._target_lever(question, df, lever_col)
        company_avg = float(stats["avg_score"].mean())
        if target and target in stats.index:
            v = float(stats.loc[target, "avg_score"])
            response = (
                f"Benchmark for {target} at {company_name or 'this company'}:\n\n"
                "Relative position:\n"
                f"- Lever score: {v:.1f}%\n"
                f"- Company lever-average benchmark: {company_avg:.1f}%\n"
                f"- Gap: {v - company_avg:+.1f} points\n\n"
                "Interpretation:\n"
                f"- This lever is {'above' if v >= company_avg else 'below'} internal benchmark."
            )
            return stats.loc[[target]], response
        response = (
            f"Internal benchmark across levers at {company_name or 'this company'}:\n\n"
            "Benchmark summary:\n"
            f"- Mean lever score: {company_avg:.1f}%\n"
            f"- Top lever: {stats['avg_score'].idxmax()} ({float(stats['avg_score'].max()):.1f}%)\n"
            f"- Bottom lever: {stats['avg_score'].idxmin()} ({float(stats['avg_score'].min()):.1f}%)\n\n"
            "Interpretation:\n"
            "- Use top-lever practices as reference controls for weaker levers."
        )
        return stats.sort_values("avg_score", ascending=False), response

    def _handle_trends(
        self,
        question: str,
        mapped_question: str,
        df: pd.DataFrame,
        company_name: Optional[str]
    ) -> Tuple[pd.DataFrame, str]:
        score_col = self._score_column(df)
        if not score_col:
            return self._ensure_df({"error": "No score column found"}), "No score column found for trend analysis."
        dfc = df.copy()
        dfc[score_col] = self._prepare_score(dfc, score_col)

        # Time-based trend if date-like column exists.
        for date_col_name in ["DOJ", "Date", "created_at", "timestamp", "uploaded_at"]:
            date_col = self._find_column(dfc, [date_col_name])
            if not date_col:
                continue
            dt = pd.to_datetime(dfc[date_col], errors="coerce")
            valid = dt.notna().sum()
            if valid < 20:
                continue
            temp = dfc.loc[dt.notna(), [score_col]].copy()
            temp = temp[temp[score_col].notna()]
            if len(temp) < 20:
                continue
            temp["period"] = dt[dt.notna()].dt.to_period("M").astype(str)
            trend = temp.groupby("period")[score_col].mean().reset_index(name="avg_score")
            trend = trend.sort_values("period")
            if len(trend) >= 2:
                direction = "upward" if float(trend["avg_score"].iloc[-1]) >= float(trend["avg_score"].iloc[0]) else "downward"
                delta = float(trend["avg_score"].iloc[-1] - trend["avg_score"].iloc[0])
                response = (
                    f"Score trend ({direction}) for {company_name or 'this company'} based on `{date_col}`:\n\n"
                    "Trend summary:\n"
                    f"- Start: {trend.iloc[0]['avg_score']:.1f}% ({trend.iloc[0]['period']})\n"
                    f"- Latest: {trend.iloc[-1]['avg_score']:.1f}% ({trend.iloc[-1]['period']})\n"
                    f"- Net change: {delta:+.1f} points\n\n"
                    "Interpretation:\n"
                    "- Validate if trend aligns with intervention timelines."
                )
                return trend, response

        # Fallback proxy trend using tenure buckets.
        tenure_col = self._find_column(dfc, ["Tenure_Bucket", "Tenure Bucket", "Tenure"])
        if tenure_col:
            t = dfc.groupby(tenure_col)[score_col].mean().reset_index(name="avg_score")
            t = t.sort_values("avg_score", ascending=False)
            response = (
                f"Trend proxy using `{tenure_col}` for {company_name or 'this company'}:\n\n"
                "Cohort pattern:\n"
                f"- Highest cohort: {t.iloc[0][tenure_col]} ({t.iloc[0]['avg_score']:.1f}%)\n"
                f"- Lowest cohort: {t.iloc[-1][tenure_col]} ({t.iloc[-1]['avg_score']:.1f}%)\n\n"
                "Interpretation:\n"
                "- Treat this as cohort gradient, not strict time series."
            )
            return t, response

        # Final fallback.
        return self._handle_raw_score(question, mapped_question, df, company_name)


question_intent_engine = QuestionIntentEngine()
