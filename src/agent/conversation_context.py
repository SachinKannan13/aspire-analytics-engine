"""
Conversation context tracking for follow-up questions
"""
from typing import List, Dict, Optional
from datetime import datetime

class ConversationContext:
    """Tracks conversation history for context-aware responses"""

    def __init__(self):
        self.history: List[Dict] = []
        self.max_history = 5  # Keep last 5 exchanges
        self.current_topic = None
        self.entities_mentioned = {}
        self.awaiting_company_name = False  # Track if we just asked for company name

    def add_exchange(self, question: str, answer: str, entities: Dict = None):
        """Add a Q&A exchange to history"""
        self.history.append({
            'question': question,
            'answer': answer,
            'entities': entities or {},
            'timestamp': datetime.now()
        })

        # Keep only recent history
        if len(self.history) > self.max_history:
            self.history = self.history[-self.max_history:]

        # Update entities
        if entities:
            self.entities_mentioned.update(entities)

    def get_context_for_question(self, question: str) -> str:
        """Get relevant context for a new question"""
        if not self.history:
            return ""

        # Build context from recent exchanges
        context_parts = []
        for exchange in self.history[-3:]:  # Last 3 exchanges
            context_parts.append(f"Previous Q: {exchange['question']}")
            context_parts.append(f"Previous A: {exchange['answer'][:200]}...")

        return "\n".join(context_parts)

    def resolve_references(self, question: str) -> str:
        """Resolve references like 'it', 'them', 'that' to actual entities"""
        if not self.history:
            return question

        last_exchange = self.history[-1]

        # Simple reference resolution
        resolved = question

        # Replace "it" or "that" with last mentioned entity
        if any(word in question.lower() for word in ['it', 'that', 'this']):
            if 'topic' in last_exchange.get('entities', {}):
                topic = last_exchange['entities']['topic']
                resolved = resolved.replace(' it ', f' {topic} ')
                resolved = resolved.replace(' It ', f' {topic} ')
                resolved = resolved.replace(' that ', f' {topic} ')
                resolved = resolved.replace(' That ', f' {topic} ')

        return resolved

    def extract_topic(self, question: str, answer: str) -> Optional[str]:
        """Extract main topic from Q&A for context"""
        # Simple topic extraction - look for capitalized entities
        import re

        # Extract quoted terms or capitalized phrases from answer
        topics = re.findall(r'\*\*([^*]+)\*\*', answer)
        if topics:
            return topics[0]

        # Fall back to question
        words = question.split()
        for word in words:
            if word[0].isupper() and len(word) > 3:
                return word

        return None

    def is_company_name_response(self, text: str) -> bool:
        """Check if text looks like a company name response"""
        text_clean = text.strip()

        # Empty or very long text is not a company name
        if not text_clean or len(text_clean) > 100:
            return False

        # If it contains question marks or multiple sentences, not a company name
        if '?' in text_clean or text_clean.count('.') > 1:
            return False

        # If it starts with common question words, not a company name
        question_words = ['what', 'how', 'why', 'when', 'where', 'who', 'which', 'show', 'tell', 'give', 'list']
        if any(text_clean.lower().startswith(word) for word in question_words):
            return False

        # Short text (1-5 words) that doesn't look like a question is likely a company name
        words = text_clean.split()
        if 1 <= len(words) <= 5:
            return True

        return False

# Global instance per session
contexts = {}

def get_context(session_id: str) -> ConversationContext:
    """Get or create context for session"""
    if session_id not in contexts:
        contexts[session_id] = ConversationContext()
    return contexts[session_id]
