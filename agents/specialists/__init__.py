from agents.specialists.graph_agent import GraphAgent
from agents.specialists.research_agent import ResearchAgent
from agents.specialists.research_supervisor import ResearchSupervisorAgent
from agents.specialists.sql_agent import SQLAgent
from agents.specialists.synthesis_agent import AnswerSynthesisAgent
from agents.specialists.vector_agents import DocumentAgent, VectorRetrievalAgent
from agents.specialists.verification_agent import EvidenceVerificationAgent

ALL_AGENTS = [
    ResearchSupervisorAgent,
    ResearchAgent,
    DocumentAgent,
    VectorRetrievalAgent,
    SQLAgent,
    GraphAgent,
    EvidenceVerificationAgent,
    AnswerSynthesisAgent,
]

__all__ = [
    "ALL_AGENTS",
    "AnswerSynthesisAgent",
    "DocumentAgent",
    "EvidenceVerificationAgent",
    "GraphAgent",
    "ResearchAgent",
    "ResearchSupervisorAgent",
    "SQLAgent",
    "VectorRetrievalAgent",
]
