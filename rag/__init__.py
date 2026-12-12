"""
RAG (Retrieval-Augmented Generation) pipeline — Phase 6.

Modules:
  ingest         P6-1  Document parsing, chunking
  vector_store   P6-2  VectorStoreService protocol + InMemoryVectorStore
  graph_store    P6-3  GraphStoreService protocol + InMemoryGraphStore + typed traversals
  retriever      P6-4  HybridRetriever (semantic + BM25 + RRF + rerank)
  sql_retrieval  P6-5  SQLRetriever, SQL templates, validate_sql()
"""
