import pandas as pd
from src.datasets.multi_dataset_manager import dataset_manager
from src.datasets.query_planner import query_planner
from src.datasets.column_mapper import ColumnMapper
from src.agent.conversation_context import get_context
from src.utils.llm_client import llm_client
from src.utils.query_cache import query_cache
from src.utils.web_researcher import (
    classify_question_type,
    enrich_answer_with_research,
    needs_company_name
)
from src.utils.question_intent_engine import question_intent_engine
from src.utils.answer_composer import answer_composer
from src.utils.logger import get_logger

logger = get_logger(__name__)

class Agent:
    """Main agent orchestrator with context awareness"""

    def __init__(self):
        self.company_names = {}  # session_id -> company_name

    def set_company_name(self, session_id: str, company_name: str):
        """Set company name for a session"""
        self.company_names[session_id] = company_name
        logger.info("company_name_set", session=session_id, company=company_name)

        # Clear cache when company name is set
        # This ensures previously cached basic answers get replaced with enriched ones
        query_cache.clear_session(session_id)
        logger.info("cache_cleared_for_research", session=session_id)

    def get_company_name(self, session_id: str) -> str:
        """Get company name for a session"""
        return self.company_names.get(session_id)

    async def process_question(
        self,
        question: str,
        session_id: str
    ) -> str:
        """Process user question with error handling"""

        logger.info("processing_question", question=question[:100], session=session_id)

        try:
            return await self._process_question_internal(question, session_id)
        except Exception as e:
            logger.error("question_processing_failed", error=str(e), session=session_id)
            return f"I encountered an issue: {str(e)}\n\nPlease try rephrasing your question or check if your data is properly loaded."

    async def _process_question_internal(
        self,
        question: str,
        session_id: str
    ) -> str:
        """Internal question processing logic"""

        # Get dataset context
        context = dataset_manager.get_context(session_id)
        if not context:
            return "No datasets loaded. Please upload datasets first."

        # Get conversation context early for company name detection
        conv_context = get_context(session_id)

        # Check if this is a company name response (without "company:" prefix)
        if conv_context.awaiting_company_name and conv_context.is_company_name_response(question):
            company_name = question.strip()
            self.set_company_name(session_id, company_name)
            conv_context.awaiting_company_name = False
            logger.info("company_name_detected_implicitly", company=company_name)
            return f"[OK] Company name set to: {company_name}\n\nNow I can provide industry insights! Feel free to ask your question again or continue with new questions."

        # Check cache first
        cached = query_cache.get(question, session_id)
        if cached is not None:
            cached_df, cached_response = cached
            logger.info("returning_cached_response", question=question[:50])

            # Still update conversation context for follow-ups
            topic = conv_context.extract_topic(question, cached_response)
            conv_context.add_exchange(
                question,
                cached_response,
                {'topic': topic} if topic else {}
            )

            return f"{cached_response}\n\n[Retrieved from cache]"

        # Resolve references (it, that, etc.)
        resolved_question = conv_context.resolve_references(question)

        # Get column names for mapping
        dataset = list(context.datasets.values())[0]
        columns = [col.name for col in dataset.columns]

        # Map user terms to column names
        mapper = ColumnMapper(columns)
        mapped_question = mapper.map_question(resolved_question)

        # Add conversation context
        context_str = conv_context.get_context_for_question(mapped_question)

        # Get dataframes
        dataframes = dataset_manager.get_dataframes(session_id)
        first_df = list(dataframes.values())[0] if dataframes else None

        # Deterministic intent-driven path (10 explicit question types).
        company_name = self.get_company_name(session_id)
        deterministic = None
        if first_df is not None:
            deterministic = question_intent_engine.answer(
                question=question,
                mapped_question=mapped_question,
                df=first_df,
                company_name=company_name
            )

        if deterministic and deterministic.get("handled"):
            result_df = deterministic["result_df"]
            response = await answer_composer.compose(
                question=question,
                result_df=result_df,
                company_name=company_name,
                question_type=deterministic.get("question_type"),
                base_response=deterministic.get("response"),
                conversation_context=context_str,
            )
            logger.info("intent_engine_handled", question_type=deterministic.get("question_type"))
        else:
            # Fallback to LLM query planner
            result_df = await query_planner.execute_query(
                mapped_question,
                context,
                dataframes,
                conversation_context=context_str
            )
            response = await answer_composer.compose(
                question=question,
                result_df=result_df,
                company_name=company_name,
                question_type="query_planner",
                base_response=await self._synthesize_response(
                    mapped_question,
                    result_df,
                    context_str
                ),
                conversation_context=context_str,
            )

        # Check if question needs web research (7 question types)
        question_type = classify_question_type(question)
        company_name = self.get_company_name(session_id)

        if question_type == 'web_research':
            logger.info("web_research_question_detected", question=question[:50])

            # Check if we need to ask for company name
            if needs_company_name(question, company_name):
                # Return data answer + prompt for company name
                response_with_prompt = f"""{response}

---
To provide industry insights and best practices, could you share your company name?
(Type: "company: [Your Company Name]" or just continue with more questions)"""

                # DON'T cache when asking for company name
                # Once company name is provided, cache will be cleared and
                # the enriched response will be cached properly

                # Set flag so next input is recognized as company name
                conv_context.awaiting_company_name = True

                conv_context.add_exchange(
                    question,
                    response_with_prompt,
                    {'topic': conv_context.extract_topic(question, response)}
                )

                return response_with_prompt

            # Have company name - enrich with web research
            logger.info("enriching_with_web_research", company=company_name or "General")
            response = await enrich_answer_with_research(
                response,
                question,
                company_name
            )
            response += "\n\n[Enhanced with industry research]"

        # Store in cache
        query_cache.set(question, session_id, result_df, response)

        # Extract topic and update context
        topic = conv_context.extract_topic(question, response)
        conv_context.add_exchange(
            question,
            response,
                {'topic': topic} if topic else {}
            )

        logger.info("question_processed", session=session_id)
        return response

    async def _synthesize_response(
        self,
        question: str,
        data: pd.DataFrame,
        context: str = ""
    ) -> str:
        """Convert data to natural language response with context"""
        from src.utils.insights import derive_lever_insights, identify_problem_areas, summarize_dataframe

        # Check if this is an insights question
        question_lower = question.lower()
        needs_insights = any(word in question_lower for word in [
            'insight', 'derive', 'analysis', 'what does', 'tell me about',
            'problem', 'concern', 'issue', 'low', 'high', 'best', 'worst'
        ])

        # Try to derive insights if appropriate
        insights_text = ""
        if needs_insights and not data.empty:
            # Check if data has lever statistics structure
            has_stats = any(col in data.columns for col in ['avg_score', 'count_0', 'count_100'])

            if has_stats:
                # Extract lever name from question if present
                lever_name = None
                for idx in data.index:
                    if str(idx).lower() in question_lower:
                        lever_name = idx
                        break

                insights_text = "\n\n" + derive_lever_insights(data, lever_name)

                # Also identify problem areas if asking about issues
                if any(word in question_lower for word in ['problem', 'concern', 'issue', 'low']):
                    problem_areas = identify_problem_areas(data)
                    if problem_areas:
                        insights_text += f"\n\n**Areas of concern**: {', '.join(problem_areas)}"

        # Convert dataframe to readable format
        data_str = data.to_string(index=True, max_rows=20)

        context_section = ""
        if context:
            context_section = f"\nPrevious conversation:\n{context}\n"

        prompt = f"""Answer this question based on the data provided.

{context_section}
Current Question: {question}

Data:
{data_str}
{insights_text}

Provide a clear, concise answer. Be natural and conversational.
If this is a follow-up question, reference the previous context naturally.
If insights are provided above, incorporate them into your answer.
"""

        return await llm_client.generate(prompt, max_tokens=500)

# Global instance
agent = Agent()
