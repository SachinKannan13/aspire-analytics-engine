"""
Answer composer for high-quality, evidence-grounded responses.

Keeps deterministic analytics as source of truth while improving
natural-language quality and structure.
"""
from __future__ import annotations

import json
import re
from typing import Optional
import pandas as pd

from src.utils.llm_client import llm_client
from src.utils.logger import get_logger

logger = get_logger(__name__)


class AnswerComposer:
    """Compose natural answers from deterministic/queried results."""

    async def compose(
        self,
        question: str,
        result_df: pd.DataFrame,
        *,
        company_name: Optional[str] = None,
        question_type: Optional[str] = None,
        base_response: Optional[str] = None,
        conversation_context: str = "",
    ) -> str:
        """
        Build a polished response while preserving numerical fidelity.
        """
        if result_df is None:
            return base_response or "No result data available."

        if result_df.empty:
            return base_response or "No matching records found."

        preview_rows = min(len(result_df), 12)
        preview_data = result_df.head(preview_rows).to_dict("records")
        context_section = (
            f"\nConversation context:\n{conversation_context}\n"
            if conversation_context else ""
        )
        company = company_name or "the company"
        qtype = question_type or "general"

        prompt = f"""You are an analytics response writer.
Create a high-quality answer grounded only in provided evidence.

Question: {question}
Company: {company}
Question type: {qtype}
{context_section}
Deterministic draft answer (if any):
{base_response or "None"}

Data preview ({preview_rows} rows):
{json.dumps(preview_data, indent=2)}

Rules:
1. Be natural, direct, and specific.
2. Use exact numbers from the data preview where referenced.
3. If question asks for insights/recommendations/solutions, include:
   - Key findings
   - What it means
   - Priority actions
4. Do not invent missing data.
5. Keep length concise-to-medium.
6. Never use external sources, citations, URLs, or bracketed references like [1].
"""

        try:
            answer = await llm_client.generate(prompt, max_tokens=700, temperature=0.2)
            if not answer or not answer.strip():
                return base_response or self._fallback(result_df, question, company_name)
            cleaned = answer.strip()
            cleaned = re.sub(r"\[\d+\]", "", cleaned)
            cleaned = re.sub(r"\s{2,}", " ", cleaned)
            return cleaned
        except Exception as e:
            logger.warning("answer_composition_failed", error=str(e))
            return base_response or self._fallback(result_df, question, company_name)

    def _fallback(self, result_df: pd.DataFrame, question: str, company_name: Optional[str]) -> str:
        rows = len(result_df)
        cols = len(result_df.columns)
        sample = result_df.head(5).to_dict("records")
        return (
            f"Here is the analysis for {company_name or 'the dataset'}.\n"
            f"- Question: {question}\n"
            f"- Result size: {rows} rows x {cols} columns\n"
            f"- Sample: {json.dumps(sample, indent=2)}"
        )


answer_composer = AnswerComposer()
