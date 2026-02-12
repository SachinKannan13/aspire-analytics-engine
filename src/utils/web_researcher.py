"""
Web research integration for enriching data insights with external context
"""
from typing import Optional, List, Dict, Any
from src.utils.llm_client import llm_client
from src.utils.logger import get_logger
from src.utils.question_intent_engine import question_intent_engine

logger = get_logger(__name__)


def classify_question_type(question: str) -> str:
    """
    Classify question as needing data-only or data + web research.

    Returns:
        'data_only' - Answer from CSV data only (3 types)
        'web_research' - Answer from data + web search (7 types)
    """
    subtype = question_intent_engine.classify(question)
    if subtype in {"count", "raw_score", "list"}:
        return "data_only"
    return "web_research"


def classify_question_subtype(question: str) -> str:
    """Return one of the 10 explicit question subtypes."""
    return question_intent_engine.classify(question)


async def research_similar_companies(
    topic: str,
    company_name: Optional[str] = None,
    industry: Optional[str] = None
) -> Dict[str, Any]:
    """
    Research how similar companies approach a specific topic.

    Args:
        topic: The topic to research (e.g., "low career health scores")
        company_name: Optional company name for context
        industry: Optional industry for more relevant results

    Returns:
        Dict with research findings
    """
    # Build search query
    search_terms = []

    if company_name:
        search_terms.append(company_name)

    if industry:
        search_terms.append(industry)

    search_terms.extend([
        topic,
        "best practices",
        "solutions",
        "approaches"
    ])

    search_query = " ".join(search_terms)

    logger.info("web_research_started", query=search_query[:100])

    # Note: In production, use actual web search API
    # For now, simulate with LLM knowledge
    research_prompt = f"""Based on general business knowledge, provide insights on:

Topic: {topic}
Company context: {company_name or 'General'}
Industry: {industry or 'General'}

Provide:
1. Common approaches companies use to address this
2. Best practices from successful companies
3. Typical solutions and strategies
4. Key recommendations

Keep it concise (3-5 bullet points per section).
"""

    research_result = await llm_client.generate(research_prompt, max_tokens=800)

    return {
        'query': search_query,
        'findings': research_result,
        'sources': 'General business knowledge'  # In production: actual source URLs
    }


async def enrich_answer_with_research(
    data_answer: str,
    question: str,
    company_name: Optional[str] = None
) -> str:
    """
    Enrich a data-based answer with web research insights.

    Args:
        data_answer: The answer derived from CSV data
        question: Original user question
        company_name: Optional company name for context

    Returns:
        Enhanced answer combining data + research
    """
    # Extract topic from data answer
    topic_extraction_prompt = f"""From this data analysis, extract the main topic/issue being discussed:

Data Answer: {data_answer[:500]}

Extract just the core topic in 2-5 words (e.g., "low career health scores", "employee retention issues").
"""

    topic = await llm_client.generate(topic_extraction_prompt, max_tokens=50)
    topic = topic.strip().strip('"').strip("'")

    logger.info("extracted_research_topic", topic=topic)

    # Research similar companies' approaches
    research = await research_similar_companies(
        topic=topic,
        company_name=company_name
    )

    # Combine data answer with research
    enriched_prompt = f"""Combine these two sources of information into a comprehensive answer:

USER QUESTION: {question}

YOUR DATA ANALYSIS:
{data_answer}

INDUSTRY RESEARCH & BEST PRACTICES:
{research['findings']}

Create a cohesive answer that:
1. Starts with the data findings
2. Then adds context from research
3. Provides actionable recommendations based on both

Keep it conversational and practical.
"""

    enriched_answer = await llm_client.generate(enriched_prompt, max_tokens=1000)

    return enriched_answer


def needs_company_name(question: str, company_name: Optional[str]) -> bool:
    """
    Determine if we should ask for company name for better context.

    Args:
        question: User question
        company_name: Current company name (if any)

    Returns:
        True if we should prompt for company name
    """
    q = question.lower()

    # If already have company name, don't ask again
    if company_name:
        return False

    # Ask for company name if question involves:
    # - Recommendations, insights, or best practices
    # - Industry-specific context would help
    context_keywords = [
        'recommend', 'suggest', 'best practice', 'insight',
        'solution', 'approach', 'strategy', 'improve'
    ]

    return any(keyword in q for keyword in context_keywords)
